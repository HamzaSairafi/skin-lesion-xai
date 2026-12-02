# UI Journey Contracts

**Feature** 002-lesioncam-ui-ux-redesign  
**Canonical protocol** [Baseline OpenAPI](../../001-lesioncam-research-app/contracts/openapi.json)

The two existing pages use the same-origin client and the existing payloads, status codes, error envelopes, multipart fields and asset paths. See the [approved specification](../spec.md) and [presentation state model](../data-model.md). This document describes what the interface renders and how it responds to user actions.

| Surface | Existing requests | Observable behavior |
|---|---|---|
| Shared top navigation | Direct GET / or /research | LesionCAM branding, Analysis and Research links, and current-page state via visible styling and aria-current. Navigation aborts or invalidates obsolete client work and releases resources owned by the departed page |
| Connection and model | GET /api/health, GET /api/model | Show actual policy availability and checks, active model identity and device, and actionable unavailable states. A connection or policy failure leaves unrelated content readable |
| Image selection | None for browse, drop, replace or remove | Use one selection and validation flow. Inspect content and limits before preview as already implemented. Replace or remove clears obsolete results and releases their resources. The preview uses the raw-raster coordinate system. Keep the submitted bytes unchanged |
| Analyze | POST /api/analyze with image | Explicit submission uses the existing fixed transport filename. Preserve the verified model/image binding, first-argmax prediction and MEL, SK, NV scores. Initial explanation targets the prediction. A failed initial explanation leaves the verified classification displayed and exposes explanation retry |
| Change explanation target | POST /api/explain with image, modelId, imageId and target | Send the same image bytes and the verified identities. A new target invalidates the previous displayed map. Confirm the returned identities, target and PNG geometry before display. Empty maps show an explicit no-highlights state. Stale identities require a fresh analysis. Retry uses the current target and image |
| Change explanation view or opacity | None | Wide screens show Original, Grad-CAM and Overlay side by side. On narrower screens a named keyboard-operable selector indicates the current view and keeps target selection available. Opacity is available for the overlay and affects presentation only. View and opacity changes leave target, scores and attribution unchanged |
| Gallery | GET /api/gallery, GET /api/gallery/{id}/image | Keep the six examples and their dataset labels, source, permission, fold and model-relative relationship. Selecting an example prepares a preview using its original bytes and the common selection flow. Analyze still requires an explicit action. Gallery failure and retry remain local |
| Research | GET /api/research | Render verified historical sections independently. Keep summaries, visualizations, major limitations and unfavorable findings visible with details collapsed. Named disclosures expose the complete tables and methodology by keyboard. A failed refresh labels retained results as previously loaded. Disclosure changes require no request |

Image selection, Analyze and target changes respect the existing shared processing locks, including gallery interaction during analysis or explanation. Announce meaningful processing, success and failure transitions with accessible text. On cancellation, replacement and unmount, discard stale results and release owned object URLs and bitmaps. Client-side cancellation and response rejection preserve the existing server cleanup semantics.

Use academic language throughout. Model scores and dataset labels have distinct purposes. Grad-CAM shows positive attribution to a selected class score, and the overlay uses the same native aspect ratio and alignment as the original. Preserve distinct empty, failed and unavailable states. Keep the historical experiment separate from the reproduced model identity.
