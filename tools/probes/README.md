# Standalone evidence probes

Run probes from the repository root with the recorded device-specific interpreter.
Probes use explicitly supplied local fixtures and write under ignored
`outputs/evidence/upload/` or `outputs/evidence/parity/`. They run independently
of the application and leave historical research outputs intact.

Each record includes the Git revision, OS, device and driver, interpreter and
dependency versions, browser/version when relevant, commands and parameters,
fixture hashes and permissions, observed measurements and their disposition.
Identify representative attribution or substitute weights explicitly and record
which checks were unavailable. Run peak-memory and timing measurements separately
on the intended machine.

Gate U will use the standalone multipart and browser probe. Gate P uses the
offline Stage 2 research reference and the validation-selected checkpoint.
See the [measurement protocols](../../specs/001-lesioncam-research-app/research.md).

## Reproduce Gate P evidence

Run from the repository root, with both verified environments and the authorized
ISIC 2017 archives in the locations recorded by the reproduction. Use a fresh
subdirectory to reproduce an existing record side by side. These commands
capture calibration, freeze the tolerances, then measure verification.

```powershell
$root = 'outputs/evidence/parity/replay'
$activation = 'outputs/models/run3-reproduced/manifest.json'
$reproduction = 'outputs/reproductions/run3-repro/manifest.json'
$cpuPython = '.\.venv-cpu\Scripts\python.exe'
& $cpuPython -m tools.probes.parity_evidence prepare --root $root --model-manifest $activation --reproduction-manifest $reproduction
if ($LASTEXITCODE -ne 0) { throw 'Fixture preparation failed' }

foreach ($split in @('calibration', 'verification')) {
    foreach ($deviceName in @('cpu', 'cuda')) {
        & ".\.venv-$deviceName\Scripts\python.exe" -m tools.probes.parity --model-manifest $activation --reproduction-manifest $reproduction --fixtures "$root/fixtures.json" --device $deviceName --split $split --repeats 3 --threads 4 --output "$root/$split-$deviceName"
        if ($LASTEXITCODE -ne 0) { throw "Reference probe failed for $split on $deviceName" }
    }
    $action = if ($split -eq 'calibration') { 'calibrate' } else { 'verify' }
    & $cpuPython -m tools.probes.parity_evidence $action --root $root
    if ($LASTEXITCODE -ne 0) { throw "Gate P $action failed" }
}
```

Each device directory contains a `measurements.json` index and lossless NPZ
captures for the input tensor, logits, scores, native CAMs and full-size CAMs.
Axes are ordered as `(1, C, H, W)` for tensors and `(target, H, W)` for maps,
with targets in MEL, SK, NV order. The index records hashes, exact class and
empty-map results, timing phases, environment, Git HEAD and probe source SHA-256.
The analysis files record individual pairwise comparisons and timing summaries.
Use `report.json` and the frozen `tolerances.json` for later application parity
checks. Capture and analysis commands refuse to overwrite existing outputs.
