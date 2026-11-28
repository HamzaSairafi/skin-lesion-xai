# Local setup and validation guide

This is the intended runbook after implementation. The repository currently contains the
research pipeline and planning artifacts. The proposed application entry points, locks,
approved limits, reference fixtures and reproduced weights still have to be delivered.

## Prepare the machine

Use the repository root, a clean 64-bit CPython 3.12 environment, Node 24 with npm, a local
browser and enough disk for the chosen setup. Reproduction also requires the authorized ISIC
2017 data, labels/masks, the recorded ImageNet initialization and disk for all five folds.
The initial dependency/artifact acquisition can be performed on another team machine.
Once installed and built, local demonstration requires no network beyond loopback.

Expected PowerShell commands, using the CPU lock for a CPU-only machine:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-cpu.txt -r requirements-test.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
```

On a CUDA machine use the verified `requirements-cu128.txt` in place of the CPU lock.
The locks specify the matching torch/vision wheels and source index. Check the runtime
before accepting a checkpoint verification run:

```powershell
.\.venv\Scripts\python.exe -c "import torch, torchvision; print(torch.__version__, torchvision.__version__, torch.cuda.is_available())"
```

## Obtain and configure a model

Use the team's reproduced artifact and trusted manifest. Copy them into an ignored local
directory, for example `outputs/models/run3-reproduced/`. Verify the SHA-256 against the
trusted selection record. The manifest points to the checkpoint relative to its own location,
so moving the pair together preserves the reference. Select a different supported pair by
changing the manifest setting and restarting Flask.

If a winner does not yet exist, use the offline reproduction procedure in [research.md](research.md).
Start from the Stage 1 notebook and package at the recorded revision with the research dependencies
installed, map the saved Run 3 config to fresh reproduction/cache directories, perform the
documented split comparison **before training**, run the five original folds and record the
validation-only choice and digests. Verify the code revision actually imported by the notebook
when attaching the code dataset. Preserve the five candidate records and share the selected
pair. Keep research runs separate from serving and from the historical outputs.

Use the planned configuration below. The limits file holds only the reviewer-approved positive
integers maxBytes, maxWidth, maxHeight, maxPixels and maxBodyBytes. The gallery manifest maps
authorized asset IDs to team-local image files. The repository's results/ paths are the default
historical sources.

```powershell
$env:LESIONCAM_MODEL_MANIFEST = 'outputs/models/run3-reproduced/manifest.json'
$env:LESIONCAM_UPLOAD_POLICY = 'outputs/config/upload-policy.json'
$env:LESIONCAM_GALLERY_MANIFEST = 'gallery/manifest.json'
Get-FileHash -Algorithm SHA256 outputs/models/run3-reproduced/best.pt
.\.venv\Scripts\python.exe -m flask --app backend.app:create_app run --host 127.0.0.1 --port 5000 --no-reload --without-threads
```

Open `http://127.0.0.1:5000/` for analysis and `http://127.0.0.1:5000/research` for the
dashboard. During frontend development, start `npm.cmd --prefix frontend run dev -- --host 127.0.0.1`
in a second terminal and use the printed local address. Vite forwards /api to port 5000.
The normal demonstration serves the built assets through Flask.

## Verify the installation

From the repository root, run the planned automated test commands:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -m "not artifact"
npm.cmd --prefix frontend test -- --run
.\.venv\Scripts\python.exe -m pytest backend/tests -m artifact
```

For the artifact suite, provide the selected checkpoint plus authorized hashed fixture inputs,
reference outputs and the approved tolerance record using the test fixture directory documented
with the reproduction. Run on CPU and available CUDA, using the matching approved environment.
A missing artifact or an unevaluated device path must be reported in the verification record.
Fixture-only tests cannot establish real-model parity.

| Validation scenario | Expected observation |
| --- | --- |
| Start with the model path unavailable | Health responds, model status identifies the problem, analysis cannot predict, and the dashboard still presents verified historical files. Restore the pair, restart and retry. |
| Select a JPEG, PNG or gallery image | Preview appears before Analyze. The six gallery items have two ground-truth labels of each class and traceable provenance. Dataset labels and predictions are visibly distinct. |
| Submit an authorized non-square image | Controls lock while processing, the three labeled scores and model identity appear, and the predicted target opens. All three target selections match the reference. Opacity changes issue no request. Check overlay and original share orientation and bounds. |
| Force empty and failed explanations in controlled tests | Empty attribution has no highlights. Failed attribution keeps scores, identifies the target and permits manual retry. No test doubles are reachable from the running demo. |
| Exercise approved size boundaries and failures | Exactly admissible fixtures succeed. Above-limit requests identify the bound, and unreadable/unsupported input has its own error. Check file streams, temporary directories, response caching and logs after success and failure. |
| Open the dashboard | Cross-validation mean macro AUC rounds to 0.8911. The centered Gaussian beats CAM IoU for all classes, and SK deletion AUC is worse than random. In isolated fixture directories damage one source and retry: unrelated verified tables and curves survive. |
| Replace a compatible model and repeat | Same pages/API work after restart. The model ID changes, and a target request from the older analysis cannot attach to the new model. |
| Record real measurements | Record revision, OS, dependency versions, artifact and fixture hashes, CPU/GPU identity, precision, parity residuals and cold/warm timings. Compare with approved limits/tolerances; identify the device and each check actually exercised. |

The project workflow moves from approved specification through design and evidence review to
task generation and implementation, with verification against the acceptance criteria before
completion. This planning record ends before task generation.
