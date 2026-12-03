# Feature Specification: LesionCAM UI/UX Redesign

**Feature Branch** `002-lesioncam-ui-ux-redesign`  
**Created** 2026-12-01  
**Status** Complete clarified specification approved by the project team on 2026-12-01.

**Input** Redesign the existing LesionCAM analysis and research pages for team members, university instructors and academic demonstration attendees. Improve image selection, results presentation and access to scientific evidence while preserving the verified local workflow.

**Baseline** The approved [LesionCAM research application](../001-lesioncam-research-app/spec.md), [constitution v1.0.0](../../.specify/memory/constitution.md), and completed application at `e9251b1`. The project leader reports that manual testing is complete. The [manual walkthrough](../../docs/manual-testing.md) and existing verification evidence provide scenarios for regression testing.

## Specification Approval

On 2026-12-01, the project leader confirmed the project team's review and approval of the complete clarified specification for `002-lesioncam-ui-ux-redesign` under Principle IX and the constitution's Compliance Review. The approval covers feature scope and objectives, all five user stories and their acceptance scenarios, all functional requirements and success criteria, required automated and manual verification, all five clarification decisions, accessibility, research integrity, privacy and responsible AI, and all technical constraints and scope exclusions.

## Clarifications

### Session 2026-12-01

Approved by the project leader.

- Q: How should users compare explanations on narrow screens? → A: Use a labeled, keyboard-accessible selector for Original, Grad-CAM and Overlay on narrow screens. Keep the three views side by side on wide screens. View switching preserves aspect ratio, raw-raster alignment, target, scores and attribution, with zero inference requests.
- Q: How should Research present summary findings and detailed results? → A: Use progressive disclosure. Show key findings, summary metrics and visualizations first. Keep major limitations and both unfavorable comparisons visible with all details collapsed. Make numerical detail, methodology, context and sources available through labeled, keyboard-operable disclosure controls.
- Q: What accessibility verification is in scope? → A: Apply targeted, relevant WCAG 2.2 Level A and AA checks to the main journeys and shared controls. Use applicable thresholds and combine automated checks with manual keyboard and screen-reader verification. A comprehensive assessment is required for any full conformance claim.
- Q: Which visual theme should the application provide? → A: Use one light theme with neutral surfaces, readable type, clear hierarchy and restrained accents. Navy and teal remain provisional. Dark mode, theme switching, preference persistence and clinical safety or danger coloring are outside scope.
- Q: How should Analysis and Research navigation be presented? → A: Use a shared responsive top bar with LesionCAM branding and accessible Analysis and Research items. Keep `/` and `/research`, indicate the active page, and preserve request abort, stale-response protection and cleanup on navigation. A permanent sidebar and additional pages are outside scope.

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

**Independent Test** Analyze a non-square, orientation-tagged fixture with a known prediction. Compare the wide layout with the narrow-screen selector, select all three targets, change opacity, and inspect empty and failed explanations.

**Acceptance Scenarios**

1. **Given** a verified classification, **when** results appear, **then** the predicted class, all three labeled scores and the active model are easy to distinguish. The original, Grad-CAM and overlay are labeled. The initial target matches the prediction.
2. **Given** a completed result, **when** a different target is selected, **then** the explanation targets that class and the image, prediction and scores stay fixed. Opacity changes only the displayed blend.
3. **Given** an empty map or an explanation failure, **when** the result appears, **then** the target and outcome are identified and the verified classification stays visible. Only a failed explanation offers an explanation retry.
4. **Given** a completed analysis at a narrow width, **when** a user selects Original, Grad-CAM or Overlay with the keyboard, **then** the selector identifies the current view, proportions and alignment are preserved, and the explanation target remains accessible. Overlay opacity is available when the overlay is displayed and adjustable. Switching views issues no inference requests and preserves the scores and attribution values.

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

**Independent Test** Open Research with no active model. Check the summary with details collapsed, expand the detail sections using the keyboard, verify recorded values and sources, then exercise one failed research source in the existing test setup.

**Acceptance Scenarios**

1. **Given** the historical results, **when** Research opens with details collapsed, **then** the overview attributes the results to historical Run 3 and its five held-out folds. The summary metrics, visualizations, major limitations and both unfavorable comparisons are visible without expanding details.
2. **Given** an unfamiliar metric or a need for proof, **when** the reader uses a labeled disclosure control by keyboard, **then** the relevant numerical tables, methodology, context and sources become available. Metric definitions, scale or units, references and preferred direction are understandable where applicable.
3. **Given** one unavailable research source, **when** the dashboard loads, **then** it identifies the affected section, keeps independently available results readable and offers the existing retry.

### User Story 5 – Navigate and operate both pages accessibly (Priority: P1)

A user can complete the main demonstration with a keyboard or assistive technology and use either page on a narrow or wide display.

**Why this priority** Access is part of the primary journey on both pages.

**Independent Test** Combine automated accessibility checks with manual keyboard and screen-reader walks through both pages. Verify contrast, target size and reflow against applicable WCAG 2.2 AA criteria.

**Acceptance Scenarios**

1. **Given** keyboard-only use, **when** the user moves through the top navigation, image selection, gallery, Analyze, target controls, the narrow-screen view selector, opacity, dashboard disclosures and retry, **then** focus is visible, unobscured, follows a meaningful order and reaches each available action.
2. **Given** a screen reader, **when** the user selects a file or view, reads an image or chart, expands a section, or encounters processing, completion or failure, **then** form labels and instructions, meaningful descriptions, control names and states, and relevant announcements are available in context.
3. **Given** either page at a narrow or wide width, **when** the user uses the top bar, **then** LesionCAM branding and the Analysis and Research items remain accessible, the existing destinations open, and the current page is indicated visually and to assistive technology.
4. **Given** an in-flight analysis, explanation or research request, **when** a user navigates to the other page, **then** the outgoing page aborts its outstanding client requests, releases obsolete resources and prevents late responses from altering the destination or a fresh visit.

### Edge Cases

| Condition | Expected behavior |
| --- | --- |
| No selection, or several files dropped together | Require one image. A multi-file drop starts no analysis and explains how to select one file. |
| Unsupported, corrupt or over-limit image | Identify the problem and provide a way to select a valid image. Keep the existing format and resource limits. |
| Rapid clicks, drops or target changes during a request | Preserve the processing lock. Attempts do not queue new work or relabel results. |
| Stale image, model or target identity, or navigation during processing | Never associate obsolete data with the current view. Preserve recovery. When leaving a page, abort outstanding client requests, ignore late responses and release obsolete resources. |
| Initial explanation fails after classification, or attribution is empty | Keep verified scores. Clearly distinguish a failed map with retry from a valid map with no positive attribution. |
| Model, upload policy or gallery unavailable | Indicate the affected capability. Keep unaffected navigation, dashboard and available input paths usable. No prediction appears for an unavailable model. |
| Unavailable or invalid research source, or dashboard refresh failure | Identify the affected source, preserve independently verified sections and offer retry. Identify previously loaded values as such when applicable. |
| Narrow display or legend colors difficult to distinguish | Preserve labels and values. Use non-color cues and give dense tables or plots local scrolling where necessary. |

## Requirements

### Functional Requirements

- **FR-001** — Both existing pages MUST use a responsive top navigation bar with LesionCAM branding and keyboard-accessible **Analysis** and **Research** items at `/` and `/research`. Give both items accessible names and indicate the active page visually and programmatically. Both pages MUST share one light theme with light neutral backgrounds, distinguishable surfaces, readable typography, restrained accents and consistent spacing. Headings, buttons, form controls, cards, tables, charts, loading, errors and empty states MUST use a consistent visual hierarchy that distinguishes the primary action and current result. Prediction colors MUST NOT imply clinical safety or danger.
- **FR-002** — Analysis MUST provide drag-and-drop and conventional file browsing for a single JPEG or PNG. Both MUST use the same validation and preview behavior. Supported formats and effective upload limits MUST be visible before submission.
- **FR-003** — A prominent preview MUST support explicit replace, remove and Analyze actions. Removing or replacing an image MUST clear obsolete predictions and attribution and release obsolete image resources. Selecting any input MUST wait for explicit submission.
- **FR-004** — Preview, submission and explanation processing MUST identify the current operation. Preserve the existing processing locks, recovery and retry behavior. Errors MUST describe what failed and present the next available action. Model and image identities MUST remain verifiable, and stale results MUST never be shown as current. Navigation MUST preserve client request abortion, stale-response protection and resource cleanup.
- **FR-005** — Results MUST visibly distinguish the predicted class and active model. The three numeric scores MUST be labeled in MEL, SK, NV order and agree with the verified response at the established display precision or better. Visual indicators MUST match their numeric values and use a common scale without implying diagnostic certainty.
- **FR-006** — The original image, Grad-CAM and aligned overlay MUST appear side by side on wide displays. On narrow displays, an accessible, keyboard-operable selector MUST offer Original, Grad-CAM and Overlay and identify the selected view visually and to assistive technology. All views MUST preserve the original aspect ratio, raw-raster orientation and full-image alignment, including for non-square and orientation-tagged inputs. The independently accessible explanation target starts at the predicted class and remains selectable among MEL, SK and NV. Overlay opacity MUST be available when an adjustable overlay is displayed. Switching presentation views or adjusting opacity MUST change only the display, with no inference request or change to the scores or attribution values.
- **FR-007** — An empty attribution MUST identify its target and show no highlights. A failed explanation MUST identify the failure and allow manual retry without discarding verified classification or showing an older map as the current target.
- **FR-008** — The compact gallery MUST make all six existing examples easy to find while retaining dataset label, source, permission and fold relationship. Selection MUST follow the common preview and analysis workflow. Dataset labels and model predictions MUST remain separately identified.
- **FR-009** — Research MUST present the overview, classification, localization, faithfulness and cascading model-randomization sections in that order. Use progressive disclosure to present key findings, summary metrics and visualizations before detailed numerical tables, methods and supporting context. Detailed information MUST be available via clearly labeled, keyboard-operable disclosure controls with accessible expanded and collapsed states. The dashboard MUST identify historical Run 3, its five held-out folds and recorded sources, separate from the active reproduced checkpoint.
- **FR-010** — The dashboard MUST preserve every existing metric family, displayed value, class, fold, stage and reference comparison. This includes macro AUC, accuracy, balanced accuracy and per-class AUC and recall. Preserve energy-based pointing game and IoU with centered Gaussian references, deletion and insertion AUC and curves with random-order references, and Spearman correlation, SSIM and empty-map fraction by randomization stage. Keep the higher centered Gaussian IoU for every class, SK deletion AUC performing worse than random ordering, and major research limitations visible with all details collapsed. Application requests MUST continue to read recorded results.
- **FR-011** — Scientific displays MUST provide plain-language metric descriptions, scales or units, labeled visuals or tables, legends and preferred direction where applicable. Similarity and empty-map rates MUST be explained in the context of randomization. Provide a text or table equivalent for the key information conveyed by charts.
- **FR-012** — Apply the relevant WCAG 2.2 Level A and AA checks to the main journeys and shared components. All available actions MUST be operable with the keyboard, including the browsing alternative to dragging, navigation, replace, remove, gallery, Analyze, explanation targets, view selection, opacity, dashboard disclosures and retry. Focus MUST follow a logical order and be visible and unobscured. Provide accessible control names, states, form labels and instructions, meaningful image descriptions, readable chart equivalents, and screen-reader announcements for loading, errors and completion. Important information MUST have non-color cues. Verify with automated checks and manual keyboard and screen-reader checks. [WCAG 2.2](https://www.w3.org/TR/WCAG22/)
- **FR-013** — Apply the relevant WCAG 2.2 AA contrast, target-size and reflow criteria. Verify at least 4.5:1 for ordinary text and 3:1 for large text, and at least 3:1 against adjacent colors for required visual cues for controls, states and graphics, subject to the applicable WCAG exceptions. Pointer targets MUST meet the 24 × 24 CSS pixel minimum or a documented exception under criterion 2.5.8. At a width equivalent to 320 CSS pixels, both pages MUST retain information and functions without requiring two-dimensional scrolling, except within content that requires a two-dimensional layout for use or meaning. [Text contrast](https://www.w3.org/TR/WCAG22/#contrast-minimum) · [Non-text contrast](https://www.w3.org/TR/WCAG22/#non-text-contrast) · [Target size](https://www.w3.org/TR/WCAG22/#target-size-minimum) · [Reflow](https://www.w3.org/TR/WCAG22/#reflow)
- **FR-014** — Missing model, upload policy, gallery or research sources MUST produce a local, truthful unavailable state. Preserve independent functionality and retry behavior. Model unavailability permits preview when the policy is available, while an unavailable gallery leaves ordinary upload available under its existing prerequisites.
- **FR-015** — The interface MUST identify academic research use, the three-class scope and clinical limitations. It MUST explain Grad-CAM as positive attribution to the selected score. Scores MUST NOT be described as diagnostic probabilities. Heatmaps MUST NOT be described as segmentation or evidence of diagnostic correctness.
- **FR-016** — Preserve offline operation, in-memory image handling, privacy and cleanup, validated model replacement, and the previously verified scientific results. All assets needed at runtime MUST be local. Existing behavioral and real-artifact regression coverage MUST remain in place, with new interaction checks added for the redesign.

### Existing Constraints

- Retain the Flask backend, React with JavaScript, Vite, public OpenAPI contract, model and upload-policy configuration, and single-server offline demonstration. Preserve CPU and CUDA support and the verified upload limits.
- Preserve the selected checkpoint, model and image identity checks, class ordering, scores and predictions, scientific methodology, explanation targets, alignment, empty-map handling, historical datasets, gallery examples and provenance, and frozen verification tolerances.
- The single light theme is approved. Navy and teal are preferred provisional accents. Plan exact color tokens, typography, spacing, branding details and component styling. Consider additional frontend dependencies only during planning, with justification and approval.

### Out of Scope

- Model training, fine-tuning, optimization, new model architectures, explainability algorithms, and new or changed scientific evaluations. Model work is owned by a separate team member.
- Clinical diagnosis, authentication, databases, cloud deployment, upload history and patient records.
- Dark mode, theme switching, theme preference persistence and multiple visual themes.
- A permanent sidebar, additional application pages, route changes and backend redesign.

### Key Entities

- **Image selection** — The current uploaded or gallery image, its preview and source. It exists for the current interaction.
- **Analysis result** — The verified image identity, active model identity, predicted class and ordered scores.
- **Explanation view** — The selected target, attribution outcome and aligned visual comparison. The selected presentation view and overlay opacity are display settings independent of the explanation target and attribution.
- **Gallery example** — An authorized source image with a dataset label, provenance and model-relative fold membership.
- **Historical research section** — Recorded metrics, reference results, interpretation and independent availability for each evaluation family.

## Success Criteria

### Measurable Outcomes

- **SC-001** — In a walkthrough, browsing and dragging each produce a valid preview with zero inference before Analyze. Replace and remove clear obsolete results. One deliberate submission yields one classification or a clearly identified error.
- **SC-002** — For each verified fixture, the displayed prediction, model identity and all three scores agree with the existing response. The initial target and the three manually selected targets agree with the verified explanations. On an orientation-tagged, non-square fixture, original aspect ratio, raw-raster orientation and spatial alignment are preserved across the comparison. Switching views and changing opacity issue zero inference requests and leave the scores, target and attribution values unchanged. An empty map shows no highlights.
- **SC-003** — All six gallery examples remain discoverable with the same provenance. In the default-model fixture where the dataset label is MEL and the prediction is NV, each is clearly labeled in its own context.
- **SC-004** — With all detailed sections collapsed, verify visible summaries, visualizations, major limitations and both unfavorable comparisons. Mean macro AUC reads 0.8911 and mean balanced accuracy reads 73.73%. Expand and collapse each labeled detail section using the keyboard and verify its accessible state. Compare the revealed values in all four historical evaluation families with their committed sources at the existing display precision or better. Verify that source references and methodology remain available and that the displayed figures are attributed to historical Run 3.
- **SC-005** — Walk through both pages at 1440 × 900, 768 × 1024 and 390 × 844 CSS pixels. At each size verify direct entry and top-bar navigation to `/` and `/research`, accessible current-page indication, and operability without page-wide horizontal scrolling. All three comparison panels appear side by side at the wide desktop size. At 390 × 844, select each of the three labeled views using the keyboard, verify the selected state, change the explanation target and adjust opacity on an available overlay. Verify that both pages use the same light theme even when the operating system prefers a dark theme, that no theme-switching control is present and that colors carry no clinical safety or danger meaning.
- **SC-006** — Record automated accessibility results and manual keyboard and screen-reader results for the main journeys on both pages and shared controls. Verify logical focus order, visible and unobscured focus, no keyboard traps, control names and states, input labels and instructions, image descriptions, loading, error and completion announcements, and non-color cues. Verify accessible operation of the explanation selector and dashboard disclosures. Record measured contrast and target sizes against FR-013, with any applicable exceptions, and verify reflow at a width equivalent to 320 CSS pixels. These checks establish targeted verification. A full conformance claim requires a comprehensive assessment.
- **SC-007** — For invalid and over-limit images, blocked concurrent actions, stale identities, unavailable dependencies and failed or empty attributions, each tested outcome identifies the affected state and preserves unaffected data and applicable recovery actions. Navigate away during in-flight analysis, explanation and research requests and verify client request abortion, cleanup and rejection of delayed responses. No stale or fabricated result appears.
- **SC-008** — With external network access blocked, open both pages from the local demo server and complete a gallery or upload analysis, target change and research inspection. All assets required for those journeys load locally.
- **SC-009** — Preserve the intent and passing outcome of the existing behavioral and real-artifact suites for supported CPU and CUDA operation. Reverify image and class mapping, model replacement, numerical parity at frozen tolerances, gallery equivalence, research values, locking and cleanup. Add observable coverage for drag-and-drop, remove and accessibility behavior. Neither timing gains nor usability-study results are acceptance prerequisites.

## Assumptions

- The completed English-language application, authorized images, replayable failure cases, hardware and verification artifacts remain available to the team. The existing manual checklist supplies baseline scenarios for the redesign.
- The three viewport sizes are verification samples for a wide desktop, tablet and narrow mobile-width layout. The existing offline Windows demo browser is the primary verification environment. This feature does not require mobile deployment.
- Accessibility verification is targeted to the academic demonstration journeys and shared controls. A comprehensive conformance assessment is outside the approved verification scope.
