# Changelog

All notable changes to this project are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-09

### Added

- `v2fhir convert` command: HL7 v2 `ORU^R01` to a FHIR R4 transaction Bundle (Patient, Specimen, Observation, DiagnosticReport).
- Stable resource IDs from filler order (OBR-3 with namespace) + code (OBX-3) + sub-ID (OBX-4), so corrected and final messages update earlier results in place.
- Explicit mapping tables for OBR-25, OBX-11, OBX-8, PID-8 and OBX-2 value types; unknown codes stop with an error naming the segment and field.
- Ten synthetic sample messages covering final, preliminary, corrected, cancelled, missing units, local codes, escapes, coded and comparator results.
- Safeguards against attaching results to the wrong patient: required OBR-3 and PID-3, one patient per message, no repeated filler orders.
- Number precision kept as sent; units coded as UCUM only when the lab says so; times without a zone kept at date precision unless `--tz-offset` is given.
- One-click GitHub Codespaces launch, contributor guide, security policy, code of conduct, issue forms, Dependabot.

[Unreleased]: https://github.com/jsfaulkner86/hl7v2-lab-results-to-fhir/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/jsfaulkner86/hl7v2-lab-results-to-fhir/releases/tag/v0.1.0
