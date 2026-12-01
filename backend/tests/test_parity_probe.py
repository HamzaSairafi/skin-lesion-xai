"""Controlled reference-probe tests. These weights are local test fixtures."""

import json

import numpy as np
from PIL import Image
import pytest
import torch
from torch import nn

from lesioncam import data, gradcam
from lesioncam.config import Config
from tools.probes import parity, parity_evidence
from tools.run3_artifacts import artifact_manifest, digest


class TinyModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.layer4 = nn.Sequential(nn.Conv2d(3, 3, 1, bias=False), nn.AdaptiveAvgPool2d((7, 7)))
        self.head = nn.Linear(3, 3)
        with torch.no_grad():
            self.layer4[0].weight.copy_(torch.eye(3).reshape(3, 3, 1, 1))
            self.head.weight.copy_(torch.tensor([[1, 0, 0], [0, 0, 0], [0, 0, 1.]]))
            self.head.bias.copy_(torch.tensor([0., 4., -2.]))

    def forward(self, tensor):
        return self.head(self.layer4(tensor).mean(dim=(2, 3)))


@pytest.fixture
def fixture(tmp_path):
    path = tmp_path / "sample.png"
    Image.new("RGB", (45, 31), (230, 50, 180)).save(path)
    return path, {"id": "sample-png", "sha256": digest(path), "width": 45, "height": 31,
                  "format": "PNG", "labelIndex": 1}


def test_preprocess_is_exact_research_cached_images_path(fixture):
    path, row = fixture
    cfg = Config()
    _, _, _, pixels = data._process_one((str(path), cfg.hash_size, cfg.cache_size))
    _, evaluate = data.make_transforms(cfg)
    expected, _ = data.CachedImages(pixels[None], [0], [1], evaluate)[0]
    torch.testing.assert_close(parity.preprocess(path, row, cfg)[0], expected, rtol=0, atol=0)
    path.write_bytes(path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="digest"):
        parity.preprocess(path, row, cfg)


def test_shapes_targets_scores_empty_maps_and_cleanup(fixture, monkeypatch):
    path, row = fixture
    model = TinyModel().eval()
    tensor = parity.preprocess(path, row, Config())
    arrays, labels, timings = parity.measure(model, "resnet50", tensor, (31, 45), torch.device("cpu"))
    assert labels == {"predictedIndex": 1, "predictedClass": "SK",
                      "targets": ["MEL", "SK", "NV"], "empty": [False, True, False]}
    assert arrays["native"].shape == (3, 7, 7)
    assert arrays["full"].shape == (3, 31, 45)
    assert np.all(arrays["native"][1] == 0) and np.all(arrays["full"][1] == 0)
    assert np.isfinite(arrays["scores"]).all()
    assert arrays["scores"].sum() == pytest.approx(1.0)
    assert set(timings) == {"classification", "cam", "upsample", "firstTarget"}
    assert not model.layer4._forward_hooks

    def fail(*args):
        raise RuntimeError("CAM failed")

    monkeypatch.setattr(gradcam.GradCAM, "__call__", fail)
    with pytest.raises(RuntimeError, match="CAM failed"):
        parity.measure(model, "resnet50", tensor, (31, 45), torch.device("cpu"))
    assert not model.layer4._forward_hooks


def test_device_selection(monkeypatch):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    assert parity.requested_device("cpu") == torch.device("cpu")
    with pytest.raises(ValueError, match="CUDA"):
        parity.requested_device("cuda")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    assert parity.requested_device("cuda") == torch.device("cuda")


def test_manifest_identity_and_strict_cpu_load(tmp_path, monkeypatch):
    cfg = Config()
    settings = json.loads(json.dumps(cfg.to_dict()))
    checkpoint = tmp_path / "best.pt"
    torch.save({"model": TinyModel().state_dict(), "config": settings, "fold": 3, "epoch": 23}, checkpoint)
    candidates = [{"fold": fold, "epoch": 23, "validationMacroAuc": 0.9 if fold == 3 else 0.8,
                   "checkpointDigest": digest(checkpoint)} for fold in range(5)]
    record = {"runId": "controlled-run", "effectiveConfig": {"values": settings},
              "candidates": candidates, "winner": candidates[3]}
    trusted = tmp_path / "trusted.json"
    trusted.write_text(json.dumps(record))
    manifest = tmp_path / "manifest.json"
    link = {"path": "trusted.json", "sha256": digest(trusted)}
    activation = artifact_manifest(record, record["winner"], "validation-selected", link)
    manifest.write_text(json.dumps(activation))

    def build(config):
        assert config.pretrained is False
        return TinyModel()

    original_load = torch.load

    def load(path, *, map_location, weights_only):
        assert map_location == "cpu" and weights_only is True
        return original_load(path, map_location=map_location, weights_only=weights_only)

    monkeypatch.setattr(parity, "build_model", build)
    monkeypatch.setattr(torch, "load", load)
    verified = parity.verify_activation(manifest, trusted)
    model, _ = parity.load_model(verified, torch.device("cpu"))
    assert not model.training and verified["activation"]["modelId"] == activation["modelId"]
    manifest.write_text(json.dumps({**activation, "profileDigest": "0" * 64}))
    with pytest.raises(ValueError, match="activation"):
        parity.verify_activation(manifest, trusted)
    manifest.write_text(json.dumps(activation))
    checkpoint.write_bytes(b"altered")
    with pytest.raises(ValueError, match="digest"):
        parity.verify_activation(manifest, trusted)


def test_evidence_rejects_incomplete_results():
    assert parity_evidence.expected_runs(["a", "b"], 3) == [
        ("a", "cold", 0), ("a", "warm", 0), ("a", "warm", 1), ("a", "warm", 2),
        ("b", "warm", 0), ("b", "warm", 1), ("b", "warm", 2),
    ]
    with pytest.raises(ValueError, match="Incomplete"):
        parity_evidence.check_runs([], ["a", "b"], 3)


def test_lossless_capture_records_and_validates_labels_and_maps(fixture):
    path, fixture_row = fixture
    device = torch.device("cpu")
    tensor = parity.preprocess(path, fixture_row, Config())
    arrays, labels, _ = parity.measure(TinyModel().eval(), "resnet50", tensor, (31, 45), device)
    output = path.with_suffix(".npz")
    np.savez_compressed(output, tensor=tensor.numpy(), **arrays)
    record = {"arrayFile": output.name, "arraySha256": digest(output),
              "fixtureSha256": fixture_row["sha256"], "dimensions": [31, 45], **labels}
    captured = parity_evidence.load_capture(path.parent, record, fixture_row)
    compared = parity_evidence.compare_pair(captured, captured)
    assert all(compared["exact"].values())
    assert compared["residuals"]["full"] == 0
    assert np.array_equal(captured[1]["tensor"], tensor.numpy())
    with pytest.raises(ValueError, match="Recorded class or empty-map status"):
        parity_evidence.load_capture(path.parent, {**record, "empty": [True, True, True]}, fixture_row)
    np.savez_compressed(output, scores=arrays["scores"])
    with pytest.raises(ValueError, match="Incomplete array"):
        parity_evidence.load_capture(path.parent, {**record, "arraySha256": digest(output)}, fixture_row)


def test_fixture_selection_covers_each_class_without_using_scores():
    rows = [{"fold": "3", "label": str(index), "cluster_size": "1", "width": str(width),
             "height": "30", "image_id": f"{index}-{width}"}
            for index in range(3) for width in (20, 25, 35)]
    selected = list(parity_evidence.select_sources(iter(rows), 3))
    assert [(split, row["image_id"]) for split, row in selected] == [
        ("calibration", "0-20"), ("verification", "0-35"),
        ("calibration", "1-20"), ("verification", "1-35"),
        ("calibration", "2-20"), ("verification", "2-35"),
    ]
