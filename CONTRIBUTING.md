# Contributing

Bug reports, mapping questions and pull requests are welcome.

## Ground rules

- **Synthetic data only.** Test messages must be invented; use the `Testpatient` surname. See [SECURITY.md](SECURITY.md).
- **Fail loudly, never guess.** A new code or field mapping goes into an explicit table in `src/v2fhir/mapping.py` with a test. Unknown input must raise an error naming the segment and field.
- **Cite the source** for a mapping: the [HL7 v2-to-FHIR IG](https://build.fhir.org/ig/HL7/v2-to-fhir/) or the relevant HL7 table.

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q
```

Or click **Open in GitHub Codespaces** in the README for a ready-made environment.

## Pull requests

1. Write the failing test first, then the change.
2. Keep [docs/mapping.md](docs/mapping.md) in step with the code.
3. Add a line under **Unreleased** in [CHANGELOG.md](CHANGELOG.md).
