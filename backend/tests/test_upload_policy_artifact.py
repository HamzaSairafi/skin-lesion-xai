from hashlib import file_digest

import pytest

from backend.images import UploadError, decode_upload, load_upload_policy
from backend.tests.test_classification_artifact import GATE_U, POLICY, ROOT, read
from backend.tests.test_upload import multipart, request_for


@pytest.mark.artifact
def test_measured_policy_inclusive_limits_on_real_decoder():
    directory = ROOT / "outputs/evidence/upload"
    boundaries = directory / "boundaries.json"
    if not all(path.is_file() for path in (boundaries, GATE_U, POLICY)):
        pytest.skip("Measured Gate U policy and boundary fixtures are required")
    policy = load_upload_policy(str(POLICY))
    report = read(GATE_U)
    assert policy == report["policy"]
    fixtures = {item["id"]: item for item in read(boundaries)["fixtures"]}
    for fixture, constraint, expected in (
        ("max-rgba.png", "maxBytes", None), ("portrait-max.png", "maxHeight", None),
        ("file-plus-one.png", "maxBytes", 413), ("width-plus-one.png", "maxWidth", 413),
        ("height-plus-one.png", "maxHeight", 413), ("pixels-over.png", "maxPixels", 413),
    ):
        row = fixtures[fixture]
        path = directory / row["path"]
        with path.open("rb") as original:
            assert file_digest(original, "sha256").hexdigest() == row["sha256"]
        raw = path.read_bytes()
        limit_value = {"maxBytes": "bytes", "maxHeight": "height", "maxWidth": "width", "maxPixels": "pixels"}
        if expected:
            assert row[limit_value[constraint]] > policy[constraint]
        else:
            assert row[limit_value[constraint]] == policy[constraint]
            assert row["pixels"] == policy["maxPixels"]
        # Pad the filename in this controlled envelope so the largest image
        # also exercises the exact, independently measured body limit.
        filename = "input.png"
        if fixture == "max-rgba.png":
            overhead = len(multipart(("image", filename, b"", None)))
            filename = "a" * (policy["maxBodyBytes"] - len(raw) - overhead) + filename
        packet = multipart(("image", filename, raw, None))
        del raw
        if fixture == "max-rgba.png":
            assert len(packet) == policy["maxBodyBytes"]
            assert row["width"] == policy["maxWidth"]
        with request_for(packet) as incoming:
            if expected:
                with pytest.raises(UploadError) as failure, decode_upload(incoming, policy):
                    pytest.fail("Accepted an over-limit fixture")
                assert failure.value.status == expected
            else:
                with decode_upload(incoming, policy) as uploaded:
                    assert uploaded.rgb.size == (row["width"], row["height"])
                    assert uploaded.image_id == row["sha256"]
                with pytest.raises(ValueError):
                    uploaded.rgb.getpixel((0, 0))
            assert incoming.upload_streams and all(stream.closed for stream in incoming.upload_streams)
        if fixture == "max-rgba.png":
            with request_for(packet + b"\n") as incoming:
                with pytest.raises(UploadError) as failure, decode_upload(incoming, policy):
                    pytest.fail("Accepted a multipart body one byte above the measured cap")
                assert failure.value.status == 413 and not incoming.upload_streams
