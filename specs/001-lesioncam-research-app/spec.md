# Feature Specification: LesionCAM Research and Analysis Application

**Branch** `app-development` · **Created** 2026-11-28 · **Status** Draft for team approval  
**Basis** LesionCAM Constitution v1.0.0, the Run 3 research baseline, and the six recorded decisions below.

Team members and the instructor need to ask two distinct questions during a local demonstration.
The analysis page answers “What did this model predict for this image, and where did it look?”
The research dashboard answers “How reliably did the explanations perform across the five historical
test folds?” The active model is a single reproduced checkpoint. Its output cannot establish the
performance of the historical experiment, or vice versa.

## User Scenarios & Testing

### User Story 1 – Analyze a dermoscopic image (P1)

A presenter can inspect a classification without running a notebook. This is the primary demo flow.
**Independent test.** Supply an authorized image and a compatible checkpoint, then analyze two images in succession.

1. **Given** the analysis page, **when** a user selects a valid JPEG or PNG, **then** the page previews the selected image and waits for an explicit Analyze action.
2. **Given** a preview, **when** Analyze is submitted, **then** the page shows processing and locks controls that could start or change the request. On success it identifies the image, active model, predicted class and all three labeled model scores.
3. **Given** a completed or failed request, **when** the user selects a different image, **then** its preview is ready for explicit submission without restarting, and the previous image’s results cannot be mistaken for its own.

### User Story 2 – Explore a class explanation (P1)

A researcher can inspect which regions influence each target-class score. This is the project's central XAI question.
**Independent test.** Start with a known classification and reference maps for a non-square image.

1. **Given** a successful analysis, **when** the explanation opens, **then** the original image, predicted-class heatmap and spatially aligned overlay are visible and the target is named.
2. **Given** the same analysis, **when** the user selects MEL, SK or NV, **then** the map and overlay correspond to that target. The prediction and all classification scores stay fixed.
3. **Given** a displayed map, **when** opacity changes, **then** only the visual blend changes. Original geometry, scores, target and underlying attribution values stay fixed.
4. **Given** an empty reference map, **when** displayed, **then** the page identifies the target and explains that there is no positive attribution, with no highlighted region.

### User Story 3 – Read the historical experiment (P2)

The instructor can assess the evidence behind the explanations, including comparisons that favor the baseline.
**Independent test.** Open the dashboard with the recorded files and no trained checkpoint.

1. **Given** the Run 3 outputs, **when** the dashboard opens, **then** it identifies the five-fold experiment, reports the measures in FR-07–10 and explains their references. Reading it requires no upload, live prediction or evaluation run.
2. **Given** a missing or malformed source, **when** the dashboard loads, **then** it identifies the affected results, preserves unaffected sections, and offers manual retry. Unavailable values are never replaced with zero or invented results.

### User Story 4 – Use a curated example (P2)

A presenter without an upload can demonstrate every supported category. **Independent test.**
Inspect the six gallery entries and compare a gallery analysis with an upload of the same image.

1. **Given** the gallery, **when** browsing, **then** two authorized examples for each class can be traced to their source, dataset label and fold.
2. **Given** a selected example, **when** Analyze is submitted, **then** the preview, prediction, scores and explanation follow the upload workflow. Any displayed dataset label is identified separately even when the prediction disagrees.

### User Story 5 – Reproduce and identify the active model (P1)

A team member needs a traceable checkpoint before demonstrating a prediction. **Independent test.**
Check a reproduction record, then exercise valid, missing and incompatible configurations.

1. **Given** five reproduced folds, **when** selecting the demo model, **then** the recorded fold, epoch and artifact satisfy FR-11 and can be verified from validation records alone.
2. **Given** a compatible supported replacement, **when** activated through configuration, **then** analysis identifies and uses the replacement through the same interface and public contract.
3. **Given** a missing or incompatible artifact, **when** analysis is requested, **then** the user sees the model availability problem and receives no prediction. Historical results remain independently accessible.

### Edge Cases

| Condition | Observable outcome |
| --- | --- |
| Nothing selected | Indicate that an image is required. No inference starts. |
| Unsupported format or corrupt/unreadable JPEG or PNG | Reject the input, identify the format or readability problem and allow another selection. Renaming a file cannot make invalid content acceptable. |
| File bytes or decoded dimensions exceed approved limits | Reject before inference and identify the violated limit. Publish limits alongside accepted formats. |
| Backend unreachable or inference fails | On failure, end the processing state, identify the service or analysis failure and restore controls for manual retry. Show no prediction for the failed analysis. |
| Grad-CAM fails after classification | Keep the verified classification, identify the failed target explanation and allow manual retry. Never show a stale map as the requested target. |
| Valid attribution is empty | Display the empty-map outcome in Story 2. A valid zero map is distinguishable from an explanation error. |
| Repeated clicks, rapid target changes, attempted image switch | During each request show processing and disable submission, upload, gallery selection and target changes. Attempts cannot queue a change or relabel an in-flight result. Restore relevant controls on success or failure. |
| Repeated analysis after completion | Associate each displayed result with the submitted image, model and target. A subsequent analysis works within the same session. |
| Missing checkpoint, incompatible model or damaged research source | Apply Stories 3 and 5. Identify the failed component and preserve unrelated verified results. Manual retry is available after correction. |

## Requirements

### Functional Requirements

- **FR-01.** The English analysis page MUST support JPEG and PNG upload, original-image preview, explicit submission, processing feedback, intelligible errors and repeated analysis as specified above. It MUST identify dermoscopy as the only intended input. File validity does not establish that an image depicts a dermoscopic examination.
- **FR-02.** Each valid classification MUST identify the active checkpoint and predicted class and show three labeled model scores in research order: melanoma (MEL), seborrheic keratosis (SK), benign nevus (NV). Scores MUST be finite, in [0, 1], normalized as in research inference, and mapped to the class with the highest score using the research prediction rule.
- **FR-03.** The page MUST describe predictions as research outputs without clinical validation. It MUST state the three-class scope, lack of validation for arbitrary skin conditions, and academic demonstration purpose. Scores MUST NOT be presented as diagnostic probabilities.
- **FR-04.** The original image, target-labeled Grad-CAM and adjustable overlay MUST satisfy Story 2. The explanation MUST describe regions influencing the selected class score and explain that highlighted regions cannot establish diagnostic correctness. Preserve Run 3 class-logit attribution at ResNet-50 layer4, positive per-image normalized maps, empty-map behavior and full-image alignment.
- **FR-05.** The gallery MUST contain six authorized dermoscopic images, two per ground-truth class, selected for within-class visual variation without screening on prediction correctness. Prefer the active checkpoint’s held-out test fold. Document each image’s source, permission, dataset label, fold membership and relationship to the active checkpoint; disclose exceptions to the held-out preference. Do not claim independent generalization from examples without verified evaluation status.
- **FR-06.** Both pages MUST be accessible locally. The dashboard MUST identify historical Run 3 results and their sources separately from the reproduced checkpoint. No application request may run a research evaluation. Historical metrics MUST NOT be attributed to the active checkpoint without independent verification.
- **FR-07.** Show classification macro-averaged AUC, accuracy, balanced accuracy and each class’s AUC and recall. Identify the reported aggregation and the held-out test folds over pooled ISIC 2017 data.
- **FR-08.** For each class, show energy-based pointing game (fraction of map energy inside the annotated lesion) and thresholded intersection over union (IoU), alongside the centered Gaussian reference for each. State that higher values mean greater localization agreement.
- **FR-09.** For each class, show deletion and insertion AUC and the corresponding random-order curve comparisons from recorded outputs. Explain why lower deletion AUC and higher insertion AUC favor the attribution ordering.
- **FR-10.** Show cascading model randomization by class and stage, with recorded Spearman rank correlation, structural similarity (SSIM) and empty-map fraction. Explain that similarity to the trained model’s map probes sensitivity to learned weights. Preserve limitations and unfavorable comparisons, including center-reference IoU exceeding Grad-CAM IoU for every class and SK deletion performing worse than random order.
- **FR-11.** Reproduce the five-fold Run 3 ResNet-50 baseline under the saved configuration and cluster-preserving split methodology. Within each fold keep the best eligible epoch by validation macro AUC under the existing training rule. Across those checkpoints select the highest reproduced validation macro AUC, breaking exact ties by lowest fold number. Test metrics MUST have no influence. Write reproduction outputs separately and preserve all historical results.
- **FR-12.** Support one active checkpoint at a configurable location. Verify compatibility of weights, architecture, preprocessing, ordered class metadata and Grad-CAM target before serving predictions. Record code revision, environment, run configuration, splits, architecture, fold, epoch, validation score and criterion, preprocessing and reproducible artifact identity. Identify the artifact as a reproduction.
- **FR-13.** Use CUDA automatically when available and CPU otherwise. Reproduce the evaluation path for uploaded and gallery images, including RGB conversion, whole-image resize to 256 × 256 followed by 224 × 224, tensor conversion and ImageNet normalization for Run 3. Exclude training augmentation.
- **FR-14.** Process uploads without permanent copies in files, logs, databases or persistent caches. Discard temporary request image data after every success and failure. A preview for the current interaction does not authorize a retained upload history.
- **FR-15.** Repository documentation MUST enable a team member to install dependencies, acquire a reproduced artifact or reproduce it, configure the model, start locally, open both pages and run tests. Identify research and application directories, dashboard sources, sample provenance and the Spec Kit workflow.

### Project constraints and quality requirements

The approved implementation setting is local Python Flask and React with JavaScript, with English user-facing text. Application execution MUST work without cloud infrastructure. Reuse the existing PyTorch `lesioncam/` package and preserve the notebooks, configurations and recorded outputs. The frontend MUST rely only on the public application contract. Model replacement for supported configurations MUST require no frontend or public contract changes. Baseline checkpoint reproduction is required for verification. Optimization follows application development and is outside this feature.

### Automated testing requirements

| Area | Required evidence for acceptance |
| --- | --- |
| Core preprocessing and classification | On identical authorized fixtures and the same checkpoint, compare the application’s evaluation input, all three scores and predicted index with the existing research path, including both resize steps. Check finite scores, bounds, unit sum within justified tolerance, exact class agreement and exact index-to-label mapping. Include non-square input. |
| Core explanations and compatibility | Compare selected target and map against research Grad-CAM for each class. Require exact target agreement and numerical map agreement within justified tolerance. Exercise a zero map and verify finite zero attribution. Exercise missing weights and mismatches in architecture, preprocessing, class order and target. Confirm device selection for both availability conditions. |
| Backend | Exercise valid JPEG and PNG classification and all three target explanations. Cover absent, invalid, unreadable and over-limit inputs, model unavailability, failed inference and failed explanation. Verify predictable distinguishable errors, preserved verified results and no fabricated output. Inspect temporary and persistent destinations, including logs, after successful and failed uploads for retained image data. Exercise a compatible replacement with the same public contract. |
| Frontend analysis | Exercise selection, preview before submission, loading, locked controls, restored controls after success and failure, service unavailability, retry and successive images. Check model identity, score labels, responsible-use wording, predicted default target, each target change, alignment, opacity-only changes and empty versus failed explanation. |
| Gallery and dashboard | Verify count, class coverage and provenance. Analyze identical gallery/upload content through the same workflow. Check historical attribution and each metric family against recorded sources including unfavorable comparisons. Exercise missing and malformed files, unaffected sections and manual retry. Verify dashboard access with the active checkpoint absent. |

Tests MUST be automated for all three application layers. Fixes require regression coverage. Before dependent implementation, planning MUST document local reference fixtures and justify tolerances for score, normalization and map comparisons. Exact class and target agreement is mandatory. Measure and document local inference performance with the device and conditions used. A mandatory latency or timeout target requires supporting evidence and approval.

### Key Entities

| Entity | Responsibility |
| --- | --- |
| Analysis image | Current dermoscopic input and preview, supplied by upload or gallery. |
| Active model record | Connects one configured artifact to its reproduced fold, validation selection evidence, class order, preprocessing and explanation target layer. |
| Classification | Associates one image and active model with three ordered scores and one predicted class. |
| Target explanation | Associates that classification with a selected class and attribution map, including a valid empty map. Opacity belongs to presentation. |
| Gallery example | Associates an authorized sample with its source, ground truth, fold and selection context. |
| Historical result | Associates a recorded measure with its experiment, fold aggregation, class, comparator or randomization stage as applicable. |

## Success Criteria

### Measurable Outcomes

- **SC-01.** A presenter can analyze successive valid images in one session, identify the active model, read all three scores and distinguish the prediction from a dataset label. Every tested class prediction agrees with same-checkpoint reference inference.
- **SC-02.** All three explanation targets agree with the reference targets and maps under the documented tolerances. A non-square fixture retains full-image alignment, opacity changes affect zero attribution values, and an empty map produces zero highlights.
- **SC-03.** All six examples meet the provenance and class distribution rules. Each example produces the same prediction and numerically equivalent scores and explanation as uploading identical content.
- **SC-04.** All four dashboard result families agree with their recorded sources to displayed precision. For example, the five-fold mean macro AUC rounds to 0.8911 and balanced accuracy to 0.7373. Both unfavorable comparisons in FR-10 are visible and correctly interpreted.
- **SC-05.** Every listed failure case has an observable outcome, with zero fabricated predictions, highlights or metrics. No submitted image remains in application-managed storage after request cleanup.
- **SC-06.** A team member following the documentation can start the demo locally, reach both pages and run the automated tests. The team can trace the single active checkpoint to the winning validation record, verify all five candidates and identify its reproduction outputs independently of the historical results.
- **SC-07.** A supported checkpoint replacement passes the same user journeys through the existing public contract. Device choice and measured local inference performance are recorded for the verification environment.

## Assumptions

### Dependencies and evidence

- Baseline sources are `lesioncam/{data,splits,model,train,metrics,gradcam,evaluate}.py`, `notebooks/01_train.ipynb`, `notebooks/02_gradcam.ipynb`, the two recorded run configurations, and `results/run3/splits.csv`. Reproduction requires authorized access to the research data and a suitable training environment. The original trained checkpoints are unavailable.
- Dashboard evidence comes from `results/run3/summary.csv` and `results/gradcam_run3/` files `summary_localisation.csv`, `summary_faithfulness.csv`, `curves_mean.csv` and `summary_sanity.csv`. Gallery publication depends on documented permission and traceable labels and folds for the six examples.
- Users provide dermoscopic inputs. The interface communicates this scope; a separate image-type classifier requires explicit approval.

### Clarifications and remaining decisions

| Decision | Recorded outcome |
| --- | --- |
| Q1 · Active fold | Highest reproduced validation macro AUC across fold winners, lowest fold number for an exact tie. |
| Q2 · Gallery | Six images, two per class, selected for variation; prefer the active held-out fold and document provenance, labels and membership. |
| Q3 · Upload envelope | JPEG and PNG. During planning, justify and document maximum file bytes and decoded dimensions using supported dataset samples and the local machine. Verify the exact boundaries and inputs above them. |
| Q4 · Partial failure | Preserve verified classification or unaffected dashboard sections, identify the failed component and offer manual retry. |
| Q5 · In-flight changes | Disable changes while processing and restore controls after success or failure. |
| Q6 · Parity and performance | Exact class and target agreement. Justify score and map tolerances on local reference fixtures during planning. Measure inference performance. No mandatory time target without evidence. |

No unresolved product choice blocks specification review. The numeric upload limits and comparison tolerances remain open by agreement until technical planning. The winning artifact and exact gallery members depend on reproduction and authorization. Team approval of this specification is required before planning.

### Out of scope

Public deployment, accounts and authentication, databases, retained uploads, prediction history, ensembles, clinical diagnosis, ordinary smartphone skin photos, ground-truth mask uploads, online localization, deletion/insertion or model randomization experiments, interactive training, model optimization, unsupported architectures and additional explanation methods are excluded.
