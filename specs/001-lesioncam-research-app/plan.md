# Implementation Plan: LesionCAM Research and Analysis Application

**Branch** `app-development` · **Date** 2026-11-28 · **Feature** [Approved specification](spec.md)

The feature pointer resolves to `specs/001-lesioncam-research-app`. HEAD at planning was
`756e484` (specification approval), descended from Run 3 at `77ef5b3`. The spec and checklist now reference that approval. The checklist has 16 reviewed items.

## Summary

Build a loopback-only Flask application with two React pages. The analysis page uses one
validated, reproduced model to classify an image and explain any of its three scores.
The dashboard serves historical files independently of inference. Ship one frontend build,
one backend process, and an identifiable local artifact. Two evidence gates remain open:
the upload envelope and same-checkpoint numerical parity. Neither prevents work on historical
results, the interface contract, or UI interactions with test-only fixtures.

## Technical Context

| Concern | Decision |
| --- | --- |
| Runtime | CPython 3.12 in a venv; pip with platform-specific torch wheels. Node 24 and npm for JavaScript development and build. Exact candidate lines, dependency purposes and locking checks are in [research.md](research.md). |
| Interface | JSON over local HTTP, multipart for image bytes. Flask serves the Vite build for a single-origin demonstration; development Vite proxies /api to the same backend. Bind both to loopback, disable Flask debug/reloader. No CORS dependency. |
| Rendering | React local state, Fetch and plain CSS. Use two URL paths, / and /research, with ordinary links and Flask/Vite entry-page fallback for these paths. API errors always remain API responses. |
| Storage and scale | Two pages, three labels, six sample assets, one active model. Read-only local research files, vetted gallery manifest and trusted checkpoint. In-memory request data and browser preview. |
| Quality | pytest plus Flask test client; Vitest, Testing Library and jsdom. Real-device and same-artifact verification required in addition to controlled tests. |
| Performance | Measure actual local inference with device and warmup conditions. No response-time threshold. One process and serialized model use fit an instructor demonstration. |

## Constitution Check

Initial review found the approved scope consistent with all ten principles. The post-design
review below records how each rule is satisfied and which evidence is still outstanding.

| Principle | Design check and acceptance evidence |
| --- | --- |
| I. Simplicity | One server and one UI; standard CSV/JSON readers, browser Fetch, static contract and simple charts. Every direct package has a purpose in research.md. |
| II. Research integrity | Reproduce the saved training config and assignments. Validation-only selection from five reproduced winners. Historical source labels, aggregation and unfavorable comparisons are mandatory. |
| III. Preservation and reuse | Use research training, model builder, evaluation transform, target selection and CAM directly. The first resize needs an in-memory adapter because the research path writes a cache. Compare it against that path. |
| IV. Separation | Offline training/evaluation never run on requests. Flask owns transport, inference owns tensors, React consumes public results only. |
| V. Model independence | One manifest selects checkpoint/profile at startup. Validated supported replacements preserve hashes/IDs semantics, three labels and API shapes; frontend need not know module names. Test a second compatible artifact. |
| VI. Reproducibility | Record all five selection records, original and effective config, verified splits, environment, digests and device. Gate P requires real same-checkpoint evidence. |
| VII. Quality | Fixtures cover success and failures independently per layer. Artifact-dependent tests and run evidence are required before acceptance. |
| VIII. Privacy and responsible AI | Gate U bounds memory. No spool or upload history. Verify cleanup and notices that scores lack clinical validation and maps only explain a selected score. |
| IX. Specification first | Q1–Q6 and FR-01–15 govern this design. Numeric decisions require recorded local evidence before dependent implementation. Scope deviations require team review. |
| X. Maintainability | Keep module boundaries narrow; root README and reproducible local instructions must follow verified setup, tests, provenance and execution paths. |

No constitutional waiver is needed. FR-04's layer4 and cache sizes refer to Run 3; FR-12
requires profile compatibility for a supported replacement. Both conditions can hold without
special-casing the frontend. Evidence gates are open engineering decisions. Any proposed change
to research assignments, methods or approved input coverage requires separate review.

## Project Structure

The feature documentation consists of this plan, [research decisions](research.md),
[entities and lifetimes](data-model.md), the [HTTP contract](contracts/openapi.json),
and the [quickstart and verification guide](quickstart.md).

Proposed source layout for implementation:

```text
lesioncam/  notebooks/  kaggle/  results/   existing research and historical outputs
backend/
  app.py                 Flask factory, routes, error mapping and built frontend
  images.py              bounded in-memory parsing and content validation
  inference.py           model/profile validation, preprocessing, prediction and CAM
  research.py            historical source readers and validation
  gallery.py             authorized manifest and sample lookup
  tests/                 core, Flask, artifact and parity tests
frontend/
  src/                   Analysis, ResearchDashboard, api.js, charts, plain CSS
  tests/                 user-level behavior and display regression tests
  package.json  package-lock.json  vite.config.js
gallery/manifest.json    permission and membership records; image bytes by authorized path
data/gallery/            local authorized originals (already under ignored data/)
outputs/models/          local checkpoint and associated manifest
outputs/reproductions/   distinct run records, weights and measured evidence
requirements*.txt        locked environment(s), test and offline research requirements
README.md                setup, acquisition, configuration, testing and research locations
```

Keep the existing Spec Kit tree. The proposed locations above describe future source files;
the linked planning artifacts are the deliverables of this step.

## Component behavior

**Analysis.** The Flask factory reads application settings independently of model initialization.
A missing manifest or failed model load leaves health, model status, gallery and historical
routes available. Load once per process, replace by editing trusted configuration and
restarting. Expose an actionable model error; UI manual retry can succeed after correction.
On each request consult the validated context, enforce image limits, classify under the
model lock, and capture the verified classification before attempting the default explanation.
Use the same guarded explanation routine for a new target. A failed explanation alone yields
an embedded error with the original classification; an explanation-only request reports
failure without touching client classification state. A valid empty map is a successful outcome.

**Presentation.** Preview the current File/Blob in browser memory. Enforce published size bounds
on selection; inspect dimensions before large rendering allocation. Present preview and PNG
at the same aspect ratio, full field and raw orientation. For EXIF-tagged inputs use a browser
decode that honors raw raster orientation (verify on the intended browser), or apply identical
display orientation to both layers. Test with asymmetric landmarks. Opacity controls CSS only.
Use visible English labels for full class names, model ID and scores. Explain the academic
purpose, three-class scope and Grad-CAM limitations on the analysis page. Label the gallery's
ground truth separately. When busy, lock all request-changing controls and show progress.
On failure restore controls, preserve unaffected results and allow manual retry. Clear old
results on replacement, check image/model/target identity before accepting a response,
abort or ignore stale responses on unmount and release object URLs, bitmaps and references.
Use no browser persistent storage, analytics, service-worker cache or upload logs.

**Research page.** Read the fixed local result paths fresh per GET for manual retry. Validate
each file independently for required columns, unique keys, finite/ranged values and complete
expected groups; cross-check the Run 3 configuration for classes and methods. A missing or
invalid metadata dependency invalidates only displays that use it. For a bad curve source,
keep a valid AUC table visible; a bad AUC table does not hide valid curves. Return safe
source-specific messages without placeholders for unavailable measures. Validate:

| Source | Display and interpretation |
| --- | --- |
| results/run3/summary.csv | Five held-out test rows and fold mean/SD. Macro AUC, accuracy, balanced accuracy and class-wise AUC/recall table. Historical means include 0.8911 macro AUC and 0.7373 balanced accuracy rounded. |
| summary_localisation.csv | Predicted-target maps grouped by ground-truth class. Compare mean energy and thresholded IoU (threshold 0.5) against their centered Gaussian references. Higher is better. All three class IoUs favor the center. |
| summary_faithfulness.csv and curves_mean.csv | Per-class deletion/insertion AUC tables and four labeled curves per class, including random order, with fraction perturbed on x and mean target score on y. Require the expected steps 0–100 for Run 3. Lower deletion and higher insertion favor the ordering. SK deletion is 0.3805 against random 0.2149. |
| summary_sanity.csv | For each class show fc → layer4 → layer3 → layer2 → layer1 → conv1, Spearman, SSIM and empty fraction. Explain cumulative randomization and learned-weight sensitivity. Similarity does not establish diagnostic correctness. |

The last three rows use `results/gradcam_run3/`. Localization and faithfulness summaries use
image means per class; their fold_std columns, if displayed, are deviations of fold means.
Distinguish cross-validation evidence from this session’s single checkpoint throughout.

**Gallery.** After selecting the active fold, choose two visually varied authorized examples per
class without consulting predictions. Prefer the held-out fold; document exceptions, source,
permission, identity, class, membership and relationship. Verify authorized bytes against their
recorded IDs and restrict file serving to manifest entries. Fetch the original into a Blob and
submit it exactly as an upload. After a supported model change recompute or mark the relationship
unknown. Dataset availability or the code dataset's license alone cannot establish sample rights.

## Task-generation review corrections

The public contract enforces three ordered positions for model classes, scores and dashboard
classification rows. Validate order again at the producer and consumer boundaries and test
invalid permutations. Gate U uses a standalone browser and multipart probe through native-size
PNG, Base64, response decoding and overlay rendering. Gate P uses the existing offline research
path with the reproduced winner. Neither probe imports the unfinished application.

For the two inference POSTs, enforce an exact configured loopback Host/port and, when supplied,
an exact approved loopback Origin (scheme, host, port) before reading multipart data or loading
pixels. Reject foreign, malformed and literal null origins. Direct local clients may omit Origin
with a valid Host. Ignore forwarded host headers. Use the production loopback origin and the
actual configured Vite loopback development origin. Vite must preserve the browser Origin and
forward a permitted Host. Return the contract's 403 invalid_request for either mismatch. This
small request check complements the loopback bind and requires no authentication or CORS package.
[Flask host guidance](https://flask.palletsprojects.com/en/stable/web-security/#host-header-validation)

## Sequencing and verification

1. **Independent preparation.** The contract, historical CSV readers/dashboard, UI state and failure tests, documentation outline and gallery record format can proceed with controlled test data. In parallel, prepare the isolated reproduction environment, obtain authorized research inputs, verify assignments, reproduce the five winners and distribute the selected artifact. No optimization or online research evaluation.
2. **Evidence before dependent work.** Resolve Gate U before implementing upload/preview bounds. Resolve Gate P before implementing dependent parity-sensitive inference and its numerical acceptance checks. Profile the research reference directly to collect evidence without relying on a completed application. Record the decisions in research.md; independent work can continue. Gallery membership depends on authorization and the winner.
3. **Integration and acceptance.** Wire the verified profile, in-memory decoding, Flask and React using the contract. Run the controlled and real-artifact suites, then the quickstart on the target machine. Record actual device, timings, tested artifact and outcomes; application development and verification precede any later optimization.

| Verification layer | Controlled automation | Real evidence required |
| --- | --- | --- |
| Core (US1, 2, 5) | Test first-resize geometry, exact label order, finite normalized scores, empty maps, target selection, malformed config, digest/head/shape/target mismatch, CPU/CUDA selection branches, cleanup on hook failure and overlapping direct calls. | Compare fresh research-cache tensors and full-precision reference scores/maps for identical authorized bytes and checkpoint, all targets, native and non-square aligned maps; exact class/target agreement. Load verified replacement via configuration and repeat the public journeys. |
| Flask (US1–5) | Test every contract status, model metadata/unavailability, valid JPEG/PNG, false filename, duplicates, missing fields, truncated content, exact and above file/width/height/pixel/body limits. Check no spool at creation or cleanup, no body in logs and no temp residue on parser/decode/model/CAM failures. Force partial successes, retry, model/image mismatch, research source corruption with independent sections intact. | Exercise the same multipart requests with the reproduced model and approved gallery bytes; verify the built app runs offline and the historical files stay intact. |
| React (US1–4) | Test both pages with controlled Fetch replies: upload and gallery previews, explicit submit, loading, locked controls, restored controls on every outcome, score order, target/opacity, empty/error, manual retry, replacement, repeated analysis, navigation and stale responses. Verify research values, curve references, limits and academic notices. | Verify native orientation/overlay alignment on tagged non-square fixtures in the target browser, and complete local demo and dashboard with checkpoint removed. |

Controlled weights/responses live only in tests and never serve as ordinary fallback predictions.
Tests that require the real artifact must be identified separately; an unavailable artifact
blocks acceptance even if all fixture tests pass.
