# Mapping reference

How each HL7 v2 field becomes FHIR R4, matching [`mapping.py`](../src/v2fhir/mapping.py) and [`build.py`](../src/v2fhir/build.py) exactly. Based on the [HL7 v2-to-FHIR Implementation Guide](https://build.fhir.org/ig/HL7/v2-to-fhir/), simplified to what lab results need.

## Fields

| HL7 v2 | FHIR R4 | Notes |
|---|---|---|
| PID-3.1 | `Patient.identifier.value` | Also the basis of the Patient ID |
| PID-5.1 / PID-5.2 | `Patient.name.family` / `given` | |
| PID-7 | `Patient.birthDate` | Omitted when empty |
| PID-8 | `Patient.gender` | Table below; omitted when empty |
| OBR-3.1 | `DiagnosticReport.id` (hashed) | Filler order number: the report's identity |
| OBR-4 | `DiagnosticReport.code` | |
| OBR-7 | `effectiveDateTime` (report and its results) | See dates and times |
| OBR-25 | `DiagnosticReport.status` | Table below |
| OBX-2 | chooses `Observation.value[x]` | Table below |
| OBR-3 + OBX-3.1 + OBX-4 | `Observation.id` (hashed) | Never OBX-1 |
| OBX-3 | `Observation.code` | |
| OBX-5 | `Observation.value[x]` | Empty → no value |
| OBX-6.1 / OBX-6.3 | `valueQuantity.unit` / UCUM `system` + `code` | Coded as UCUM only when OBX-6.3 is `UCUM` |
| OBX-7 | `Observation.referenceRange.text` | As sent |
| OBX-8 (repeats) | `Observation.interpretation` | As sent; never re-derived |
| OBX-11 | `Observation.status` | Table below |
| SPM-2 / SPM-4 / SPM-17 | `Specimen.identifier` / `type` / `collection.collectedDateTime` | Linked to results only when the message has one specimen |

Every Observation carries category `observation-category|laboratory`; every DiagnosticReport carries `v2-0074|LAB`.

## Code tables

**OBR-25 → DiagnosticReport.status:** `P` preliminary · `F` final · `C` corrected · `X` cancelled · `A` partial · `I`, `O`, `S` registered

**OBX-11 → Observation.status:** `P` preliminary · `F` final · `C` corrected · `X` cancelled · `D`, `W` entered-in-error

**OBX-2 → value[x]:** `NM` valueQuantity · `SN` valueQuantity (`<`, `>`, `<=`, `>=` become `comparator`; ratios and ranges are refused) · `ST`, `TX`, `FT` valueString · `CE`, `CWE` valueCodeableConcept

**OBX-8 → interpretation** ([v3-ObservationInterpretation](https://terminology.hl7.org/CodeSystem-v3-ObservationInterpretation.html)): `H`, `L`, `HH`, `LL`, `N`, `A`, `AA`

**PID-8 → gender:** `F` female · `M` male · `O`, `A` other · `U`, `N` unknown

**Coding systems:** `LN` → `http://loinc.org` · `SCT` → `http://snomed.info/sct` · `HL70487` → `http://terminology.hl7.org/CodeSystem/v2-0487` · anything else → `urn:v2fhir:local:<name>` (kept, visibly local)

Anything not in these tables stops the conversion with an error naming the segment and field.

## Identity and corrections

A corrected or final message must update the resources an earlier message created. Resource IDs are the first 16 hex characters of a SHA-256 hash of the result's identity, so the same result always gets the same ID, and the Bundle uses `PUT` so loading it creates or replaces:

| Resource | Identity |
|---|---|
| Observation | OBR-3 + OBX-3.1 + OBX-4 |
| DiagnosticReport | OBR-3 |
| Patient | PID-3.1 |
| Specimen | SPM-2 |

If one report has the same test code twice with no distinguishing OBX-4 sub-ID, the conversion stops: the two results would otherwise overwrite each other.

## Dates and times

FHIR requires a time zone whenever a time is given. So:

- A v2 time with an offset (`202612010830-0500`) becomes `2026-12-01T08:30:00-05:00`.
- A time without an offset is kept at **date precision** (`2026-12-01`) rather than guessing the zone, unless you pass `--tz-offset` to state it.
