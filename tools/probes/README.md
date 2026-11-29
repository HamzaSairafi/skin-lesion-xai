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

Gate U will use the standalone multipart and browser probe. Gate P will use the
offline Stage 2 research reference and the validation-selected checkpoint. See
the [measurement protocols](../../specs/001-lesioncam-research-app/research.md).
