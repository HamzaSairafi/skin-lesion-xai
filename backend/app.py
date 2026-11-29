import os
from pathlib import Path

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from .research import research


INFERENCE_PATHS = {"/api/analyze", "/api/explain"}


def create_app():
    app = Flask(__name__, static_folder=None)
    port = int(os.getenv("LESIONCAM_PORT", "5000"))
    local_host = f"127.0.0.1:{port}"
    local_origins = {f"http://{local_host}", "http://127.0.0.1:5173"}
    for name in ("MODEL_MANIFEST", "GALLERY_MANIFEST", "UPLOAD_POLICY"):
        app.config[name] = os.getenv(f"LESIONCAM_{name}")

    @app.before_request
    def guard_inference():
        if request.method == "POST" and request.path in INFERENCE_PATHS:
            origin = request.headers.get("Origin")
            if request.host != local_host or (origin is not None and origin not in local_origins):
                return jsonify(error={
                    "code": "invalid_request",
                    "message": "Use the local LesionCAM address to submit a request.",
                }), 403

    @app.after_request
    def prevent_inference_caching(response):
        if request.path in INFERENCE_PATHS:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def api_error(error):
        if not request.path.startswith("/api/"):
            return error
        response = jsonify(error={
            "code": "invalid_request",
            "message": f"{error.name}.",
        })
        response.status_code = error.code
        if error.code == 405 and error.valid_methods:
            response.headers["Allow"] = ", ".join(error.valid_methods)
        return response

    @app.get("/api/health")
    def health():
        return jsonify(status="ok", uploadLimits=None)

    @app.get("/api/model")
    def model_status():
        manifest = app.config["MODEL_MANIFEST"]
        configured = bool(manifest and Path(manifest).is_file())
        return jsonify(status="unavailable", error={
            "code": "model_incompatible" if configured else "model_missing",
            "message": "No trained model is available in this application build.",
        })

    app.register_blueprint(research)
    return app
