from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json

from flask import Flask, request
from PIL import Image
import pytest
from werkzeug.exceptions import ClientDisconnected

from backend.images import UploadError, UploadRequest, decode_upload, load_upload_policy


POLICY = {"maxBytes": 1024, "maxBodyBytes": 2048, "maxWidth": 8, "maxHeight": 8, "maxPixels": 48}


def picture(format_="PNG", size=(8, 6), **options):
    with BytesIO() as data, Image.new("RGB", size, "red") as image:
        image.save(data, format_, **options)
        return data.getvalue()


def multipart(*parts, closing=True):
    content = b""
    for name, filename, data, part_length in parts:
        header = f'Content-Disposition: form-data; name="{name}"'
        if filename is not None:
            header += f'; filename="{filename}"'
        if part_length is not None:
            header += f"\r\nContent-Length: {part_length}"
        content += b"--boundary\r\n" + header.encode() + b"\r\n\r\n" + data + b"\r\n"
    return content + (b"--boundary--\r\n" if closing else b"")


@contextmanager
def request_for(body, media="multipart/form-data; boundary=boundary", terminated=False):
    app = Flask(__name__)
    app.request_class = UploadRequest
    with app.test_request_context(method="POST", data=body, content_type=media):
        if terminated:
            request.environ.pop("CONTENT_LENGTH", None)
            request.environ["wsgi.input_terminated"] = True
        yield request._get_current_object()


def check(body, status, policy=POLICY, **kwargs):
    with request_for(body, **kwargs) as req:
        with pytest.raises(UploadError) as error, decode_upload(req, policy):
            pytest.fail("Unexpected success")
        assert error.value.status == status
        assert all(stream.closed for stream in req.upload_streams)


@pytest.mark.parametrize("format_", ["JPEG", "PNG"])
@pytest.mark.parametrize("part_length", [None, 1, 999999])
def test_verified_content_and_real_bytes_round_trip(format_, part_length):
    body = picture(format_)
    payload = multipart(("image", "ignored.gif", body, part_length))
    policy = {**POLICY, "maxBytes": len(body), "maxBodyBytes": len(payload)}
    for terminated in (False, True):
        with request_for(payload, terminated=terminated) as req:
            with decode_upload(req, policy) as upload:
                assert upload.image_id == sha256(body).hexdigest()
                assert upload.rgb.mode == "RGB" and upload.rgb.size == (8, 6)
                assert all(isinstance(stream, BytesIO) for stream in req.upload_streams)
            assert req.upload_streams and all(stream.closed for stream in req.upload_streams)
            with pytest.raises(ValueError):
                upload.rgb.getpixel((0, 0))
        check(payload, 413, {**policy, "maxBytes": len(body) - 1}, terminated=terminated)
        check(payload, 413, {**policy, "maxBodyBytes": len(payload) - 1}, terminated=terminated)


@pytest.mark.parametrize(("part_name", "filename"), [("unknown", "x"), ("image", None)])
def test_reject_missing_wrong_and_text_parts(part_name, filename):
    check(multipart(), 400)
    check(multipart((part_name, filename, picture(), None)), 400)
    check(multipart(("image", "x", b"", None)), 422)


def test_duplicate_and_truncated_multipart_close_partial_streams():
    part = ("image", "ignored", picture(), None)
    for body in (multipart(part, part), multipart(part, closing=False)):
        with request_for(body) as req:
            with pytest.raises(UploadError) as error, decode_upload(req, POLICY):
                pytest.fail("Unexpected success")
            assert error.value.status == 400
            assert req.upload_streams and all(stream.closed for stream in req.upload_streams)


def test_connection_interruption_closes_allocated_in_memory_stream():
    partial = multipart(("image", "private.png", picture(), None), closing=False)

    class Interrupted:
        chunks = iter((partial,))

        def read(self, _size):
            try:
                return next(self.chunks)
            except StopIteration:
                raise ClientDisconnected() from None

    with request_for(partial, terminated=True) as req:
        req.environ["wsgi.input"] = Interrupted()
        with pytest.raises(UploadError) as failed, decode_upload(req, POLICY):
            pytest.fail("Interrupted request reached inference")
        assert failed.value.status == 400
        assert req.upload_streams and all(isinstance(part, BytesIO) and part.closed for part in req.upload_streams)


@pytest.mark.parametrize(("payload", "status"), [
    (picture("GIF"), 415), (b"\x89PNG\r\n\x1a\nbroken", 422),
    (picture("JPEG")[:-20], 422), (picture()[:45], 422),
])
def test_image_format_and_corruption(payload, status):
    check(multipart(("image", "image.png", payload, None)), status)


def test_wrong_media_type_and_missing_boundary():
    check(b"", 415, media="application/json")
    check(b"", 400, media="multipart/form-data")


def test_accepts_height_and_pixel_count_exactly_at_the_limit():
    body = multipart(("image", "image.png", picture(size=(6, 8)), None))
    with request_for(body) as req, decode_upload(req, POLICY) as upload:
        assert upload.rgb.size == (6, POLICY["maxHeight"])
        assert upload.rgb.width * upload.rgb.height == POLICY["maxPixels"]


@pytest.mark.parametrize("size", [(9, 4), (4, 9), (8, 7)])
def test_bounds_fail_before_loading_raster(size, monkeypatch):
    body = multipart(("image", "x", picture(size=size), None))
    monkeypatch.setattr(Image.Image, "load", lambda self: pytest.fail("Decoded over-limit pixels"))
    check(body, 413)


@pytest.mark.parametrize("pillow_limit", [30, 20])
def test_pillow_bomb_warning_and_error_are_rejections(pillow_limit, monkeypatch):
    body = multipart(("image", "x", picture(), None))
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", pillow_limit)
    check(body, 413)


@pytest.mark.parametrize("format_", ["JPEG", "PNG"])
@pytest.mark.parametrize("orientation", [2, 3, 6, 8])
def test_decoding_keeps_raw_orientation(format_, orientation):
    exif = Image.Exif()
    exif[274] = orientation
    body = multipart(("image", "original", picture(format_, exif=exif), None))
    with request_for(body) as req, decode_upload(req, POLICY) as upload:
        assert upload.rgb.size == (8, 6)


def test_missing_malformed_and_inconsistent_policy(tmp_path):
    policy_file = tmp_path / "measured.json"
    evidence = tmp_path / "report.json"
    assert load_upload_policy(policy_file, evidence=evidence) is None
    for candidate in ({**POLICY, "maxBytes": True}, {**POLICY, "maxBodyBytes": 64},
                      {**POLICY, "maxPixels": 65}, {"maxBytes": 1}, POLICY):
        raw = json.dumps(candidate)
        policy_file.write_text(raw)
        evidence.write_text(json.dumps({"status": "passed", "gate": "U", "policy": candidate,
                                        "policySha256": sha256(raw.encode()).hexdigest()}))
        assert load_upload_policy(policy_file, evidence=evidence) == (POLICY if candidate == POLICY else None)
    policy_file.write_text(json.dumps(POLICY) + " ")
    assert load_upload_policy(policy_file, evidence=evidence) is None
    policy_file.write_text("{bad")
    assert load_upload_policy(policy_file, evidence=evidence) is None
