# UI/UX Redesign Validation Quickstart

Use this guide to reproduce the compiled demonstration and review the redesign evidence. The [baseline quickstart](../001-lesioncam-research-app/quickstart.md) governs provisioning, authorized artifact staging and research reproduction. The [manual-testing guide](../../docs/manual-testing.md) includes the project-leader demonstration sequence.

## Prepare the existing baseline

Use standard-user PowerShell from the repository root. For a fresh machine, install the locked Python 3.12 CPU and/or CUDA environment using the [Feature 001 setup](../001-lesioncam-research-app/quickstart.md#prepare-the-machine), and stage the [verified demonstration files](../001-lesioncam-research-app/quickstart.md#stage-the-demonstration-files). Run `npm.cmd --prefix frontend ci` with Node 24 and npm to install the locked frontend dependencies. An existing verified installation can be reused.

```powershell
if (-not (Get-Command node.exe -ErrorAction SilentlyContinue)) {
    $env:Path = "$(Resolve-Path 'outputs/setup/node/node-v24.22.3-win-x64');$env:Path"
}
node.exe --version
npm.cmd --version
```

Keep an existing root .env. If absent, copy the tracked example. Check that the variables below point to the verified local artifacts. Shell values override .env values. Run from the root for consistent relative-path resolution. Keep the existing development proxy port aligned with Flask.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

```dotenv
LESIONCAM_PORT=5001
LESIONCAM_MODEL_MANIFEST=outputs/models/run3-reproduced/manifest.json
LESIONCAM_UPLOAD_POLICY=outputs/config/upload-policy.json
LESIONCAM_GALLERY_MANIFEST=gallery/manifest.json
```

Check the primary checkpoint and activation manifest, their trusted reproduction manifest, Gate P report and frozen tolerances, Gate U report and policy, the six registered gallery assets and their split provenance, and the committed historical results. For real-artifact tests also retain the Gate P fixture registry, fixture bytes and reference captures, replacement activation, and the authorized upload boundary fixtures. Use the baseline guide for any missing verified prerequisite. Keep datasets, weights and generated evidence in their existing ignored locations.

```powershell
$lesionPython = '.\.venv-cuda\Scripts\python.exe'
& $lesionPython -c "import sys, torch, torchvision; print(sys.version.split()[0], torch.__version__, torchvision.__version__, torch.cuda.is_available())"
& $lesionPython -c "from pathlib import Path; from backend.inference import validate_activation; from tools.run3_artifacts import digest; a,p,_,_=validate_activation(Path('outputs/models/run3-reproduced/manifest.json')); assert digest(p)==a['artifactDigest']; print(a['modelId'], a['profileDigest'], a['artifactDigest'])"
Get-FileHash -Algorithm SHA256 outputs/config/upload-policy.json
```

## Build and run

For exact build reproduction, put Node **24.22.3** and npm **11.19.1** first on PATH. On the prepared machine this is a workspace-local installation. A teammate can point PATH to an equivalent installation elsewhere. T020 used the pinned pair to compile the integrated application. T025 used the system pair, Node **24.19.0** and npm **11.17.0**, for resource verification against the already compiled Flask assets. The package lock and served bytes were unchanged. T026 reproduced the final assets with the pinned pair.

```powershell
$env:Path = "$(Resolve-Path 'outputs/setup/node/node-v24.22.3-win-x64');$env:Path"
Get-Command node.exe,npm.cmd
node.exe --version
npm.cmd --version
npm.cmd --prefix frontend run build
& .\.venv-cuda\Scripts\python.exe -m backend
```

Use `& .\.venv-cpu\Scripts\python.exe -m backend` for a CPU launch. Flask binds to loopback, serves one request at a time, and stays in the foreground until **Ctrl+C**. Check for a listener before choosing a port. For example, `Get-NetTCPConnection -LocalPort 5001 -State Listen -ErrorAction SilentlyContinue` reports a listener when present. Choose another available port with `LESIONCAM_PORT` if needed. The documentation smoke used port 5016 while keeping the normal configuration intact.

```powershell
$base = 'http://127.0.0.1:5001'
Invoke-RestMethod "$base/api/health"
Invoke-RestMethod "$base/api/model"
```

Open [Analysis](http://127.0.0.1:5001/) and [Research](http://127.0.0.1:5001/research) on the effective port. Confirm `ready`, ResNet-50, Fold 3, epoch 23, class order MEL/SK/NV, the expected CUDA or CPU device, and validation macro AUC `0.9024071728930442`. The selected model ID is `65a961d9c02c388b50c9229cd500beae825520d9dafd2dcad0c630f005b300c6`. The checkpoint SHA-256 is `a1fcaf35ee9dc7fa86fef63d6a16b9d6d92fac911379666afa7c5b096c10c73e`. Follow the [startup troubleshooting table](../../README.md#startup-troubleshooting) for unavailable dependencies or model activation.

### Development mode

Keep Flask running in terminal 1. From the root in terminal 2, run the following command. When overriding the port, use the same `LESIONCAM_PORT` in both terminals. Vite reads the common root `.env` by default.

```powershell
npm.cmd --prefix frontend run dev
```

Open [Analysis](http://127.0.0.1:5173/) or [Research](http://127.0.0.1:5173/research) on the Vite server for hot reload. Verify `http://127.0.0.1:5173/api/model` returns the intended backend. Stop both foreground processes individually. Use the Flask-hosted build for offline acceptance.

## Run regressions

Run controlled and real-artifact tests in both verified environments and preserve exit codes and counts. Verify that the artifact suites execute on the requested device.

```powershell
npm.cmd --prefix frontend test -- --run --maxWorkers=1
$env:LESIONCAM_EXPECT_DEVICE = 'cpu'
.\.venv-cpu\Scripts\python.exe -m pytest backend/tests -m 'not artifact' -q
.\.venv-cpu\Scripts\python.exe -m pytest backend/tests -m artifact -q
$env:LESIONCAM_EXPECT_DEVICE = 'cuda'
.\.venv-cuda\Scripts\python.exe -m pytest backend/tests -m 'not artifact' -q
.\.venv-cuda\Scripts\python.exe -m pytest backend/tests -m artifact -q
Remove-Item Env:LESIONCAM_EXPECT_DEVICE
```

Use the authorized, hashed JPEG and PNG fixture pair, orientation-tagged non-square fixture, and existing Gate U at-limit and over-limit samples. Recheck frozen CPU/CUDA classification and map parity, all six gallery/upload pairs, and model replacement. Perform unavailable-model, policy, gallery and research-source checks with isolated configuration or copies. Restore and verify Fold 3 and the unchanged policy and gallery before finishing. Keep controlled backend failures in the test harness.

If Windows denies access to pytest's default temp location, add a new writable `--basetemp` under the ignored evidence directory, for example `--basetemp outputs/verification/ui-redesign/local-pytest-run1`. Use different locations for separate runs when preserving evidence. The existing artifact report records the executed CPU/CUDA suites and frozen residuals.

## Verify the built UI in Edge

Use an isolated browser profile and block external requests for the tested pages through a local interception harness or a non-loopback proxy block with loopback bypass. Record the configuration, observed request URLs, allowed local origins and blocked external requests. Load both pages directly and complete a real analysis, target change and research inspection while isolation is active. Use only local assets. The baseline Edge probes provide a precedent for local inspection and clean shutdown.

With the compiled app running in Flask, run the development-only Edge harness from the repository root in a second PowerShell terminal. Match the origin to the Flask port.

```powershell
node.exe frontend/tests/browser/accessibility.mjs --origin http://127.0.0.1:5001 --route / --viewport 1440x900 --output local-audit-analysis.json
node.exe frontend/tests/browser/accessibility.mjs --origin http://127.0.0.1:5001 --route /research --viewport 390x844 --scheme dark --output local-audit-research.json
node.exe frontend/tests/browser/accessibility.mjs --help
```

The harness reads the installed axe script from disk, verifies the locally served build, and launches Edge with a temporary profile and a loopback debugger. A sandbox may require permission to launch Edge and create its temporary profile. Use `--edge` if Edge is installed at a different path. Reports are written to the ignored redesign evidence directory. Exit status reports harness execution. Check the separate rule outcome and review both violations and incomplete findings.

For T022, use `--state` with `--interactive` to prepare a stable rendered state in visible Edge, or import `runAudit` from a local test driver and use its `beforeNavigate` and `prepare` callbacks for controlled transient states. Assert the intended state before scanning it. Use authorized fixtures or controlled non-private cases. Check idle, preview, processing, result, unavailable and partial-failure states, comparison selectors, and expanded/collapsed disclosures. `--viewport` emulates CSS viewport dimensions. Record actual browser zoom, OS preference, and manual reflow separately during T023.

Under manual testing, record Edge and screen-reader versions, for example Windows Narrator, the spoken labels and state changes, focus order and visibility, interaction outcomes, contrast measurements and target dimensions. Use Tab and Shift+Tab, Enter or Space to activate controls, and the appropriate arrow keys for the chosen selector and opacity controls. Verify that visible focus remains unobscured, status is announced without losing context, and color is never the only cue. Check 320 CSS px reflow, including an equivalent zoom setting, and document any WCAG exceptions for inherently two-dimensional data. Automated and manual checks together provide targeted evidence against [WCAG 2.2](https://www.w3.org/TR/WCAG22/).

### Accessibility findings and final evidence

Review all applicable automated violations and manually disposition incomplete audit results. Record the rule, affected journey, observed outcome, and rationale for any applicable WCAG exception. Fix defects affecting approved requirements, rebuild, and rerun the affected automated, keyboard and actual screen-reader checks. Record the exact source revision and build identity for each result, and revalidate other affected evidence. Use superseded-build results for an affected criterion only when explicit evidence demonstrates equivalence for the check. A required unresolved defect or missing evidence leaves the task and criterion incomplete. Keep the claim limited to the targeted verification performed.

### Structured visual review

Review both pages at **1440 × 900**, **768 × 1024** and **390 × 844** CSS pixels in Edge. At each size open both routes directly, follow both top-bar links, and check branding and the visual and programmatic current-page state. Inspect typography hierarchy, spacing and alignment, surface consistency, primary actions, file input and preview, predicted class and ordered scores, active model information, explanation comparison and controls, gallery provenance, research summaries and charts, and progressive disclosure. Inspect representative loading, empty, failure and unavailable states, using controlled non-private states where necessary. Look for clipping, inaccessible or overlapping controls, and unintended page-wide overflow. Also check reflow and breakpoint-adjacent layouts as part of T022.

Capture applicable screenshots at these checkpoints and make them available for project-leader review.

| Checkpoint | Screenshot subjects |
|---|---|
| T006 Shared foundation | Both routes, shared top bar, current-page treatment and focus destination |
| T009 Analysis | Empty input, preview, classification and model information, processing and recoverable failure |
| T011 Grad-CAM | Wide comparison, narrow selector, target and opacity controls, empty and failed states |
| T015 Gallery | Grouped examples and provenance, selection preview and unavailable state |
| T018 Research | Overview and visible unfavorable findings, charts, expanded detail tables and a partial-source failure |
| T022/T024 Integrated | Both routes at all three representative sizes, responsive comparison, gallery and research states, including the verified offline workflow |

Use authorized fixtures or controlled non-private data exclusively. Write screenshots to ignored `outputs/verification/ui-redesign/screenshots/`. Label each capture with route, viewport, state, source revision, build identity and actual or controlled data provenance. This is qualitative design review against the approved requirements.

### Navigation lifecycle verification

The project leader authorized Batch 10 to execute T024 while detailed T023 observations are deferred. Keep T023 unchecked and UI-R05 open. Carry the outstanding keyboard and actual screen-reader evidence into final acceptance reconciliation, with the existing worksheet and earlier evidence preserved.

First exercise controlled React unmount and remount for delayed Analyze, Explain and Research replies. Observe request-controller abortion, generation invalidation, rejection of resumed work and page-owned cleanup. Check URL revocation and bitmap closure in the image journeys, including an outstanding decode when applicable.

Separately exercise the following in the compiled app in Edge using the **actual top-bar links**. Use controlled response delays where needed and release delayed responses after leaving the page.

| In-flight operation | Navigate away | Verify on return |
|---|---|---|
| Analyze | Follow Research from Analysis | Analysis has fresh selection and result state |
| Explain | Follow Research from Analysis during a target request | No old classification, target or map reappears |
| Research | Follow Analysis from Research while data is loading | Fresh Research request state; an obsolete response cannot populate it |

For each operation record observable client cancellation, invalidated pending generations, no destination update from late work and release of obsolete application-owned resources. Exercise the return link and browser Back and Forward, recording whether Edge restored a cached document. When restoration applies, verify fresh page state and no obsolete scientific results. Where restoration is unavailable, record that outcome and verify the browser lifecycle handling independently in controlled tests. Distinguish client cancellation from server execution. A canceled browser request alone provides no evidence that model computation stopped.

### SC-002 rendered-response matrix

T024 uses the verified Fold 3 model and the existing Gate P registry at `outputs/evidence/parity/fixtures.json`. Include all 12 applicable entries from the calibration and verification sets. Verify the registry and authorized fixture hashes against the existing evidence. Use the matrix to compare the built UI with the **corresponding live API responses**, and record one case per fixture in `outputs/verification/ui-redesign/rendered-responses.json`.

| Field | Required comparison per fixture |
|---|---|
| Fixture and model | Record authorized fixture ID and active model identity. Check the displayed model metadata against the active response and verify Analyze and Explain response identities against the current fixture and model |
| Classification | Record API and displayed prediction and all three API and displayed scores in MEL, SK, NV order. Compare at the established display precision or better |
| Explanations | Check the initial predicted-class target, then deliberately request MEL, SK and NV, including returning to the predicted class as needed. For each, record requested, response and displayed target, matching model/image identity, and ready, empty or failure state. Check that an old map cannot appear as the new target and that a valid empty state has no highlights |
| Geometry and display-only controls | Record native image and map geometry when a map is available. Check the orientation-tagged non-square landmark alignment case and verify view and opacity changes send zero inference requests and leave scores, target and attribution unchanged |

Log identity comparison outcomes without retaining transient upload identifiers or raw response payloads. A controlled empty or failure state supplements the live matrix where needed. Retain the six gallery/upload comparisons and the existing CPU/CUDA artifact suites. Those suites continue to own scientific numerical parity and the frozen tolerances.

| Criterion | Evidence to capture |
|---|---|
| SC-001 | Browse and drop yield previews, and replace/remove clear obsolete results. Record zero inference before Analyze, one deliberate submission, and a verified result or localized error |
| SC-002 | Complete the rendered-response matrix for every authorized registry fixture, with initial and all three requested CAM targets, matching identities, non-square EXIF alignment and empty attribution evidence. Record that view and opacity changes leave responses and values unchanged and trigger zero inference requests |
| SC-003 | Identify all six unchanged gallery entries and their provenance. Verify that the MEL label and NV prediction for ISIC_0000004 remain independently visible with Fold 3 |
| SC-004 | With all disclosures collapsed, record visible limits, key visualizations, both unfavorable findings, 0.8911 macro AUC and 73.73% balanced accuracy. Open details by keyboard, verify accessible state, and compare each family and source reference with the historical files |
| SC-005 | Use the structured visual review and screenshots for both direct routes and both top-bar destinations at each representative viewport, with active-page semantics and no page-wide horizontal overflow. Check the wide triptych. At 390 × 844, select each labeled view by keyboard, check its selected state, change the target and adjust opacity on an available overlay. With a system dark preference, verify both pages retain one light theme, offer no theme switch and use no clinical safety or danger cues |
| SC-006 | Record the Edge scan, manual keyboard and screen-reader evidence, contrast, non-color cues, target sizes and 320 CSS px reflow. Record applicable exceptions or failures and the targeted verification scope |
| SC-007 | Walk through invalid and over-limit input, processing locks, stale identities, unavailable dependencies, failures, retries and empty attribution. Run controlled unmount and actual Edge document navigation during Analyze, Explain and Research. Verify client cancellation, generation invalidation, resource release, late-result rejection and fresh state on return, including Back/Forward |
| SC-008 | Record the compiled offline session, local asset requests, both pages, real analysis, target change and research inspection |
| SC-009 | Record both device regressions and added frontend behavioral and accessibility coverage. Include actual numerical residuals, gallery equivalence, replacement and restoration, policy identity and cleanup. Recheck the representative maximum-size path in the compiled UI on Edge and compare resource headroom with the existing Gate U evidence |

Save new reports under the ignored outputs/verification/ui-redesign/ directory. Record tested revision and build digests, environments, model/profile and fixture identities, frozen tolerance and policy digests, gallery identity, test outcomes and limitations. Keep baseline verification evidence intact. Keep uploaded-image bytes, local filenames and transient user-image identities out of reports, browser persistence and application logs. Record authorized fixture identifiers only where needed for reproducibility.

## Demonstration evidence and remaining acceptance

Look under `outputs/verification/ui-redesign/` on the verification machine or in the team's authorized evidence copy.

| Verification | Evidence |
| --- | --- |
| Build and installation | `frontend.json`, `t026-toolchain.json`, `t026-documentation.json` |
| Scientific parity and replacement | `artifacts.json`, `rendered-responses.json` |
| Historical fidelity | `research-values.json` and the final-build reconciliation in `accessibility-verification.json` |
| Offline compiled app | `offline-edge.json` and `screenshots/offline/` |
| Gate U headroom and cleanup | `resources.json` and its linked Windows, Edge and CUDA samples |
| Targeted accessibility | `accessibility-edge.json`, `accessibility-verification.json`, and the deferred `accessibility-manual.md` |
| Final reconciliation | `acceptance.md` and `results.json` |

The verified build digest is `c075eec31bce21660f783760ecd13065a8924c50ab97e2cce7380faa94ea1e25`. Offline checks used browser-scoped blocking with loopback retained. Gate U reported three representative maximum-size cycles. Its polling can miss short peaks and WDDM did not expose per-process VRAM totals. These results describe the tested machine and workload.

The application is ready for an academic demonstration. The scheduling deferral leaves T023 and UI-R05 open. The detailed manual keyboard and actual screen-reader observations remain required for T027 and full specification acceptance.
