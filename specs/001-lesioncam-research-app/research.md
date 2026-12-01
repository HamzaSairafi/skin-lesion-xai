# Technical research and decisions

## Baseline and provenance

Use the working research package at baseline `77ef5b3`. The repository README describes an earlier proposal. The saved configs, notebooks and source establish the executed method. The Stage 1 Kaggle metadata requests a Tesla T4. The notebooks contain no saved runtime inventory. A new locked environment can support a traceable reproduction; equivalence to the original software environment is unverified.

**Reproduction decision.** Use the authorized ISIC 2017 labels, images and masks for all three official partitions, recorded pretrained torchvision ResNet50 IMAGENET1K_V2 initialization and the code recorded for the run. Reserve local disk for the archives (the downloader estimates about 13 GB), cache, weights and five outputs. Use a fresh ignored `outputs/reproductions/<run-id>/` and fresh cache. Start from `results/run3/config.json`; remap only machine-specific paths and record them. Do not silently resolve a resource problem by changing the recorded training settings.

1. Run the existing index/cache/split preparation in isolation before starting the first fold. Verify 2,750 unique ordered image IDs, 2,506 clusters and five outer test folds of 550. Compare IDs, labels, partition, dHash as text, native dimensions, cluster, cluster size and fold against the committed CSV. Local paths may differ. Verify regenerated validation and test IDs against the **ID and role columns only** in each historical predictions file, with training by complement. Confirm clusters are disjoint among the three roles. Save input and normalized assignment digests, counts and all differences. Stop for review on any scientific discrepancy.
2. Reuse `lesioncam.train` and `splits.fold_roles` with the verified assignments. Config includes seed 42 (+ fold for training and inner roles), hash distance 5, inner validation fraction 0.125, weighted cross-entropy, dropout 0.2, batch size 32, AdamW, warmup/cosine schedule, 40 epochs, configured CUDA AMP and unchanged training transforms. The stage-one notebook delegates to the package. A pre-existing cache or splits file can pass its ID-only reuse check, and a metrics file makes training skip that fold. Never seed reproduction with old outputs. For a retry, verify the run identity and completeness of every resumed fold or restart separately.
3. For each fold record its first epoch attaining the maximum eligible unrounded validation macro AUC (zero-based epoch ≥5, strict improvement, patience 12). Check saved epoch, fold, matching validation history and validation metrics. Reject missing, nonfinite or inconsistent candidates. Select the highest reproduced selection score among all five, breaking an exact tie by lowest fold number. Keep all five candidate records. The historical summary contains **test** values. Neither that file nor any test performance enters the selection.
4. Record repo SHA, dependency locks, Python, accelerator/driver, data identity, config and split hashes, five candidates, winner, checkpoint SHA-256 and method in the reproduction manifest. For a new compatibility profile record the version of the preprocessing and Grad-CAM behavior. Keep original historical artifacts immutable. Distribute the winner plus manifest by team-controlled offline copy or existing restricted team storage with redistribution permission. Verify the digest against a trusted team record before loading. No application-time download.

The planning check reran the split functions on committed dHashes and labels. Cluster IDs,
cluster sizes and outer fold assignments matched all 2,750 rows. Each inner split produced
1,925 training, 275 validation and 550 test images. The two held-out ID sets matched the
corresponding prediction-file roles in all five folds. The subsequent reproduction audited
fresh decoding and dHashes, trained all five folds and recorded the chosen checkpoint.
The Git blob SHA-256 for the historical splits
is `fc43fd5a6f1bf56a9be794c612f10fed380f8eab84ad681d7e772dc3a9f09e75`; compare
logical fields or canonical LF bytes because a Windows checkout can translate newlines.

## Runtime and dependency decisions

These are proposed compatible release lines for a fresh environment. Validate wheel and peer resolution, imports, machine/device execution and tests before freezing exact patches; save pip locks per CPU/CUDA platform and npm's package-lock. No dependency installation or training environment verification was performed here.

| Component | Proposed version and purpose |
| --- | --- |
| CPython and pip | 64-bit Python 3.12, venv and bundled pip. Independent of the planning host's Anaconda 3.14.6 base. |
| PyTorch and torchvision | 2.9.1 + 0.24.1 paired CPU or CUDA 12.8 wheels as appropriate. Required for model construction, transforms, training and gradients. Use identical builds for each same-device reference comparison. [Official wheel pairs](https://pytorch.org/get-started/previous-versions/#v291) |
| Pillow, NumPy, pandas | Candidates Pillow 12.x for decode/resizing, NumPy 2.x for the cache and numerical comparison, pandas 2.3.x for the existing data module and research tables. Lock interpolation behavior with fixtures. |
| Research-only packages | scikit-learn 1.7.x for historical metric code and matplotlib 3.10.x for offline plotting where invoked. Kaggle notebook execution uses its notebook runtime. No external Grad-CAM package. |
| Flask, Werkzeug | Flask 3.1.x for local HTTP handling, compatible Werkzeug 3.1.x for bounded multipart parsing. Explicitly lock both because stream behavior affects privacy. [Flask configuration](https://flask.palletsprojects.com/en/stable/config/) |
| Python testing | pytest 9.x for unit, Flask client, and artifact-dependent comparison tests. |
| Frontend | Node 24 LTS with bundled npm, matching React and React DOM 19.x. Vite 8.x for JSX/build and the local API proxy, React plugin 6.x for JSX integration/refresh. Browser Fetch, FormData, local component state and plain CSS cover two pages. [Node releases](https://nodejs.org/en/about/previous-releases) · [React versions](https://react.dev/versions) · [Vite 8](https://vite.dev/blog/announcing-vite8) |
| Frontend testing | Vitest 4.1.x for Vite-compatible tests, React Testing Library 16.x and its DOM 10.x peer for user-observable behavior, jsdom 27.x for DOM execution. Use native test spies on fetch. [Vitest 4.1](https://vitest.dev/blog/vitest-4-1) · [RTL peer requirements](https://github.com/testing-library/react-testing-library/blob/v16.3.0/package.json) |
| Contract and charts | OpenAPI 3.1.1 as a checked-in static contract, without generated clients or a runtime schema framework. Tables and a shared SVG line chart suffice for fixed series with accessible labels. Recharts adds a dependency for one chart shape. [OpenAPI specification](https://spec.openapis.org/oas/v3.1.1.html) |

Local evidence: the planning host exposed an RTX 5050 Laptop GPU (8,151 MiB), driver 617.14 and about 31.6 GiB visible system RAM. Its default Python includes Flask 3.1.3 and Werkzeug 3.1.6 but lacks the torch/torchvision pair. Node and npm were absent from PATH. Hardware identity alone establishes neither usable CUDA kernels nor demo memory headroom. Before locking, exercise a forward/backward pass on the intended hardware, also test CPU, and record exact builds. A CUDA runtime failure with CUDA reported available must be visible.

## Model restore and attribution

Use a process-local model loaded from trusted configuration at startup. Only its availability record fails if restore fails. Use CPU deserialization with explicit `weights_only=True` for the saved dictionary of tensors and primitive config/fold/epoch values. Validate schema, digest, declared profile, finite usable parameters, ordered classes, epoch and fold, build via `build_model` with `pretrained=False`, strictly load the state and validate the output head and target module before moving to device and calling `eval()`. A failed restricted load is an incompatibility; never fall back to unrestricted pickle. The offline `evaluate.load_fold_model` explicitly opts out of the restriction. Only its construction and evaluation semantics are appropriate for the application. [PyTorch serialization](https://docs.pytorch.org/docs/2.9/notes/serialization.html)

Reuse the second transform returned by `data.make_transforms`. Its input is a PIL image reconstructed from the uint8 cache. Adapt the RGB and full-image first resize from `data._process_one` in memory (PIL BILINEAR, 256 square, reducing_gap=3.0, uint8). The evaluation transform resizes the whole PIL image to 224 square, bilinear, converts to tensor and normalizes RGB by means (0.485, 0.456, 0.406) and standard deviations (0.229, 0.224, 0.225). No crop, augmentation or EXIF rotation occurs. Test the adapter against the independent cache path. The file/cache writer does not belong in upload handling.

Use the full-precision Stage 2 path for the reference forward and explanations. Stage 1 prediction can use CUDA autocast; its historical prediction CSV is not a same-checkpoint parity oracle. In eval mode compute softmax on float logits, choose first argmax in MEL/SK/NV order and validate finite outputs before attempting the explanation. Then call the existing GradCAM with gradients enabled for the selected class logit and `gc.target_layer` (ResNet-50 layer4). Never surround the CAM call with inference_mode. The method averages spatial gradients, weights activations, sums, applies ReLU and peak-normalizes. Zero peak yields zero map. Compare native-grid floats before visualization. For display, reuse `gc.upsample` at native (height,width), bilinear with align_corners=False and peak renormalization. Render a lossless colorized PNG with zero attribution transparent. Encode only at the presentation boundary.

One lock per loaded model covers **every** forward, including classification, from before installing a request-local hook until its removal. Use try/finally, call remove(), then discard the CAM object (it still holds _acts), graphs and intermediate tensors on every path. Return detached CPU data only. The local server handles one request at a time to bound simultaneous decodes. Guard the inference component independently so two direct callers cannot cross-contaminate maps. Use a supported profile table for architecture, transforms, target and classes. FR-04 names Run 3 specifically; FR-12 checks compatibility for every model. No blanket layer4 requirement applies to a future validated profile.

## Input handling decision and blocking evidence

Current evidence covers recorded dimensions, not compressed byte sizes. Maximum dimensions and area in splits.csv are 6,748 × 4,499 and 30,359,252 pixels (ISIC_0014923). Packed 3-channel RGB alone at that size is 91,077,756 bytes. Actual peak includes codec buffers, converted raster, CAM resize, coloring, PNG encoding/base64, browser and model. The repository has report figures but no source-image corpus or trained checkpoint. These figures are **not upload limits**.

### Gate U — measured upload policy

**Gate U passed on 2026-12-01** for sequential requests on the Windows 11 demonstration
machine with Edge 158.0.4370.45, an Intel Core 7 240H, 31.61 GiB physical RAM and a
43.11 GiB Windows commit limit. CUDA measurements used the RTX 5050 Laptop GPU with
8,151 MiB VRAM and driver 617.14. Both Python 3.12.16 environments used Flask 3.1.3,
Werkzeug 3.1.9, Pillow 12.3.0 and PyTorch 2.9.1 with device-matched builds.

All three ISIC 2017 image archives matched their full acquisition digests. The probe
inspected 2,750 JPEG headers and selected seven sources across size and aspect ratios,
including independently located maximum width, height, area and JPEG byte counts.
Seven unchanged JPEGs and their seven lossless RGB PNG conversions cover the authorized
samples. The largest original was 22,760,378 bytes and the largest registered conversion
was 46,746,581 bytes. All recorded originals were RGB with no EXIF orientation tag.
Controlled RGBA, grayscale and palette PNGs and one orientation-6 JPEG supplement them.
Edge applies the JPEG tag on decode. The harness omitted the EXIF segment from its
preview Blob while submitting the unchanged JPEG. It verified the raw-raster landmark
and full-resolution overlay dimensions in the browser.

The loopback probe ran the verified Fold 3 model in FP32 on each device. It used real
classification and Grad-CAM, then upsampled, colorized, encoded and transferred the
native map while Edge held the original preview. A controlled zero map followed a
real CAM call and rendered transparent. Each device ran 26 browser requests, with 21
accepted, including repeated maximum-size requests, and five rejected size boundaries.
Win32 memory samples use a 25 ms polling delay plus explicit phase checkpoints.
Edge totals sum private process memory across the measured instance and descendants.
NVIDIA system memory was sampled every 200 ms. Torch allocator peaks and backend
lifetime working-set peaks supplement the polling, which can miss transient allocations.

| Resource | CPU run | CUDA run |
| --- | ---: | ---: |
| Backend lifetime peak working set | 1.72 GiB | 2.09 GiB |
| Backend sampled peak private commit | 2.30 GiB | 3.94 GiB |
| Edge tree peak private working set | 1.30 GiB | 1.25 GiB |
| Edge tree peak private commit | 2.08 GiB | 2.04 GiB |
| Minimum available physical RAM | 8.05 GiB | 7.95 GiB |
| Peak system commit | 33.87 GiB | 35.58 GiB |
| Minimum remaining system commit | 9.23 GiB | 7.52 GiB |
| Peak overall GPU memory used | 2,837 MiB | 3,816 MiB |
| Minimum overall GPU memory free | 5,074 MiB | 4,095 MiB |

CUDA resident allocated and reserved memory were approximately 90 and 118 MiB.
Peak allocated memory by completion of the real CAM was approximately 236 MiB.
The complete path peaked at 688 MiB allocated and 858 MiB reserved. The decision
retains one additional observed whole-workload increase in physical availability
and commit, and another 858 MiB of CUDA reserve. Under that calculation the CUDA
run retained approximately 2.71 GiB of commit and 3,237 MiB of free VRAM beyond
the reserve. The evidence includes post-cleanup samples. The model and allocator
caches remained resident at that checkpoint.

| Inclusive limit | Chosen value | Evidence |
| --- | ---: | --- |
| `maxBytes` | 128,113,544 bytes | Actual encoded size of the seeded high-entropy RGBA PNG at the largest recorded raster. Both request shapes processed it fully and the file plus one byte was rejected. |
| `maxWidth` | 6,748 px | Maximum recorded native width, measured on the landscape stress fixture. A width of 6,749 px was rejected. |
| `maxHeight` | 6,748 px | Measured transposed raster with the same maximum area. A height of 6,749 px was rejected. |
| `maxPixels` | 30,359,252 pixels | Maximum recorded area, rendered at both 6,748 × 4,499 and 4,499 × 6,748. A 6,748 × 4,500 image fit both axes and was rejected before full decode. |
| `maxBodyBytes` | 128,114,887 bytes | Edge generated 931 bytes of Analyze overhead and 1,343 bytes of Explain overhead with the tested 255-character multibyte filename. The exact Explain envelope passed and one additional byte was rejected before parsing. |

The receiver counted actual part bytes and closed its in-memory streams on both outcomes.
Controlled parser tests covered absent and inaccurate part lengths and duplicate and
unexpected fields. Edge released its object URLs, bitmaps, file input and canvas after
each request. Results apply to the measured machine, Edge multipart encoding and the
single-request workflow. A larger transport envelope can be rejected even when its
image bytes meet the file limit. Dataset-wide geometry is covered by the scanned bounds.
PNG byte coverage was measured for registered conversions and the controlled stress
fixture. The probe does not establish bounds for every possible external image encoding.

The ignored policy is `outputs/config/upload-policy.json`. Raw samples, browser and
request records, and their digests are linked from `outputs/evidence/upload/report.json`.
The [reproduction procedure](../../tools/probes/README.md#reproduce-gate-u-evidence)
documents the exact commands. Application upload validation and preview enforcement
remain dependent implementation work.

Set Flask's request-wide MAX_CONTENT_LENGTH before reading input. Bound text fields and parts (analyze one file, explain a file plus the named fields in the contract). MAX_FORM_MEMORY_SIZE alone cannot cap file bytes. Override the Flask request's Werkzeug file-stream factory with a seekable bounded BytesIO whose writes check actual byte count before allocation. Respect the total-body limit for missing or inaccurate part lengths. Keep a request-owned list of allocated streams for cleanup even when multipart parsing raises before files become available. Reject duplicate/unknown fields, wrong media type and absent content. No default spool, raw request logging, saving files, debug dumps or file-backed proxy buffering. Use the local backend directly or Vite's streaming proxy and verify the entire path. [Werkzeug request streams](https://werkzeug.palletsprojects.com/en/stable/wrappers/#werkzeug.wrappers.Request._get_file_stream) · [Flask resource limits](https://flask.palletsprojects.com/en/stable/web-security/)

Pillow opens a restricted JPEG/PNG decoder lazily. Inspect content signature/format and width, height and area before raster allocation, treat decompression-bomb warnings/errors as rejection, verify then rewind/reopen and fully load the same bounded bytes to catch truncation. For supported content use the research decoder's initial raster, including initial frame. Preserve raw pixel orientation for preview and overlay. Close file streams, PIL objects and intermediate buffers on success, invalid input, decoder failures and CAM exceptions. Test temp directories and logs on each exit, including multipart data above the normal spool crossover. [Pillow Image API](https://pillow.readthedocs.io/en/stable/reference/Image.html)

## Reference fixtures and measurement decision

### Gate P — reference inference

The offline probe verified the Fold 3, epoch 23 activation against the trusted reproduction
manifest and restored the ResNet-50 weights in eval mode. Each set uses three distinct
non-square held-out ISIC 2017 sources from singleton clusters, one per ground-truth class.
For each class, rank by pixel area then image ID and take the smallest source for calibration
and the middle of the remaining differently sized sources for verification. Both sets retain
the original JPEG and a lossless PNG of the decoded RGB pixels for each source. The acquisition
record supplies the ISIC challenge CC0 basis. These fixtures exercise both encodings, all three
classes and different dimensions for every class. The selection used no model predictions.

The probe reused the research cache function, CachedImages evaluation transform, GradCAM and
native-resolution upsampler. Each device and set ran at batch size 1 in FP32 with autocast and
TF32 disabled, four intra-op threads and one inter-op thread. The probe captured one
process-cold run of the first fixture, then three warm runs for each of the six files. This
repetition checks observed stability across repeated calls and device pairs on this machine.
The controlled tests separately exercise an empty attribution map.

Calibration froze each numerical limit at four times its observed maximum to allow for
input-dependent FP32 operation order with this small fixture set. The independent verification
measurements began after the limits were written. Exact tensor, predicted class and index,
target order and empty status are separate conditions. Runtime evidence covers device and
model initialization, preprocessing, classification, per-target CAM and spatial upsampling,
and complete numerical inference. CUDA operations were synchronized for timing.

**Disposition on 2026-12-01. Gate P passed for the standalone reference.** Both sets passed
all five exact checks in all 103 same-device and cross-device pairs per set. The verification
residuals satisfied the frozen calibration limits.

| Maximum absolute residual | Calibration | Frozen limit | Independent verification |
| --- | ---: | ---: | ---: |
| Classification score | 1.728534698e-6 | 6.914138794e-6 | 3.188848495e-6 |
| Score unit sum | 5.753827281e-8 | 2.301530913e-7 | 4.703179002e-8 |
| Native-grid Grad-CAM | 2.512335777e-5 | 1.004934311e-4 | 1.144409180e-5 |
| Full-resolution Grad-CAM | 2.492964268e-5 | 9.971857071e-5 | 1.144409180e-5 |

The verification process-cold inference took 302 ms on CPU and 15,633 ms on CUDA for
the first target. Warm medians across 18 runs per device were 270 ms and 213 ms. The
first CUDA classification forward took about 15 seconds on both sets. Model loading took
213 ms on CPU and 267 ms on CUDA on verification. The warm MEL CAM medians were 64.09 ms
on CPU and 14.05 ms on CUDA. Upsampling the MEL map took a warm median of 31.91 ms on CPU
and 2.58 ms on CUDA. Evidence separates checkpoint and device setup from inference.
Measured preprocessing includes fixture digest verification and the research cache dHash.

This resolves the reference-data prerequisite for implementation. Application inference must
still be compared against these captures under the same precision policy.

See the [reproduction commands](../../tools/probes/README.md#reproduce-gate-p-evidence).
The ignored evidence under `outputs/evidence/parity/` includes the fixture registry,
per-device capture indexes and lossless arrays, pairwise comparison reports, frozen limits
and final disposition. Timings are for the standalone probe, with no latency or timeout
acceptance target.
