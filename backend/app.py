import os
from pathlib import Path
from threading import Lock

from flask import Flask, abort, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

from .analysis import analysis_handler, explain_handler
from .gallery import gallery
from .images import PUBLIC_LIMITS, UploadRequest, load_upload_policy
from .inference import explain_image, load_score_tolerance, load_service
from .research import research


INFERENCE_PATHS = {"/api/analyze", "/api/explain"}
FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend/dist"


def create_app():
    app = Flask(__name__, static_folder=None)
    app.request_class = UploadRequest
    port = int(os.getenv("LESIONCAM_PORT", "5000"))
    local_host = f"127.0.0.1:{port}"
    local_origins = {f"http://{local_host}", "http://127.0.0.1:5173"}
    for name in ("MODEL_MANIFEST", "GALLERY_MANIFEST", "UPLOAD_POLICY"):
        app.config[name] = os.getenv(f"LESIONCAM_{name}")
    model_service = load_service(app.config["MODEL_MANIFEST"])
    app.extensions["model_service"] = model_service
    app.extensions["upload_policy"] = load_upload_policy(app.config["UPLOAD_POLICY"])
    app.extensions["score_tolerance"] = load_score_tolerance()
    app.extensions["upload_lock"] = Lock()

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
        if request.path != "/api" and not request.path.startswith("/api/"):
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
        policy = app.extensions["upload_policy"]
        return jsonify(status="ok", uploadLimits={key: policy[key] for key in PUBLIC_LIMITS} if policy else None)

    @app.get("/api/model")
    def model_status():
        return jsonify(model_service.status())

    @app.get("/")
    @app.get("/research")
    def frontend_page():
        index = FRONTEND_DIST / "index.html"
        if not index.is_file() or index.resolve() != FRONTEND_DIST / "index.html":
            return "The frontend build is unavailable. Build the React application locally.", 503
        return send_file(index, max_age=0)

    @app.get("/assets/<path:name>")
    def frontend_asset(name):
        assets = FRONTEND_DIST / "assets"
        path = (assets / name).resolve()
        if not path.is_relative_to(assets) or not path.is_file():
            abort(404)
        return send_file(path)

    app.add_url_rule("/api/analyze", endpoint="analyze", view_func=analysis_handler(explain=explain_image),
                     methods=["POST"])
    app.add_url_rule("/api/explain", endpoint="explain", view_func=explain_handler(explain=explain_image),
                     methods=["POST"])
    app.register_blueprint(research)
    app.register_blueprint(gallery)
    return app
