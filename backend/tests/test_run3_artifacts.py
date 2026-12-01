import csv
import json
import multiprocessing
import pickle

import numpy as np
import pandas as pd
import pytest
import torch

from lesioncam import train
from lesioncam.config import Config
from tools.reproduce_run3 import HISTORY, digest
from tools.run3_artifacts import (
    artifact_manifest, profile_digest, select_candidates, stage_artifacts, verify_candidate,
)
from tools.run3_training import ReadOnlyCache


@pytest.fixture
def reproduction(tmp_path):
    config = json.loads((HISTORY / "config.json").read_text())
    candidates = [
        {"fold": fold, "epoch": 5, "validationMacroAuc": score, "checkpointDigest": format(fold, "064x")}
        for fold, score in enumerate((0.9, 0.8, 0.91, 0.91, 0.87))
    ]
    work = tmp_path / "reproduction"
    work.mkdir()
    return work, config, candidates


def test_selection_uses_full_validation_score_and_lowest_fold_on_exact_ties(reproduction):
    _, _, candidates = reproduction
    for candidate in candidates:
        candidate["testMacroAuc"] = 1 if candidate["fold"] == 4 else 0
    assert select_candidates(list(reversed(candidates))) == 2
    candidates[3]["validationMacroAuc"] = 0.9100000000000001
    assert select_candidates(candidates) == 3
    for wrong in (candidates[:-1], [*candidates[:-1], candidates[0]]):
        with pytest.raises(ValueError, match="fold candidates"):
            select_candidates(wrong)
    candidates[0]["epoch"] = 4.5
    with pytest.raises(ValueError, match="epoch"):
        select_candidates(candidates)
    candidates[0]["epoch"] = 5
    candidates[0]["validationMacroAuc"] = float("nan")
    with pytest.raises(ValueError, match="validation macro AUC"):
        select_candidates(candidates)


def test_verified_history_checkpoint_and_validation_agree(reproduction, monkeypatch):
    work, config, _ = reproduction
    config = {**config, "epochs": 8, "patience": 2}
    directory = work / "fold0"
    directory.mkdir()
    scores = [0.98] * 5 + [0.91, 0.91, 0.87]
    with (directory / "history.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["epoch", "macro_auc"])
        writer.writerows(enumerate(scores))
    metrics = {"fold": 0, "best_epoch": 5, "val": {"macro_auc": scores[5]}}
    (directory / "metrics.json").write_text(json.dumps(metrics))
    model = {"fc.1.weight": torch.ones(3, 2048), "fc.1.bias": torch.ones(3)}
    checkpoint = {"fold": 0, "epoch": 5, "config": config, "model": model}
    torch.save(checkpoint, directory / "best.pt")
    report = {"status": "verified", "epochs": 8, "best_epoch": 5,
              "validation_macro_auc": 0.91, "validation_metrics": metrics["val"],
              "sha256": {p.name: digest(p) for p in directory.iterdir()}}
    original_load = torch.load

    def load(path, *, map_location, weights_only):
        assert map_location == "cpu" and weights_only is True
        return original_load(path, map_location=map_location, weights_only=weights_only)

    monkeypatch.setattr(torch, "load", load)
    assert verify_candidate(directory, 0, config, report)["epoch"] == 5
    checkpoint["epoch"] = 6
    torch.save(checkpoint, directory / "best.pt")
    with pytest.raises(ValueError, match="digest"):
        verify_candidate(directory, 0, config, report)
    report["sha256"]["best.pt"] = digest(directory / "best.pt")
    with pytest.raises(ValueError, match="checkpoint metadata"):
        verify_candidate(directory, 0, config, report)
    checkpoint["epoch"] = 5
    checkpoint["config"] = {**config, "dropout": 0.4}
    torch.save(checkpoint, directory / "best.pt")
    report["sha256"]["best.pt"] = digest(directory / "best.pt")
    with pytest.raises(ValueError, match="configuration"):
        verify_candidate(directory, 0, config, report)
    checkpoint["config"] = config
    checkpoint["model"]["fc.1.bias"] = torch.ones(2)
    torch.save(checkpoint, directory / "best.pt")
    report["sha256"]["best.pt"] = digest(directory / "best.pt")
    with pytest.raises(ValueError, match="head"):
        verify_candidate(directory, 0, config, report)


def test_stage_preserves_bytes_and_selection_and_detects_incompatible_manifest(reproduction):
    work, config, candidates = reproduction
    for candidate in candidates:
        checkpoint = work / "folds" / f"fold{candidate['fold']}" / "best.pt"
        checkpoint.parent.mkdir(parents=True)
        checkpoint.write_bytes(bytes([candidate["fold"]]) * 8)
        candidate["checkpointDigest"] = digest(checkpoint)
    trusted = work / "manifest.json"
    record = {"runId": "run", "candidates": candidates, "winner": candidates[2],
              "effectiveConfig": {"values": config}}
    trusted.write_text(json.dumps(record))
    before = trusted.read_bytes()
    primary, replacement = stage_artifacts(work, work.parent / "models", 0)
    assert (primary["fold"], replacement["fold"]) == (2, 0)
    assert (primary["role"], replacement["role"]) == ("validation-selected", "replacement-test")
    assert primary["modelId"] != replacement["modelId"]
    assert primary["profileDigest"] == replacement["profileDigest"]
    assert primary["profileDigest"] == "034182cb399790f7ce1e3c1913b6bf075c0a09befca25964ec613d62adadb85e"
    assert primary["profileDigest"] == profile_digest(dict(reversed(list(primary["profile"].items()))))
    for name, artifact in (("run3-reproduced", primary), ("replacement-check", replacement)):
        folder = work.parent / "models" / name
        assert artifact["artifactPath"] == "best.pt"
        assert (folder / artifact["artifactPath"]).read_bytes() == bytes([artifact["fold"]]) * 8
        manifest_path = folder / "manifest.json"
        assert json.loads(manifest_path.read_text()) == artifact
        linked = folder / artifact["reproductionManifest"]["path"]
        assert linked.resolve() == trusted
        assert artifact["reproductionManifest"]["sha256"] == digest(trusted)
    assert trusted.read_bytes() == before
    assert stage_artifacts(work, work.parent / "models", 0) == (primary, replacement)
    with pytest.raises(ValueError, match="distinct"):
        stage_artifacts(work, work.parent / "models", 2)
    folder = work.parent / "models/replacement-check"
    (folder / "manifest.json").write_text(json.dumps({**replacement, "artifactPath": "../best.pt"}))
    with pytest.raises(ValueError, match="activation manifest"):
        stage_artifacts(work, work.parent / "models", 0)
    (folder / "manifest.json").write_text(json.dumps({**replacement, "schemaVersion": True}))
    with pytest.raises(ValueError, match="activation manifest"):
        stage_artifacts(work, work.parent / "models", 0)
    with pytest.raises(ValueError, match="profile"):
        artifact_manifest({**record, "effectiveConfig": {"values": {**config, "classes": ["SK", "MEL", "NV"]}}},
                          record["winner"], "validation-selected", {})


def test_spawned_cache_preserves_research_loader_samples(tmp_path):
    config = Config()
    config.batch_size, config.num_workers = 32, 4
    source = np.random.default_rng(42).integers(0, 256, (36, 28, 31, 3), dtype=np.uint8)
    cache_path = tmp_path / "images.npy"
    np.save(cache_path, source)
    cache = pickle.loads(pickle.dumps(ReadOnlyCache(cache_path)))
    assert not cache.array.flags.writeable
    np.testing.assert_array_equal(cache.array, source)
    train_rows, val_rows, test_rows = np.arange(31, -1, -1), np.array([33, 32]), np.array([35, 34])
    assignment = pd.DataFrame({"label": np.arange(len(source)) % 3})
    expected = train._loaders(config, source, assignment, train_rows, val_rows, test_rows)
    actual = train._loaders(config, cache, assignment, train_rows, val_rows, test_rows)
    for index, (plain, mapped) in enumerate(zip(expected, actual)):
        assert mapped.num_workers == plain.num_workers == 4
        assert mapped.batch_size == plain.batch_size == 32
        assert mapped.drop_last == plain.drop_last == (index == 0)
        assert type(mapped.sampler) is type(plain.sampler)
        np.testing.assert_array_equal(mapped.dataset.rows, plain.dataset.rows)
        np.testing.assert_array_equal(mapped.dataset.labels, plain.dataset.labels)
        # Compare each role through unchanged transforms with identical random state.
        train.seed_everything(42)
        expected_image, expected_label = plain.dataset[0]
        train.seed_everything(42)
        actual_image, actual_label = mapped.dataset[0]
        torch.testing.assert_close(actual_image, expected_image, rtol=0, atol=0)
        assert actual_label == expected_label
    for loader in (expected[0], actual[0]):
        loader.multiprocessing_context = multiprocessing.get_context("spawn")
    train.seed_everything(42)
    expected_images, expected_labels = next(iter(expected[0]))
    train.seed_everything(42)
    images, labels = next(iter(actual[0]))
    torch.testing.assert_close(images, expected_images, rtol=0, atol=0)
    torch.testing.assert_close(labels, expected_labels, rtol=0, atol=0)
