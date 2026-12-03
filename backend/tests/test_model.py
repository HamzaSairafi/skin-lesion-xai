import json
import pickle
from threading import Event, Thread

from jsonschema import Draft202012Validator
import pytest
import torch
from torch import nn

from backend import inference
from backend.app import create_app
from lesioncam.config import Config
from tools.run3_artifacts import artifact_manifest, digest


class SmallRun3Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.layer4 = nn.Identity()
        self.fc = nn.Sequential(nn.Dropout(0.2), nn.Linear(2048, 3))


def validate_model_response(contract, body):
    schema = contract["paths"]["/api/model"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    Draft202012Validator({**schema, "components": contract["components"]}).validate(body)


@pytest.fixture
def staged(tmp_path, monkeypatch):
    record_path = tmp_path / "reproductions/run3-repro/manifest.json"
    record_path.parent.mkdir(parents=True)
    config = json.loads(json.dumps(Config().to_dict()))
    candidates = []
    paths = []
    for fold, folder in ((3, "winner"), (0, "replacement")):
        path = tmp_path / "models" / folder / "manifest.json"
        path.parent.mkdir(parents=True)
        checkpoint = path.with_name("best.pt")
        state = SmallRun3Model().state_dict()
        torch.save({"model": state, "config": config, "fold": fold, "epoch": 13 + fold}, checkpoint)
        candidates.append({"fold": fold, "epoch": 13 + fold, "validationMacroAuc": 0.8 + fold / 100,
                           "checkpointDigest": digest(checkpoint)})
        paths.append(path)
    candidates.extend({"fold": fold, "epoch": 5, "validationMacroAuc": 0.7, "checkpointDigest": "a" * 64}
                      for fold in (1, 2, 4))
    record = {"schemaVersion": 1, "runId": "b" * 64, "effectiveConfig": {"values": config},
              "selection": {"metric": "validation macro AUC", "firstEligibleEpoch": 5},
              "candidates": candidates, "winner": candidates[0]}
    record_path.write_text(json.dumps(record), encoding="utf-8")
    for index, path in enumerate(paths):
        path.write_text(json.dumps(artifact_manifest(
            record, candidates[index], ("validation-selected", "replacement-test")[index],
            {"path": "../../reproductions/run3-repro/manifest.json", "sha256": digest(record_path)},
        )), encoding="utf-8")
    monkeypatch.setattr(inference, "TRUSTED_REPRODUCTION", record_path)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    monkeypatch.setenv("LESIONCAM_MODEL_MANIFEST", str(paths[0]))
    return paths, record_path


@pytest.fixture
def builder(monkeypatch):
    applications = []

    def build(config):
        assert config.pretrained is False
        applications.append(config)
        return SmallRun3Model()

    monkeypatch.setattr(inference, "build_model", build)
    return applications


def assert_unavailable(contract, code):
    client = create_app().test_client()
    result = client.get("/api/model")
    assert result.status_code == 200
    validate_model_response(contract, result.json)
    assert result.json["status"] == "unavailable"
    assert result.json["error"]["code"] == code
    assert "manifest.json" not in result.text and "Traceback" not in result.text
    assert client.get("/api/health").json == {"status": "ok", "uploadLimits": None}
    assert client.get("/api/research").json["classification"]["status"] == "ok"
    return result.json


@pytest.mark.parametrize("missing", ["config", "activation", "checkpoint", "trusted"])
def test_missing_artifacts_keep_other_routes_available(staged, monkeypatch, contract, missing):
    (path, _), record = staged
    if missing == "config":
        monkeypatch.delenv("LESIONCAM_MODEL_MANIFEST")
    else:
        {"activation": path, "checkpoint": path.with_name("best.pt"), "trusted": record}[missing].unlink()
    assert_unavailable(contract, "model_missing")


@pytest.mark.parametrize(("fields", "value"), [
    (("schemaVersion",), 2), (("schemaVersion",), True), (("artifactPath",), "../best.pt"),
    (("artifactPath",), "C:/best.pt"), (("artifactDigest",), "a" * 64),
    (("profileDigest",), "a" * 64), (("modelId",), "a" * 64), (("runId",), "a" * 64),
    (("fold",), 4), (("epoch",), 2), (("validationMacroAuc",), 0.1),
    (("role",), "replacement-test"), (("profile", "architecture"), "efficientnet_b0"),
    (("profile", "dropout"), 0.4), (("profile", "headShape"), [3, 7]),
    (("profile", "classes"), ["SK", "MEL", "NV"]), (("profile", "imageSize"), 256),
    (("profile", "cacheSize"), 128), (("profile", "targetModule"), "fc"),
    (("profile", "preprocessing", "colorMode"), "L"),
    (("profile", "preprocessing", "cacheResize", "reducingGap"), 2.0),
    (("profile", "preprocessing", "evaluationResize", "antialias"), False),
    (("profile", "preprocessing", "normalize", "mean"), [0, 0, 0]),
    (("reproductionManifest", "path"), "../../arbitrary.json"),
    (("reproductionManifest", "sha256"), "a" * 64),
])
def test_manifest_disagreement_is_rejected_before_checkpoint_load(staged, monkeypatch, contract, fields, value):
    path = staged[0][0]
    manifest = json.loads(path.read_text())
    owner = manifest
    for name in fields[:-1]:
        owner = owner[name]
    owner[fields[-1]] = value
    path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(torch, "load", lambda *args, **kw: pytest.fail("Opened unverified checkpoint"))
    assert_unavailable(contract, "model_incompatible")


@pytest.mark.parametrize("invalid", ["malformed", "duplicate", "checkpoint-digest", "trusted-digest", "self-declared"])
def test_invalid_local_artifacts_are_rejected(staged, contract, invalid):
    (path, _), record_path = staged
    if invalid == "malformed":
        path.write_text("{broken", encoding="utf-8")
    elif invalid == "duplicate":
        path.write_text('{"schemaVersion": 2, ' + path.read_text()[1:], encoding="utf-8")
    elif invalid == "checkpoint-digest":
        path.with_name("best.pt").write_bytes(b"different")
    elif invalid == "trusted-digest":
        record_path.write_text(" " + record_path.read_text(), encoding="utf-8")
    else:
        substitute = path.with_name("untrusted.json")
        substitute.write_bytes(record_path.read_bytes())
        manifest = json.loads(path.read_text())
        manifest["reproductionManifest"] = {"path": substitute.name, "sha256": digest(substitute)}
        path.write_text(json.dumps(manifest), encoding="utf-8")
    assert_unavailable(contract, "model_incompatible")


@pytest.mark.parametrize("damage", ["metadata", "primitive", "missing", "unexpected", "shape", "nonfinite", "dtype"])
def test_strict_checkpoint_validation(staged, builder, monkeypatch, contract, damage):
    path = staged[0][0].with_name("best.pt")
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    if damage == "metadata":
        checkpoint["epoch"] = True
    elif damage == "primitive":
        checkpoint["config"]["arch"] = torch.tensor(42)
    elif damage == "missing":
        del checkpoint["model"]["fc.1.bias"]
    elif damage == "unexpected":
        checkpoint["model"]["new"] = torch.ones(1)
    elif damage == "shape":
        checkpoint["model"]["fc.1.weight"] = torch.zeros(3, 2)
    elif damage == "nonfinite":
        checkpoint["model"]["fc.1.bias"][0] = float("nan")
    else:
        checkpoint["model"]["fc.1.bias"] = checkpoint["model"]["fc.1.bias"].half()
    monkeypatch.setattr(torch, "load", lambda *args, **kw: checkpoint)
    assert_unavailable(contract, "model_incompatible")


def test_restricted_load_is_attempted_once(staged, monkeypatch, contract):
    options = []

    def fail(stream, **kwargs):
        options.append(kwargs)
        raise pickle.UnpicklingError("Unsafe pickle at C:/private/checkpoint")

    monkeypatch.setattr(torch, "load", fail)
    body = assert_unavailable(contract, "model_incompatible")
    assert options == [{"map_location": "cpu", "weights_only": True}]
    assert "private" not in body["error"]["message"]


def test_ready_loads_once_and_replacement_applies_on_restart(staged, builder, monkeypatch, contract):
    (primary, replacement), _ = staged
    original = torch.load
    calls = []

    def load(stream, **kwargs):
        calls.append(stream.name)
        assert kwargs == {"map_location": "cpu", "weights_only": True}
        return original(stream, **kwargs)

    monkeypatch.setattr(torch, "load", load)
    app = create_app()
    client = app.test_client()
    expected = json.loads(primary.read_text())
    first = client.get("/api/model").json
    validate_model_response(contract, first)
    assert first == {"status": "ready", "model": {
        **{key: expected[key] for key in ("modelId", "label", "runId", "fold", "epoch", "validationMacroAuc")},
        "architecture": "resnet50", "classes": ["MEL", "SK", "NV"], "device": "cpu",
    }}
    runtime = app.extensions["model_service"].runtime
    assert not runtime.model.training
    assert all(p.dtype == torch.float32 for p in runtime.model.parameters())
    assert torch.get_float32_matmul_precision() == "highest"
    assert not torch.backends.cuda.matmul.allow_tf32 and not torch.backends.cudnn.allow_tf32
    assert torch.get_num_threads() == 4 and torch.get_num_interop_threads() == 1
    with torch.autocast("cpu"):
        with runtime.operation():
            assert not torch.is_autocast_enabled("cpu")
            assert torch.is_grad_enabled()
            assert runtime.lock.locked()
    assert not runtime.lock.locked()
    with pytest.raises(RuntimeError, match="simulated"):
        with runtime.operation():
            raise RuntimeError("simulated")
    assert not runtime.lock.locked()
    monkeypatch.setenv("LESIONCAM_MODEL_MANIFEST", str(replacement))
    assert client.get("/api/model").json == first
    assert len(calls) == len(builder) == 1
    second = create_app().test_client().get("/api/model").json
    validate_model_response(contract, second)
    replacement_record = json.loads(replacement.read_text())
    assert second["status"] == "ready" and second["model"]["modelId"] == replacement_record["modelId"]
    assert second["model"]["fold"] == 0
    assert len(calls) == len(builder) == 2


def test_operation_serializes_calls(staged, builder):
    runtime = create_app().extensions["model_service"].runtime
    waiting = Event()
    entered = Event()

    def operation():
        waiting.set()
        with runtime.operation():
            entered.set()

    worker = Thread(target=operation, daemon=True)
    with runtime.operation():
        worker.start()
        assert waiting.wait(2)
        assert not entered.wait(0.05)
    assert entered.wait(2)
    worker.join(2)
    assert not worker.is_alive()


@pytest.mark.parametrize("fail", [True, False])
def test_cuda_is_selected_without_silent_cpu_fallback(staged, builder, monkeypatch, contract, fail):
    devices = []

    def initialize(model, device):
        devices.append(device.type)
        if fail:
            raise RuntimeError(r"C:\private\driver initialization")
        return model

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(inference, "place_model", initialize)
    if fail:
        body = assert_unavailable(contract, "model_incompatible")
        assert "CUDA" in body["error"]["message"] and "private" not in body["error"]["message"]
    else:
        body = create_app().test_client().get("/api/model").json
        validate_model_response(contract, body)
        assert body["model"]["device"] == "cuda"
    assert devices == ["cuda"]
