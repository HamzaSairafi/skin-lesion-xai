"""Measured upload policy, bounded multipart streams and raw-raster decoding."""

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from struct import error as StructError
import warnings

from flask import Request
from PIL import Image
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge
from werkzeug.formparser import FormDataParser


ROOT = Path(__file__).resolve().parents[1]
GATE_U_REPORT = ROOT / "outputs/evidence/upload/report.json"
PUBLIC_LIMITS = ("maxBytes", "maxWidth", "maxHeight", "maxPixels")


def load_upload_policy(config, *, evidence=GATE_U_REPORT):
    if not config:
        return None
    try:
        raw = (ROOT / config).read_bytes()
        limits = json.loads(raw)
        report = json.loads(evidence.read_bytes())
        if (set(limits) != {*PUBLIC_LIMITS, "maxBodyBytes"}
                or any(type(value) is not int or value <= 0 for value in limits.values())
                or limits["maxBytes"] >= limits["maxBodyBytes"]
                or not max(limits["maxWidth"], limits["maxHeight"]) <= limits["maxPixels"]
                <= limits["maxWidth"] * limits["maxHeight"]
                or report["status"] != "passed" or report["gate"] != "U"
                or report["policy"] != limits or report["policySha256"] != sha256(raw).hexdigest()):
            return None
        return limits
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


class UploadError(ValueError):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


class MemoryPart(BytesIO):
    def __init__(self, limit):
        super().__init__()
        self.limit = limit

    def write(self, data):
        if self.tell() + len(data) > self.limit:
            raise UploadError(413, "image_too_large", "The image exceeds the encoded byte limit.")
        return super().write(data)


class BodyReader:
    def __init__(self, stream, limit):
        self.stream = stream
        self.remaining = limit

    def read(self, size):
        try:
            data = self.stream.read(min(size, self.remaining + 1))
        except RequestEntityTooLarge:
            raise body_limit_error() from None
        self.remaining -= len(data)
        if self.remaining < 0:
            raise body_limit_error()
        return data


def body_limit_error():
    return UploadError(413, "image_too_large", "The multipart request exceeds the body limit.")


class StrictParser(FormDataParser):
    def __init__(self, **kwargs):
        super().__init__(silent=False, **kwargs)


class UploadRequest(Request):
    form_data_parser_class = StrictParser
    upload_policy = None

    @property
    def upload_streams(self):
        return self.__dict__.setdefault("_upload_streams", [])

    def _get_file_stream(self, total_content_length, content_type, filename=None, content_length=None):
        if self.upload_policy is None:
            raise UploadError(503, "limits_unavailable", "The measured upload limits are unavailable.")
        stream = MemoryPart(self.upload_policy["maxBytes"])
        self.upload_streams.append(stream)
        return stream

    def _get_stream_for_parsing(self):
        if self.upload_policy is None:
            return super()._get_stream_for_parsing()
        if self.environ.get("wsgi.input_terminated"):
            # The server frames this stream. Our reader checks one byte past the bound
            # so a lengthless upload at the exact limit can still reach EOF.
            stream = self.environ["wsgi.input"]
        else:
            try:
                stream = super()._get_stream_for_parsing()
            except RequestEntityTooLarge:
                raise body_limit_error() from None
        return BodyReader(stream, self.upload_policy["maxBodyBytes"])

    def close_uploads(self):
        for stream in self.upload_streams:
            stream.close()

    def close(self):
        try:
            super().close()
        finally:
            self.close_uploads()


@dataclass
class DecodedImage:
    rgb: Image.Image
    image_id: str
    fields: dict


def receive_image(req, policy, fields):
    if req.mimetype != "multipart/form-data":
        raise UploadError(415, "unsupported_format", "Send one JPEG or PNG as multipart form data.")
    req.upload_policy = policy
    req.max_content_length = policy["maxBodyBytes"]
    # Werkzeug also uses this value for the parser's working buffer.
    req.max_form_memory_size = 128 * 1024
    req.max_form_parts = 1 + len(fields)
    if req.content_length is not None and req.content_length > req.max_content_length:
        raise body_limit_error()
    try:
        files, form = req.files, req.form
    except UploadError:
        raise
    except (ValueError, BadRequest, RequestEntityTooLarge):
        raise UploadError(400, "invalid_request", "Send the required fields in a valid multipart request.") from None
    if (set(files) != {"image"} or len(files.getlist("image")) != 1 or set(form) != set(fields)
            or any(len(form.getlist(name)) != 1 for name in fields)):
        raise UploadError(400, "invalid_request", "Send each required multipart field exactly once.")
    return files["image"].stream, {name: form[name] for name in fields}


def decode_raster(stream, policy):
    signature = stream.read(8)
    if not signature:
        raise UploadError(422, "unreadable_image", "The selected image is empty.")
    if not (signature.startswith(b"\xff\xd8") or signature == b"\x89PNG\r\n\x1a\n"):
        raise UploadError(415, "unsupported_format", "The image must be JPEG or PNG.")
    stream.seek(0)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(stream, formats=("JPEG", "PNG")) as image:
                width, height = image.size
                bounds = (
                    (width, policy["maxWidth"], "width"), (height, policy["maxHeight"], "height"),
                    (width * height, policy["maxPixels"], "pixel count"),
                )
                for value, limit, name in bounds:
                    if value > limit:
                        raise UploadError(413, "image_too_large", f"The image exceeds the {name} limit.")
                image.verify()
            stream.seek(0)
            with Image.open(stream, formats=("JPEG", "PNG")) as image:
                image.load()
                return image.convert("RGB")
    except (Image.DecompressionBombWarning, Image.DecompressionBombError):
        raise UploadError(413, "image_too_large", "The decoded image exceeds the safe pixel limit.") from None
    except UploadError:
        raise
    except (OSError, SyntaxError, ValueError, EOFError, StructError, IndexError, OverflowError):
        raise UploadError(422, "unreadable_image", "The JPEG or PNG could not be decoded.") from None


@contextmanager
def decode_upload(req, policy, *, fields=(), validate=None):
    try:
        stream, values = receive_image(req, policy, fields)
        with stream.getbuffer() as original:
            image_id = sha256(original).hexdigest()
        if validate is not None:
            validate(values, image_id)
        with decode_raster(stream, policy) as rgb:
            try:
                yield DecodedImage(rgb, image_id, values)
            finally:
                rgb.close()
    finally:
        req.close_uploads()
