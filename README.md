# Where Does the Model Look? Explaining Skin Lesion Classification

An academic research project exploring **explainable AI (XAI)** for dermoscopic skin lesion classification.

## Overview

A classifier can rely on lesion features or incidental artifacts such as a ruler, ink marking, or hair. The completed Run 3 experiment classified dermoscopic images as **melanoma**, **seborrheic keratosis**, or **benign nevus** and used **Grad-CAM** to study regions influencing predictions.

Run 3 measured explanation quality per class:

1. **Localization:** Do highlighted regions overlap the expert-annotated lesion?
2. **Faithfulness:** Do the highlighted regions actually drive the model's output?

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

- [ISIC 2017 challenge dataset](https://isic-challenge-data.s3.amazonaws.com/2017/)
- Run 3 matched images, labels and masks by image ID.

**Dataset files will not be committed to this repository.**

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

Implementation tasks, decisions, and progress are tracked in [GitHub Issues](../../issues).

### Local application

The application and offline research have separate entry points.

| Directory | Purpose |
| --- | --- |
| `lesioncam/`, `notebooks/`, `kaggle/` | Existing research pipeline and reproducibility settings |
| `results/` | Historical Run 3 training and explanation results |
| `backend/`, `frontend/` | Local analysis and explanation APIs, React analysis and research pages, and tests |
| `gallery/`, `data/gallery/` | Tracked sample provenance and ignored authorized JPG originals |
| `tools/probes/` | Standalone upload and reference inference evidence tools |
| `outputs/` | Ignored runtime model pairs, trusted evidence and verification records |
| `specs/001-lesioncam-research-app/` | Approved specification, design, contract and task status |

Use 64-bit Python 3.12 with the matching CPU or CUDA lock and Node 24 with npm.
The local guide gives the verified installation commands, artifact acquisition
and digest checks, and the separate research reproduction and acceptance steps.
Both dependency locks were checked with fresh installs. [Local setup and validation guide](specs/001-lesioncam-research-app/quickstart.md)

#### Run analysis and research locally

For the normal demonstration, use one loopback Flask server. First install the
locked dependencies and stage the trusted runtime files listed in the local guide.
Run these commands from the repository root. The [example](.env.example) selects
Fold 3, the measured upload policy and the curated gallery. Use the CUDA
interpreter below or substitute `./.venv-cpu/Scripts/python.exe`. Invoking the
environment's Python directly avoids needing to activate it.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
if (-not (Test-Path frontend/dist/index.html)) {
    if (-not (Test-Path frontend/node_modules/vite/package.json)) { npm.cmd --prefix frontend ci }
    npm.cmd --prefix frontend run build
}
& ./.venv-cuda/Scripts/python.exe -m backend
```

Edit the root `.env` using plain `NAME=value` lines and repository-relative paths.
PowerShell environment variables override the file. If port 5001 is occupied,
reuse the running LesionCAM instance after checking `/api/model`, or change
`LESIONCAM_PORT` in `.env` to a free port such as 5002 before a fresh launch.
Use that port for both pages.

Visit `http://127.0.0.1:5001/research` for the historical dashboard. It runs with
the committed CSV and JSON files even when the model and upload policy are
unavailable. Open `http://127.0.0.1:5001/` to preview a JPEG or PNG within the
limits published by `/api/health`. Missing or invalid policy configuration
disables selection. Click **Analyze** for the three ordered model scores and
the predicted class's Grad-CAM. Select MEL, SK or NV to request another
explanation while keeping the classification. The overlay opacity slider
changes only the display. A target with no positive attribution has no
highlights. If an explanation fails, use **Retry explanation**. Successful
classification remains visible.

Model scores are not diagnostic probabilities. Grad-CAM shows positive
attribution to the selected class score and cannot establish diagnostic
correctness or clinical validity. Both compiled pages and their assets run
without external network access after dependencies and artifacts are staged.

For frontend development, keep Flask running and use Vite in a second terminal
from the repository root. Vite reads the backend port from the shared `.env`.
If you override that port in PowerShell, set it in both terminals.
Open `http://127.0.0.1:5173/` or
`http://127.0.0.1:5173/research`.

```powershell
npm.cmd --prefix frontend run dev
```

If Node is absent from PATH on the verification machine, prepend the installed
`node-v24*` directory under `outputs/setup/node/` in the Vite terminal.
Use the [manual testing checklist](docs/manual-testing.md) for the walkthrough.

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
& .\.venv-cpu\Scripts\python.exe -m pytest backend/tests -m 'not artifact' -q
& .\.venv-cpu\Scripts\python.exe -m pytest backend/tests -m artifact -q
npm.cmd --prefix frontend test -- --run
```

Run the same backend suites with the CUDA interpreter for device-specific parity.
Environment and lock records are in `outputs/setup/`. Final evidence includes
`outputs/verification/demo.md`, `results.json`, and `acceptance.md`.

Spec Kit tracks work from the approved specification through planning, task
execution and verification. Follow the `After` prerequisites in the
[task list](specs/001-lesioncam-research-app/tasks.md) and leave incomplete
work unchecked.

## Team

Umm Al-Qura University — College of Computing  
Computer Science & Artificial Intelligence Department — Selected Topics I (2026)

- Hamza Sairafi
- Mohammed Ebrahim Omar
- Badr Mousa Alyasi

## Disclaimer

This repository is for **academic research and education only**. Its classifier
and visual explanations are **not validated for medical diagnosis or clinical
decision-making**. The model covers three lesion categories, and a heatmap
shows attribution to a class score. The six gallery examples illustrate model
behavior, including a melanoma predicted as benign nevus. They do not establish
clinical validity or generalization beyond the studied images.
