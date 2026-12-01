from backend import __main__ as startup


def test_loads_repository_settings_and_preserves_shell_overrides(tmp_path, monkeypatch):
    for name in ("LESIONCAM_PORT", "LESIONCAM_MODEL_MANIFEST", "LESIONCAM_UPLOAD_POLICY", "LESIONCAM_GALLERY_MANIFEST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LESIONCAM_PORT", "5002")
    monkeypatch.setattr(startup, "ROOT", tmp_path)
    (tmp_path / ".env").write_text(
        "# Local configuration\nLESIONCAM_PORT=5001\n"
        "LESIONCAM_MODEL_MANIFEST=outputs/models/run3-reproduced/manifest.json\n"
        "LESIONCAM_UPLOAD_POLICY=outputs/config/upload-policy.json\n"
        "LESIONCAM_GALLERY_MANIFEST=gallery/manifest.json\nUNRELATED=value\n",
        encoding="utf-8-sig",
    )
    env = dict(startup.os.environ)
    monkeypatch.setattr(startup.os, "environ", env)

    startup.load_local_environment()

    assert env["LESIONCAM_PORT"] == "5002"
    assert env["LESIONCAM_MODEL_MANIFEST"] == "outputs/models/run3-reproduced/manifest.json"
    assert env["LESIONCAM_UPLOAD_POLICY"] == "outputs/config/upload-policy.json"
    assert env["LESIONCAM_GALLERY_MANIFEST"] == "gallery/manifest.json"
    assert "UNRELATED" not in env


def test_launcher_uses_loopback_and_one_request_at_a_time(monkeypatch, tmp_path):
    monkeypatch.setattr(startup, "ROOT", tmp_path)
    monkeypatch.setenv("LESIONCAM_PORT", "5002")
    settings = {}

    class Application:
        def run(self, **kwargs):
            settings.update(kwargs)

    monkeypatch.setattr(startup, "create_app", Application)
    startup.main()

    assert settings == {"host": "127.0.0.1", "port": 5002, "debug": False, "use_reloader": False,
                        "threaded": False, "load_dotenv": False}
