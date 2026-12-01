from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
from time import perf_counter

from flask import request
import numpy as np
import pytest
import torch

from backend.app import create_app
from backend.images import decode_upload
from backend.inference import classify_image, preprocess_rgb
from backend.tests.test_upload import multipart
from tools.run3_artifacts import digest


ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "outputs/evidence/parity"
GATE_U = ROOT / "outputs/evidence/upload/report.json"
POLICY = ROOT / "outputs/config/upload-policy.json"
ACTIVATION = ROOT / "outputs/models/run3-reproduced/manifest.json"


def read(path):
    return json.loads(path.read_bytes())


def reference_captures(split, device, fixture_manifest, gate, activation):
    directory = REFERENCE / f"{split}-{device}"
    comparison_path = REFERENCE / f"{split}.json"
    assert digest(comparison_path) == gate[split]["sha256"]
    index = read(comparison_path)["measurementReports"][device]
    index_path = directory / "measurements.json"
    assert digest(index_path) == index["sha256"]
    evidence = read(index_path)
    assert evidence["model"] == activation and evidence["batchSize"] == 1
    assert evidence["fixtureManifestSha256"] == digest(fixture_manifest)
    return directory, evidence["measurements"]


@pytest.mark.artifact
def test_classification_matches_frozen_reference_in_both_fixture_sets(monkeypatch, tmp_path, caplog):
    fixture_manifest = REFERENCE / "fixtures.json"
    if not all(path.is_file() for path in (ACTIVATION, POLICY, fixture_manifest, REFERENCE / "report.json", GATE_U)):
        pytest.skip("Stage the trusted checkpoint, measured upload policy and frozen parity evidence")
    expected_device = os.getenv("LESIONCAM_EXPECT_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")
    gate = read(REFERENCE / "report.json")
    assert gate["status"] == "passed"
    tolerance_path = REFERENCE / "tolerances.json"
    assert digest(tolerance_path) == gate["tolerancesSha256"]
    assert digest(fixture_manifest) == gate["fixtureManifestSha256"]
    limits = read(tolerance_path)["limits"]
    gate_u = read(GATE_U)
    assert gate_u["status"] == "passed" and digest(POLICY) == gate_u["policySha256"]
    activation = read(ACTIVATION)
    trusted = read(ROOT / "outputs/reproductions/run3-repro/manifest.json")
    assert activation["modelId"] == gate["modelId"] == read(fixture_manifest)["modelId"]
    assert activation["fold"] == trusted["winner"]["fold"]
    assert activation["artifactDigest"] == trusted["winner"]["checkpointDigest"] == digest(ACTIVATION.with_name("best.pt"))

    monkeypatch.setenv("LESIONCAM_MODEL_MANIFEST", str(ACTIVATION))
    monkeypatch.setenv("LESIONCAM_UPLOAD_POLICY", str(POLICY))
    app = create_app()
    state = app.extensions
    runtime = state["model_service"].runtime
    assert runtime is not None and runtime.device.type == expected_device
    assert app.test_client().get("/api/model").json["model"]["modelId"] == activation["modelId"]
    assert state["upload_policy"] == gate_u["policy"]
    assert state["score_tolerance"] == limits["unitSum"]
    policy = state["upload_policy"]
    fixtures = {row["id"]: row for row in read(fixture_manifest)["fixtures"]}
    observations = []

    def synchronize():
        if runtime.device.type == "cuda":
            torch.cuda.synchronize(runtime.device)

    for split in ("calibration", "verification"):
        directory, rows = reference_captures(split, expected_device, fixture_manifest, gate, activation)
        ids = {key for key, row in fixtures.items() if row["set"] == split}
        assert len(ids) == 6
        assert {row["fixture"] for row in rows if row["phase"] == "warm" and row["repeat"] == 0} == ids
        for fixture_id in sorted(ids):
            fixture = fixtures[fixture_id]
            raw = (REFERENCE / fixture["path"]).read_bytes()
            assert sha256(raw).hexdigest() == fixture["sha256"]
            payload = multipart(("image", "image.bin", raw, None))
            row = next(item for item in rows if item["fixture"] == fixture_id
                       and item["phase"] == "warm" and item["repeat"] == 0)
            capture_path = directory / row["arrayFile"]
            assert fixture["sha256"] == row["fixtureSha256"]
            assert digest(capture_path) == row["arraySha256"]
            with np.load(capture_path, allow_pickle=False) as capture:
                reference_tensor = capture["tensor"]
                reference_scores = capture["scores"].astype(np.float64)
            headers = "multipart/form-data; boundary=boundary"
            for repeat in range(2):
                with app.test_request_context(method="POST", data=payload, content_type=headers):
                    req = request._get_current_object()
                    with decode_upload(req, policy) as upload:
                        assert upload.image_id == fixture["sha256"]
                        assert upload.rgb.size == (fixture["width"], fixture["height"])
                        assert np.array_equal(preprocess_rgb(runtime, upload.rgb).numpy(), reference_tensor)
                        synchronize()
                        start = perf_counter()
                        result = classify_image(runtime, upload, limits["unitSum"])
                        synchronize()
                        seconds = perf_counter() - start
                        assert result.model_id == activation["modelId"] and result.image_id == fixture["sha256"]
                        assert result.index == row["predictedIndex"]
                        assert result.public()["predictedClass"] == row["predictedClass"]
                        assert [score["classId"] for score in result.public()["scores"]] == ["MEL", "SK", "NV"]
                        residual = float(np.max(np.abs(np.asarray(result.scores) - reference_scores)))
                        unit_sum = abs(math.fsum(result.scores) - 1)
                        assert residual <= limits["score"]
                        assert unit_sum <= limits["unitSum"]
                    assert req.upload_streams and all(stream.closed for stream in req.upload_streams)
                    with pytest.raises(ValueError):
                        upload.rgb.getpixel((0, 0))
                observations.append({"fixture": fixture_id, "fixtureSha256": fixture["sha256"],
                                     "split": split, "repeat": repeat,
                                     "phase": "cold" if not observations else "warm",
                                     "predictedClass": row["predictedClass"], "predictedIndex": result.index,
                                     "scores": result.scores, "referenceScores": reference_scores.tolist(),
                                     "reference": str(capture_path.relative_to(ROOT)),
                                     "referenceSha256": row["arraySha256"], "exactTensor": True,
                                     "scoreResidual": residual, "unitSumResidual": unit_sum,
                                     "classificationSeconds": seconds, "resourcesReleased": True})
            assert fixture_id not in caplog.text and fixture["sha256"] not in caplog.text
    assert not list(tmp_path.iterdir())
    print(json.dumps({"device": runtime.device.type, "interpreter": sys.executable, "torch": torch.__version__,
                      "modelId": activation["modelId"], "checkpointSha256": activation["artifactDigest"],
                      "toleranceSha256": gate["tolerancesSha256"], "tolerances": limits,
                      "uploadPolicySha256": gate_u["policySha256"], "observations": observations}))
