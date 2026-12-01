"""Analysis orchestration. Route registration requires an explanation callable."""

from flask import current_app, jsonify, request

from .images import UploadError, decode_upload
from .inference import classify_image, validate_scores


def error_response(status, code, message):
    return jsonify(error={"code": code, "message": message}), status


def explanation_outcome(explain, runtime, upload, target):
    try:
        outcome = explain(runtime, upload, target)
        if outcome["target"] == target:
            if outcome["status"] == "empty" and set(outcome) == {"status", "target"}:
                return outcome
            if (outcome["status"] == "ok" and set(outcome) == {"status", "target", "width", "height", "pngBase64"}
                    and (outcome["width"], outcome["height"]) == upload.rgb.size
                    and isinstance(outcome["pngBase64"], str) and outcome["pngBase64"]):
                return outcome
    except Exception:
        # Keep the verified classification and discard private exception details.
        pass
    return {"status": "error", "target": target,
            "error": {"code": "explanation_failed", "message": "The explanation could not be generated."}}


def analysis_handler(*, explain, classify=classify_image):
    def analyze():
        state = current_app.extensions
        policy = state["upload_policy"]
        if policy is None:
            return error_response(503, "limits_unavailable", "The measured upload limits are unavailable.")
        service = state["model_service"]
        runtime = service.runtime
        if runtime is None:
            return jsonify(error=service.error), 503
        tolerance = state["score_tolerance"]
        if tolerance is None:
            return error_response(503, "model_incompatible", "The verified classification tolerance is unavailable.")

        lock = state["upload_lock"]
        if not lock.acquire(blocking=False):
            return error_response(503, "limits_unavailable", "Upload processing is busy. Try again.")
        try:
            with decode_upload(request, policy) as upload:
                try:
                    result = classify(runtime, upload, tolerance)
                    validate_scores(result.scores, result.index, tolerance)
                    if result.model_id != runtime.metadata["modelId"] or result.image_id != upload.image_id:
                        raise ValueError("Classification identity mismatch")
                    classification = result.public()
                except Exception:
                    return error_response(500, "inference_failed", "The image could not be classified.")
                explanation = explanation_outcome(explain, runtime, upload, classification["predictedClass"])
                return jsonify(model=runtime.metadata, imageId=result.image_id,
                               classification=classification, explanation=explanation)
        except UploadError as error:
            return error_response(error.status, error.code, str(error))
        finally:
            lock.release()

    return analyze
