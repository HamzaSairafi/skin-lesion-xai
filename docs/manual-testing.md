# LesionCAM manual testing

Use the [local startup instructions](../README.md#run-analysis-and-research-locally)
from the repository root. The URLs below use port 5001. Substitute the port in
your root `.env` or PowerShell override if you start on a different port.
Use authorized test images and leave the checkboxes for your own results.

## Startup and analysis

- [ ] Start Flask with the selected CPU or CUDA interpreter. — Startup prints a loopback URL. The server runs in the foreground.
- [ ] Open `http://127.0.0.1:5001/` and navigate to Research. Also open `http://127.0.0.1:5001/research` directly. — Both pages load, and the navigation links work in both directions.
- [ ] Open `http://127.0.0.1:5001/api/model` and compare it with the Active model panel. — Status is ready, the model is ResNet-50 Fold 3, epoch 23, and the device matches the interpreter. The validation macro AUC is `0.9024071728930442`.
- [ ] Choose `outputs/evidence/parity/fixtures/ISIC_0000166.jpg` or another authorized JPEG. Wait before pressing Analyze. — An original-image preview appears. Classification starts only after Analyze.
- [ ] Click Analyze and try to change the image or pick a gallery entry while it runs. — Processing is shown. Request-changing controls are disabled and return when processing finishes.
- [ ] Check the result. — The predicted class appears with three scores ordered MEL, SK, NV. The initial Grad-CAM targets the prediction. The page identifies the model as a research demonstration.
- [ ] Choose MEL, SK, and NV in turn. — The displayed target changes. The classification and scores remain fixed. The map aligns with the original. A valid empty map displays a message with no highlights.
- [ ] Move Overlay opacity on a nonempty map. — Only the visual blend changes. With the browser Network panel open, moving the slider adds no `/api/analyze` or `/api/explain` request.
- [ ] Choose `outputs/evidence/parity/fixtures/ISIC_0000166.png` or another authorized PNG. Preview and analyze it, then analyze another image. — PNG and JPEG both work. Selecting a new image clears obsolete results. Each completed result belongs to its selected image.

## Gallery

Select each sample, check its preview and provenance, then click Analyze.
Check the dataset label separately from the prediction. All six should show
outer fold 3 and held-out test membership with the default model.

- [ ] `ISIC_0000004` — Dataset label **MEL**. Fold 3 predicts **NV**, so the initial explanation targets NV. Both labels remain visible in their own contexts.
- [ ] `ISIC_0000516` — Dataset label MEL and a real result after explicit submission.
- [ ] `ISIC_0012143` — Dataset label SK and a real result after explicit submission.
- [ ] `ISIC_0014580` — Dataset label SK and a real result after explicit submission.
- [ ] `ISIC_0000274` — Dataset label NV and a real result after explicit submission.
- [ ] `ISIC_0010851` — Dataset label NV and a real result after explicit submission.

## Errors, research and restart

- [ ] Try a small text file renamed to `.jpg`. Then choose a valid JPEG. — The invalid file shows an intelligible error and no prediction. You can select the valid image and try again.
- [ ] Select `outputs/evidence/upload/boundaries/file-plus-one.png`, if available. — The 128,113,545-byte test file exceeds the published 128,113,544-byte limit and is rejected before inference.
- [ ] Select `outputs/evidence/upload/boundaries/width-plus-one.png`, if available. — The 6749-pixel width exceeds the 6748-pixel limit and is rejected before inference.
- [ ] On Research, inspect the classification table. — The page identifies historical Run 3 and the five held-out test folds. Mean macro AUC is **0.8911**, mean balanced accuracy is **73.73%**, and accuracy, per-class AUC and recall are visible.
- [ ] Inspect localization, faithfulness and randomization. — Centered Gaussian IoU exceeds Grad-CAM IoU for all three classes. SK deletion AUC is worse than random ordering. The page explains the comparison directions and the purpose of randomization.
- [ ] Return to Analysis, then stop Flask with Ctrl+C. Refresh the page. — The dedicated Flask instance stops accepting connections. If you used Vite, stop it with Ctrl+C in its own terminal.
- [ ] Restart with the same configuration and analyze a valid image. — The same Fold 3 identity and device return. A fresh page starts with no previous upload or result.
