# hl7v2-lab-results-to-fhir

[![CI](https://github.com/jsfaulkner86/hl7v2-lab-results-to-fhir/actions/workflows/ci.yml/badge.svg)](https://github.com/jsfaulkner86/hl7v2-lab-results-to-fhir/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)
[![FHIR R4](https://img.shields.io/badge/FHIR-R4%204.0.1-orange.svg)](https://hl7.org/fhir/R4/)
[![HL7 v2.5.1 ORU^R01](https://img.shields.io/badge/HL7%20v2-ORU%5ER01-orange.svg)](https://build.fhir.org/ig/HL7/v2-to-fhir/)

Converts HL7 v2 `ORU^R01` lab result messages into a FHIR R4 transaction Bundle, with one focus: **a corrected result must update the result already on file, never show up as a second result.**

It's a small, readable demonstration of the mapping rules in my [EHR integration reference architecture](https://github.com/jsfaulkner86/ehr-integration-reference-architecture), specifically [decision 0005: where v2-to-FHIR mapping lives](https://github.com/jsfaulkner86/ehr-integration-reference-architecture/blob/HEAD/decisions/0005-where-v2-to-fhir-mapping-lives.md) and the [lab results data flow](https://github.com/jsfaulkner86/ehr-integration-reference-architecture/blob/HEAD/architecture/lab-results-data-flow.md).

> **Synthetic data only.** Every message in [`samples/`](samples/) is invented. All patients share the surname `Testpatient`, and no real patient, lab or organization appears anywhere.
>
> **Not production software.** It's a reference implementation for discussion and learning. A production feed belongs in an interface engine with monitoring, replay and a full message test library.

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/jsfaulkner86/hl7v2-lab-results-to-fhir?quickstart=1)

## Try it in your browser

Click **Open in GitHub Codespaces** above (a free GitHub account is needed; it runs on your own account's free monthly hours). Everything installs automatically. When the terminal appears, run:

```bash
v2fhir convert samples/04-corrected-potassium.hl7
```

Then compare it with `samples/01-final-basic-metabolic.hl7`: the potassium result has the same ID in both, so the correction replaces the original. `pytest -q` runs the full test suite.

## Quick start (on your own machine)

Requires Python 3.12 or later.

```bash
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/v2fhir convert samples/04-corrected-potassium.hl7
```

Options: `--out bundle.json` writes to a file; `--tz-offset -05:00` applies a time zone to times the lab sent without one (see [Dates and times](docs/mapping.md#dates-and-times)).

Exit codes: `0` converted, `1` file not found or output can't be written, `2` the message couldn't be parsed or mapped (the error names the segment and field, for example `OBX-11: unsupported value "Z"`).

## What it demonstrates

**Corrections update in place.** Sample 01 reports a potassium of 6.8 (critical high). Sample 04 corrects it to 4.1, and the lab has renumbered the OBX segments. Both produce the same resource ID, so loading 04 replaces the earlier value:

```json
{
  "resourceType": "Observation",
  "id": "obs-42d3085148e49f1e",
  "status": "corrected",
  "code": { "coding": [{ "system": "http://loinc.org", "code": "2823-3", "display": "Potassium [Moles/volume] in Serum or Plasma" }] },
  "effectiveDateTime": "2026-12-01T08:30:00-05:00",
  "valueQuantity": { "value": 4.1, "unit": "mmol/L", "system": "http://unitsofmeasure.org", "code": "mmol/L" },
  "referenceRange": [{ "text": "3.5-5.1" }]
}
```
*(excerpt: category, subject and specimen omitted)*

The ID comes from the result's identity: **filler order number with its namespace (OBR-3) + test code (OBX-3) + sub-ID (OBX-4)**. OBX-1 (Set ID) is ignored because it's only a position, and labs renumber it.

The Bundle uses `PUT` to these IDs ("update as create"), which keeps the demo self-contained. Many production EHR FHIR APIs don't let clients choose IDs. There, the portable equivalent is a conditional update on the business identifier the Bundle also carries, for example `PUT DiagnosticReport?identifier=<system>|F-5001`.

**It refuses anything that could attach a result to the wrong patient.** An empty filler order number or patient identifier, a second patient in one message, or the same order or test appearing twice all stop the conversion. Each of those would otherwise let two different records share an ID.

**The value type follows OBX-2.** `NM` and `SN` become `valueQuantity` (including `<`/`>` comparators), `ST`/`TX`/`FT` become `valueString`, and `CE`/`CWE` become `valueCodeableConcept`.

**Values are passed through as sent.** No unit conversion, no recalculated abnormal flags, and numbers keep their written precision (`1.50` stays `1.50`). Units are coded as UCUM only when the lab marks them UCUM.

**It fails loudly.** An unknown status, flag or value type, a missing test code, or an impossible date stops the conversion and names the field. Multi-line text results keep every line. A local (non-LOINC) code is kept and clearly labeled as local. It's never dropped or guessed.

## Samples

| File | Scenario |
|---|---|
| `01-final-basic-metabolic.hl7` | Final chemistry panel with a critical-high potassium |
| `02-preliminary.hl7` | Preliminary blood count |
| `03-final-after-preliminary.hl7` | Same blood count, now final: updates the same resources |
| `04-corrected-potassium.hl7` | Correction of 01, with OBX-1 renumbered |
| `05-cancelled.hl7` | Cancelled test with no value |
| `06-missing-units-and-range.hl7` | Result with no units or reference range: none invented |
| `07-local-non-loinc-code.hl7` | In-house code with no LOINC mapping |
| `08-text-comment-with-escapes.hl7` | Text comment containing HL7 escape sequences |
| `09-coded-result.hl7` | Coded (SNOMED CT) result |
| `10-sn-comparator.hl7` | Structured numeric result below the reporting limit (`<3`) |

## How it's built

```mermaid
flowchart LR
    A["HL7 v2 ORU^R01<br/>(synthetic message)"] --> B["parse.py<br/>typed segments"]
    B --> C["mapping.py<br/>explicit code tables"]
    C --> D["build.py<br/>stable IDs from<br/>OBR-3 + OBX-3 + OBX-4"]
    D --> E["FHIR R4 transaction Bundle<br/>Patient · Specimen ·<br/>Observation · DiagnosticReport"]
    C -. "unknown code" .-> X["Stops with error<br/>naming segment-field"]
```

| Module | Responsibility |
|---|---|
| [`parse.py`](src/v2fhir/parse.py) | Message text → typed segments (accepts `\r`, `\n` or `\r\n`; unescapes HL7 escape sequences; one patient per message) |
| [`mapping.py`](src/v2fhir/mapping.py) | v2 codes → FHIR codes, as explicit tables |
| [`build.py`](src/v2fhir/build.py) | Segments → FHIR transaction Bundle with stable IDs |
| [`cli.py`](src/v2fhir/cli.py) | Command line (reads UTF-8, falling back to ISO-8859-1) |

The full field-by-field mapping is in [docs/mapping.md](docs/mapping.md).

Tests: `.venv/bin/pip install -e ".[dev]" && .venv/bin/pytest`. Output is validated against FHIR models from [`fhir.resources`](https://pypi.org/project/fhir.resources/) (its R4B package: Patient, Specimen, Observation and DiagnosticReport have the same structure in R4 and R4B).

## Roadmap

Known limits, from the independent review, planned as next steps:

- Map the remaining common status codes (`R` unverified, `I` pending) using the HL7 v2-to-FHIR concept maps. Today they stop the conversion rather than guess.
- Read result comments from NTE segments and per-result times from OBX-14.
- Strip MLLP framing so messages captured from a network feed convert directly.
- Add business identifiers and `fullUrl` to every entry, ready for conditional update against an EHR.

Changes are recorded in the [changelog](CHANGELOG.md).

## Contributing and security

Bug reports and mapping requests are welcome, using synthetic messages only: see [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). By John Faulkner, EHR Integration Solution Architect · [LinkedIn](https://linkedin.com/in/johnathonfaulkner)
