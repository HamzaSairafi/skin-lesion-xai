from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from base64 import b64decode
from threading import Event
from types import SimpleNamespace

from jsonschema import Draft202012Validator
from PIL import Image
import pytest
import torch
from torch import nn
from werkzeug.exceptions import RequestEntityTooLarge

from backend import inference
from backend.analysis import explain_handler
from backend.app import create_app
from backend.inference import unavailable
from backend.tests.test_analysis_api import BASE, MODEL
from backend.tests.test_upload import POLICY, multipart, picture


@pytest.fixture
def endpoint(monkeypatch):
    monkeypatch.setenv("LESIONCAM_PORT", "5000")
    monkeypatch.delenv("LESIONCAM_MODEL_MANIFEST", raising=False)
    app = create_app()
    app.extensions.update(upload_policy=POLICY, model_service=SimpleNamespace(
        runtime=SimpleNamespace(metadata=MODEL)))
    observed = []
    hook = SimpleNamespace(fail=False)

    def explain(runtime, upload, target):
        observed.append((upload, target))
        if hook.fail:
            raise RuntimeError("private.png graph")
        return {"target": target, "status": "empty"}

    app.view_functions["explain"] = explain_handler(explain=explain)
    return app, observed, hook


def body(*, raw=None, **overrides):
    raw = picture() if raw is None else raw
    fields = {"modelId": MODEL["modelId"], "imageId": sha256(raw).hexdigest(), "target": "MEL", **overrides}
    return multipart(("image", "private.png", raw, None),
                     *((key, None, value.encode(), None) for key, value in fields.items() if value is not None))


def send(app, payload, **kwargs):
    return app.test_client().post("/api/explain", base_url=kwargs.pop("base_url", BASE), data=payload,
                                  content_type="multipart/form-data; boundary=boundary", **kwargs)


def validate(response, contract):
    schema = contract["paths"]["/api/explain"]["post"]["responses"][str(response.status_code)]
    schema = schema["content"]["application/json"]["schema"]
    Draft202012Validator({**schema, "components": contract["components"]}).validate(response.json)
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("target", ["MEL", "SK", "NV"])
def test_matching_target_returns_empty_and_releases_image(endpoint, contract, target):
    app, seen, _ = endpoint
    response = send(app, body(target=target))
    assert response.status_code == 200
    validate(response, contract)
    assert response.json == {"modelId": MODEL["modelId"], "imageId": sha256(picture()).hexdigest(),
                             "explanation": {"status": "empty", "target": target}}
    assert seen[0][1] == target
    with pytest.raises(ValueError):
        seen[0][0].rgb.getpixel((0, 0))


@pytest.mark.parametrize(("overrides", "status", "code"), [
    ({"target": "OTHER"}, 400, "invalid_request"), ({"target": None}, 400, "invalid_request"),
    ({"modelId": "broken"}, 400, "invalid_request"), ({"imageId": "A" * 64}, 400, "invalid_request"),
    ({"modelId": "b" * 64}, 409, "model_changed"), ({"imageId": "b" * 64}, 409, "image_changed"),
    ({"unexpected": "1"}, 400, "invalid_request"),
])
def test_invalid_and_stale_fields_fail_before_decode(endpoint, contract, monkeypatch, overrides, status, code):
    from backend import images

    app, seen, _ = endpoint
    monkeypatch.setattr(images, "decode_raster", lambda *_: pytest.fail("Decoded an invalid request"))
    response = send(app, body(**overrides))
    assert response.status_code == status
    validate(response, contract)
    assert response.json["error"]["code"] == code and not seen


@pytest.mark.parametrize("kind", ["duplicate", "malformed", "lengthless-over", "declared-over", "upstream-over", "guard"])
def test_shared_parser_distinguishes_size_shape_and_origin(endpoint, contract, kind):
    app, seen, _ = endpoint
    payload = body()
    options = {}
    if kind == "duplicate":
        payload = payload[:-len(b"--boundary--\r\n")] + multipart(("target", None, b"SK", None))
    elif kind == "malformed":
        payload = payload[:-len(b"--boundary--\r\n")]
    elif kind == "upstream-over":
        class BoundedInput:
            def read(self, _amount):
                raise RequestEntityTooLarge()
        options["environ_overrides"] = {"wsgi.input_terminated": True, "wsgi.input": BoundedInput()}
    elif kind.endswith("-over"):
        app.extensions["upload_policy"] = {**POLICY, "maxBodyBytes": len(payload) - 1}
        if kind == "lengthless-over":
            options["environ_overrides"] = {"wsgi.input_terminated": True, "CONTENT_LENGTH": ""}
    else:
        options["headers"] = {"Origin": "https://external.test"}
    response = send(app, payload, **options)
    assert response.status_code == (413 if kind.endswith("-over") else 403 if kind == "guard" else 400)
    validate(response, contract)
    assert not seen and not app.extensions["upload_lock"].locked()


def test_explain_failure_is_sanitized_and_retry_uses_same_image(endpoint, contract, caplog):
    app, seen, hook = endpoint
    hook.fail = True
    failed = send(app, body())
    assert failed.status_code == 500 and failed.json["error"]["code"] == "explanation_failed"
    validate(failed, contract)
    assert "private" not in failed.text + caplog.text
    hook.fail = False
    recovery = send(app, body())
    assert recovery.status_code == 200
    validate(recovery, contract)
    for upload, _ in seen:
        with pytest.raises(ValueError):
            upload.rgb.getpixel((0, 0))


@pytest.mark.parametrize(("case", "status", "code"), [
    (picture("GIF"), 415, "unsupported_format"),
    (b"\x89PNG\r\n\x1a\nbroken", 422, "unreadable_image"),
    ("limits_unavailable", 503, "limits_unavailable"),
    ("model_missing", 503, "model_missing"),
    ("model_incompatible", 503, "model_incompatible"),
])
def test_explain_content_and_service_errors(endpoint, contract, case, status, code):
    app, seen, _ = endpoint
    if case == "limits_unavailable":
        app.extensions["upload_policy"] = None
    elif isinstance(case, str):
        app.extensions["model_service"] = unavailable(case, "Local model unavailable.")
    response = send(app, body(raw=case if isinstance(case, bytes) else None))
    assert response.status_code == status and response.json["error"]["code"] == code
    validate(response, contract)
    assert not seen


class TinyCAM(nn.Module):
    def __init__(self):
        super().__init__()
        self.layer4 = nn.Conv2d(3, 1, 1, bias=False)
        with torch.no_grad():
            self.layer4.weight.fill_(1)
        self.inside = None

    def forward(self, tensor):
        values = self.layer4(tensor)
        if self.inside:
            self.inside()
        score = values.mean((2, 3))
        return torch.cat((score, -score, score * 0), dim=1)


@pytest.fixture
def cam_runtime(monkeypatch):
    model = TinyCAM().eval()
    runtime = inference.ModelRuntime(model, torch.device("cpu"), MODEL, 256, None)
    grids = {}

    def preprocess(_runtime, rgb):
        return grids[id(rgb)]

    monkeypatch.setattr(inference, "preprocess_rgb", preprocess)
    return runtime, grids


def tensor(column):
    x = torch.zeros(1, 3, 7, 7)
    x[:, :, :, :column] = 1
    return x


def test_actual_maps_are_detached_normalized_aligned_and_transparent(cam_runtime):
    runtime, grids = cam_runtime
    with Image.new("RGB", (21, 9)) as rgb:
        grids[id(rgb)] = tensor(3)
        upload = SimpleNamespace(rgb=rgb, image_id="b" * 64)
        maps = inference.compute_attribution(runtime, upload, "MEL")
        assert maps.index == 0 and maps.native.shape == (7, 7) and maps.full.shape == (9, 21)
        assert maps.image_id == upload.image_id and maps.model_id == MODEL["modelId"]
        assert all(x.dtype == torch.float32 and x.max() == 1 and x.min() == 0
                   and x.grad_fn is None and torch.isfinite(x).all() for x in (maps.native, maps.full))
        rendered = inference.render_attribution(maps)
        with Image.open(BytesIO(b64decode(rendered["pngBase64"]))) as png:
            assert png.mode == "RGBA" and png.size == rgb.size
            assert png.getpixel((0, 0))[3] == 255 and png.getpixel((20, 0))[3] == 0
        assert inference.explain_image(runtime, upload, "NV") == {"status": "empty", "target": "NV"}
        assert not runtime.model.layer4._forward_hooks


@pytest.mark.parametrize("stage", ["forward", "gradient", "render"])
def test_failure_clears_hooks_and_activation_references(cam_runtime, monkeypatch, stage):
    runtime, grids = cam_runtime
    from lesioncam import gradcam

    cameras = []

    class RecordingCAM(gradcam.GradCAM):
        def __init__(self, *args):
            super().__init__(*args)
            cameras.append(self)

    monkeypatch.setattr(gradcam, "GradCAM", RecordingCAM)

    def fail(*args, **kwargs):
        raise RuntimeError("controlled failure")

    if stage == "forward":
        runtime.model.inside = fail
    elif stage == "gradient":
        monkeypatch.setattr(torch.autograd, "grad", fail)
    else:
        monkeypatch.setattr(inference, "render_attribution", fail)
    with Image.new("RGB", (21, 9)) as rgb:
        grids[id(rgb)] = tensor(3)
        with pytest.raises(RuntimeError, match="controlled"):
            inference.explain_image(runtime, SimpleNamespace(rgb=rgb, image_id="b" * 64), "MEL")
    assert cameras and all(cam._acts is None for cam in cameras)
    assert not runtime.model.layer4._forward_hooks and not runtime.lock.locked()


def test_distinct_cam_calls_and_classification_share_the_hook_lock(cam_runtime):
    runtime, grids = cam_runtime
    entered, release, classified = Event(), Event(), Event()

    def inside():
        if torch.is_grad_enabled() and not entered.is_set():
            entered.set()
            assert release.wait(5)
        if not torch.is_grad_enabled():
            assert not runtime.model.layer4._forward_hooks
            classified.set()

    runtime.model.inside = inside
    with Image.new("RGB", (21, 9)) as first, Image.new("RGB", (21, 9)) as second:
        inputs = [SimpleNamespace(rgb=rgb, image_id=d * 64) for rgb, d in ((first, "a"), (second, "b"))]
        grids.update({id(first): tensor(2), id(second): tensor(5)})
        with ThreadPoolExecutor(max_workers=3) as workers:
            cam = workers.submit(inference.compute_attribution, runtime, inputs[0], "MEL")
            assert entered.wait(5)
            classification = workers.submit(inference.classify_image, runtime, inputs[1], 1e-6)
            other = workers.submit(inference.compute_attribution, runtime, inputs[1], "MEL")
            assert not classified.wait(0.05)
            release.set()
            first_map, second_map = cam.result(5), other.result(5)
            assert classification.result(5).index == 0
    assert first_map.image_id != second_map.image_id and not torch.equal(first_map.full, second_map.full)
    assert not runtime.model.layer4._forward_hooks
