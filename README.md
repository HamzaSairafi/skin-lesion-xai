# Where Does the Model Look? Explaining Skin Lesion Classification

An academic research project exploring **explainable AI (XAI)** for dermoscopic skin lesion classification.

## Overview

A classifier can rely on lesion features or incidental artifacts such as a ruler, ink marking, or hair. The completed Run 3 experiment classified dermoscopic images as **melanoma**, **seborrheic keratosis**, or **benign nevus** and used **Grad-CAM** to study regions influencing predictions.

Run 3 measured explanation quality per class:

1. **Localization:** Do highlighted regions overlap the expert-annotated lesion?
2. **Faithfulness:** Do the highlighted regions actually drive the model's output?

The local research dashboard presents the committed classification, localization, faithfulness
and model randomization results. Image analysis with a reproduced checkpoint is planned
application work and will require its own verification.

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

## Proposed Technology Stack

| Purpose | Tools |
| --- | --- |
| Programming | Python |
| Models and training | PyTorch, torchvision |
| Candidate architectures | ResNet-50, EfficientNet-B0 |
| Explainability | Custom Grad-CAM in `lesioncam/gradcam.py` |
| Image and tabular processing | Pillow, NumPy, pandas |
| Metrics and evaluation | scikit-learn |
| Training environment | Kaggle Notebooks with GPU |

## Project Management

Implementation tasks, decisions, and progress are tracked in [GitHub Issues](../../issues).

### Local application foundation

The application and offline research have separate entry points.

| Directory | Purpose |
| --- | --- |
| `lesioncam/`, `notebooks/`, `kaggle/` | Existing research pipeline and reproducibility settings |
| `results/` | Historical Run 3 training and explanation results |
| `backend/`, `frontend/` | Local analysis and explanation APIs, React analysis and research pages, and tests |
| `tools/probes/` | Standalone upload and reference inference evidence tools |
| `specs/001-lesioncam-research-app/` | Approved specification, design, contract and task status |

Use Python 3.12 with separate CPU and CUDA environments and Node 24 with npm.
The [local guide](specs/001-lesioncam-research-app/quickstart.md) describes setup,
checkpoint acquisition and the checks planned for the full demonstration. Use
the trusted reproduction record to verify checkpoints received from the team.
The five-fold reproduction, reference parity and upload resource measurements are
complete. Image classification, interactive Grad-CAM and the historical dashboard
are available through the local Flask and Vite servers. Classification and
Grad-CAM pass CPU and CUDA reference checks. The analysis page also supports
six curated ISIC 2017 examples with verified provenance.

#### Run analysis and research locally

With the installed project environments, run these commands from the repository
root in separate PowerShell terminals. Set the same port in both terminals. This
Windows host reserves port 5000, so the live check used 5001.

```powershell
$env:LESIONCAM_PORT = '5001'
$env:LESIONCAM_MODEL_MANIFEST = 'outputs/models/run3-reproduced/manifest.json'
$env:LESIONCAM_UPLOAD_POLICY = 'outputs/config/upload-policy.json'
$env:LESIONCAM_GALLERY_MANIFEST = 'gallery/manifest.json'
& .\.venv-cpu\Scripts\python.exe -m flask --app backend.app:create_app run --host 127.0.0.1 --port $env:LESIONCAM_PORT --no-reload --without-threads
```

```powershell
$env:LESIONCAM_PORT = '5001'
$nodeDir = Get-ChildItem outputs/setup/node -Directory -Filter 'node-v24*' | Select-Object -First 1
$env:Path = "$($nodeDir.FullName);$env:Path"
npm.cmd --prefix frontend run dev
```

When Node 24 and npm are already on PATH, the frontend terminal can use:

```powershell
$env:LESIONCAM_PORT = '5001'
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

Visit `http://127.0.0.1:5173/research` for the historical dashboard. It runs with
the committed CSV and JSON files even when the model and upload policy are
unavailable. Open `http://127.0.0.1:5173/` to preview a JPEG or PNG within the
limits published by `/api/health`. Missing or invalid policy configuration
disables selection. Click **Analyze** for the three ordered model scores and
the predicted class's Grad-CAM. Select MEL, SK or NV to request another
explanation while keeping the classification. The overlay opacity slider
changes only the display. A target with no positive attribution has no
highlights. If an explanation fails, use **Retry explanation**. Successful
classification remains visible.

Model scores are not diagnostic probabilities. Grad-CAM shows positive
attribution to the selected class score and cannot establish diagnostic
correctness or clinical validity. Final verification of the Flask-hosted React
build is tracked in the implementation tasks.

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

Foundation checks use `python -m pytest -q` from the isolated Python environment,
`npm.cmd --prefix frontend test -- --run`, and
`npm.cmd --prefix frontend run build`. The frontend lock was checked with
`npm.cmd --prefix frontend ci`. CPU and CUDA imports and ResNet-50 forward/backward
execution were verified on Python 3.12.16. The installed CPU environment uses
the candidate configuration in `requirements.in` and the official CPU wheel pair.
The complementary CPU lock and its clean-install check belong to T049.

The CUDA training lock was verified by a clean reinstall on Windows x64 and
a second forward/backward pass. To reproduce that install with uv:

```powershell
uv pip install --index-strategy unsafe-best-match --python .venv-cuda/Scripts/python.exe --index-url https://pypi.org/simple -r requirements-cu128.txt -r requirements-test.txt -r requirements-research.txt
```

Local version and test records are in `outputs/setup/`, including lock hashes
in `training-env.json`.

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

This repository is for **academic research and education only**. Its eventual classifier and visual explanations are **not validated for medical diagnosis or clinical decision-making**.
