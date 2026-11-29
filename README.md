# Where Does the Model Look? Explaining Skin Lesion Classification

An academic research project exploring **explainable AI (XAI)** for dermoscopic skin lesion classification.

## Overview

A classifier's prediction alone does not show whether it relied on meaningful lesion features or incidental artifacts such as a ruler, ink marking, or hair. This project will classify dermoscopic images into three categories—**melanoma**, **seborrheic keratosis**, and **benign nevus**—and generate **Grad-CAM** heatmaps to visualize regions influencing predictions.

**The main goal is to evaluate the explanations**, not simply maximize classification accuracy. We will investigate:

1. **Localization:** Do highlighted regions overlap the expert-annotated lesion?
2. **Faithfulness:** Do the highlighted regions actually drive the model's output?

Results will be analyzed **per class**, with particular attention to the less frequent melanoma and seborrheic keratosis cases.

## Dataset

We plan to use **ISIC 2017: Skin Lesion Analysis Towards Melanoma Detection**, with **2,750 dermoscopic images** across the official training (2,000), validation (150), and test (600) partitions. The dataset includes diagnostic labels and lesion boundary masks for quantitative localization assessment.

| Class | Total images |
| --- | ---: |
| Melanoma | 521 |
| Seborrheic keratosis | 386 |
| Benign nevus | 1,843 |
| **Total** | **2,750** |

- [ISIC 2017 challenge dataset](https://isic-challenge-data.s3.amazonaws.com/2017/)
- Images, labels, and masks will be checked and matched by image ID during the data-audit stage.

**Dataset files will not be committed to this repository.**

## Planned Approach

1. **Data audit and manifest:** Verify image/label/mask matching and document dataset characteristics.
2. **Split design:** Detect near duplicates using perceptual (difference) hashing and create class-aware, cluster-level splits. Also retain a separate experiment using the official ISIC 2017 partitions for comparison.
3. **Preprocessing and training:** Resize inputs to 224 × 224, normalize for ImageNet pretraining, apply careful training-only augmentation, and address class imbalance using weighted loss and balanced sampling.
4. **Classification:** Fine-tune pretrained **ResNet-50** and **EfficientNet-B0** as three-class CNN classifiers.
5. **Explanations:** Generate class-conditional **Grad-CAM** heatmaps and overlays. Acquisition artifacts will be left in place for analysis rather than automatically removed.
6. **Evaluation:**
   - **Classification:** Per-class recall and macro-averaged AUC.
   - **Localization:** Thresholded heatmap intersection over union (IoU) and energy-based pointing-game scores compared with the expert lesion masks.
   - **Faithfulness:** Progressively remove highly attributed image regions and measure the effect on model confidence.
   - **Sanity checks:** Test sensitivity of attribution maps to model-weight randomization.

These are planned methods, not completed experiments. Exact experimental settings and all results will be documented as implementation proceeds.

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
| `backend/`, `frontend/` | Local Flask and React application foundation and tests |
| `tools/probes/` | Conventions for collecting upload and inference evidence |
| `specs/001-lesioncam-research-app/` | Approved specification, design, contract and task status |

Use Python 3.12 with separate CPU and CUDA environments and Node 24 with npm.
The [local guide](specs/001-lesioncam-research-app/quickstart.md) describes setup,
checkpoint acquisition and the checks planned for the full demonstration. Use
the trusted reproduction record to verify any checkpoint received from the team.
The five-fold reproduction, authorized gallery assets, measured upload policy
and reference parity evidence are outstanding.

#### Run the foundation shells

With the installed project environments, run these commands from the repository
root in separate PowerShell terminals. Set the same port in both terminals. This
Windows host reserves port 5000, so the live check used 5001.

```powershell
$env:LESIONCAM_PORT = '5001'
& .\.venv-cpu\Scripts\python.exe -m flask --app backend.app:create_app run --host 127.0.0.1 --port $env:LESIONCAM_PORT --no-reload --without-threads
```

```powershell
$env:LESIONCAM_PORT = '5001'
$nodeDir = Get-ChildItem outputs/setup/node -Directory -Filter 'node-v24*' | Select-Object -First 1
$env:Path = "$($nodeDir.FullName);$env:Path"
npm.cmd --prefix frontend run dev
```

Visit `http://127.0.0.1:5173/` or `http://127.0.0.1:5173/research`.
The shell pages link to each other and can check backend health through the
development proxy. Flask reports an unavailable model and null upload limits.
The complete-application commands in the local guide apply after their
implementation prerequisites are met.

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
