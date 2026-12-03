# Frontend State Model

The redesign keeps page-local state. The [baseline data model](../001-lesioncam-research-app/data-model.md) and [OpenAPI contract](../001-lesioncam-research-app/contracts/openapi.json) define wire values and validation. The UI consumes verified results and stores only current interaction state. These descriptions define frontend fields for subsequent task citations.

## Entities and fields

| Entity.field | Constraints and ownership |
| --- | --- |
| `PageNavigation.path` | `/` or `/research` as already used by Shell. Derive the current-page indicator from the route. Neither page persists state for the other |
| `ConnectionState.model` | Current verified model payload, or unavailable. Preserve label, architecture, run identifier, fold, epoch, validation AUC, model ID, class order and reported device. Validate before enabling Analyze |
| `ConnectionState.uploadLimits` | Current positive integer fields maxBytes, maxWidth, maxHeight and maxPixels validated from health, or unavailable. Limits are inclusive. The body maximum remains server-side |
| `ImageSelection.source` | One local upload, or one verified gallery sample with a distinct dataset label. The same preview path serves both; use the original bytes |
| `ImageSelection.file` | One admitted JPEG/PNG File or Blob with unchanged original bytes. Page memory only. Never derive the transport payload from the preview Blob |
| `ImageSelection.previewUrl` | Current object URL for the prepared preview. Revoke it on replacement, removal, decode failure, release or page exit |
| `ImageSelection.raster` | Positive native dimensions, accepted format and preserved raw orientation from verified preparation. The attribution must match these dimensions |
| `AnalysisResult.identity` | Model ID from verified metadata and a transient image ID from the original bytes. Exact response match to current submission and selected identity required |
| `AnalysisResult.scores` | Exactly three ordered MEL, SK and NV finite model scores on the existing softmax scale, each in [0,1]. Presentation calls them model scores. Preserve existing normalization check and wire format |
| `AnalysisResult.predictedClass` | The current verified prediction. It agrees with the first highest verified score in research order. Initial explanation target is this class |
| `ExplanationResult.target` | One of MEL, SK and NV. Independent of visual view selection. Keep verified classification while the target or current explanation changes |
| `ExplanationResult.state` | Client processing, verified available map, valid empty or failure. Do not render an obsolete map for a new target. Only failure offers same-target retry |
| `ExplanationResult.mapUrl` | One current validated native-size PNG object URL for a ready map. Original map bytes retained in current memory only. Close temporary bitmap after checking geometry. Revoke replaced or obsolete URL |
| `ExplanationPresentation.view` | Original, Grad-CAM or Overlay. Default Original when a new explanation session mounts. Narrow and medium show the selected figure, while wide shows all three. Target requests do not set this field |
| `ExplanationPresentation.opacity` | 0–100, initially 55. Affects only the displayed overlay blend. Applicable to an available adjustable overlay. View changes preserve it within the same session |
| `RequestLifecycle.generation` | Increment or invalidate before discarding previous selection/requests. Only the matching active generation can commit UI results |
| `RequestLifecycle.operation` | Idle or an active operation for preparation, gallery fetch, analysis or explanation. Preserve existing processing locks and request controller ownership. No deferred submission queue |
| `GalleryExample.provenance` | Fixed source, source identifier, permission, dataset class, fold relationship and registered image URL validated by the existing boundaries. Six current examples, two per class. Dataset label never determines model result |
| `ResearchSection.outcome` | Verified available rows or source error per existing response section. Research fetch progress and stale/previously loaded status are presentation state. AUC and curves remain independent |
| `ResearchDisclosure.expanded` | UI-only native open state for a labeled detail group. Default collapsed for optional details. No inferred values, data changes, API requests or persistent preferences |

## Transitions

| Event | State and resource behavior |
| --- | --- |
| Browse or drop a single candidate, or choose a gallery sample | Run admission/preview preparation before committing. Guard against busy operations. Clear obsolete image, map and result on replacement. Canceled browse and rejected multi-file drop keep the prior current selection identified |
| Remove image | Block during processing under the existing request-changing lock. Invalidate the old selection generation, clear old results and errors, revoke its URLs and return to the no-selection state. Put keyboard focus on a meaningful selection control if the focused control disappears |
| Submit Analyze | Explicit action with available model, policy and image only. Capture original bytes and identity, lock inputs and invoke the baseline analysis request. Accept only a response for the current active operation |
| Choose or retry an explanation target | Update only explanation processing and its outcome. Retain the verified classification. Retry the current failed target. An identity conflict uses existing model refresh behavior and requires fresh analysis |
| Choose a view or change opacity | Update presentation state only. No application API call, target mutation, scientific data changes or creation of another map URL |
| Read, disclose or retry research | Read the independent validated outcomes. Disclosure reveals detail only. Retry repeats the existing research fetch. Prior verified values retained on a fetch failure are labeled as previously loaded |
| Navigate away | On React unmount and native document departure, abort page-owned client requests, invalidate pending generations and release owned URLs/bitmaps. Late completions may release their own transient resources but cannot update the destination or a new visit. On Back/Forward restoration, discard obsolete interaction state and begin a fresh visit where needed |

Configuration, measurements, artifacts, results, scores, attribution values and user uploads remain bounded by the established verified runtime and privacy policy. No new persistent entity or wire field is required.
