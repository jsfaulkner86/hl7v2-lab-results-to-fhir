import re
from pathlib import Path

import pytest
from fhir.resources.R4B import get_fhir_model_class

from v2fhir.build import build_bundle
from v2fhir.parse import parse_oru

SAMPLES = Path(__file__).parent.parent / "samples"
ALL = sorted(SAMPLES.glob("*.hl7"))


def convert(name: str) -> dict:
    return build_bundle(parse_oru((SAMPLES / name).read_text()))


def ids(bundle: dict, rtype: str) -> list[str]:
    return sorted(e["resource"]["id"] for e in bundle["entry"] if e["resource"]["resourceType"] == rtype)


def by_type(bundle: dict, rtype: str) -> list[dict]:
    return [e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == rtype]


def test_ten_samples_exist():
    assert len(ALL) == 10


@pytest.mark.parametrize("path", ALL, ids=lambda p: p.name)
def test_every_sample_converts(path):
    bundle = build_bundle(parse_oru(path.read_text()))
    for entry in bundle["entry"]:
        res = entry["resource"]
        get_fhir_model_class(res["resourceType"]).model_validate(res)
    get_fhir_model_class("Bundle").model_validate(bundle)


@pytest.mark.parametrize("path", ALL, ids=lambda p: p.name)
def test_samples_are_synthetic(path):
    family_names = re.findall(r"^PID\|(?:[^|]*\|){4}([^|^]*)", path.read_text(), re.M)
    assert family_names and set(family_names) == {"Testpatient"}


def test_preliminary_then_final_same_ids():
    pre, fin = convert("02-preliminary.hl7"), convert("03-final-after-preliminary.hl7")
    assert ids(pre, "Observation") == ids(fin, "Observation")
    assert ids(pre, "DiagnosticReport") == ids(fin, "DiagnosticReport")
    assert by_type(pre, "DiagnosticReport")[0]["status"] == "preliminary"
    assert by_type(fin, "DiagnosticReport")[0]["status"] == "final"


def test_corrected_same_ids():
    fin, cor = convert("01-final-basic-metabolic.hl7"), convert("04-corrected-potassium.hl7")
    assert ids(fin, "Observation") == ids(cor, "Observation")
    assert ids(fin, "DiagnosticReport") == ids(cor, "DiagnosticReport")
    assert by_type(cor, "DiagnosticReport")[0]["status"] == "corrected"
    assert "corrected" in {o["status"] for o in by_type(cor, "Observation")}


def test_cancelled_has_no_value():
    obs = by_type(convert("05-cancelled.hl7"), "Observation")[0]
    assert obs["status"] == "cancelled"
    assert not any(k.startswith("value") for k in obs)


def test_missing_units_and_range_not_invented():
    obs = by_type(convert("06-missing-units-and-range.hl7"), "Observation")[0]
    assert "unit" not in obs["valueQuantity"] and "referenceRange" not in obs


def test_local_code_kept():
    obs = by_type(convert("07-local-non-loinc-code.hl7"), "Observation")[0]
    assert obs["code"]["coding"][0]["system"].startswith("urn:v2fhir:local:")


def test_escaped_comment_unescaped():
    texts = [o.get("valueString", "") for o in by_type(convert("08-text-comment-with-escapes.hl7"), "Observation")]
    assert any("&" in t for t in texts)


def test_coded_and_comparator_samples():
    coded = by_type(convert("09-coded-result.hl7"), "Observation")[0]
    assert coded["valueCodeableConcept"]["coding"][0]["system"] == "http://snomed.info/sct"
    sn = by_type(convert("10-sn-comparator.hl7"), "Observation")[0]
    assert sn["valueQuantity"]["comparator"] == "<"
