# Application data model

Flask reads immutable local inputs and produces request-scoped results. React owns the current interaction. These entities require no database.

| Entity and ownership | Fields and validation | Relationship and lifetime |
| --- | --- | --- |
| Reproduction manifest · research | Run ID, source revision, environment, original and effective configs/hashes, data/split identity, five unique candidates for folds 0–4. Candidate has fold, eligible epoch, finite validation macro AUC and checkpoint digest. Winner follows the approved selection and tie rule. | Durable evidence, stored separately from historical runs. One winner identifies one checkpoint. |
| Model profile · inference | Architecture, dropout/head shape, declared ordered class IDs, cache and network sizes, RGB/resize/normalization recipe, target module, artifact path and SHA-256. Compare training metadata with the pinned supported recipe, including semantics absent from checkpoint config. | Selected by trusted local manifest. Current profile represents reproduced Run 3. A compatible change activates on process restart. |
| Active model · backend | Public modelId derived from checkpoint and validated profile digests, label, architecture, reproduced run, fold, epoch, validation macro AUC, three class IDs and device. Unavailable carries an error instead. | One per process. Hash paths never exposed. Health and historical data have independent lifetimes. |
| Image and input policy · request/UI | One verified JPEG/PNG, encoded bytes, native width and height, ephemeral imageId (SHA-256 of submitted bytes). Configured maxima for bytes, width, height and pixels are inclusive. | Uploaded file stays in request/browser memory. Never persist imageId or record it in logs. React retains the current File/Blob until replacement or page exit. |
| Classification · inference | modelId, imageId, ordered scores MEL/SK/NV, predicted class = first maximum. All scores finite, each in [0,1], unit sum under approved tolerance. | Immutable within the displayed analysis. Each later explanation must match both IDs. |
| Explanation · inference/UI | Target class, status ok/empty/error. An ok map is a native-raster-size PNG for presentation, derived from a finite normalized float map. Empty carries no highlighted image. Error carries a stable code and safe message. | One displayed target per classification. Browser opacity is presentation-only. Discard the previous map when switching. |
| Gallery example · curated content | Stable sample ID, source and source ID, authorization basis/attribution, ground-truth class, fold, relationship to the active checkpoint, image URL. Six unique entries, exactly two per class. | Image bytes are team-authorized static assets. Join fold membership to the current profile; use unknown when a replacement's membership is unverified. Dataset label never supplies a prediction. |
| Historical dashboard · offline results | Experiment ID run3, five test folds, named sections/series with finite numbers, class, aggregation, unit and reference as appropriate. Each independently parsed source is either verified or has an error. | Rows originate from the committed CSVs/configs. No dependency on model loading, gallery or current analysis. |

## Field references

The following keys name the constraints in the table above for task traceability. Names for
offline or client-side fields are logical references. The OpenAPI contract defines wire names
and nesting. Policy.maxBodyBytes bounds the complete multipart envelope on the server.

| Entity in the table | Field references |
| --- | --- |
| Reproduction | `Reproduction.runId`, `Reproduction.sourceRevision`, `Reproduction.environment`, `Reproduction.originalConfig`, `Reproduction.effectiveConfig`, `Reproduction.dataDigest`, `Reproduction.splitDigest`, `Reproduction.candidates`, `Reproduction.winner` |
| Candidate | `Candidate.fold`, `Candidate.epoch`, `Candidate.validationMacroAuc`, `Candidate.checkpointDigest` |
| Profile | `Profile.architecture`, `Profile.dropout`, `Profile.headShape`, `Profile.classes`, `Profile.cacheSize`, `Profile.imageSize`, `Profile.preprocessing`, `Profile.targetModule`, `Profile.artifactPath`, `Profile.artifactDigest` |
| Model | `Model.modelId`, `Model.label`, `Model.architecture`, `Model.runId`, `Model.fold`, `Model.epoch`, `Model.validationMacroAuc`, `Model.classes`, `Model.device`, `Model.error` |
| Image | `Image.format`, `Image.bytes`, `Image.width`, `Image.height`, `Image.imageId` |
| Policy | `Policy.maxBytes`, `Policy.maxWidth`, `Policy.maxHeight`, `Policy.maxPixels`, `Policy.maxBodyBytes` |
| Classification | `Classification.modelId`, `Classification.imageId`, `Classification.scores`, `Classification.predictedClass` |
| Explanation | `Explanation.target`, `Explanation.status`, `Explanation.width`, `Explanation.height`, `Explanation.map`, `Explanation.pngBase64`, `Explanation.error`, `Explanation.opacity` |
| Gallery | `Gallery.examples`, `Gallery.id`, `Gallery.source`, `Gallery.sourceId`, `Gallery.permission`, `Gallery.label`, `Gallery.fold`, `Gallery.relationship`, `Gallery.imageUrl` |
| Research | `Research.experiment`, `Research.foldCount`, `Research.sections`, `Research.status`, `Research.rows`, `Research.classId`, `Research.aggregation`, `Research.unit`, `Research.reference`, `Research.error` |

## Interaction states

Selecting an image clears the old analysis and creates a preview. Explicit Analyze moves ready → processing → classified, classified with explanation error, or failed. A classified result may have an empty map. A target request preserves the classification, locks changes, then stores only its matching target result or explanation error. Retrying the explanation resends the current image and IDs. A model identity mismatch invalidates use of the old classification for a new explanation and invites a fresh Analyze; do not combine two checkpoints. Every terminal state releases the processing lock. Navigation/unmount discards stale completions and releases resources. Dashboard retry rereads independent source results.
