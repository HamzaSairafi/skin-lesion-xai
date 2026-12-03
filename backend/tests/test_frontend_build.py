import pytest

from backend import app as application


@pytest.fixture
def client(monkeypatch, tmp_path):
    for setting in ("MODEL_MANIFEST", "UPLOAD_POLICY", "GALLERY_MANIFEST"):
        monkeypatch.delenv(f"LESIONCAM_{setting}", raising=False)
    monkeypatch.setattr(application, "FRONTEND_DIST", tmp_path / "dist", raising=False)
    return application.create_app().test_client(), tmp_path / "dist"


def test_both_pages_and_local_assets(client):
    browser, dist = client
    assets = dist / "assets"
    assets.mkdir(parents=True)
    index = b'<script type="module" src="/assets/index-abc.js"></script>'
    (dist / "index.html").write_bytes(index)
    (assets / "index-abc.js").write_bytes(b"export const analysis = true;")
    for path in ("/", "/research"):
        reply = browser.get(path)
        assert reply.status_code == 200 and reply.mimetype == "text/html" and reply.data == index
    script = browser.get("/assets/index-abc.js")
    assert script.status_code == 200 and script.data == b"export const analysis = true;"
    missing = browser.get("/api/unknown")
    assert missing.status_code == 404 and missing.json["error"]["code"] == "invalid_request"
    assert browser.get("/api").is_json
    assert browser.get("/assets/unknown.js").status_code == 404
    assert browser.get("/other-page").status_code == 404


def test_build_cannot_serve_files_outside_assets(client):
    browser, dist = client
    (dist / "assets").mkdir(parents=True)
    (dist / "private.txt").write_text("verification artifact", encoding="utf-8")
    for path in ("/private.txt", "/assets/../private.txt", "/assets/%2e%2e/private.txt",
                 "/assets/..%5cprivate.txt", "/outputs/models/manifest.json", "/gallery/manifest.json"):
        reply = browser.get(path)
        assert reply.status_code == 404 and b"verification artifact" not in reply.data


def test_missing_build_preserves_api_access(client):
    browser, _ = client
    for path in ("/", "/research"):
        reply = browser.get(path)
        assert reply.status_code == 503 and b"frontend build is unavailable" in reply.data
    assert browser.get("/api/health").json == {"status": "ok", "uploadLimits": None}
    assert browser.get("/api/research").json["experiment"] == "run3"
