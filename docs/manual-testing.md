# LesionCAM manual testing

Use the [local startup instructions](../README.md#run-analysis-and-research-locally)
from the repository root. The URLs below use port 5001. Substitute the effective
port if you override it. Use authorized test images. The unchecked boxes are for
your own observations.

## Project-leader demonstration sequence

1. Start the compiled application. Show the active ResNet-50 Fold 3 model, its device, and selection by validation macro AUC.
2. Select gallery example `ISIC_0000004`. Point out the MEL dataset annotation, source, and held-out membership. The preview prepares the input and sends zero inference requests.
3. Click **Analyze**. Explain MEL, SK and NV model scores and show that the current prediction is NV even though the dataset label is MEL.
4. Compare **Original**, **Grad-CAM** and **Overlay**. Change the target, then adjust opacity. Explain that the target requests a new attribution while opacity and comparison views affect display only.
5. Open **Research**. Identify historical Run 3 and its five held-out folds. Explain the classification, localization, faithfulness, and randomization sections.
6. Highlight that the centered Gaussian has higher IoU for each class, and SK deletion AUC is worse than random ordering. Explain the academic scope, the difference between positive attribution and segmentation, and the limits of drawing conclusions from six selected examples.

## Startup and Analysis

- [ ] Start Flask using the intended CPU or CUDA interpreter. Check [health](http://127.0.0.1:5001/api/health) and [model readiness](http://127.0.0.1:5001/api/model). Expect `ready`, ResNet-50 Fold 3, zero-based epoch 23, the intended device, class order MEL/SK/NV, and validation macro AUC `0.9024071728930442`.
- [ ] Open [Analysis](http://127.0.0.1:5001/) and [Research](http://127.0.0.1:5001/research) directly. Follow both links in the top bar and check the current-page marker.
- [ ] Browse for `outputs/evidence/parity/fixtures/ISIC_0000166.jpg` and drop the paired `ISIC_0000166.png` or another authorized PNG. Check that format and limits are visible and both produce a correctly oriented preview. Inspect the Network panel to confirm zero inference on selection.
- [ ] Use **Replace image** and **Remove image**. Cancel one file-picker attempt. Confirm that cancellation retains the selection and that replacement or removal clears obsolete results.
- [ ] Click **Analyze** once and try a conflicting image or gallery action. Confirm that the page indicates processing and locks competing requests until it can accept them. Verify the prediction, ordered MEL/SK/NV scores, model identity and initial predicted-class target.
- [ ] At 1440 × 900, compare the original, map and overlay in three panels. At 390 × 844, select all three views in the comparison group. The view changes leave the current target, scores and request count unchanged.
- [ ] Change explanation targets among MEL, SK and NV. Expect one Explain request per target change and stable classification. If available, use the non-square orientation-tagged fixture to check landmarks and alignment. An empty result has no highlights, and a failed result offers a same-target retry with classification preserved.
- [ ] On a ready overlay, change opacity across its range. Check that opacity changes the blend without an inference request.

## Gallery

- [ ] Check all six cards, their source and permission, and their model-relative membership. The default Fold 3 checkpoint reports held-out test membership for these samples. Confirm that gallery selection alone only prepares a preview.
- [ ] Verify `ISIC_0000004` shows dataset MEL and Fold 3 prediction NV in different places. The initial explanation targets NV.
- [ ] Check the other five listed originals. MEL includes `ISIC_0000516`, SK includes `ISIC_0012143` and `ISIC_0014580`, and NV includes `ISIC_0000274` and `ISIC_0010851`.

## Research

- [ ] With all disclosures collapsed, identify historical Run 3 and its five held-out folds. Look for **0.8911** mean macro AUC, **76.62%** mean accuracy, and **73.73%** mean balanced accuracy. These describe the historical experiment.
- [ ] Open the classification, localization, faithfulness and model-randomization disclosures. Confirm the tables, per-class curve charts and equivalents, source references, methodology, and metric directions.
- [ ] Confirm that both unfavorable findings remain visible when details are closed. The centered Gaussian has higher IoU for each class, and SK deletion AUC is worse than random ordering.
- [ ] In an isolated test configuration with a missing model or a controlled independent source error, confirm unaffected historical sections remain usable. A failed refresh labels retained results, and a retry can recover. Use the recorded [verification procedure](../specs/002-lesioncam-ui-ux-redesign/quickstart.md#verify-the-built-ui-in-edge) for controlled states.

## Errors, offline behavior and cleanup

- [ ] Try an invalid image and an available authorized over-limit fixture such as `outputs/evidence/upload/boundaries/file-plus-one.png` or `width-plus-one.png`. Confirm rejection before inference and recovery with a valid upload. Check that a gallery error still allows eligible local uploads.
- [ ] Use the compiled Flask application and an isolated browser policy that blocks external traffic while allowing the loopback origin. Verify that both routes, gallery selection, Analyze, target change, opacity, and Research still work using local resources.
- [ ] In a controlled run with a request in flight, follow the app’s navigation and return. Confirm an abandoned Analysis result does not return, Research refetches appropriately, and a fresh visit is usable. Client cancellation and server completion are separate observations.
- [ ] Stop the foreground Flask server with **Ctrl+C**. Stop Vite separately if it was running. Restart Flask with the same configuration. Check that the same Fold 3 identity returns and a new Analysis visit contains no previous image.

## Accessibility walkthrough for later acceptance

This is a reusable guide. Actual T023 evidence belongs in the separate ignored
`outputs/verification/ui-redesign/accessibility-manual.md` worksheet. T023 is
deferred and UI-R05 remains open.

- [ ] Record build identity, Edge and screen-reader versions, viewport, zoom, and OS theme. Test both routes using Tab, Shift+Tab, Enter or Space, and native arrow-key controls.
- [ ] Check the skip link, accessible current-page state, logical unobscured focus, image-selection alternative, gallery preview focus, view selector at narrow widths, opacity and target controls, Research disclosures and local table scrolling.
- [ ] Observe actual spoken names, states, values, and status and error announcements with a screen reader. Record what was heard, focus destinations, delays, duplicate speech, and any missing observations. Use the worksheet to distinguish observations from expected outcomes.
- [ ] Retain the rendered contrast, target-size and 320 CSS px reflow evidence and rerun affected checks after a build change. Automated audits complement the manual checks.
