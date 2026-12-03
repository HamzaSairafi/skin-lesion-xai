import pytest

from backend.app import create_app


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.delenv("LESIONCAM_PORT", raising=False)
    for name in ("MODEL_MANIFEST", "GALLERY_MANIFEST", "UPLOAD_POLICY"):
        monkeypatch.setenv(f"LESIONCAM_{name}", str(tmp_path / name))
    return create_app()


def test_missing_optional_assets_leave_health_available(app):
    client = app.test_client()
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json == {"status": "ok", "uploadLimits": None}
    model = client.get("/api/model")
    assert model.status_code == 200
    assert model.json["status"] == "unavailable"
    assert model.json["error"]["code"] == "model_missing"
    assert "MODEL_MANIFEST" not in model.get_data(as_text=True)
    research = client.get("/api/research")
    assert research.status_code == 200
    assert research.json["classification"]["status"] == "ok"


@pytest.mark.parametrize("path", ["/api/analyze", "/api/explain"])
@pytest.mark.parametrize(("host", "origin", "expected"), [
    ("127.0.0.1:5000", None, 204),
    ("127.0.0.1:5000", "http://127.0.0.1:5000", 204),
    ("127.0.0.1:5000", "http://127.0.0.1:5173", 204),
    ("external.test", None, 403),
    ("127.0.0.1:5001", None, 403),
    ("127.0.0.1:5000", "null", 403),
    ("127.0.0.1:5000", "https://external.test", 403),
    ("127.0.0.1:5000", "http://127.0.0.1:5173/", 403),
])
def test_inference_guard_runs_before_route_or_body(app, path, host, origin, expected):
    calls = []

    def probe():
        calls.append(True)
        return "", 204

    app.view_functions[path.rsplit("/", 1)[1]] = probe
    headers = {"X-Forwarded-Host": "external.test" if expected == 204 else "127.0.0.1:5000"}
    if origin is not None:
        headers["Origin"] = origin
    response = app.test_client().post(path, base_url=f"http://{host}", headers=headers)
    assert response.status_code == expected
    assert bool(calls) == (expected == 204)
    assert response.headers["Cache-Control"] == "no-store"
    if expected == 403:
        assert response.json["error"]["code"] == "invalid_request"


@pytest.mark.parametrize("path", ["/api/analyze", "/api/explain"])
def test_ordinary_routes_fail_safely_without_measured_policy(app, path):
    response = app.test_client().post(path, base_url="http://127.0.0.1:5000")
    assert response.status_code == 503
    assert response.json["error"]["code"] == "limits_unavailable"


def test_alternate_loopback_port(monkeypatch):
    monkeypatch.setenv("LESIONCAM_PORT", "5001")
    client = create_app().test_client()
    assert client.post("/api/analyze", base_url="http://127.0.0.1:5000").status_code == 403
    assert client.post("/api/analyze", base_url="http://127.0.0.1:5001").status_code == 503
