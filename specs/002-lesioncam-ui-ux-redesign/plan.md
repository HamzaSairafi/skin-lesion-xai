# Implementation Plan: LesionCAM UI/UX Redesign

**Branch** `002-lesioncam-ui-ux-redesign` · **Planning date** 2026-12-02 · **Spec** [approved specification](spec.md)  
**Status** Approved by the project leader on 2026-12-02. Team specification approval was recorded on 2026-12-01. The [requirements-quality checklist](checklists/requirements.md) passes 16 of 16 checks.

## Technical Plan Approval

On 2026-12-02, the project leader approved the technical plan reviewed at commit `a0803bba611269a5453b9340253dbb84ea22d5d7`. Approval covers React with JavaScript and Vite, centralized plain CSS design tokens, native accessible controls, existing SVG scientific charts, unchanged Flask and public API, and existing page-local state ownership. The sole approved dependency addition is development-only `axe-core@4.13.0`, subject to clean npm installation and an isolated Microsoft Edge smoke check. Production dependencies remain unchanged. This approval authorizes task generation. Implementation is a separate stage.

## Summary

Modernize the two existing pages with shared light-theme CSS tokens and a small set of React presentations built from native controls. Keep Analysis as the owner of request and image state. Keep ResearchDashboard as the owner of the verified historical response. Display the same verified scientific information with responsive comparison views, accessible disclosures and explicit handling of empty, error and unavailable states. The existing Flask APIs and compiled loopback demo remain the integration boundary. This plan covers redesign. Scientific and model work stays with its assigned team member.

## Technical Context

| Area | Planned approach |
| --- | --- |
| Application | React 19.3.1 and React DOM 19.3.1, JavaScript and JSX, Vite 8.4.0, official React plugin 6.3.0, Node 24.22.3 and npm 11.19.1 from the verified local setup |
| Styling and visuals | Centralized plain CSS, system fonts, native controls and existing SVG chart approach. No new production dependency |
| Verification | Vitest 4.1.12, Testing Library React 16.3.3 and jsdom 27.4.0. Use approved axe-core 4.13.0 for development-only Edge scans, subject to a clean-install/browser smoke check during implementation. Keep existing pytest and real CPU/CUDA suites |
| Runtime | Two English-language pages, `/` and `/research`, served with built assets by the existing loopback Flask launcher. The current Vite proxy is available for development |
| State and storage | Page-local React state and current image resources in memory. Historical inputs and model artifacts retain their existing local read-only roles |
| Performance | Use existing measured limits and one active inference request. Record bundle sizes, requests and resource behavior against baseline, with no new latency or bundle quota. Presentation changes add zero inference requests |
| Constraints | Preserve class order, the canonical API, model/profile and policy identities, raw-raster alignment, frozen tolerances, gallery provenance and historical values. Run offline with local assets |

Evidence for the choices is in [research.md](research.md). The [existing OpenAPI contract](../001-lesioncam-research-app/contracts/openapi.json) remains canonical.

## Constitution Check

| Principle | Before research | After design and required verification |
| --- | --- | --- |
| I. Simplicity | Pass. Same pages and runtime | Pass. Use native controls and a small set of shared styles. The sole approved development-only dependency supports automated browser accessibility checks |
| II. Research integrity | Pass. Historical files and model baseline protected | Pass. Keep historical metrics and unfavorable findings visible. Recheck source values and distinguish the reproduced checkpoint from historical Run 3 |
| III. Existing code preservation | Pass. Reuse application workflow and chart source | Pass. Keep response validators, byte preparation, request guards and state owners. Extend current tests where presentation or interaction changes |
| IV. Separation of concerns | Pass. Frontend presentation feature | Pass. React consumes the existing public API. Flask, inference and scientific code remain unchanged. Any backend dependency identified later requires a documented reason and approval before implementation |
| V. Model independence | Pass. Model configuration remains independent of UI | Pass. Bind predictions to validated model and image identities. Exercise configured replacement and restore the selected winner after verification |
| VI. Reproducibility | Pass. Reference the verified environments and artifacts | Pass. Use locked installs, authorized fixtures, measured policy, frozen tolerances and the same checkpoint and CPU/CUDA environments for regression |
| VII. Testing and quality | Pass. Spec names measurable behaviors and preserves tests | Pass. Retain existing suites and add controlled interaction tests, real browser checks and targeted accessibility review. Record actual results and apply the acceptance criteria before completion |
| VIII. Privacy and responsible AI | Pass. Local processing and academic-use restrictions retained | Pass. Release preview resources and reject stale responses. Preserve notices and gallery permissions. Use neutral score and class colors and redact identifiers and upload data from diagnostics |
| IX. Specification-first | Pass. Complete scope, scenarios, criteria, tests and constraints approved and recorded in the spec | Pass. Separate plan review, later task generation and implementation. Track deviations and approval for scope changes |
| X. Documentation | Pass. Existing startup and reviewer walkthrough retained | Pass. Use the existing launcher and documented evidence. Update the manual walkthrough alongside implementation to cover the redesigned controls |

Planning compliance is satisfied. Actual implementation, artifact, browser and accessibility checks remain acceptance work.

## Project Structure

### Documentation (this feature)

- [plan.md](plan.md) records design, sequencing and the Constitution Check.
- [research.md](research.md) records alternatives, compatibility, contrast evidence and tradeoffs.
- [data-model.md](data-model.md) records page-local state, field constraints and transitions.
- [contracts/ui-journeys.md](contracts/ui-journeys.md) records the user-facing interface and unchanged protocol boundaries.
- [quickstart.md](quickstart.md) records commands and acceptance evidence.

### Source code (repository root)

| Existing or proposed location | Disposition and rationale |
| --- | --- |
| `frontend/src/Shell.jsx` | Refactor shared top header, current-page semantics, skip link and main-content target. Keep existing direct routes and page link navigation |
| `frontend/src/main.jsx`, new `frontend/src/theme.css` | Import shared tokens, typography, controls, layout and surface styles at the existing entry point |
| `frontend/src/Analysis.jsx` | Keep the connection, selection, request and URL lifecycles in the page. Centralize existing reset/release steps where browse, drop, replace and remove share work |
| `frontend/src/ImageSelection.jsx` and `frontend/src/ClassificationResult.jsx` | Extract two display-focused components as needed. Receive validated state and callbacks. Keep image bytes, identity checks and requests in Analysis |
| `frontend/src/Explanation.jsx`, `frontend/src/analysis.css` | Retain map decoding and add responsive figures, a presentation selector and display-only opacity. Keep geometry and scientific image bytes |
| `frontend/src/Gallery.jsx` | Refactor gallery layout and statuses. Preserve list fetch, authorized metadata, selection callback and stale-response checks |
| `frontend/src/ResearchDashboard.jsx`, `frontend/src/research.css` | Keep fetch, validator and independent section outcomes. Reorganize rendering using native disclosures, existing tables and curves. Extract local presentational chart components only where a repeated layout warrants it |
| `frontend/src/api.js`, `frontend/src/preview.js` | Retain API wrapper, validated bytes and orientation behavior |
| `frontend/tests/`, `backend/tests/` | Extend existing frontend behavior assertions and keep backend tests. Add a development-only Edge audit harness at `frontend/tests/browser/accessibility.mjs` with the approved development-only dependency after its installation and smoke checks |
| `frontend/package.json`, `frontend/package-lock.json` | Limit dependency changes to the approved dev-only axe-core integration. Preserve Vite and startup configuration |
| `backend/`, `lesioncam/`, `notebooks/`, `kaggle/`, `results/`, `gallery/manifest.json` | Preserve verified backend and research behavior, source data and sample provenance |

**Structure decision** Keep page owners and plain props. Native buttons, range inputs, radio controls and details elements use shared CSS. Use a small reusable status presentation only where Analysis and Research share a real pattern. Avoid a global store, router, mandatory hook extraction or generic layout framework.

## Visual Design

### Light theme

| Role | Design token or treatment |
| --- | --- |
| Canvas and surfaces | Canvas `#F8FAFC`, primary surface `#FFFFFF`, quiet surface `#E2E8F0` for labeled controls and neutral tracks. Borders `#CBD5E1` for decoration and `#64748B` where the boundary identifies a control |
| Text | Main `#0F172A`, supporting `#475569`, muted `#64748B` on canvas or white only. Use `#475569` on quiet surfaces. Use tabular numerals for scores and tables |
| Actions | Primary `#0F766E` with white text, hover `#115E59`, active `#134E4A`. Secondary outlined or text controls use navy text and the control border. Destructive **Remove image** has a text label and secondary emphasis. Disabled controls retain legible text and a distinct quiet surface |
| Focus and selection | `#1D4ED8` outline with a light gap and visible offset, keyboard focus kept in view. Selected page and view use text or underline/shape as well as color. Use normal document flow for the top bar |
| Status | Progress uses a brief operation label and optional reduced-motion-aware indicator. Errors use `#991B1B` on `#FEF2F2` with an actionable message. Success text may use `#115E59` on `#F0FDFA`. Empty and unavailable panels use text headings and the available next action |
| Scientific colors | Keep class bars a neutral common accent. Charts distinguish method and curve with labels, strokes and line patterns. Preserve the existing Grad-CAM PNG encoding and its attribution meaning |
| Typography | Local system UI stack, 16 px default at 1.5 line spacing, page headings 28–36 px, section headings 20–24 px, body 16 px, supporting labels at least 14 px where appropriate. Keep narrative runs near 65–75 characters |
| Spacing and surfaces | 4, 8, 12, 16, 24, 32 and 48 px spacing steps, 8 px controls and 12 px cards. Use light borders and modest separation. Provide a 44 px control target where practical, and apply the WCAG 24 × 24 CSS px minimum or documented exception during acceptance |
| Tables and charts | Meaningful captions, headers and labels. Keep bars based on the displayed data, with numeric equivalents. Dense scientific tables may have a labeled, focusable local scroller. Wrap paths, IDs and descriptions to prevent page-wide overflow |

[Contrast calculations](research.md#contrast-check) show the intended token pairs meet the selected thresholds. Verify actual rendered combinations, focus, resizing, states and chart marks in Edge before acceptance. No runtime external fonts, icons or scripts are needed.

### Responsive design

| Width | Layout and behavior |
| --- | --- |
| Narrow, below 48rem (768 CSS px at the default root size) | Header with wrapping branding and both visible links. Single-column upload, results and gallery cards. One explanation figure with a labeled Original, Grad-CAM, Overlay selector. Target control remains outside the figure. Tables scroll within their region if essential |
| Medium, 48rem to below 64rem | Header in one row when it fits. Two-column input and results or a stacked fallback when content needs space. Two or three gallery columns by available width. Keep the explanation selector and use two columns for small summary cards or charts where labels fit |
| Wide, 64rem (1024 CSS px) and above | Two-column analysis work area, original/map/overlay side by side, grouped gallery cards, multi-column research summaries, and full-width detailed tables. Limit page width to about 80rem and preserve readable prose |

Apply consistent CSS media queries to figure visibility, selector and opacity controls. A checked presentation value is retained through resizing without changing the target. Do not place keyboard focus in a collapsed or hidden control. Verify 1440 × 900, 768 × 1024 and 390 × 844, reflow at 320 CSS px equivalent, and widths immediately around each breakpoint. Keep uncropped native-raster geometry and use identical layer sizing and origin for the overlay.

### Analysis layout and interactions

```text
LesionCAM  ·  Academic research                       Analysis | Research
Image analysis               academic scope and supported input
┌ Choose and preview an image ─────────┐ ┌ Classification and active model ─┐
│ Drop one image or browse             │ │ Predicted class and status       │
│ JPEG/PNG and measured limits         │ │ MEL, SK, NV values and 0–1 bars   │
│ Preview with source and label        │ │ Model name, device, fold and ID  │
│ Replace · Remove · Analyze          │ │ Research interpretation notice   │
└──────────────────────────────────────┘ └───────────────────────────────────┘
Explanation target · MEL / SK / NV                           Overlay opacity
[Original] [Grad-CAM with target] [Aligned overlay]     wide
[Original | Grad-CAM | Overlay] → current figure         narrow and medium
Curated gallery · MEL / SK / NV · two examples per group · provenance
```

- **Select and prepare.** Browse remains the keyboard and single-pointer alternative to drag. Route a single dropped file through the same selection and `preparePreview` path as browsing. Reject a multi-file drop with a one-file instruction, leave the current selection explicitly identified and start no request. Reject unsupported, corrupt or oversized inputs with the available browse/replace action. Surface limits from `/api/health` and preserve the server-only multipart body limit. Gallery bytes still enter through the shared preview flow.
- **Preview and submit.** Cross-check source, show original aspect ratio and retain original file bytes for hashing and multipart submit. Replace invokes browse, and a canceled dialog leaves the selection intact. Remove clears current selection, stale results and status associated with it, revokes URLs and invalidates pending work. Lock request-changing controls during processing and guard callback entry points against fast repeated actions. Selection never submits.
- **Results.** Use a restrained visual emphasis for the prediction with an adjacent explicit label. Display ordered MEL, SK and NV scores with at least four decimal places and optional decorative bars using the same 0–1 scale. Preserve existing active model identity and device metadata. Keep scores and prediction separately labeled from gallery dataset labels. Distinguish upload policy, backend and model availability and expose the existing recovery action.
- **Explanations.** Show the selected target independently of the presentation view. Use native grouped radio controls for Original, Grad-CAM and Overlay on constrained widths. Original remains accessible during target processing, empty or failed attribution. Map and overlay views show the outcome for the current target when no valid image exists. Enable opacity only for an available, adjustable overlay in view and preserve the existing initial 55% value. Use the same validated map URL across views, with no reload or re-encoding driven by view selection or opacity. Retry a failed explanation for the same target while retaining classification.
- **Gallery.** Compact, labeled MEL, SK and NV groups retain each source, permission, dataset label, outer fold and verified relationship to the active model. Fetch the original sample only through the existing endpoint and prepare its preview on selection. Keep list/image retry behavior and ordinary uploads independent. Keep all six originals and the ISIC_0000004 MEL-to-NV demonstration.

### Research layout and interactions

```text
LesionCAM                                              Analysis | Research
Historical Run 3 overview · five held-out folds · source and scope
Major limitations and both unfavorable reference comparisons
Classification           mean score cards and per-class comparison
                         ▸ Detailed fold and class values
Localization             per-class Grad-CAM / centered IoU comparison
                         ▸ IoU and energy-based pointing game tables
Faithfulness             deletion/insertion curves and random references
                         ▸ AUC values and detailed curve readings
Cascading randomization  ordered stage comparison and interpretation
                         ▸ Per-class stage metrics
▸ Sources, methodology and supporting context
```

| Section | First view | Detailed view and interpretation |
| --- | --- | --- |
| Overview | Historical Run 3, five held-out test folds, major limitations, centered Gaussian IoU higher for every class and SK deletion AUC worse than random | Source files, evaluation methodology, train/validation selection context as currently documented, and grouping and aggregation notes. Make clear these are historical results |
| Classification | Mean macro AUC, accuracy and balanced accuracy, with readable per-class AUC and recall indicators or numeric summary | Five fold rows plus mean and standard deviation. Identify AUC scale and accuracy/recall proportions or percentages consistent with current precision |
| Localization | Paired horizontal IoU bars per class with labels for Grad-CAM and centered Gaussian | Preserve all exact displayed energy-based pointing game and IoU rows, class counts and references. Higher values indicate greater localization agreement |
| Faithfulness | Preserve the existing per-class SVG deletion and insertion curves, axes, perturbation fractions, score values and all four series including random references | Preserve all AUC rows and class counts. Provide curve data access with per-class tables in disclosure so the SVG is not the sole representation. Document why lower deletion AUC and higher insertion AUC favor the ordering |
| Cascading randomization | Ordered stage comparison, with metric labels and explanation of sensitivity to learned weights | Show all class/stage Spearman, SSIM and empty-map fractions with the existing population. Use separate labeled scales if plotting unlike metrics. Avoid suggesting that a single direction establishes clinical quality |

Use native keyboard-operable disclosures and meaningful summary labels. With all optional details collapsed, the overview and each available section remain interpretable. Apply each research source's independent present/error result to its matching section. Faithfulness AUC and curves retain independent availability inside one group. Keep the existing shared research request and retry. A page fetch failure may retain prior verified data only with the existing previously-loaded label. A partial or malformed source shows its own safe message. No new query or evaluation runs on expand or collapse. When a source supplying an unfavorable finding is unavailable, identify its unavailability and distinguish any provenance-backed historical context from currently available values.

## Behavioral Preservation

- **Identity and validation.** Preserve the original decoded raster vs uploaded byte distinction. Hash original image bytes, retain ordered normalized scores and exact model/image/target checks, and preserve structured errors. Keep browser validation and server enforcement at their current boundaries.
- **Independent state.** Keep verified classification during target changes and explanation retry. Previous maps never appear for a new target. Switching views and opacity changes presentation state only. For independently unavailable assets or research sections, keep valid sibling results and the existing recovery.
- **Lifecycle and privacy.** Maintain the existing request controller and generation guards across replacement, removal and navigation. Invalidate old work before resetting visible state, abort outgoing page requests, close decoded bitmaps and revoke only obsolete object URLs. Retain native document links and page ownership. Verify controlled React unmount separately from real Edge document departure and Back/Forward restoration. Apply minimal browser lifecycle handling if needed to abort outgoing client requests, invalidate generations and prevent obsolete results from being restored. Client cancellation alone provides no evidence of server inference interruption. Do not queue requests or persist upload bytes, IDs, history or maps. Feedback and audit logs must avoid private paths and submitted data.
- **Protected baseline.** Preserve existing backend and public contract, the selected checkpoint and verified replacement, image preprocessing, Grad-CAM algorithm and rendering bytes, measured upload-policy digest, frozen tolerance digest, curated manifest, and original research and verification records. Use a new ignored evidence destination for future redesign verification. Record source revisions, environment, fixture/model/policy/tolerance digests and actual test outcomes.

## Testing and Acceptance

| Layer | Planned evidence |
| --- | --- |
| Controlled UI | Retain the behavioral suites and update selectors to roles and accessible names where needed. Assert the same preview validator and bytes for browse/drop, including multiple files, invalid content, limits, replace and remove, explicit submit, processing lock and cancellation. Test target vs view separation, zero inference on view/opacity changes, empty/failure/retry, neutral ordered scores, authorized gallery workflow, dashboard disclosure and independent outcomes, and navigation cleanup. Verify focus and accessible names, and use browser checks for the real CSS |
| Backend and real artifacts | Keep existing contract, upload, privacy, aborted requests, stream/spool and failure isolation tests. Run controlled and artifact suites on CPU and CUDA with the existing staged checkpoints and verified fixtures. Check exact classes, targets, identities and raster geometry and numerical agreement against unchanged Gate P tolerances, inclusive Gate U boundaries, all gallery/upload pairs and historical values. Preserve the baseline readings and unfavorable comparisons |
| Built app and Edge | From the unchanged Flask launcher, build locally and exercise both direct routes with external requests blocked. Verify wide/narrow comparison, appearance, target switching, request counts, overlay geometry, asset locality, and layout/focus at the representative sizes and 320 CSS px reflow. Use offline local axe-core plus manual keyboard, screen reader, contrast, target-size, non-color and disclosure checks. Record rule IDs, scoped exceptions, remaining limitations and actual results |

The full [validation guide](quickstart.md) maps the walkthrough to SC-001–SC-009. Usability-study or performance-improvement outcomes are outside acceptance.

## Incremental Implementation Sequence

1. Add shared tokens, base typography, control and focus styles. Verify visual pairs and build without changing data or behavior.
2. Apply the shared top navigation and page shell. Verify routes, keyboard access and navigation cleanup.
3. Refactor the Analysis image-selection and classification presentation behind the existing request ownership. Verify browse/drop, validation, remove, replace and partial result behavior.
4. Update explanation comparison using the same map and request path. The Analysis reset guarantees should be stable before accepting the responsive selector changes.
5. Restyle the gallery after the shared selection contract is stable. Verify metadata, locks and gallery/upload equivalence.
6. Reorganize Research behind its existing validator and section states. This can proceed independently of Analysis after shared styles and shell stabilize.
7. Verify responsive and accessibility details on both pages, including dark OS preference, disclosures, notices and focus during transitions.
8. Run the full controlled, real-artifact and offline visual acceptance. Update the manual walkthrough using actual results and leave the selected Fold 3 configuration active.

Review each increment with controlled cases and the applicable visual checkpoint before integrated verification. The task list defines executable review boundaries and its After graph governs actual scheduling once implementation is authorized.

## Risks and Decisions for Review

- **Image allocations and alignment.** Hidden figures must not introduce additional source or map downloads, new bitmaps or durable buffers. Measure maximum-size analysis with the built app and compare the established Gate U reserves. Verify landmarks at narrow and wide widths.
- **Accessible hidden state.** Confirm focus stays usable through CSS breakpoints, blocked input, resize, selector changes and collapsible content. Browser layout and speech checks are required alongside the test DOM.
- **Research fidelity.** Preserve native numeric formatting and the independent AUC/curve outcomes. Check visible findings with disclosures collapsed and compare revealed rows to committed sources.
- **Tool approval and environment.** Validate lockfile resolution and local Edge execution before using the approved dev-only package for browser acceptance evidence. Record the manual screen reader and its version on the demo host. No unresolved product choice blocks this plan.
