# Local setup and validation guide

Flask serves the compiled React application and API on one loopback origin.
Open `http://127.0.0.1:5001/` for analysis or `http://127.0.0.1:5001/research`
for the historical Run 3 dashboard. This guide covers normal demonstration
first, then full research reproduction and the extra materials for acceptance.

## Prepare the machine

Use the repository root, a clean 64-bit CPython 3.12 environment, Node 24 with npm, a local
browser and enough disk for the chosen setup. Reproduction also requires the authorized ISIC
2017 data, labels/masks, the recorded ImageNet initialization and disk for all five folds.
The initial dependency/artifact acquisition can be performed on another team machine.
Once installed and built, local demonstration requires no network beyond loopback.

Use the device-specific interpreter for every install, launch and test.
The verified Windows environments used CPython 3.12.16 and uv 0.13.9.
Run the CPU commands in a new environment:

```powershell
uv venv --python 3.12 .venv-cpu
$lesionPython = '.\.venv-cpu\Scripts\python.exe'
uv pip install --index-strategy unsafe-best-match --python $lesionPython --index-url https://pypi.org/simple -r requirements-cpu.txt -r requirements-research.txt -r requirements-test.txt
```

For CUDA, use a separate environment:

```powershell
uv venv --python 3.12 .venv-cuda
$lesionPython = '.\.venv-cuda\Scripts\python.exe'
uv pip install --index-strategy unsafe-best-match --python $lesionPython --index-url https://pypi.org/simple -r requirements-cu128.txt -r requirements-research.txt -r requirements-test.txt
```

Set `$lesionPython` to the intended interpreter in each new terminal. Add Node 24
and npm to PATH before building the UI. On the demonstration machine, the
workspace-local Node installation is under `outputs/setup/node/`.

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
```

Both locks were clean-installed and checked with imports and a ResNet-50
forward and backward pass. The CPU wheels come from
`https://download.pytorch.org/whl/cpu` and the CUDA 12.8 wheels from
`https://download.pytorch.org/whl/cu128`. The other pinned wheels come from
PyPI. Check `outputs/setup/training-env.json` and
`outputs/setup/verification-env.json` for the actual device, interpreter and
lock digests. Inspect the active interpreter before each verification run:

```powershell
& $lesionPython -c "import sys, torch, torchvision; print(sys.executable, torch.__version__, torchvision.__version__, torch.cuda.is_available())"
```

## Stage the demonstration files

Use the selected artifact and trusted records from an authorized team copy or
produce them with the full reproduction instructions below. Keep these paths:

| Required for | Files |
| --- | --- |
| Active demonstration model | `outputs/models/run3-reproduced/manifest.json` and `best.pt` in the same directory, plus the independently trusted `outputs/reproductions/run3-repro/manifest.json` |
| Classification score validation | `outputs/evidence/parity/report.json` and `tolerances.json` |
| Image uploads | `outputs/config/upload-policy.json` and `outputs/evidence/upload/report.json` |
| Gallery with verified membership | Tracked `gallery/manifest.json`, the six matching originals in `data/gallery/`, and `outputs/reproductions/run3-repro/folds/splits.csv` |
| Historical dashboard | Tracked `results/run3/` and `results/gradcam_run3/` files |
| Replacement verification only | `outputs/models/replacement-check/manifest.json` and its `best.pt` |

Preserve the activation manifest’s relative link to the trusted reproduction
record. Compare the independently transferred verification hashes for each
evidence file before use. Verify the activation linkage and checkpoint digest
with the installed interpreter:

```powershell
& $lesionPython -c "from pathlib import Path; from backend.inference import validate_activation; from tools.run3_artifacts import digest; a,p,_,_=validate_activation(Path('outputs/models/run3-reproduced/manifest.json')); assert digest(p)==a['artifactDigest']; print(a['modelId'], a['profileDigest'], a['artifactDigest'])"
```

The winner is Fold 3, zero-based epoch 23, and validation macro AUC
`0.9024071728930442`. Its checkpoint SHA-256 is
`a1fcaf35ee9dc7fa86fef63d6a16b9d6d92fac911379666afa7c5b096c10c73e`.
The measured upload-policy SHA-256 is
`2b141fffd11f05c0a404391e0d9bc65c7844480a9acb534bf32dff808c28bdb5`.
The referenced local files stay out of Git. The standard demonstration can
use the staged artifacts without access to the full ISIC archive, parity
capture arrays or training outputs.

### Run the compiled demonstration

From the repository root, after building and staging, create the shared local
configuration and start one server:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
& $lesionPython -m backend
```

The root `.env` defaults to port 5001 and the selected Fold 3 model. Edit it
using plain `NAME=value` lines and repository-relative paths. Shell variables
override file values. If 5001 is occupied, reuse the running demo after checking
`/api/model`, or change the port in `.env` and use it for both pages.
The launcher binds to 127.0.0.1 and serves one request at a time. APIs remain
available if the frontend build is missing. Run the build to restore page access.

For UI development, keep Flask running and use a second PowerShell terminal at
the repository root for `npm.cmd --prefix frontend run dev`. Vite reads only
the backend port from the shared root `.env`. The compiled pages use the Flask
origin. See the [manual testing checklist](../../docs/manual-testing.md).

## Full research reproduction

### Prepare and audit the Run 3 inputs

Run from the repository root with the verified CUDA interpreter. Use the
[official ISIC 2017 challenge files](https://challenge.isic-archive.com/data/#2017)
listed under CC0. Prefer a complete authorized copy with the official archive
and extracted mask layout. Leave the files under ignored `data/isic2017/`.
Allow room for about 13 GB of downloads, the extracted masks and the resized
cache. The existing downloader verifies response lengths and extracts the
Part 1 masks. For a fresh acquisition, use:

```powershell
& .\.venv-cuda\Scripts\python.exe -c "from pathlib import Path; from lesioncam import Config; from lesioncam.download import fetch; p=Path('data/isic2017').resolve(); fetch(Config(raw_dir=p, input_root=p))"
```

The downloader discovers a copy by its training label CSV. If a transfer was
interrupted, use a separate empty `input_root` and the same `raw_dir` to let
the downloader check and reuse complete files. Keep the dataset out of the
application asset directories. Cite Codella et al. (2017), arXiv:1710.05006,
when reporting the challenge data.

Then record the local artifacts and run the audit:

```powershell
$env:TORCH_HOME = Join-Path $PWD 'outputs/setup/torch'
& .\.venv-cuda\Scripts\python.exe -c "from torchvision.models import ResNet50_Weights; ResNet50_Weights.IMAGENET1K_V2.get_state_dict(check_hash=True)"
& .\.venv-cuda\Scripts\python.exe -m tools.reproduce_run3 record-input --dataset data/isic2017 --work-dir outputs/reproductions/run3-repro
& .\.venv-cuda\Scripts\python.exe -m tools.reproduce_run3 prepare --dataset data/isic2017 --work-dir outputs/reproductions/run3-repro --cache-dir cache/run3-repro
```

`prepare` runs offline using the cached initialization. It checks the pinned
research source and training environment, then builds a fresh cache and
reconstructs the assignments and fold roles. The work directory may contain
only the input record, and the cache directory must be empty or absent. Use
fresh paths for a retry and preserve any previous failure report.
`split-audit.json` records completed, failed and outstanding checks. A passing
audit also writes `folds/splits.csv` and `effective-config.json`. Preparation
does not start training.

### Reproduce the five Stage 1 folds

Run from the repository root in the verified CUDA environment:

```powershell
$env:TORCH_HOME = Join-Path $PWD 'outputs/setup/torch'
$run = 'outputs/reproductions/run3-repro'
& .\.venv-cuda\Scripts\python.exe -u -m tools.reproduce_run3 train --work-dir $run 2>&1 |
    Tee-Object (Join-Path $run ("training-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + ".log"))
if ($LASTEXITCODE) { throw "Run 3 training exited with code $LASTEXITCODE" }
```

Add `--preflight-only` to verify the input digests, rebuild a temporary reference
cache and run the controlled CUDA workload by itself. The full command reruns
these checks, then calls the original trainer for each fold in sequence.
The controlled workload writes resource observations and discards its model.
On Windows, spawned workers reopen the verified NumPy cache read-only by path.
This keeps the original worker count and image data while avoiding a separate
pickle of the entire array for each worker.

After an interruption, inspect the process and the log before running the command
again. The runner checks every completed fold against its recorded hashes and
validates its history, checkpoint and predictions. After confirming the previous
process has exited, clear a stale `training.lock` left by forced termination.
Use `--restart-incomplete` to move an unverified fold aside and restart it from
epoch zero. A different reproduction identity requires a separate run directory.
`training-report.json` records per-fold verification and timing.

### Activate a reproduced checkpoint

After all five folds pass training verification, run these commands from the repository root
using the verified CPU environment. For a different reproduction, supply its own work directory
and verified training-source commit.

```powershell
$run = 'outputs/reproductions/run3-repro'
$lesionPython = '.\.venv-cpu\Scripts\python.exe'
& $lesionPython -m tools.reproduce_run3 select --work-dir $run --training-revision abf3748ee2ce0324b9413e88c657f6c59236a313
& $lesionPython -m tools.reproduce_run3 stage-artifacts --work-dir $run --replacement-fold 0
& $lesionPython -m tools.reproduce_run3 verify-artifacts --work-dir $run --replacement-fold 0
```

`select` verifies the five checkpoint candidates and writes the validation-only result to
`outputs/reproductions/run3-repro/manifest.json`. The training report is preserved as generated.
For this reproduction, both training scripts in the checkout before selection changes and their
blobs in `abf3748` matched the executed SHA-256 records byte for byte. The report recorded
`119ea52` as HEAD at execution. The later commit captures the exact scripts used, and the
selection manifest records this relationship.

`stage-artifacts` copies the winner and the separate replacement checkpoint into
`outputs/models/run3-reproduced/` and `outputs/models/replacement-check/`.
`verify-artifacts` checks each original and staged checkpoint against the candidate digest,
rechecks both activation manifests, and prints each artifact, profile and model identity.
Each pair contains `manifest.json` and its relative `artifactPath`, `best.pt`. The activation
manifest links to the reproduction record by relative path and SHA-256. If transferring to
another authorized verification machine, preserve the relative layout with the trusted
reproduction record and independently hash each received file. The selected artifact is the
Fold 3 winner. Fold 0 uses the same validated profile and carries the `replacement-test` role.

Manifest schema version 1 uses lowercase hexadecimal SHA-256. Compute `profileDigest` from the
`profile` object as UTF-8 JSON with sorted keys, comma and colon separators without whitespace,
Unicode characters kept as-is, no trailing newline and finite numbers only (Python
`json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)`).
Compute `modelId` with the same convention over
`{"artifactDigest": "<checkpoint SHA-256>", "profileDigest": "<profile SHA-256>"}`.
The profile includes the ordered classes, dropout, linear weight shape in output-by-input order,
RGB conversion, both whole-image resize sizes and settings, tensor conversion, ImageNet
normalization and the Grad-CAM target. The identity stays stable when a pair is moved.

The runtime reads the independently trusted record at
`outputs/reproductions/run3-repro/manifest.json`. Keep that path and the relative
link in each activation manifest intact. An activation path from
`LESIONCAM_MODEL_MANIFEST` is resolved relative to the repository root unless
it is absolute. Use a trusted local pair readable by the account running Flask.

Start Flask with the compiled demonstration command above and the CPU or
CUDA interpreter.

Check `Invoke-RestMethod http://127.0.0.1:5001/api/model` in a second terminal.
HTTP 200 with `status: ready` includes the model ID, run ID, architecture,
role-specific label, ordered classes, fold, epoch, validation macro AUC and
actual device. HTTP 200 with `status: unavailable` includes a sanitized
`model_missing` or `model_incompatible` error. Both `/api/health` and
`/api/research` remain independently available.

The loader uses CUDA when PyTorch reports availability and CPU otherwise.
If CUDA reports availability and initialization fails, the response remains
`unavailable` and identifies the CUDA initialization failure. The model starts
in eval mode with FP32 parameters and no warm-up forward. Classification and Grad-CAM
use the model lock and run with autocast disabled. TF32 is disabled, float32
matmul precision is highest, and intra-op and inter-op thread counts are four
and one as in Gate P.

Stop Flask, set `LESIONCAM_MODEL_MANIFEST` to
`outputs/models/replacement-check/manifest.json`, and restart with the same
command. Confirm Fold 0, epoch 13 and its distinct model ID. Restore the primary
path, restart and verify Fold 3, epoch 23 and the winner's model ID. A process
loads its configured model at startup. These checks verify artifact restoration
and public metadata. Classification and Grad-CAM have separate device-specific parity tests.

### Upload policy and preview

`LESIONCAM_UPLOAD_POLICY` points to the measured JSON. The backend verifies the
five positive integers and the file digest against the trusted Gate U report
at `outputs/evidence/upload/report.json`. `GET /api/health` publishes the four
preview limits and returns `uploadLimits: null` when the policy is unavailable.
The multipart body limit remains server-side. Changing the configured policy
requires a backend restart.

```powershell
$env:LESIONCAM_UPLOAD_POLICY = 'outputs/config/upload-policy.json'
certutil.exe -hashfile $env:LESIONCAM_UPLOAD_POLICY SHA256
Invoke-RestMethod http://127.0.0.1:5001/api/health
```

On the analysis page, choose a JPEG or PNG to see a bounded preview and the
current model. The page rejects oversized files before creating a preview
and reports unsupported or unreadable headers. For tagged JPEGs and PNGs it
preserves the original raster by omitting orientation metadata from the
preview Blob. The selected file's original bytes stay in browser memory and
are resubmitted unchanged for each requested target.

Use the configured Flask port for API calls. During frontend development, use
the same `.env` or match any PowerShell `LESIONCAM_PORT` override in both
terminals. Start
`npm.cmd --prefix frontend run dev -- --host 127.0.0.1`. Open the address Vite
prints, with `/research` for the historical dashboard.
Final acceptance used the compiled Flask application with outbound requests
blocked in Edge. The Vite proxy was checked separately.
Use the chosen port in the Flask URLs.
Vite continues to listen on port 5173 and proxies to the configured Flask port.

### Analyze and inspect an explanation

Choose a supported dermoscopic image and click **Analyze**. The page shows
the predicted class, ordered scores, original image and the predicted class's
Grad-CAM. Select MEL, SK or NV to change the target without rerunning classification.
Adjust **Overlay opacity** to change the display locally.

An empty map reports no positive attribution. When an explanation fails, the
verified classification stays visible and **Retry explanation** repeats only
the explanation request. If the image or model identity changes, the page
refreshes model information and requires a fresh analysis.

The server enforces the frozen Gate P score unit-sum tolerance before returning
classification. The browser checks the contract fields, score range and finiteness,
MEL/SK/NV ordering, first argmax and identities. The public contract supplies
no numerical tolerance, so normalization is enforced at the server boundary.
Model scores are not diagnostic probabilities. Grad-CAM indicates positive
attribution to the selected class score and does not establish clinical validity.

## Verify the installation

From the repository root, run the automated test commands. For real artifact
checks, stage both checkpoints, the authorized ISIC archive originals, the
Gate P fixture registry and capture arrays, the Gate U boundary registry and
fixtures, and the trusted split assignments.

```powershell
& $lesionPython -m pytest backend/tests/test_upload.py
& $lesionPython -m pytest backend/tests -m "not artifact"
npm.cmd --prefix frontend test -- --run
& $lesionPython -m pytest backend/tests -m artifact
```

For the artifact suite, provide the selected checkpoint plus authorized hashed fixture inputs,
reference outputs and the approved tolerance record using the test fixture directory documented
with the reproduction. Run on CPU and available CUDA, using the matching approved environment.
A missing artifact or an unevaluated device path must be reported in the verification record.
Fixture-only tests cannot establish real-model parity.

For model activation and replacement alone, stage both checkpoints and run the
following from the repository root. The selected device is asserted explicitly.

```powershell
foreach ($device in @('cpu', 'cuda')) {
    $env:LESIONCAM_EXPECT_DEVICE = $device
    & ".\.venv-$device\Scripts\python.exe" -m pytest -q -s -m artifact backend/tests/test_model_artifact.py
    if ($LASTEXITCODE -ne 0) { throw "Model activation failed on $device" }
}
Remove-Item Env:LESIONCAM_EXPECT_DEVICE
```

For real classification parity, keep the trusted primary checkpoint, Gate U
report and policy, and the Gate P fixture registry and capture files in their
recorded locations. Run both devices from the repository root.

```powershell
foreach ($device in @('cpu', 'cuda')) {
    $env:LESIONCAM_EXPECT_DEVICE = $device
    & ".\.venv-$device\Scripts\python.exe" -m pytest -q -s -m artifact backend/tests/test_classification_artifact.py
    if ($LASTEXITCODE -ne 0) { throw "Classification parity failed on $device" }
}
Remove-Item Env:LESIONCAM_EXPECT_DEVICE
```

For real Grad-CAM parity, use the same artifacts and run both device environments
against the frozen reference captures. This compares the native 7 × 7 and
full-resolution numerical maps before the PNG presentation check.

```powershell
foreach ($device in @('cpu', 'cuda')) {
    $env:LESIONCAM_EXPECT_DEVICE = $device
    & ".\.venv-$device\Scripts\python.exe" -m pytest -q -s -m artifact backend/tests/test_cam_artifact.py
    if ($LASTEXITCODE -ne 0) { throw "Grad-CAM parity failed on $device" }
}
Remove-Item Env:LESIONCAM_EXPECT_DEVICE
```

Live Flask and Edge verification covered the real analysis and explanation
workflow. Controlled tests cover explanation failures and empty maps. The
project verification used the freshly installed CPU environment and the
verified CUDA host. A separate team member has yet to repeat this walkthrough.

### Curated research gallery

With the authorized ISIC 2017 archives and reproduction evidence staged, run
the preparation command from the repository root before starting Flask.

```powershell
& .\.venv-cpu\Scripts\python.exe -m tools.prepare_gallery
$env:LESIONCAM_GALLERY_MANIFEST = 'gallery/manifest.json'
```

The manifest declares schema version 1 and six examples, two per MEL, SK and
NV. Each entry has stable gallery and source IDs, rights and source references,
ground truth, outer fold and near-duplicate cluster, the primary checkpoint's
relationship, a relative path under `data/gallery/`, JPEG or PNG format,
dimensions, byte count, SHA-256, and a selection rationale. The supplied
entries also identify the original archive and member. The staging command
checks the official acquisition record, archive digests, audited assignments,
asset metadata and measured limits. Keep original JPEGs and local evidence out of
Git. The ISIC challenge catalog provides CC0 for these 2017 archives. Use the
registered originals for the local team demonstration and include the source
credit. [ISIC Challenge catalog](https://challenge.isic-archive.com/data/#2017) · [CC0 deed](https://creativecommons.org/publicdomain/zero/1.0/)

Select a gallery sample to preview it. **Analyze** uses the same upload and
explanation flow as a local file. The dataset label stays separate from the
model prediction. The active checkpoint determines held-out, training or
validation membership through the verified outer and inner split assignments.
Membership is unverified when the model or its provenance is unavailable.
Missing or invalid gallery files show a gallery error with manual retry.
Ordinary uploads and historical research remain available according to their
own configuration.

Run the real equivalence tests in both environments. Each comparison fetches
the registered bytes through Flask and independently reads the original archive
member. The test compares all three scores and pre-encoding float maps for all
three targets under the frozen Gate P tolerances.

```powershell
New-Item -ItemType Directory -Force outputs/verification/gallery | Out-Null
foreach ($device in @('cpu', 'cuda')) {
    $env:LESIONCAM_EXPECT_DEVICE = $device
    $env:LESIONCAM_GALLERY_ARTIFACT_REPORT = "outputs/verification/gallery/$device.json"
    & ".\.venv-$device\Scripts\python.exe" -m pytest -q -s -m artifact backend/tests/test_gallery_artifact.py
    if ($LASTEXITCODE -ne 0) { throw "Gallery equivalence failed on $device" }
}
Remove-Item Env:LESIONCAM_EXPECT_DEVICE, Env:LESIONCAM_GALLERY_ARTIFACT_REPORT
```

### Final acceptance

Run final browser checks against the **built React application served by Flask** on loopback.
Record the build revision, browser and version, machine, actual inference device, loaded
checkpoint SHA-256, profile digest, modelId and SHA-256 of the loaded upload-policy file.
Compare these with the trusted selection record and measured Gate U policy; check the live
model metadata and advertised limits. Record the six paired comparisons and restored winner
in `outputs/verification/demo.md`, with numerical evidence in the artifact test results.

| Validation scenario | Expected observation |
| --- | --- |
| Start with the model path unavailable | Health responds, model status identifies the problem, analysis cannot predict, and the dashboard still presents verified historical files. Restore the pair, restart and retry. |
| Select a JPEG, PNG or gallery image | Preview appears before Analyze. The six gallery items have two ground-truth labels of each class and traceable provenance. Dataset labels and predictions are visibly distinct. |
| Analyze each gallery image and upload its identical bytes | On the winner, compare each pair for all three targets. Require exact predicted class, target and empty-map agreement. Compare all three model scores and the native-grid and full-resolution numerical attributions before PNG encoding under Gate P tolerances. Use the artifact harness for float comparisons and the built UI to verify both workflows and their rendered results. |
| Submit an authorized non-square image | Controls lock while processing, the three labeled scores and model identity appear, and the predicted target opens. All three target selections match the reference. Opacity changes issue no request. Check overlay and original share orientation and bounds. |
| Force empty and failed explanations in controlled tests | Empty attribution has no highlights. Failed attribution keeps scores, identifies the target and permits manual retry. No test doubles are reachable from the running demo. |
| Exercise approved size boundaries and failures | Exactly admissible fixtures succeed. Above-limit requests identify the bound, and unreadable/unsupported input has its own error. Check file streams, temporary directories, response caching and logs after success and failure. |
| Open the dashboard | Cross-validation mean macro AUC rounds to 0.8911. The centered Gaussian beats CAM IoU for all classes, and SK deletion AUC is worse than random. In isolated fixture directories damage one source and retry: unrelated verified tables and curves survive. |
| Replace, then restore | Set the manifest to the replacement pair and restart. Verify its own identity and fold metadata, exercise the same pages/API and reject an older analysis ID on target change. After the replacement and missing-model checks, restore the winner manifest, restart, verify its loaded identity against T015 and analyze an authorized image in the built UI. Leave the winner active. |
| Record real measurements | Record revision, OS, dependency versions, artifact and fixture hashes, CPU/GPU identity, precision, parity residuals and cold/warm timings. Compare with approved limits/tolerances; identify the device and each check actually exercised. |

The [task list](tasks.md) tracks implementation and the evidence required for final acceptance.
The [feature specification](spec.md), [plan](plan.md), and [API contract](contracts/openapi.json)
record the approved design. Follow the `After` graph when working through GitHub Spec Kit.
The local final records are `outputs/verification/demo.md`, `results.json`, and
`acceptance.md`. The browser resource observations apply to the verified Windows
host. The study and application are for academic research. The three-class outputs,
gallery and heatmaps do not establish clinical validity.
