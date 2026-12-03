"""Analysis orchestration. Route registration requires an explanation callable."""

from functools import partial

from flask import current_app, jsonify, request

from lesioncam.config import CLASSES

from .images import UploadError, decode_upload
from .inference import SHA256, classify_image, validate_scores


EXPLAIN_FIELDS = ("modelId", "imageId", "target")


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


def validate_explain_fields(model_id, fields, image_id):
    if (not SHA256.fullmatch(fields["modelId"]) or not SHA256.fullmatch(fields["imageId"])
            or fields["target"] not in CLASSES):
        raise UploadError(400, "invalid_request", "Use valid image and model identifiers and a supported target.")
    if fields["modelId"] != model_id:
        raise UploadError(409, "model_changed", "The active model changed. Analyze the image again.")
    if fields["imageId"] != image_id:
        raise UploadError(409, "image_changed", "The image changed. Analyze the image again.")


def upload_handler(operation, *, target_only=False):
    def handle():
        state = current_app.extensions
        policy = state["upload_policy"]
        if policy is None:
            return error_response(503, "limits_unavailable", "The measured upload limits are unavailable.")
        service = state["model_service"]
        runtime = service.runtime
        if runtime is None:
            return jsonify(error=service.error), 503
        tolerance = state["score_tolerance"]
        if not target_only and tolerance is None:
            return error_response(503, "model_incompatible", "The verified classification tolerance is unavailable.")

        lock = state["upload_lock"]
        if not lock.acquire(blocking=False):
            return error_response(503, "limits_unavailable", "Upload processing is busy. Try again.")
        try:
            fields = EXPLAIN_FIELDS if target_only else ()
            validator = partial(validate_explain_fields, runtime.metadata["modelId"]) if target_only else None
            with decode_upload(request, policy, fields=fields, validate=validator) as upload:
                return operation(runtime, upload, tolerance)
        except UploadError as error:
            return error_response(error.status, error.code, str(error))
        finally:
            lock.release()

    return handle


def analysis_handler(*, explain, classify=classify_image):
    def analyze(runtime, upload, tolerance):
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

    return upload_handler(analyze)


def explain_handler(*, explain):
    def target(runtime, upload, _tolerance):
        explanation = explanation_outcome(explain, runtime, upload, upload.fields["target"])
        if explanation["status"] == "error":
            return jsonify(error=explanation["error"]), 500
        return jsonify(modelId=runtime.metadata["modelId"], imageId=upload.image_id, explanation=explanation)

    return upload_handler(target, target_only=True)
