# Where Does the Model Look? Explaining Skin Lesion Classification

An academic research project exploring **explainable AI (XAI)** for dermoscopic skin lesion classification.

## Overview

A classifier can rely on lesion features or incidental artifacts such as a ruler, ink marking, or hair. The completed Run 3 experiment classified dermoscopic images as **melanoma**, **seborrheic keratosis**, or **benign nevus** and used **Grad-CAM** to study regions influencing predictions.

Run 3 evaluated explanations by class:

1. **Localization.** Do highlighted regions overlap the expert-annotated lesion?
2. **Faithfulness.** Do the highlighted regions actually drive the model's output?
3. **Model randomization.** How do attribution maps change when learned weights are progressively randomized?

The local research dashboard presents the committed classification, localization, faithfulness
and model randomization results. The analysis page uses one reproduced ResNet-50 checkpoint for
classification and interactive Grad-CAM. The dashboard describes the original five-fold experiment,
including results that favor the reference methods.

## Dataset

Run 3 pooled the **2,750 dermoscopic images** from the official training (2,000), validation (150), and test (600) partitions of **ISIC 2017: Skin Lesion Analysis Towards Melanoma Detection**. The dataset includes diagnostic labels and lesion boundary masks.

| Class | Total images |
| --- | ---: |
| Melanoma | 521 |
| Seborrheic keratosis | 386 |
| Benign nevus | 1,843 |
| **Total** | **2,750** |

- Run 3 matched images, labels and masks by image ID.

The official ISIC 2017 distributions used here are listed under CC0. The
repository includes historical results, an example overlay figure containing
ISIC imagery, and the gallery provenance manifest. Dataset archives, staged
gallery originals, pretrained initialization weights, and trained checkpoints
are provisioned locally. Some demonstration files require an authorized team
copy. Follow the [Feature 001 provisioning guide](specs/001-lesioncam-research-app/quickstart.md#stage-the-demonstration-files)
to acquire or verify the applicable inputs. [ISIC 2017 catalog](https://challenge.isic-archive.com/data/#2017) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)

## Historical Run 3 methods

Run 3 used cluster-aware five-fold splits to keep near duplicates together.
It fine-tuned ImageNet-pretrained ResNet-50 with weighted cross-entropy,
training-only augmentation and checkpoint selection by validation macro AUC.
The explanation study measured thresholded IoU and energy within lesion masks,
deletion and insertion against random ordering, and sensitivity to cumulative
model randomization. The settings and results are recorded in
[`results/run3/`](results/run3/) and [`results/gradcam_run3/`](results/gradcam_run3/).

## Technology stack

| Purpose | Tools |
| --- | --- |
| Programming | Python |
| Models and training | PyTorch, torchvision |
| Active application architecture | ResNet-50 |
| Application | Flask and React JavaScript, built with Vite |
| Explainability | Custom Grad-CAM in `lesioncam/gradcam.py` |
| Image and tabular processing | Pillow, NumPy, pandas |
| Metrics and evaluation | scikit-learn |
| Training environment | Kaggle Notebooks with GPU |

## Project Management

Implementation tasks, decisions, and progress are recorded in [the feature specifications](specs/).

### Local application

LesionCAM runs inference with PyTorch and torchvision in a local Flask process.
Vite compiles the React interface, and Flask serves both pages, the JavaScript
and CSS, and the API from one loopback origin. The gallery reads six registered
local originals. Research reads historical CSV and JSON files independently of
the model. User images stay in memory for preview and inference.

| Directory | Purpose |
| --- | --- |
| `lesioncam/`, `notebooks/`, `kaggle/` | Existing research pipeline and reproducibility settings |
| `results/` | Historical Run 3 training and explanation results |
| `backend/`, `frontend/` | Local analysis and explanation APIs, React analysis and research pages, and tests |
| `gallery/`, `data/gallery/` | Tracked sample provenance and ignored authorized JPG originals |
| `tools/probes/` | Standalone upload and reference inference evidence tools |
| `outputs/` | Ignored runtime model pairs, trusted evidence and verification records |
| `specs/001-lesioncam-research-app/` | Approved specification, design, contract and task status |
| `specs/002-lesioncam-ui-ux-redesign/` | Approved redesign, interaction contracts, tasks and verification guide |
| `data/`, `cache/`, `frontend/dist/` | Ignored datasets, generated caches and compiled frontend assets |

#### Fresh teammate setup

Use 64-bit CPython 3.12, `uv`, Node 24 with npm, and Edge for the verification
walkthrough. The verified Python version is 3.12.16. Choose one environment
below, or prepare both for device-specific regressions.

```powershell
uv venv --python 3.12 .venv-cpu
$lesionPython = '.\.venv-cpu\Scripts\python.exe'
uv pip install --index-strategy unsafe-best-match --python $lesionPython --index-url https://pypi.org/simple -r requirements-cpu.txt -r requirements-research.txt -r requirements-test.txt
```

```powershell
uv venv --python 3.12 .venv-cuda
$lesionPython = '.\.venv-cuda\Scripts\python.exe'
uv pip install --index-strategy unsafe-best-match --python $lesionPython --index-url https://pypi.org/simple -r requirements-cu128.txt -r requirements-research.txt -r requirements-test.txt
```

Obtain the verified demonstration artifacts from an authorized team copy and
check the independently supplied digests before use. Stage the Fold 3 activation
manifest and checkpoint, trusted reproduction manifest and audited splits,
Gate P report and tolerances, Gate U report and policy, and the six gallery
originals. These files are local artifacts. The tracked repository supplies
the gallery manifest and historical result tables. A verified artifact copy
is sufficient for the demonstration. Use the acquisition and reproduction
workflow when those artifacts need to be produced. [Feature 001 provisioning guide](specs/001-lesioncam-research-app/quickstart.md#stage-the-demonstration-files)

For the locked frontend installation and build, use:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
```

#### Run analysis and research locally

On a prepared machine, run PowerShell from the repository root as a standard
user. Use the CUDA interpreter below or substitute
`./.venv-cpu/Scripts/python.exe`. Build after frontend changes or when
`frontend/dist/index.html` is missing.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
if (-not (Get-Command node.exe -ErrorAction SilentlyContinue)) {
    $bundledNode = 'outputs/setup/node/node-v24.22.3-win-x64'
    if (Test-Path "$bundledNode/node.exe") { $env:Path = "$(Resolve-Path $bundledNode);$env:Path" }
}
npm.cmd --prefix frontend run build
& ./.venv-cuda/Scripts/python.exe -m backend
```

The [root example](.env.example) sets `LESIONCAM_PORT`,
`LESIONCAM_MODEL_MANIFEST`, `LESIONCAM_UPLOAD_POLICY`, and
`LESIONCAM_GALLERY_MANIFEST`. Use plain `NAME=value` lines and
repository-relative paths. PowerShell environment variables take precedence.
If port 5001 is in use, confirm the listener is the intended demo or select
another free loopback port, for example `$env:LESIONCAM_PORT = '5016'`.
Use the chosen port for both pages and checks. Stop the foreground server
with **Ctrl+C**.

```powershell
$base = 'http://127.0.0.1:5001'
Invoke-RestMethod "$base/api/health"
Invoke-RestMethod "$base/api/model"
```

The health response lists the measured image limits. The model response should
be `ready` with validation-selected ResNet-50, Fold 3, epoch 23, and the
device expected for the chosen environment. For byte-identical build
reproduction, prepend the workspace-local Node **24.22.3** and npm **11.19.1**
directory before the build, even when a system Node is already on PATH.
T025 used system Node **24.19.0** and npm **11.17.0** to run its verification
scripts against the existing build. The lock and served assets were identical.
[Exact build and test commands](specs/002-lesioncam-ui-ux-redesign/quickstart.md#build-and-run)

#### Analysis and Research

Open [Analysis](http://127.0.0.1:5001/) and browse for or drop one JPEG or PNG.
The page shows upload limits before selection. Inspect the preview and use
**Replace image** or **Remove image** as needed. Selecting a file or one of
the six gallery entries sends no inference request. **Analyze** submits the
image and shows the active model, MEL/SK/NV scores in that order, and initial
Grad-CAM for the predicted class. The gallery's dataset annotation remains
separate from the prediction.

On wide screens, compare **Original**, **Grad-CAM**, and **Overlay** side by
side. At narrower widths, use the comparison selector. Changing the
explanation target sends an Explain request while retaining classification.
Changing the view or opacity is display-only. An empty attribution shows no
highlights. An explanation error offers **Retry explanation** while preserving
the verified classification.

Open [Research](http://127.0.0.1:5001/research) for historical Run 3
classification, localization, faithfulness, and cascading model-randomization.
The overview displays headline metrics, limitations, and both unfavorable
findings before any disclosure opens. The centered Gaussian reference has
higher IoU for all three classes. SK deletion AUC is worse than random ordering.
Three class-specific curve charts appear in Faithfulness. Open the disclosures
for numerical tables, chart equivalents, sources, and methodology. Research remains
available without a model or upload policy. A missing source gives an
independent error with retry, and a failed refresh labels retained results.

Model scores are not diagnostic probabilities. Grad-CAM shows positive
attribution to the selected class score and cannot establish diagnostic
correctness or clinical validity. Both compiled pages and their assets run
without external network access after dependencies and artifacts are staged.

#### Frontend development

Start Flask in terminal 1 using the command above. Start Vite in terminal 2
from the repository root. Vite proxies API calls to the backend port from the
shared `.env`. Set the same `LESIONCAM_PORT` in both terminals when overriding
the file. Vite serves source and hot reload. The one-server Flask launch
serves the compiled demonstration.
Open `http://127.0.0.1:5173/` or
`http://127.0.0.1:5173/research`.

```powershell
npm.cmd --prefix frontend run dev
```

Use the same Node PATH fallback in the Vite terminal if needed and stop it with
**Ctrl+C**. The [manual testing guide](docs/manual-testing.md) includes a
short project-leader demonstration sequence and a reusable checklist.

#### Stage and use the curated gallery

After acquiring the authorized ISIC 2017 challenge archives through the existing
reproduction workflow, stage the six registered original JPEGs with:

```powershell
& .\.venv-cpu\Scripts\python.exe -m tools.prepare_gallery
```

The command verifies the acquisition and archive digests, the audited splits,
each image digest and the measured upload policy. It copies only the registered
images into ignored `data/gallery/`. The tracked [gallery manifest](gallery/manifest.json)
records the source, CC0 authorization, measured dimensions and selection rationale.
Use the official challenge distribution and keep the photos in team-local demo
storage. Credit ISIC 2017 when presenting the examples. [ISIC Challenge catalog](https://challenge.isic-archive.com/data/#2017) · [CC0 deed](https://creativecommons.org/publicdomain/zero/1.0/)

Choose a sample to prepare its preview, then select **Analyze**. Its dataset
label and the model's prediction are shown separately. Held-out test means the
sample belongs to the active checkpoint's outer test fold. Training and
validation use that checkpoint's inner split. Membership appears as unverified
when the active model or its assignments cannot be verified. The six examples
illustrate within-class variation and do not constitute a generalization study.
If the gallery cannot be loaded, use **Retry gallery** or continue with a
local upload. The [quickstart](specs/001-lesioncam-research-app/quickstart.md)
includes gallery/upload parity commands.

#### Activate and replace a local model

Set the manifest before starting Flask, using the same backend command above.

```powershell
$env:LESIONCAM_MODEL_MANIFEST = 'outputs/models/run3-reproduced/manifest.json'
```

Open `http://127.0.0.1:5001/api/model` to verify a `ready` result with Fold 3,
epoch 23 and the active device. The model uses CUDA when available and CPU
otherwise. An absent or incompatible artifact produces `unavailable` with a
sanitized error. A CUDA startup failure also appears as `unavailable`.

For replacement verification, set the variable to
`outputs/models/replacement-check/manifest.json` and restart Flask. Check for
Fold 0, epoch 13 and its distinct model ID. Restore the primary path and restart
Flask again before the ordinary demonstration. Stage both artifacts and the
independent trusted reproduction record as described in the [local guide](specs/001-lesioncam-research-app/quickstart.md#activate-a-reproduced-checkpoint).

`requirements-cpu.txt` and `requirements-cu128.txt` pin separate official
PyTorch builds. The shared research and test pins keep verification reproducible.
From the matching environment, run the controlled suite, then run the artifact
suite after staging the authorized references and both checkpoints.

```powershell
$env:LESIONCAM_EXPECT_DEVICE = 'cpu'
& .\.venv-cpu\Scripts\python.exe -m pytest backend/tests -m 'not artifact' -q
& .\.venv-cpu\Scripts\python.exe -m pytest backend/tests -m artifact -q
Remove-Item Env:LESIONCAM_EXPECT_DEVICE
npm.cmd --prefix frontend test -- --run --maxWorkers=1
```

For CUDA parity, use the CUDA interpreter and set `LESIONCAM_EXPECT_DEVICE`
to `cuda`. Use a new, writable workspace-local `--basetemp` if pytest's
default Windows temporary folder is inaccessible.
Environment and lock records are in `outputs/setup/`. Final evidence includes
`outputs/verification/demo.md`, `results.json`, and `acceptance.md`.

Spec Kit tracks work from the approved specification through planning, task
execution and verification. Follow the `After` prerequisites in the
[task list](specs/001-lesioncam-research-app/tasks.md) and leave incomplete
work unchecked. [Redesign tasks and verification](specs/002-lesioncam-ui-ux-redesign/tasks.md)

#### Startup troubleshooting

| Symptom | Check |
| --- | --- |
| `model_missing` | Inspect the effective `LESIONCAM_MODEL_MANIFEST` and its relative checkpoint path. Stage any absent trusted files, then restart Flask. |
| `model_incompatible` | Use the selected environment and verify read access, the activation manifest's link to the independently trusted reproduction manifest, and the checkpoint SHA-256. Earlier Windows failures affected `outputs/models/run3-reproduced/`, `outputs/models/replacement-check/`, and `outputs/reproductions/run3-repro/manifest.json`. Targeted read access for the normal account resolved them. |
| CUDA initialization fails | Check `torch.cuda.is_available()` in the CUDA environment and inspect driver readiness. A CPU-only PyTorch installation reports CPU. A failure during CUDA initialization can leave the model unavailable. The verified CPU environment is an explicit alternative for a CPU demo. |
| Port is occupied, or Node is unavailable | Check the listener or choose a free port for Flask and its Vite proxy. Inspect `Get-Command node.exe,npm.cmd` and use the local fallback above when installed. |
| Compiled page is unavailable | Build `frontend/dist` with the locked toolchain. Check health separately to distinguish build and server failures. |
| Gallery or uploads unavailable | Check gallery originals and manifest or the upload-policy file and its Gate U report. A gallery error leaves eligible local uploads available. An invalid policy disables image selection. Research reads the recorded files independently. |

For a failed activation, inspect the effective manifest and check the digest
in standard-user PowerShell before restarting.

```powershell
$manifest = $env:LESIONCAM_MODEL_MANIFEST
if (-not $manifest) { $manifest = 'outputs/models/run3-reproduced/manifest.json' }  # Set this to the path in .env if customized.
$activation = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
$checkpoint = Join-Path (Split-Path -Parent $manifest) $activation.artifactPath
Get-FileHash -LiteralPath $checkpoint -Algorithm SHA256
$activation.artifactDigest
```

The [quickstart verification command](specs/002-lesioncam-ui-ux-redesign/quickstart.md#prepare-the-existing-baseline)
also checks the trusted reproduction linkage and profile. Ask for targeted read
access to any file that fails the standard-user check.

## Team

Umm Al-Qura University — College of Computing  
Computer Science & Artificial Intelligence Department — Selected Topics I (2026)

- Hamza Sairafi
- Mohammed Ebrahim Omar
- Badr Mousa Alyasi

## Citation and attribution

Use the [software citation](CITATION.cff) and record the Git revision you used.
The historical Run 3 research source is pinned at
`77ef5b31058d3a253b830feba12da2fad7eb0f77`. Follow the [reproduction guide](specs/001-lesioncam-research-app/quickstart.md)
for recorded inputs, settings, and artifact verification.

- Codella et al., *Skin Lesion Analysis Toward Melanoma Detection*, ISIC 2017 challenge. [arXiv:1710.05006](https://arxiv.org/abs/1710.05006)
- He et al., *Deep Residual Learning for Image Recognition*, ResNet. [arXiv:1512.03385](https://arxiv.org/abs/1512.03385)
- Selvaraju et al., *Grad-CAM: Visual Explanations from Deep Networks via Gradient-Based Localization*. [arXiv:1610.02391](https://arxiv.org/abs/1610.02391)

## Software license

The team's original software and its associated software documentation are
distributed under the [MIT license](LICENSE). Third-party software, datasets,
research outputs and model weights have separate terms. See the
[third-party notices](THIRD_PARTY_NOTICES.md) for attribution and scope.

## Verification status

The compiled application was verified for academic demonstration. The
recorded evidence includes 87 frontend tests, 274 backend test executions
per device on CPU and CUDA, the offline browser walkthrough, and the measured
maximum-size upload workflow. The 34 targeted automated accessibility scans
reported zero violations. Detailed manual keyboard and screen-reader evidence
remains incomplete. The redesign is at 25 of 27 tasks, with T023 and T027
open. [Redesign verification guide](specs/002-lesioncam-ui-ux-redesign/quickstart.md) · [Task status](specs/002-lesioncam-ui-ux-redesign/tasks.md)

## Disclaimer

This repository is for **academic research and education only**. Its classifier
and visual explanations are **not validated for medical diagnosis or clinical
decision-making**. The model covers three lesion categories, and a heatmap
shows attribution to a class score. The six gallery examples illustrate model
behavior, including a melanoma predicted as benign nevus. They do not establish
clinical validity or generalization beyond the studied images.
