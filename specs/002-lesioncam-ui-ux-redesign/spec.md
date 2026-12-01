# Feature Specification: LesionCAM UI/UX Redesign

**Feature Branch** `002-lesioncam-ui-ux-redesign`  
**Created** 2026-12-01  
**Status** Draft for team review  
**Input** Redesign the existing LesionCAM analysis and research pages for team members, university instructors and academic demonstration attendees. Improve image selection, results presentation and access to scientific evidence while preserving the verified local workflow.

**Baseline** The approved [LesionCAM research application](../001-lesioncam-research-app/spec.md), [constitution v1.0.0](../../.specify/memory/constitution.md), and completed application at `e9251b1`. The project leader reports that manual testing is complete. The [manual walkthrough](../../docs/manual-testing.md) and existing verification evidence provide scenarios for regression testing.

## User Scenarios & Testing

### User Story 1 – Prepare and analyze an image (Priority: P1)

A presenter can choose a dermoscopic image, verify its preview, and deliberately start analysis during a demonstration.

**Why this priority** The image-to-result journey is the main entry point.

**Independent Test** On a working local analysis page, browse for an authorized JPEG and drop an authorized PNG. Replace and remove the selection, then submit a valid image.

**Acceptance Scenarios**

1. **Given** an empty selection and available upload policy, **when** a user browses for a valid JPEG or drops a valid PNG, **then** the page previews the image, shows supported formats and current limits, and waits for Analyze.
2. **Given** a selected image, **when** the user removes or replaces it, **then** the old preview and obsolete results are cleared. A replacement is previewed before explicit submission.
3. **Given** an analysis in progress, **when** a user attempts another submission, removal, replacement, upload or gallery selection, **then** progress is visible and changes are blocked. When the request ends, applicable controls return and any failure offers an actionable next step.

### User Story 2 – Interpret a prediction and compare explanations (Priority: P1)

A team member can identify a predicted class, compare its model scores, and explain what the model highlights for different targets.

**Why this priority** Scientific interpretation is central to the demonstration.

**Independent Test** Analyze a non-square fixture with a known prediction. Select all three targets, change opacity, and inspect empty and failed explanation outcomes.

**Acceptance Scenarios**

1. **Given** a verified classification, **when** results appear, **then** the predicted class, all three labeled scores and the active model are easy to distinguish. The original, Grad-CAM and overlay are labeled. The initial target matches the prediction.
2. **Given** a completed result, **when** a different target is selected, **then** the explanation targets that class and the image, prediction and scores stay fixed. Opacity changes only the displayed blend.
3. **Given** an empty map or an explanation failure, **when** the result appears, **then** the target and outcome are identified and the verified classification stays visible. Only a failed explanation offers an explanation retry.

### User Story 3 – Demonstrate with a curated sample (Priority: P2)

A presenter without an upload can locate and use one of the six authorized gallery images and explain the difference between its dataset label and the model prediction.

**Why this priority** The gallery supports repeatable demonstrations with known provenance.

**Independent Test** Locate all six examples, choose the recorded MEL example `ISIC_0000004`, and compare its dataset label with its Fold 3 result.

**Acceptance Scenarios**

1. **Given** an available gallery, **when** the user browses it, **then** all six images are identifiable by dataset label and their provenance and model-relative relationship are available.
2. **Given** a selected gallery image, **when** Analyze is intentionally submitted, **then** it follows the same analysis journey as a local upload. A disagreement between the dataset label and prediction is displayed accurately.

### User Story 4 – Read and explain historical research results (Priority: P2)

An instructor or attendee can navigate the historical experiment, understand what the metrics measure, and interpret the reference comparisons.

**Why this priority** Accessible presentation helps the audience assess both favorable and unfavorable evidence.

**Independent Test** Open Research with no active model. Locate the overview and four evaluation sections, verify values against their sources, then exercise one failed research source in the existing test setup.

**Acceptance Scenarios**

1. **Given** the historical results, **when** the dashboard opens, **then** the overview identifies Run 3 and its five held-out folds. Classification, localization, faithfulness and cascading randomization each present their values and explain the comparisons.
2. **Given** an unfamiliar metric, **when** the reader inspects its description, chart or table, **then** they can identify its definition, units or scale, reference and preferred direction where applicable. Both unfavorable reference comparisons remain visible.
3. **Given** one unavailable research source, **when** the dashboard loads, **then** it identifies the affected section, keeps independently available results readable and offers the existing retry.

### User Story 5 – Navigate and operate both pages accessibly (Priority: P1)

A user can complete the main demonstration with a keyboard or assistive technology and use either page on a narrow or wide display.

**Why this priority** Access is part of the primary journey on both pages.

**Independent Test** Walk through both pages using keyboard only, repeat representative steps with a screen reader, and inspect the specified viewport sizes.

**Acceptance Scenarios**

1. **Given** keyboard-only use, **when** the user moves through navigation, image selection, gallery, Analyze, target controls, opacity and retry, **then** focus is visible, follows a meaningful order and reaches each available action.
2. **Given** a screen reader, **when** a target changes or an operation starts, succeeds or fails, **then** the relevant name, state, result or message is available in context.
3. **Given** a narrow display, **when** the user visits either page, **then** the main journey remains operable and scientific values remain readable without page-wide horizontal scrolling.

### Edge Cases

| Condition | Expected behavior |
| --- | --- |
| No selection, or several files dropped together | Require one image. A multi-file drop starts no analysis and explains how to select one file. |
| Unsupported, corrupt or over-limit image | Identify the problem and provide a way to select a valid image. Keep the existing format and resource limits. |
| Rapid clicks, drops or target changes during a request | Preserve the processing lock. Attempts do not queue new work or relabel results. |
| Stale image, model or target identity, or navigation during processing | Never associate obsolete data with the current view. Preserve the existing recovery and resource cleanup. |
| Initial explanation fails after classification, or attribution is empty | Keep verified scores. Clearly distinguish a failed map with retry from a valid map with no positive attribution. |
| Model, upload policy or gallery unavailable | Indicate the affected capability. Keep unaffected navigation, dashboard and available input paths usable. No prediction appears for an unavailable model. |
| Unavailable or invalid research source, or dashboard refresh failure | Identify the affected source, preserve independently verified sections and offer retry. Identify previously loaded values as such when applicable. |
| Narrow display or legend colors difficult to distinguish | Preserve labels and values. Use non-color cues and give dense tables or plots local scrolling where necessary. |

## Requirements

### Functional Requirements

- **FR-001** — Both existing pages MUST share the LesionCAM identity, current-page navigation and consistent presentation of headings, buttons, form controls, cards, tables, charts, loading, errors and empty states. Typography and spacing MUST make the primary action, current result and section hierarchy distinguishable.
- **FR-002** — Analysis MUST provide drag-and-drop and conventional file browsing for a single JPEG or PNG. Both MUST use the same validation and preview behavior. Supported formats and effective upload limits MUST be visible before submission.
- **FR-003** — A prominent preview MUST support explicit replace, remove and Analyze actions. Removing or replacing an image MUST clear obsolete predictions and attribution and release obsolete image resources. Selecting any input MUST wait for explicit submission.
- **FR-004** — Preview, submission and explanation processing MUST identify the current operation. Preserve the existing processing locks, recovery and retry behavior. Errors MUST describe what failed and present the next available action. Model and image identities MUST remain verifiable, and stale results MUST never be shown as current.
- **FR-005** — Results MUST visibly distinguish the predicted class and active model. The three numeric scores MUST be labeled in MEL, SK, NV order and agree with the verified response at the established display precision or better. Visual indicators MUST match their numeric values and use a common scale without implying diagnostic certainty.
- **FR-006** — The original image, Grad-CAM and overlay MUST be available in one labeled comparison area, side by side on a wide display and readable at narrow sizes. Preserve full-image alignment, including non-square and orientation-tagged inputs. The target MUST start at the predicted class and remain independently selectable among MEL, SK and NV. Changing opacity MUST affect display only.
- **FR-007** — An empty attribution MUST identify its target and show no highlights. A failed explanation MUST identify the failure and allow manual retry without discarding verified classification or showing an older map as the current target.
- **FR-008** — The compact gallery MUST make all six existing examples easy to find while retaining dataset label, source, permission and fold relationship. Selection MUST follow the common preview and analysis workflow. Dataset labels and model predictions MUST remain separately identified.
- **FR-009** — Research MUST present the overview, classification, localization, faithfulness and cascading model-randomization sections in that order. It MUST identify historical Run 3, its five held-out folds and the recorded sources, separate from the active reproduced model.
- **FR-010** — The dashboard MUST preserve every existing metric family, displayed value, class, fold, stage and reference comparison. This includes macro AUC, accuracy, balanced accuracy and per-class AUC and recall. Preserve energy-based pointing game and IoU with centered Gaussian references, deletion and insertion AUC and curves with random-order references, and Spearman correlation, SSIM and empty-map fraction by randomization stage. Keep the higher centered Gaussian IoU for every class and SK deletion AUC performing worse than random ordering visible alongside the existing limitations. Application requests MUST continue to read recorded results.
- **FR-011** — Scientific displays MUST provide plain-language metric descriptions, scales or units, labeled visuals or tables, legends and preferred direction where applicable. Similarity and empty-map rates MUST be explained in the context of randomization. Provide a text or table equivalent for the key information conveyed by charts.
- **FR-012** — The main journeys MUST work with a keyboard, including the browsing alternative to dragging, navigation, replace, remove, gallery, Analyze, targets, opacity and retry. Use a logical focus order and a visible, unobscured focus indicator. Controls, results, states, chart summaries and actionable errors MUST be understandable with a screen reader. Meaning MUST never depend on color alone.
- **FR-013** — Informational text and labels MUST meet 4.5:1 contrast, or at least 3:1 for large text. Visual information required to identify enabled controls, focus and essential chart elements MUST have at least 3:1 contrast against adjacent colors. Both pages MUST reflow without loss of controls, labels or values at the verification widths. [W3C text contrast](https://www.w3.org/TR/WCAG22/#contrast-minimum) · [W3C non-text contrast](https://www.w3.org/TR/WCAG22/#non-text-contrast)
- **FR-014** — Missing model, upload policy, gallery or research sources MUST produce a local, truthful unavailable state. Preserve independent functionality and retry behavior. Model unavailability permits preview when the policy is available, while an unavailable gallery leaves ordinary upload available under its existing prerequisites.
- **FR-015** — The interface MUST identify academic research use, the three-class scope and clinical limitations. It MUST explain Grad-CAM as positive attribution to the selected score. Scores MUST NOT be described as diagnostic probabilities. Heatmaps MUST NOT be described as segmentation or evidence of diagnostic correctness.
- **FR-016** — Preserve offline operation, in-memory image handling, privacy and cleanup, validated model replacement, and the previously verified scientific results. All assets needed at runtime MUST be local. Existing behavioral and real-artifact regression coverage MUST remain in place, with new interaction checks added for the redesign.

### Existing Constraints

- Retain the Flask backend, React with JavaScript, Vite, public OpenAPI contract, model and upload-policy configuration, and single-server offline demonstration. Preserve CPU and CUDA support and the verified upload limits.
- Preserve the selected checkpoint, model and image identity checks, class ordering, scores and predictions, scientific methodology, explanation targets, alignment, empty-map handling, historical datasets, gallery examples and provenance, and frozen verification tolerances.
- Treat light neutrals and restrained navy and teal as a proposed visual direction. Branding details, type choices, component choices, and chart treatments are design decisions. Consider additional frontend dependencies only during planning, with justification and approval.

### Out of Scope

- Model training, fine-tuning, optimization, new model architectures, explainability algorithms, and new or changed scientific evaluations. Model work is owned by a separate team member.
- Clinical diagnosis, authentication, databases, cloud deployment, upload history and patient records.
- Additional application pages and backend redesign require separate approval. This feature retains the analysis and research pages.

### Key Entities

- **Image selection** — The current uploaded or gallery image, its preview and source. It exists for the current interaction.
- **Analysis result** — The verified image identity, active model identity, predicted class and ordered scores.
- **Explanation view** — The selected target, attribution outcome and aligned visual comparison. Overlay opacity is a presentation setting.
- **Gallery example** — An authorized source image with a dataset label, provenance and model-relative fold membership.
- **Historical research section** — Recorded metrics, reference results, interpretation and independent availability for each evaluation family.

## Success Criteria

### Measurable Outcomes

- **SC-001** — In a walkthrough, browsing and dragging each produce a valid preview with zero inference before Analyze. Replace and remove clear obsolete results. One deliberate submission yields one classification or a clearly identified error.
- **SC-002** — For each verified fixture, the presented prediction, model identity and all three labeled scores agree with the existing response. The initial target and all three manual targets agree with the verified explanation. Change opacity and observe zero inference requests and no change in underlying attribution. Check non-square alignment and an empty map with no highlighted regions.
- **SC-003** — All six gallery examples remain discoverable with the same provenance. In the default-model fixture where the dataset label is MEL and the prediction is NV, each is clearly labeled in its own context.
- **SC-004** — Compare each historical evaluation family with its committed sources at the existing displayed precision or better. Mean macro AUC reads 0.8911 and mean balanced accuracy reads 73.73%. Both unfavorable comparisons remain visible. Each metric family has an understandable definition and reference or interpretation.
- **SC-005** — Both pages pass a walkthrough at representative verification sizes of 1440 × 900, 768 × 1024 and 390 × 844 CSS pixels. At each size users can navigate, read results and complete core actions without page-wide horizontal scrolling. The wide analysis view shows the three comparison panels side by side.
- **SC-006** — Complete the core analysis, gallery and research journeys using keyboard only with visible focus, no keyboard traps and no drag requirement. With a screen reader, verify labels, current target, processing, failure and result announcements. Check the defined contrast ratios and non-color cues on both pages.
- **SC-007** — For invalid and over-limit images, blocked concurrent actions, stale identities, unavailable dependencies and failed or empty attributions, each tested outcome identifies the affected state and preserves unaffected data and applicable recovery actions. No stale or fabricated result appears.
- **SC-008** — With external network access blocked, open both pages from the local demo server and complete a gallery or upload analysis, target change and research inspection. All assets required for those journeys load locally.
- **SC-009** — Preserve the intent and passing outcome of the existing behavioral and real-artifact suites for supported CPU and CUDA operation. Reverify image and class mapping, model replacement, numerical parity at frozen tolerances, gallery equivalence, research values, locking and cleanup. Add observable coverage for drag-and-drop, remove and accessibility behavior. Neither timing gains nor usability-study results are acceptance prerequisites.

## Assumptions

- The completed English-language application, authorized images, replayable failure cases, hardware and verification artifacts remain available to the team. The existing manual checklist supplies baseline scenarios for the redesign.
- The three viewport sizes are verification samples for a wide desktop, tablet and narrow mobile-width layout. The existing offline Windows demo browser is the primary verification environment. This feature does not require mobile deployment.
- The contrast, keyboard and screen-reader checks above define the proposed feature-level accessibility baseline. The team may approve a wider audit separately.
- Progressive disclosure may be used for scientific detail if the approved metrics remain reachable and important limitations and unfavorable comparisons stay visible. Users are shown the same scientific results when they choose to inspect them.

## Clarification Candidates

| Topic | Options for review | Requirement that applies in all cases |
| --- | --- | --- |
| Narrow-screen explanation comparison | Stack the three panels or use a labeled view selector for smaller screens. | Original, Grad-CAM and overlay remain easy to reach, labeled and aligned. The wide view remains side by side. |
| Dashboard detail density | Show expanded metric tables initially or show an overview with explicit access to detailed rows and source notes. | Every recorded value remains available. Unfavorable comparisons and the historical attribution stay visible. |
| Accessibility review depth | Use the targeted keyboard, contrast and screen-reader checks or commission a broader WCAG 2.2 AA review with an agreed browser and assistive-technology matrix. | The specified feature-level checks are mandatory. Any broader conformance claim requires separate evidence. |

The detailed accent palette and branding assets remain open for design review. These candidates affect presentation or review depth. The minimum observable behaviors above are testable independently of the choices. Record scope and acceptance approval under the constitution before planning.
