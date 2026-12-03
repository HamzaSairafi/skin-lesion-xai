from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
import os
import sys
from time import perf_counter

from flask import request
import numpy as np
from PIL import Image
import pytest
import torch

from backend.app import create_app
from backend.images import decode_upload
from backend.inference import classify_image, compute_attribution, preprocess_rgb, render_attribution
from backend.tests.test_classification_artifact import (
    ACTIVATION, GATE_U, POLICY, REFERENCE, ROOT, read, reference_captures,
)
from backend.tests.test_upload import multipart
from tools.model_identity import profile_digest
from tools.run3_artifacts import digest


@pytest.mark.artifact
def test_application_cam_matches_frozen_reference(monkeypatch, tmp_path, caplog):
    registry_path = REFERENCE / "fixtures.json"
    if not all(path.is_file() for path in (ACTIVATION, POLICY, registry_path, REFERENCE / "report.json", GATE_U)):
        pytest.skip("Stage the trusted checkpoint, measured upload policy and frozen parity evidence")
    device = os.getenv("LESIONCAM_EXPECT_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")
    report = read(REFERENCE / "report.json")
    tolerance_path = REFERENCE / "tolerances.json"
    registry, activation, gate_u = read(registry_path), read(ACTIVATION), read(GATE_U)
    assert report["status"] == gate_u["status"] == "passed"
    assert digest(tolerance_path) == report["tolerancesSha256"]
    assert digest(registry_path) == report["fixtureManifestSha256"]
    assert digest(POLICY) == gate_u["policySha256"]
    assert digest(ACTIVATION.with_name("best.pt")) == activation["artifactDigest"]
    assert profile_digest(activation["profile"]) == activation["profileDigest"]
    assert registry["modelId"] == report["modelId"] == activation["modelId"] and activation["role"] == "validation-selected"
    limits = read(tolerance_path)["limits"]
    monkeypatch.setenv("LESIONCAM_MODEL_MANIFEST", str(ACTIVATION))
    monkeypatch.setenv("LESIONCAM_UPLOAD_POLICY", str(POLICY))
    app = create_app()
    runtime = app.extensions["model_service"].runtime
    assert runtime.device.type == device
    assert runtime.metadata["classes"] == ["MEL", "SK", "NV"]
    policy = app.extensions["upload_policy"]
    assert policy == gate_u["policy"]
    observations = []
    repeated = None

    def synchronize():
        if device == "cuda":
            torch.cuda.synchronize(runtime.device)

    for split in ("calibration", "verification"):
        directory, rows = reference_captures(split, device, registry_path, report, activation)
        fixtures = [row for row in registry["fixtures"] if row["set"] == split]
        assert len(fixtures) == 6
        for fixture in fixtures:
            raw = (REFERENCE / fixture["path"]).read_bytes()
            assert sha256(raw).hexdigest() == fixture["sha256"]
            payload = multipart(("image", "image.bin", raw, None))
            row = next(item for item in rows if item["fixture"] == fixture["id"]
                       and item["phase"] == "warm" and item["repeat"] == 0)
            capture_path = directory / row["arrayFile"]
            assert digest(capture_path) == row["arraySha256"] and row["fixtureSha256"] == fixture["sha256"]
            with np.load(capture_path, allow_pickle=False) as capture:
                tensor, native, full = (capture[key] for key in ("tensor", "native", "full"))
            assert row["targets"] == runtime.metadata["classes"]
            with app.test_request_context(method="POST", data=payload, content_type="multipart/form-data; boundary=boundary"):
                req = request._get_current_object()
                with decode_upload(req, policy) as upload:
                    assert upload.rgb.size == (fixture["width"], fixture["height"])
                    assert np.array_equal(preprocess_rgb(runtime, upload.rgb).numpy(), tensor)
                    for index, target in enumerate(row["targets"]):
                        synchronize()
                        start = perf_counter()
                        result = compute_attribution(runtime, upload, target)
                        synchronize()
                        compute = perf_counter() - start
                        start = perf_counter()
                        image = render_attribution(result)
                        rendering = perf_counter() - start
                        assert result.model_id == activation["modelId"] and result.image_id == fixture["sha256"]
                        assert result.index == index and image["target"] == target
                        assert result.empty == row["empty"][index]
                        assert result.native.shape == native[index].shape == (7, 7)
                        assert result.full.shape == full[index].shape == (fixture["height"], fixture["width"])
                        native_error = float(np.abs(result.native.numpy() - native[index]).max())
                        full_error = float(np.abs(result.full.numpy() - full[index]).max())
                        assert native_error <= limits["native"] and full_error <= limits["full"]
                        if result.empty:
                            assert image == {"status": "empty", "target": target}
                        else:
                            assert image["status"] == "ok"
                            with Image.open(BytesIO(b64decode(image["pngBase64"], validate=True))) as decoded:
                                assert decoded.format == "PNG" and decoded.mode == "RGBA" and decoded.size == upload.rgb.size
                                alpha = np.asarray(decoded)[..., 3]
                                assert np.array_equal(alpha == 0, result.full.numpy() == 0)
                        observations.append({"split": split, "fixture": fixture["id"], "fixtureSha256": fixture["sha256"],
                                             "target": target, "targetIndex": index, "empty": result.empty,
                                             "phase": "cold" if not observations else "warm",
                                             "nativeResidual": native_error, "fullResidual": full_error,
                                             "reference": str(capture_path.relative_to(ROOT)),
                                             "referenceSha256": row["arraySha256"], "computeSeconds": compute,
                                             "renderSeconds": rendering})
                        if repeated is None:
                            repeated = payload, target, result.native.clone(), result.full.clone()
                        assert not runtime.model.layer4._forward_hooks and not runtime.lock.locked()
                assert req.upload_streams and all(stream.closed for stream in req.upload_streams)
                with pytest.raises(ValueError):
                    upload.rgb.getpixel((0, 0))
            assert fixture["id"] not in caplog.text and fixture["sha256"] not in caplog.text
    payload, target, native, full = repeated
    with app.test_request_context(method="POST", data=payload, content_type="multipart/form-data; boundary=boundary"):
        with decode_upload(request, policy) as upload:
            classify_image(runtime, upload, limits["unitSum"])
            repeat = compute_attribution(runtime, upload, target)
            assert torch.equal(native, repeat.native) and torch.equal(full, repeat.full)
    assert not list(tmp_path.iterdir())
    print(json.dumps({"device": device, "interpreter": sys.executable, "torch": torch.__version__,
                      "modelId": activation["modelId"], "checkpointSha256": activation["artifactDigest"],
                      "profileSha256": activation["profileDigest"], "uploadPolicySha256": gate_u["policySha256"],
                      "toleranceSha256": report["tolerancesSha256"], "tolerances": limits,
                      "exactTensorAndIdentity": True, "repeatAfterClassificationExact": True, "observations": observations}))
