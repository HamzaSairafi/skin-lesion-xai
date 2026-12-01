"""Standalone, loopback-only multipart-to-Edge upload measurement."""

import argparse
import base64
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Event, Thread
from time import monotonic, sleep

from flask import Flask, request, send_file
import numpy as np
from PIL import Image
import torch
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.formparser import FormDataParser
from werkzeug.serving import WSGIRequestHandler, make_server

from lesioncam import data, gradcam
from lesioncam.config import CLASSES
from tools.probes.parity import (
    classify, environment, load_model, requested_device, synchronize, target_map, verify_activation, write_record,
)
from tools.probes.upload_fixtures import fixture_metadata, orientation, verify_fixture
from tools.probes.upload_resources import Sampler
from tools.reproduce_run3 import ROOT, git, require_workspace_path
from tools.run3_artifacts import digest
from tools.run3_training import read_json


KEYS = ("maxBytes", "maxWidth", "maxHeight", "maxPixels", "maxBodyBytes")


class Rejection(ValueError):
    def __init__(self, reason, status=400):
        super().__init__(reason)
        self.status = status


class MemoryPart(BytesIO):
    def __init__(self, limit):
        super().__init__()
        self.limit = limit

    def write(self, chunk):
        if self.tell() + len(chunk) > self.limit:
            raise Rejection("maxBytes", 413)
        return super().write(chunk)


class CountedBody:
    def __init__(self, stream, limit):
        self.stream = stream
        self.limit = limit
        self.bytes = 0

    def read(self, size):
        chunk = self.stream.read(size)
        self.bytes += len(chunk)
        if self.bytes > self.limit:
            raise Rejection("maxBodyBytes", 413)
        return chunk


def validate_policy(policy):
    if (set(policy) != set(KEYS) or any(type(policy[key]) is not int or policy[key] <= 0 for key in KEYS)
            or policy["maxBodyBytes"] <= policy["maxBytes"]):
        raise ValueError("Incomplete or invalid five-integer upload policy")
    return policy


def inspect_image(stream, policy):
    stream.seek(0)
    with Image.open(stream) as image:
        width, height = image.size
        if image.format not in ("PNG", "JPEG"):
            raise Rejection("unsupported format", 415)
        for key, value in (("maxWidth", width), ("maxHeight", height), ("maxPixels", width * height)):
            if value > policy[key]:
                raise Rejection(key, 413)
        return {"width": width, "height": height, "format": image.format,
                "mode": image.mode, "orientation": orientation(image)}


def decode_image(stream):
    stream.seek(0)
    with Image.open(stream) as image:
        image.verify()
    stream.seek(0)
    with Image.open(stream) as image:
        image.load()
        return image.convert("RGB")


def research_tensor(rgb, cfg, transform, device):
    resized = np.asarray(rgb.resize((cfg.cache_size, cfg.cache_size), Image.BILINEAR, reducing_gap=3.0),
                         dtype=np.uint8)
    tensor, _ = data.CachedImages(resized[None], [0], [0], transform)[0]
    return tensor.unsqueeze(0).to(device)


def rgba_overlay(spatial):
    values = spatial.detach().cpu().numpy()
    overlay = np.empty((*values.shape, 4), dtype=np.uint8)
    overlay[..., 0] = 255
    overlay[..., 1] = values * 180
    overlay[..., 2] = (1 - values) * 100
    overlay[..., 3] = np.maximum(values * 255, values > 0)
    return overlay


def receive(policy, shape, streams, body):
    declared = request.content_length
    if declared is not None and declared > policy["maxBodyBytes"]:
        raise Rejection("maxBodyBytes", 413)
    if request.mimetype != "multipart/form-data":
        raise Rejection("multipart required")

    def factory(total_content_length, content_type, filename, content_length=None):
        stream = MemoryPart(policy["maxBytes"])
        streams.append(stream)
        return stream

    parser = FormDataParser(stream_factory=factory, max_form_parts=5, max_form_memory_size=512 * 1024,
                            silent=False)
    _, fields, files = parser.parse(body, request.mimetype, declared, request.mimetype_params)
    expected = {"modelId", "imageId", "target"} if shape == "explain" else set()
    if (set(files) != {"image"} or len(files.getlist("image")) != 1 or set(fields) != expected
            or any(len(fields.getlist(key)) != 1 for key in expected)):
        raise Rejection("missing, duplicate or unexpected multipart fields")
    return files["image"], fields


def summarize_samples(rows):
    if not rows or any(row["backend"] is None for row in rows):
        raise ValueError("Incomplete backend memory samples")
    browser = [row["browser"] for row in rows if row["browser"] and row["browser"]["privateCommit"]]
    if not browser:
        raise ValueError("Incomplete browser memory samples")
    return {
        "backendPeakWorkingSet": max(row["backend"]["workingSet"] for row in rows),
        "backendProcessLifetimePeakWorkingSet": max(row["backend"]["peakWorkingSet"] for row in rows),
        "backendPeakPrivateCommit": max(row["backend"]["privateCommit"] for row in rows),
        "browserPeakPrivateWorkingSet": max(row["privateWorkingSet"] for row in browser),
        "browserPeakPrivateCommit": max(row["privateCommit"] for row in browser),
        "systemPeakCommit": max(row["system"]["commit"] for row in rows),
        "minCommitHeadroom": min(row["system"]["limit"] - row["system"]["commit"] for row in rows),
        "minAvailablePhysical": min(row["system"]["available"] for row in rows),
    }


class QuietHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        pass


def create_probe(policy, fixtures, cases, base, state, monitor, model, cfg, device, model_id):
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = policy["maxBodyBytes"]
    app.config["MAX_FORM_PARTS"] = 5
    _, transform = data.make_transforms(cfg)
    completed = Event()
    server_rows = []
    browser_results = {}
    host = "127.0.0.1"

    @app.before_request
    def local_only():
        expected = f"{host}:{request.environ['SERVER_PORT']}"
        if request.host != expected or request.remote_addr != host:
            return "", 403
        if request.method == "POST" and request.headers.get("Origin") not in (None, f"http://{expected}"):
            return "", 403

    @app.after_request
    def no_store(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def page():
        return send_file(Path(__file__).with_name("upload_render.html"))

    @app.get("/cases")
    def plan():
        while not state.get("browserPid"):
            sleep(0.025)
        return {"cases": cases, "modelId": model_id}

    @app.get("/fixture/<id_>")
    def source(id_):
        fixture = fixtures[id_]
        return send_file(base / fixture["path"])

    @app.post("/phase")
    def phase():
        state.update(request.get_json())
        monitor.sample()
        return "", 204

    @app.post("/completed")
    def browser_complete():
        browser_results.update(request.get_json())
        monitor.sample("browser-cleanup")
        completed.set()
        return "", 204

    @app.post("/measure/<shape>")
    def measure(shape):
        if shape not in ("analyze", "explain"):
            return "", 404
        streams = []
        body = None
        info = {"case": request.args.get("case"), "shape": shape, "declaredBodyBytes": request.content_length,
                "phases": [], "status": 400}
        zero_attribution = request.args.get("zero") == "1"
        if device.type == "cuda":
            torch.cuda.reset_peak_memory_stats(device)

        def checkpoint(name):
            synchronize(device)
            state["backendPhase"] = name
            info["phases"].append({"phase": name, **({
                "allocated": torch.cuda.memory_allocated(device), "reserved": torch.cuda.memory_reserved(device),
                "peakAllocated": torch.cuda.max_memory_allocated(device),
                "peakReserved": torch.cuda.max_memory_reserved(device),
            } if device.type == "cuda" else {})})
            monitor.sample()

        try:
            checkpoint("before-multipart")
            body = CountedBody(request.stream, policy["maxBodyBytes"])
            upload, fields = receive(policy, shape, streams, body)
            with upload.stream.getbuffer() as contents:
                info["fileBytes"] = len(contents)
                info["imageSha256"] = sha256(contents).hexdigest()
            checkpoint("multipart-buffered")
            if shape == "explain" and (
                fields["modelId"] != model_id or fields["imageId"] != info["imageSha256"]
                or fields["target"] not in CLASSES
            ):
                raise Rejection("invalid explain fields")
            meta = info["image"] = inspect_image(upload.stream, policy)
            checkpoint("header-accepted")
            with decode_image(upload.stream) as rgb:
                checkpoint("decoded-rgb")
                tensor = research_tensor(rgb, cfg, transform, device)
                checkpoint("research-tensor")
                _, scores = classify(model, tensor)
                index = CLASSES.index(fields["target"]) if shape == "explain" else int(scores.argmax())
                map_grid = target_map(model, gradcam.target_layer(model, cfg.arch), tensor,
                                      torch.tensor([index], device=device))
                checkpoint("real-fold3-cam")
                info["attribution"] = "controlled zero after real CAM" if zero_attribution else "real Fold 3 CAM"
                if zero_attribution:
                    map_grid = torch.zeros_like(map_grid)
                spatial = gradcam.upsample(map_grid, (meta["height"], meta["width"]))
                checkpoint("native-float")
                rgba = rgba_overlay(spatial)
                checkpoint("colorized-rgba")
                with BytesIO() as png:
                    with Image.fromarray(rgba) as overlay:
                        overlay.save(png, "PNG")
                    checkpoint("encoded-png")
                    with png.getbuffer() as encoded:
                        info["pngBytes"] = len(encoded)
                        encoded64 = base64.b64encode(encoded)
                    checkpoint("base64")
                    payload = json.dumps({**meta, "overlay": encoded64.decode("ascii"),
                                          "empty": not bool(torch.any(map_grid))}).encode("utf-8")
                    info["responseBytes"] = len(payload)
                    checkpoint("serialized-json")
            info["status"] = 200
            return app.response_class(payload, mimetype="application/json")
        except (ValueError, OSError, SyntaxError, Image.DecompressionBombError, RequestEntityTooLarge) as error:
            status = getattr(error, "status", getattr(error, "code", 400))
            reason = str(error) if isinstance(error, Rejection) else (
                "maxBodyBytes" if status == 413 else "invalid multipart or image"
            )
            info.update(status=status, reason=reason)
            return {"error": reason}, status
        finally:
            for stream in streams:
                stream.close()
            info.update(bodyBytesRead=body.bytes if body else 0, streamsOpened=len(streams),
                        streamsClosed=all(stream.closed for stream in streams))
            server_rows.append(info)
            checkpoint("request-finally")

    return app, completed, server_rows, browser_results


def run(args):
    require_workspace_path(args.output.resolve(), ROOT / "outputs/evidence/upload")
    args.output = args.output.resolve()
    policy = validate_policy(read_json(args.policy))
    base = args.registry.resolve().parent
    fixtures = {entry["id"]: entry for entry in read_json(args.registry)["fixtures"]}
    if args.boundaries:
        fixtures.update({entry["id"]: entry for entry in read_json(args.boundaries)["fixtures"]})
    cases = read_json(args.cases)["cases"]
    for fixture_id in {case["fixture"] for case in cases}:
        verify_fixture(base / fixtures[fixture_id]["path"], fixtures[fixture_id])
    device = requested_device(args.device)
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    torch.set_float32_matmul_precision("highest")
    torch.backends.cudnn.allow_tf32 = False
    verified = verify_activation(args.activation, args.reproduction)
    model_id = verified["activation"]["modelId"]
    args.output.mkdir(parents=True, exist_ok=False)
    state = {"backendPhase": "before-model", "browserPhase": "not-launched"}
    sampler = Sampler(state, args.output, 0.025)
    server = browser = None
    node = shutil.which("node") or str(next((ROOT / "outputs/setup/node").glob("node-v24*/node.exe")))
    edge_tool = Path(__file__).with_name("upload_edge.mjs")
    port_file = args.output / "edge-profile/DevToolsActivePort"
    try:
        sampler.sample()
        model, cfg = load_model(verified, device)
        state["backendPhase"] = "model-resident"
        sampler.sample()
        residency = {"allocated": torch.cuda.memory_allocated(device), "reserved": torch.cuda.memory_reserved(device)
                     } if device.type == "cuda" else {}
        app, completed, server_rows, browser_results = create_probe(
            policy, fixtures, cases, base, state, sampler, model, cfg, device, model_id,
        )
        server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=QuietHandler)
        Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        with (args.output / "edge-stderr.log").open("x", encoding="utf-8") as browser_log:
            browser = subprocess.Popen(
                [str(args.edge), "--headless=new", "--no-first-run", "--disable-background-networking",
                 "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
                 f"--user-data-dir={args.output / 'edge-profile'}", url],
                stdout=subprocess.DEVNULL, stderr=browser_log,
            )
        deadline = monotonic() + 20
        while not port_file.is_file():
            if monotonic() > deadline or browser.poll() not in (None, 0):
                raise RuntimeError(f"Edge DevTools did not start: {browser.poll()}")
            sleep(0.1)
        browser_pid = int(subprocess.check_output([node, str(edge_tool), str(port_file), "pid"], text=True))
        state["browserPid"] = browser_pid
        print(f"{args.device} Edge PID {browser_pid} {url}", flush=True)
        del model  # The probe routes retain the verified model throughout requests.
        deadline = monotonic() + 900
        while not completed.wait(1):
            if not sampler.memory.process(browser_pid) or sampler.failure or monotonic() > deadline:
                raise RuntimeError(f"Probe did not complete in Edge: {browser.poll()}, {sampler.failure}")
        sleep(2)
        sampler.sample("after-cleanup")
        write_record(args.output / "browser.json", browser_results)
        write_record(args.output / "requests.json", server_rows)
        if browser_results.get("error"):
            raise ValueError(browser_results["error"])
        if not all(row["streamsClosed"] for row in server_rows):
            raise ValueError("Incomplete multipart cleanup")
        write_record(args.output / "measurement.json", {
            "gitHead": git("rev-parse", "HEAD"),
            "sourceSha256": {name: digest(Path(__file__).with_name(name)) for name in (
                "upload_memory.py", "upload_render.html", "upload_resources.py", "upload_edge.mjs")},
            "environment": {**environment(device), "flask": version("flask"), "werkzeug": version("werkzeug"),
                            "backendPid": os.getpid(), "browserPid": browser_pid,
                            "browserExecutable": str(args.edge)},
            "modelId": model_id, "artifactDigest": verified["activation"]["artifactDigest"],
            "policy": policy, "samplingSeconds": sampler.interval, "gpuSamplingSeconds": 0.2,
            "residentTorchBytes": residency, "peaks": summarize_samples(sampler.rows),
        })
    finally:
        if server:
            server.shutdown()
            server.server_close()
        if port_file.is_file():
            subprocess.run([node, str(edge_tool), str(port_file), "close"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        if browser and browser.poll() is None:
            browser.terminate()
            browser.wait()
        sampler.close()
        write_record(args.output / "samples.json", sampler.rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("policy", "registry", "boundaries", "cases", "activation", "reproduction", "edge", "output"):
        parser.add_argument(f"--{name}", type=Path, required=name != "boundaries")
    parser.add_argument("--device", choices=("cpu", "cuda"), required=True)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
