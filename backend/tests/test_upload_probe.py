from io import BytesIO

from PIL import Image
import pytest
from flask import Flask, request

from tools.probes import upload_memory as probe
from tools.probes.parity import write_record
from tools.probes.upload_evidence import candidate


def multipart(parts):
    body = b""
    for headers, content in parts:
        body += b"--test-boundary\r\n" + headers + b"\r\n\r\n" + content + b"\r\n"
    return body + b"--test-boundary--\r\n"


IMAGE = b'Content-Disposition: form-data; name="image"; filename="sample.png"'
POLICY = dict(maxBytes=4, maxWidth=8, maxHeight=8, maxPixels=48, maxBodyBytes=1000)


def test_native_bounds_precede_full_decode():
    stream = BytesIO()
    Image.new("RGB", (8, 6)).save(stream, "PNG")
    policy = dict(maxBytes=1000, maxWidth=8, maxHeight=8, maxPixels=48, maxBodyBytes=2000)
    assert probe.inspect_image(stream, policy)["width"] == 8
    for field, limit in (("maxWidth", 7), ("maxHeight", 5), ("maxPixels", 47)):
        with pytest.raises(probe.Rejection, match=field):
            probe.inspect_image(stream, {**policy, field: limit})


def test_part_stream_counts_actual_bytes_and_can_close():
    stream = probe.MemoryPart(4)
    stream.write(b"1234")
    assert stream.tell() == 4
    with pytest.raises(probe.Rejection, match="maxBytes"):
        stream.write(b"5")
    stream.close()
    assert stream.closed


def test_fixture_rejects_changed_bytes(tmp_path):
    path = tmp_path / "test.png"
    Image.new("RGB", (8, 6)).save(path)
    record = probe.fixture_metadata(path)
    assert probe.verify_fixture(path, record)["pixels"] == 48
    path.write_bytes(path.read_bytes() + b"x")
    with pytest.raises(ValueError, match="mismatch"):
        probe.verify_fixture(path, record)


def test_policy_requires_complete_measurements():
    with pytest.raises(ValueError, match="Incomplete"):
        probe.summarize_samples([])
    assert probe.validate_policy(POLICY) == POLICY
    with pytest.raises(ValueError, match="five-integer"):
        probe.validate_policy({**POLICY, "maxBytes": True})
    with pytest.raises(ValueError, match="five-integer"):
        probe.validate_policy({**POLICY, "maxBodyBytes": 4})


@pytest.mark.parametrize("part_header", (b"", b"\r\nContent-Length: 1", b"\r\nContent-Length: 9999"))
def test_actual_part_and_body_bytes_do_not_use_a_part_declared_length(part_header):
    app = Flask(__name__)
    for size in (4, 5):
        payload = multipart([(IMAGE + part_header, b"x" * size)])
        streams = []
        with app.test_request_context(method="POST", data=payload,
                                      content_type="multipart/form-data; boundary=test-boundary"):
            body = probe.CountedBody(request.stream, len(payload))
            try:
                if size == 4:
                    upload, _ = probe.receive(POLICY, "analyze", streams, body)
                    assert upload.read() == b"xxxx"
                    assert body.bytes == len(payload)
                else:
                    with pytest.raises(probe.Rejection, match="maxBytes"):
                        probe.receive(POLICY, "analyze", streams, body)
            finally:
                for stream in streams:
                    stream.close()
        assert streams and all(stream.closed for stream in streams)


@pytest.mark.parametrize("extra", (IMAGE, b'Content-Disposition: form-data; name="unknown"'))
def test_duplicate_and_unexpected_fields_are_rejected(extra):
    app = Flask(__name__)
    payload = multipart([(IMAGE, b"x"), (extra, b"x")])
    streams = []
    with app.test_request_context(method="POST", data=payload,
                                  content_type="multipart/form-data; boundary=test-boundary"):
        body = probe.CountedBody(request.stream, POLICY["maxBodyBytes"])
        try:
            with pytest.raises(probe.Rejection, match="duplicate or unexpected"):
                probe.receive(POLICY, "analyze", streams, body)
        finally:
            for stream in streams:
                stream.close()
    assert streams and all(stream.closed for stream in streams)


def test_unframed_body_counter_rejects_bytes_past_the_limit():
    body = probe.CountedBody(BytesIO(b"12345"), 4)
    assert body.read(4) == b"1234"
    with pytest.raises(probe.Rejection, match="maxBodyBytes"):
        body.read(1)


def test_candidate_rejects_incomplete_or_mismatched_multipart_observations(tmp_path):
    envelope = tmp_path / "envelope-edge"
    envelope.mkdir()
    write_record(tmp_path / "draft-policy.json", POLICY)
    write_record(envelope / "requests.json", [
        {"shape": "analyze", "status": 200, "fileBytes": 4, "bodyBytesRead": 900,
         "declaredBodyBytes": 901, "streamsClosed": True},
        {"shape": "explain", "status": 200, "fileBytes": 4, "bodyBytesRead": 950,
         "declaredBodyBytes": 950, "streamsClosed": True},
    ])
    with pytest.raises(ValueError, match="Incomplete"):
        candidate(tmp_path)
    assert not (tmp_path / "candidate-policy.json").exists()
