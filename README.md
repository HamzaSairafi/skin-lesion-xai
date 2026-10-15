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
| Explainability | pytorch-grad-cam |
| Image and tabular processing | Pillow, NumPy, pandas |
| Metrics and evaluation | scikit-learn |
| Training environment | Kaggle Notebooks with GPU |

## Project Management

Implementation tasks, decisions, and progress are tracked in [GitHub Issues](../../issues).

**Current status: Planning / repository setup.** No implementation has been committed.

## Team

Umm Al-Qura University — College of Computing  
Computer Science & Artificial Intelligence Department — Selected Topics I (2026)

- Hamza Sairafi
- Mohammed Ebrahim Omar
- Badr Mousa Alyasi

## Disclaimer

This repository is for **academic research and education only**. Its eventual classifier and visual explanations are **not validated for medical diagnosis or clinical decision-making**.
