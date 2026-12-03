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

Gate U uses the standalone multipart and browser probe. Gate P uses the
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

## Reproduce Gate U evidence

Use a fresh evidence root on the Windows demo machine. Run the Edge phases from
the Windows desktop account in a quiet session. Supply trusted staged manifests
readable by that account with the checkpoint beside its activation manifest.
The recorded run used byte-verified local copies under
`outputs/evidence/upload/verification-artifacts/` after the original staging
directories restricted desktop-account access. The copy preserved the manifests'
relative layout and required no permission change to the original files.

```powershell
$root = 'outputs/evidence/upload/replay'
$trusted = 'outputs/evidence/upload/verification-artifacts'
$activation = "$trusted/models/run3-reproduced/manifest.json"
$reproduction = "$trusted/reproductions/run3-repro/manifest.json"
$edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
$cpuPython = '.\.venv-cpu\Scripts\python.exe'

# Use the original acquisition and split records alongside the reproduction manifest.
& $cpuPython -m tools.probes.upload_fixtures --root $root --reproduction outputs/reproductions/run3-repro/manifest.json
if ($LASTEXITCODE -ne 0) { throw 'Fixture preparation failed' }
& $cpuPython -m tools.probes.upload_evidence prepare --root $root
if ($LASTEXITCODE -ne 0) { throw 'Stress fixture preparation failed' }

$common = @('--registry', "$root/fixtures.json", '--boundaries', "$root/boundaries.json",
            '--activation', $activation, '--reproduction', $reproduction, '--edge', $edge)
& $cpuPython -m tools.probes.upload_memory @common --cases "$root/envelope-cases.json" --policy "$root/draft-policy.json" --device cpu --output "$root/envelope-edge"
if ($LASTEXITCODE -ne 0) { throw 'Edge envelope run failed' }
& $cpuPython -m tools.probes.upload_evidence candidate --root $root
if ($LASTEXITCODE -ne 0) { throw 'Candidate policy failed' }
foreach ($deviceName in @('cpu', 'cuda')) {
    & ".\.venv-$deviceName\Scripts\python.exe" -m tools.probes.upload_memory @common --cases "$root/measured-cases.json" --policy "$root/candidate-policy.json" --device $deviceName --output "$root/$deviceName"
    if ($LASTEXITCODE -ne 0) { throw "Measurement failed for $deviceName" }
}
& $cpuPython -m tools.probes.upload_evidence finish --root $root --policy-output "$root/replayed-policy.json"
if ($LASTEXITCODE -ne 0) { throw 'Gate U evidence verification failed' }
```

Run fixture preparation with an account that can read the acquisition and original
reproduction records. The launcher uses the existing Node 24 runtime to identify
the isolated Edge browser process over its loopback DevTools socket and close it
after measurement. The request and browser logs include registered fixture IDs,
byte counts, phases and cleanup outcomes. All sample bytes, Edge profiles and
raw measurements remain local under the ignored evidence directory.

The sampler uses Windows [system memory counters](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-performance_information)
and [private process memory counters](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters_ex2).
It sums private Edge process memory across the measured instance and its descendants,
avoiding shared working-set copies. Measure alongside the global Windows commit
and available-RAM counters. Polling can miss short allocations. The probe also
records backend lifetime working-set peaks and CUDA allocator peaks.
