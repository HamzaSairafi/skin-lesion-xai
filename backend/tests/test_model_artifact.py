import json
import os
from pathlib import Path
import sys
from time import perf_counter

import pytest
import torch
from torchvision import models

from backend.app import create_app
from tools.run3_artifacts import artifact_manifest, digest, profile_digest

from backend.tests.test_model import validate_model_response


pytestmark = pytest.mark.artifact
ROOT = Path(__file__).resolve().parents[2]
TRUSTED = ROOT / "outputs/reproductions/run3-repro/manifest.json"
PRIMARY = ROOT / "outputs/models/run3-reproduced/manifest.json"
REPLACEMENT = ROOT / "outputs/models/replacement-check/manifest.json"


@pytest.fixture
def artifacts():
    paths = [TRUSTED, PRIMARY, REPLACEMENT, PRIMARY.with_name("best.pt"), REPLACEMENT.with_name("best.pt")]
    if any(not path.is_file() for path in paths):
        pytest.skip("Stage both trusted Run 3 checkpoints before running the artifact suite")
    record = json.loads(TRUSTED.read_bytes())
    by_fold = {row["fold"]: row for row in record["candidates"]}
    verified = []
    for path, role in ((PRIMARY, "validation-selected"), (REPLACEMENT, "replacement-test")):
        payload = json.loads(path.read_bytes())
        candidate = by_fold[payload["fold"]]
        assert (candidate == record["winner"]) == (role == "validation-selected")
        assert payload["reproductionManifest"]["sha256"] == digest(TRUSTED)
        assert (path.parent / payload["reproductionManifest"]["path"]).resolve() == TRUSTED
        assert payload == artifact_manifest(record, candidate, role, payload["reproductionManifest"])
        assert digest(path.with_name(payload["artifactPath"])) == candidate["checkpointDigest"]
        assert profile_digest(payload["profile"]) == payload["profileDigest"]
        verified.append(payload)
    assert verified[0]["modelId"] != verified[1]["modelId"]
    assert verified[0]["profileDigest"] == verified[1]["profileDigest"]
    return verified


def test_real_activation_replacement_and_restore(artifacts, monkeypatch, contract):
    expected_device = os.getenv("LESIONCAM_EXPECT_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")
    build = models.resnet50
    weights = []

    def no_download(*args, **kwargs):
        weights.append(kwargs["weights"])
        assert kwargs["weights"] is None
        return build(*args, **kwargs)

    monkeypatch.setattr(models, "resnet50", no_download)
    restricted_load = torch.load
    restores = []

    def restore(stream, **kwargs):
        assert kwargs == {"map_location": "cpu", "weights_only": True}
        restores.append(Path(stream.name).parent.name)
        return restricted_load(stream, **kwargs)

    monkeypatch.setattr(torch, "load", restore)
    observations = []
    for label, path, expected in zip(("primary", "replacement", "restored"),
                                     (PRIMARY, REPLACEMENT, PRIMARY), (*artifacts, artifacts[0])):
        monkeypatch.setenv("LESIONCAM_MODEL_MANIFEST", str(path.relative_to(ROOT)))
        cuda_before = torch.cuda.is_initialized()
        start = perf_counter()
        app = create_app()
        startup = perf_counter() - start
        client = app.test_client()
        response = client.get("/api/model")
        assert response.status_code == 200
        validate_model_response(contract, response.json)
        assert response.json == {"status": "ready", "model": {
            **{key: expected[key] for key in ("modelId", "label", "runId", "fold", "epoch", "validationMacroAuc")},
            "architecture": expected["profile"]["architecture"], "classes": ["MEL", "SK", "NV"],
            "device": expected_device,
        }}
        assert client.get("/api/health").json == {"status": "ok", "uploadLimits": None}
        assert client.get("/api/research").json["classification"]["status"] == "ok"
        runtime = app.extensions["model_service"].runtime
        assert runtime.device.type == expected_device and not runtime.model.training
        assert all(p.device.type == expected_device and p.dtype == torch.float32 for p in runtime.model.parameters())
        assert torch.get_float32_matmul_precision() == "highest"
        assert not torch.backends.cudnn.allow_tf32 and not torch.backends.cuda.matmul.allow_tf32
        assert not torch.backends.cudnn.benchmark and not torch.are_deterministic_algorithms_enabled()
        assert (torch.get_num_threads(), torch.get_num_interop_threads()) == (4, 1)
        with runtime.operation():
            assert not torch.is_autocast_enabled(expected_device)
            assert runtime.lock.locked() and torch.is_grad_enabled()
        observations.append({"case": label, "startupSeconds": startup, "cudaInitializedBefore": cuda_before,
                             "cudaInitializedAfter": torch.cuda.is_initialized(), "model": response.json["model"]})
        del app, runtime, client
    assert weights == [None, None, None]
    assert restores == ["run3-reproduced", "replacement-check", "run3-reproduced"]
    print(json.dumps({"interpreter": sys.executable, "torch": torch.__version__, "observations": observations}))


def test_incompatible_real_activation_leaves_independent_routes(artifacts, tmp_path, monkeypatch, contract):
    path = tmp_path / "invalid-activation.json"
    # Link directly to the real trust anchor, then fail validation on the profile.
    invalid = json.loads(json.dumps(artifacts[0]))
    try:
        invalid["reproductionManifest"]["path"] = os.path.relpath(TRUSTED, path.parent)
    except ValueError:
        pytest.skip("The temporary filesystem must be on the same drive as the trusted staging")
    invalid["profile"]["targetModule"] = "fc"
    path.write_text(json.dumps(invalid), encoding="utf-8")
    monkeypatch.setenv("LESIONCAM_MODEL_MANIFEST", str(path))
    client = create_app().test_client()
    result = client.get("/api/model")
    assert result.status_code == 200
    validate_model_response(contract, result.json)
    assert result.json["status"] == "unavailable"
    assert result.json["error"]["code"] == "model_incompatible"
    assert str(path) not in result.text
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/research").json["classification"]["status"] == "ok"
