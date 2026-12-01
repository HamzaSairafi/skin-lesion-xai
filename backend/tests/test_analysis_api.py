from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace

from jsonschema import Draft202012Validator
import pytest
import torch

from backend.analysis import analysis_handler
from backend.app import create_app
from backend import inference
from backend.inference import ClassificationResult, unavailable
from backend.tests.test_upload import POLICY, multipart, picture


MODEL = {"modelId": "a" * 64, "label": "Controlled Run 3", "architecture": "resnet50", "runId": "controlled",
         "fold": 3, "epoch": 23, "validationMacroAuc": 0.9, "classes": ["MEL", "SK", "NV"], "device": "cpu"}
BASE = "http://127.0.0.1:5000"


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setenv("LESIONCAM_PORT", "5000")
    monkeypatch.delenv("LESIONCAM_MODEL_MANIFEST", raising=False)
    monkeypatch.delenv("LESIONCAM_UPLOAD_POLICY", raising=False)
    app = create_app()
    app.extensions.update(model_service=SimpleNamespace(runtime=SimpleNamespace(metadata=MODEL)),
                          upload_policy=POLICY, score_tolerance=1e-6)
    seen = []

    def classify(runtime, upload, tolerance):
        seen.append(upload)
        return ClassificationResult(runtime.metadata["modelId"], upload.image_id, (0.2, 0.6, 0.2), 1)

    def explain(runtime, upload, target):
        assert target == "SK"
        return {"status": "empty", "target": target}

    hooks = SimpleNamespace(classify=classify, explain=explain)
    app.add_url_rule("/api/analyze", view_func=analysis_handler(
        explain=lambda *args: hooks.explain(*args), classify=lambda *args: hooks.classify(*args),
    ), methods=["POST"])
    return app, hooks, seen


def post(app, content=None, **options):
    return app.test_client().post("/api/analyze", base_url=options.pop("base_url", BASE),
                                  data={"image": (BytesIO(content or picture()), "private-name.png")}, **options)


def validate(response, contract):
    assert response.headers["Cache-Control"] == "no-store"
    schema = contract["paths"]["/api/analyze"]["post"]["responses"][str(response.status_code)]
    schema = schema["content"]["application/json"]["schema"]
    Draft202012Validator({**schema, "components": contract["components"]}).validate(response.json)


@pytest.mark.parametrize("status", ["ok", "empty", "error"])
def test_classification_binds_ids_order_and_explanation_outcome(service, status, contract, tmp_path, caplog):
    app, hooks, captured = service
    raw = picture()
    if status == "ok":
        hooks.explain = lambda *args: {"status": "ok", "target": "SK", "width": 8, "height": 6,
                                       "pngBase64": b64encode(raw).decode("ascii")}
    if status == "error":
        def fail(*args):
            raise RuntimeError("private-name.png " + sha256(raw).hexdigest())
        hooks.explain = fail
    response = post(app, raw)
    assert response.status_code == 200
    validate(response, contract)
    assert response.json["model"] == MODEL
    assert response.json["imageId"] == sha256(raw).hexdigest()
    assert response.json["classification"] == {"predictedClass": "SK", "scores": [
        {"classId": key, "score": val} for key, val in zip(MODEL["classes"], (0.2, 0.6, 0.2))
    ]}
    assert response.json["explanation"]["status"] == status
    with pytest.raises(ValueError):
        captured[0].rgb.getpixel((0, 0))
    assert "private-name" not in caplog.text and sha256(raw).hexdigest() not in caplog.text
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(("condition", "status", "code"), [
    ("model", 503, "model_missing"), ("incompatible", 503, "model_incompatible"),
    ("limits", 503, "limits_unavailable"), ("guard-host", 403, "invalid_request"),
    ("guard-origin", 403, "invalid_request"), ("inference", 500, "inference_failed"),
    ("identity", 500, "inference_failed"), ("missing", 400, "invalid_request"),
    ("oversize", 413, "image_too_large"), ("unsupported", 415, "unsupported_format"),
    ("corrupt", 422, "unreadable_image"),
])
def test_public_errors_and_cleanup(service, condition, status, code, contract, caplog):
    app, hooks, captured = service
    if condition in ("model", "incompatible"):
        app.extensions["model_service"] = unavailable(code, "Local model unavailable.")
    if condition == "limits":
        app.extensions["upload_policy"] = None
    if condition in ("inference", "identity"):
        original = hooks.classify

        def fail(*args):
            result = original(*args)
            if condition == "identity":
                return ClassificationResult("b" * 64, result.image_id, result.scores, result.index)
            raise RuntimeError(r"C:\private\bad")
        hooks.classify = fail
        hooks.explain = lambda *args: pytest.fail("Explained a failed classification")
    if condition == "oversize":
        app.extensions["upload_policy"] = {**POLICY, "maxBytes": 5}
    if condition == "missing":
        response = app.test_client().post("/api/analyze", base_url=BASE,
                                          data=multipart(), content_type="multipart/form-data; boundary=boundary")
    else:
        response = post(app, {"unsupported": picture("GIF"), "corrupt": b"\x89PNG\r\n\x1a\ncorrupt"}.get(condition),
                        base_url="http://external.test" if condition == "guard-host" else BASE,
                        headers={"Origin": "http://external.test"} if condition == "guard-origin" else {})
    assert response.status_code == status
    validate(response, contract)
    assert response.json["error"]["code"] == code
    assert "private" not in response.text + caplog.text
    for upload in captured:
        with pytest.raises(ValueError):
            upload.rgb.getpixel((0, 0))


def test_production_analysis_route_absent_and_default_health_independent(service):
    assert create_app().test_client().options("/api/analyze", base_url=BASE).status_code == 404
    app, _, _ = service
    assert app.test_client().get("/api/health").json["uploadLimits"] == {
        key: value for key, value in POLICY.items() if key != "maxBodyBytes"
    }


def test_request_admission_does_not_queue_uploads(service, contract):
    app, _, captured = service
    with app.extensions["upload_lock"]:
        response = post(app)
    assert response.status_code == 503 and not captured
    validate(response, contract)
from base64 import b64encode
from contextlib import nullcontext


@pytest.mark.parametrize("logits", [
    torch.tensor([[float("nan"), 0, 0]]), torch.tensor([[0, 0]]),
    torch.tensor([[0, 0, 0]], dtype=torch.float64), torch.tensor([[1., 1., 0.]]),
])
def test_classification_enforces_fp32_logits_and_first_argmax(monkeypatch, logits):
    input_tensor = torch.zeros((1, 3, 224, 224))
    monkeypatch.setattr(inference, "preprocess_rgb", lambda *_: input_tensor)

    def forward(tensor):
        assert not torch.is_grad_enabled()
        assert tensor is input_tensor
        return logits

    runtime = SimpleNamespace(metadata=MODEL, device=torch.device("cpu"), operation=lambda: nullcontext(forward))
    upload = SimpleNamespace(rgb=None, image_id="b" * 64)
    if logits[0, 0].item() == 1:
        result = inference.classify_image(runtime, upload, 1e-6)
        assert result.public()["predictedClass"] == "MEL"
        assert result.scores[0] == result.scores[1]
    else:
        with pytest.raises(ValueError, match="logits"):
            inference.classify_image(runtime, upload, 1e-6)
    assert torch.is_grad_enabled()
