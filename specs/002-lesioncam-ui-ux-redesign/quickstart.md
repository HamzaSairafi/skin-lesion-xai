# UI/UX Redesign Validation Quickstart

This guide specifies verification for the approved redesign, to be performed during implementation and acceptance. The [baseline quickstart](../001-lesioncam-research-app/quickstart.md) remains authoritative for provisioning and reproducing the application. The [manual-testing checklist](../../docs/manual-testing.md) supplies the original end-to-end walkthrough.

## Prepare the existing baseline

Use PowerShell from the repository root on the Windows demonstration machine. Use the verified Python 3.12 CPU and CUDA environments, Node 24.22.3, npm 11.19.1, the tracked locks and the existing installed dependencies. Check Node and npm on PATH. If needed, use the verified bundled local Node directory for this terminal session.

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

## Build and run

After the redesign is implemented, use the resolved frontend lock. A clean install with npm.cmd --prefix frontend ci is appropriate in the implementation verification environment when confirming lock reproducibility. If the proposed axe-core development dependency is approved, verify it in that clean install and verify that the build does not import it. A working install is sufficient for the walkthrough.

```powershell
npm.cmd --prefix frontend run build
.\.venv-cuda\Scripts\python.exe -m backend
```

For CPU launch, use .\.venv-cpu\Scripts\python.exe -m backend instead. Open http://127.0.0.1:5001/ and http://127.0.0.1:5001/research in Microsoft Edge. Use the existing single-request loopback launcher. Verify the reported Fold 3 model and actual device, measured policy, and independent historical research route. For hot reload keep Flask running and use npm.cmd --prefix frontend run dev in a second terminal from the repository root. Use the Flask-hosted build for offline acceptance.

## Run regressions

Run controlled and real-artifact tests in both verified environments and preserve exit codes and counts. Verify that the artifact suites execute on the requested device.

```powershell
npm.cmd --prefix frontend test -- --run
$env:LESIONCAM_EXPECT_DEVICE = 'cpu'
.\.venv-cpu\Scripts\python.exe -m pytest backend/tests -m 'not artifact' -q
.\.venv-cpu\Scripts\python.exe -m pytest backend/tests -m artifact -q
$env:LESIONCAM_EXPECT_DEVICE = 'cuda'
.\.venv-cuda\Scripts\python.exe -m pytest backend/tests -m 'not artifact' -q
.\.venv-cuda\Scripts\python.exe -m pytest backend/tests -m artifact -q
Remove-Item Env:LESIONCAM_EXPECT_DEVICE
```

Use the authorized, hashed JPEG and PNG fixture pair, orientation-tagged non-square fixture, and existing Gate U at-limit and over-limit samples. Recheck frozen CPU/CUDA classification and map parity, all six gallery/upload pairs, and model replacement. Perform unavailable-model, policy, gallery and research-source checks with isolated configuration or copies. Restore and verify Fold 3 and the unchanged policy and gallery before finishing. Keep controlled backend failures in the test harness.

## Verify the built UI in Edge

Use an isolated browser profile and block external requests for the tested pages through a local interception harness or a non-loopback proxy block with loopback bypass. Record the configuration, observed request URLs, allowed local origins and blocked external requests. Load both pages directly and complete a real analysis, target change and research inspection while isolation is active. Use only local assets. The baseline Edge probes provide a precedent for local inspection and clean shutdown.

If approved, run the local axe-core script in Edge after rendering each representative UI state. The implementation may place a small browser harness at frontend/tests/browser/accessibility.mjs. Record the finalized invocation during implementation. Check idle, preview, processing, result, unavailable and partial-failure states, comparison selectors, and expanded/collapsed disclosures. Use valid rendered states and a controlled test harness for states that cannot reliably be reached with the live model.

Under manual testing, record Edge and screen-reader versions, for example Windows Narrator, the spoken labels and state changes, focus order and visibility, interaction outcomes, contrast measurements and target dimensions. Use Tab and Shift+Tab, Enter or Space to activate controls, and the appropriate arrow keys for the chosen selector and opacity controls. Verify that visible focus remains unobscured, status is announced without losing context, and color is never the only cue. Check 320 CSS px reflow, including an equivalent zoom setting, and document any WCAG exceptions for inherently two-dimensional data. Automated and manual checks together provide targeted evidence against [WCAG 2.2](https://www.w3.org/TR/WCAG22/).

| Criterion | Evidence to capture |
|---|---|
| SC-001 | Browse and drop yield previews, and replace/remove clear obsolete results. Record zero inference before Analyze, one deliberate submission, and a verified result or localized error |
| SC-002 | Match displayed prediction, model and ordered scores to the real responses. Exercise initial and all three requested CAM targets, non-square EXIF alignment, and empty maps. Count zero inference calls on view or opacity changes and compare unchanged attribution and classification |
| SC-003 | Identify all six unchanged gallery entries and their provenance. Verify that the MEL label and NV prediction for ISIC_0000004 remain independently visible with Fold 3 |
| SC-004 | With all disclosures collapsed, record visible limits, key visualizations, both unfavorable findings, 0.8911 macro AUC and 73.73% balanced accuracy. Open details by keyboard, verify accessible state, and compare each family and source reference with the historical files |
| SC-005 | Verify both direct routes and top navigation at 1440×900, 768×1024 and 390×844 CSS px, with no page-wide horizontal overflow. Check the wide triptych and the narrow selector, keyboard target control and opacity availability. Verify the one light theme under a system dark preference |
| SC-006 | Record the Edge scan, manual keyboard and screen-reader evidence, contrast, non-color cues, target sizes and 320 CSS px reflow. Record applicable exceptions or failures and the targeted verification scope |
| SC-007 | Walk through invalid and over-limit input, processing locks, stale identities, unavailable dependencies, failures, retries and empty attribution. Navigate away during analysis, explanation and research work. Verify abort or invalidation, resource release and no stale result |
| SC-008 | Record the compiled offline session, local asset requests, both pages, real analysis, target change and research inspection |
| SC-009 | Record both device regressions and added frontend behavioral and accessibility coverage. Include actual numerical residuals, gallery equivalence, replacement and restoration, policy identity and cleanup. Recheck the representative maximum-size path in the compiled UI on Edge and compare resource headroom with the existing Gate U evidence |

Save new reports under the ignored outputs/verification/ui-redesign/ directory. Record tested revision and build digests, environments, model/profile and fixture identities, frozen tolerance and policy digests, gallery identity, test outcomes and limitations. Keep baseline verification evidence intact. Keep uploaded-image bytes, local filenames and transient user-image identities out of reports, browser persistence and application logs. Record authorized fixture identifiers only where needed for reproducibility.
