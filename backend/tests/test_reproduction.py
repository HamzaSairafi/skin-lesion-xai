import math

import pandas as pd
import pytest

from tools.reproduce_run3 import (
    compare_assignments, compare_roles, effective_config, eligible_epoch,
    require_fresh, verify_recorded_config, winning_fold,
)


def test_config_remaps_only_machine_paths(tmp_path):
    baseline = {"seed": 42, "classes": ["MEL", "SK", "NV"], "work_dir": "/kaggle/working"}
    effective = effective_config(baseline, work_dir=tmp_path)
    assert effective == {**baseline, "work_dir": str(tmp_path)}
    assert baseline["work_dir"] == "/kaggle/working"
    with pytest.raises(ValueError, match="machine paths"):
        effective_config(baseline, seed=43)


def test_config_accepts_stage_two_defaults_and_rejects_recorded_drift():
    baseline = {"seed": 42, "amp": True}
    verify_recorded_config({**baseline, "cam_threshold": 0.5}, baseline)
    for actual in ({"seed": 43, "amp": True}, {"amp": True}, {"seed": 42, "amp": 1}):
        with pytest.raises(ValueError, match="Recorded settings changed"):
            verify_recorded_config(actual, baseline)


@pytest.fixture
def assignments():
    return pd.DataFrame([
        dict(image_id="A", partition="Training", label=0, width=100, height=120,
             dhash="0012", cluster=0, cluster_size=1, fold=0, image_path="/old/A"),
        dict(image_id="B", partition="Validation", label=1, width=100, height=120,
             dhash="0088", cluster=1, cluster_size=1, fold=1, image_path="/old/B"),
    ])


def test_assignment_order_and_paths_can_differ(assignments):
    actual = assignments.iloc[::-1].assign(image_path="C:/dataset")
    assert compare_assignments(actual, assignments) == {}


@pytest.mark.parametrize(("field", "value"), [
    ("image_id", "C"), ("partition", "Test_v2"), ("label", 2), ("width", 123),
    ("height", 121), ("dhash", "12"), ("cluster", 1), ("cluster_size", 2), ("fold", 1),
])
def test_assignment_drift(assignments, field, value):
    actual = assignments.copy()
    actual.loc[0, field] = value
    differences = compare_assignments(actual, assignments)
    assert ("missing_ids" if field == "image_id" else field) in differences


def test_duplicate_image_id_is_rejected(assignments):
    with pytest.raises(ValueError, match="Duplicate image ID"):
        compare_assignments(assignments.iloc[[0, 0]], assignments)


def test_role_membership_and_cluster_leakage():
    roles = {"train": ["A"], "val": ["B"], "test": ["C"]}
    clusters = {"A": 0, "B": 1, "C": 2}
    assert compare_roles(roles, roles, clusters) == {}
    swapped = {"train": ["B"], "val": ["A"], "test": ["C"]}
    assert "membership" in compare_roles(swapped, roles, clusters)
    for left, right in (("A", "B"), ("A", "C"), ("B", "C")):
        assert "cluster_leakage" in compare_roles(roles, roles, {**clusters, right: clusters[left]})
    assert "partition" in compare_roles({**roles, "val": ["A"]}, roles, clusters)


def test_earliest_eligible_epoch_wins_unrounded_ties():
    history = [
        {"epoch": 4, "macro_auc": .99}, {"epoch": 7, "macro_auc": .73501},
        {"epoch": 5, "macro_auc": .735}, {"epoch": 6, "macro_auc": .73501},
    ]
    assert eligible_epoch(history, 5) == (6, .73501)


@pytest.mark.parametrize("epoch", [-1, "-1", 4.5, "5.0", "5e0", "", "bad", True, None, math.inf, math.nan])
def test_invalid_epoch_is_rejected_even_when_a_valid_candidate_exists(epoch):
    with pytest.raises(ValueError, match="Invalid epoch"):
        eligible_epoch([{"epoch": epoch, "macro_auc": .9}, {"epoch": 5, "macro_auc": .8}], 5)


def test_valid_csv_epoch_is_accepted():
    assert eligible_epoch([{"epoch": "5", "macro_auc": ".8"}], 5) == (5, .8)


def test_cache_validation_checks_pixels_types_and_metadata(tmp_path):
    import numpy as np
    from tools.run3_training import compare_caches

    array = np.zeros((2, 2, 2, 3), dtype=np.uint8)
    meta = pd.DataFrame({"image_id": ["A", "B"], "dhash": ["01", "02"]})
    compare_caches(array, array.copy(), meta, meta.copy(), (2, 2, 2, 3))
    for pixels, records in (
        (array.astype(np.float32), meta),
        (np.ones_like(array), meta),
        (array, meta.iloc[::-1].reset_index(drop=True)),
        (array, meta.assign(dhash=["01", "ff"])),
    ):
        with pytest.raises(ValueError, match="Cache"):
            compare_caches(pixels, array, records, meta, (2, 2, 2, 3))


def test_cache_workers_reopen_identical_read_only_array(tmp_path):
    import pickle
    import numpy as np
    from tools.run3_training import ReadOnlyCache

    source = np.arange(32 * 16 * 16 * 3, dtype=np.uint8).reshape(32, 16, 16, 3)
    path = tmp_path / "images.npy"
    np.save(path, source)
    handle = ReadOnlyCache(path)
    serialized = pickle.dumps(handle)
    assert len(serialized) < 1024
    worker = pickle.loads(serialized)
    for index, image in enumerate(source):
        assert np.array_equal(worker[index], image)
        assert not worker[index].flags.writeable


def test_existing_fold_requires_matching_verified_artifact_hashes(tmp_path):
    from tools.run3_training import fold_hashes

    for file in ("best.pt", "history.csv", "metrics.json"):
        (tmp_path / file).write_text(file)
    with pytest.raises(ValueError, match="Incomplete"):
        fold_hashes(tmp_path)
    predictions = tmp_path / "predictions.csv"
    predictions.write_text("first")
    reference = fold_hashes(tmp_path)
    assert fold_hashes(tmp_path, reference) == reference
    predictions.write_text("changed")
    with pytest.raises(ValueError, match="differ"):
        fold_hashes(tmp_path, reference)


def test_fold_verification_checks_checkpoint_and_prediction_identity(tmp_path, monkeypatch):
    import json
    import numpy as np
    import torch
    from lesioncam import Config, model, splits
    from lesioncam.metrics import classification_report
    from tools.run3_training import verify_fold

    cfg = Config(work_dir=tmp_path, epochs=1, select_from_epoch=0)
    directory = tmp_path / "fold0"
    directory.mkdir()
    assignments = pd.DataFrame({"image_id": list("ABCDEF"), "label": [0, 1, 2] * 2})
    monkeypatch.setattr(splits, "fold_roles", lambda *_: ([], [0, 1, 2], [3, 4, 5]))
    monkeypatch.setattr(model, "build_model", lambda _: torch.nn.Linear(1, 3))
    payload = {"model": model.build_model(cfg).state_dict(), "config": cfg.to_dict(), "epoch": 0, "fold": 0}
    torch.save(payload, directory / "best.pt")
    scores = np.full((3, 3), .1, dtype=np.float32)
    np.fill_diagonal(scores, .8)
    report = classification_report([0, 1, 2], scores, cfg.classes)
    (directory / "metrics.json").write_text(json.dumps({
        "fold": 0, "best_epoch": 0, "val": report, "test": report,
    }))
    pd.DataFrame([{"epoch": 0, "train_loss": 1, "lr": .001, **{
        key: value for key, value in report.items() if key != "confusion"
    }}]).to_csv(directory / "history.csv", index=False)
    predictions = assignments.assign(role=["val"] * 3 + ["test"] * 3, pred=assignments.label)
    predictions[["p_MEL", "p_SK", "p_NV"]] = np.tile(scores, (2, 1))
    predictions.to_csv(directory / "predictions.csv", index=False)
    assert verify_fold(cfg, assignments, 0)["status"] == "verified"
    torch.save({**payload, "epoch": 1}, directory / "best.pt")
    with pytest.raises(ValueError, match="checkpoint metadata"):
        verify_fold(cfg, assignments, 0)
    torch.save(payload, directory / "best.pt")
    predictions.loc[0, "image_id"] = "wrong"
    predictions.to_csv(directory / "predictions.csv", index=False)
    with pytest.raises(ValueError, match="audited assignment"):
        verify_fold(cfg, assignments, 0)


@pytest.mark.parametrize("score", [math.nan, math.inf, -0.01, 1.01, "bad", True])
def test_rejects_invalid_validation_scores(score):
    with pytest.raises(ValueError, match="validation macro AUC"):
        eligible_epoch([{"epoch": 5, "macro_auc": score}], 5)
    with pytest.raises(ValueError, match="validation macro AUC"):
        winning_fold([{"fold": 0, "validation_macro_auc": score}], [0])


def test_rejects_history_without_eligible_epoch_or_with_duplicate_epochs():
    early = {"epoch": 4, "macro_auc": .8}
    with pytest.raises(ValueError, match="No eligible"):
        eligible_epoch([early], 5)
    with pytest.raises(ValueError, match="Duplicate epoch"):
        eligible_epoch([early, early], 5)


def test_winner_uses_only_unrounded_validation_scores_then_fold_number():
    candidates = [
        {"fold": 2, "validation_macro_auc": .81231, "test": {"macro_auc": 1}},
        {"fold": 1, "validation_macro_auc": .81231, "test": {"macro_auc": .1}},
        {"fold": 0, "validation_macro_auc": .81230, "test": {"macro_auc": 1}},
    ]
    assert winning_fold(candidates, [0, 1, 2])["fold"] == 1
    for item in candidates:
        item["test"]["macro_auc"] = 1 - item["test"]["macro_auc"]
    assert winning_fold(candidates, [0, 1, 2])["fold"] == 1


@pytest.mark.parametrize("folds", [[0], [0, 0, 1], [0, 2]])
def test_rejects_missing_duplicate_or_unexpected_candidates(folds):
    with pytest.raises(ValueError, match="fold candidates"):
        winning_fold([{"fold": fold, "validation_macro_auc": .8} for fold in folds], [0, 1])


def test_fresh_work_accepts_only_acquisition_record_and_empty_cache(tmp_path):
    work, cache, dataset = (tmp_path / name for name in ("work", "cache", "data"))
    for path in (work, cache, dataset):
        path.mkdir()
    (work / "input-record.json").touch()
    require_fresh(work, cache, dataset)
    (cache / "meta.csv").touch()
    with pytest.raises(ValueError, match="stale"):
        require_fresh(work, cache, dataset)
    with pytest.raises(ValueError, match="distinct"):
        require_fresh(work, work / "cache", dataset)
    (work / "fold0").mkdir()
    with pytest.raises(ValueError, match="stale"):
        require_fresh(work, tmp_path / "fresh-cache", dataset)
