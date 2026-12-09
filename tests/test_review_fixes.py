"""Regression tests for the final-review findings: identity safety and silent data loss."""
import json
from decimal import Decimal

import pytest

from conftest import POTASSIUM, msh, obr, obx, oru, pid, seg, spm
from v2fhir.build import build_bundle
from v2fhir.cli import dumps, main
from v2fhir.mapping import MappingError, value_element
from v2fhir.parse import Obx, ParseError, parse_oru


def build(text: str, **kw) -> dict:
    return build_bundle(parse_oru(text), **kw)


def of_type(bundle: dict, rtype: str) -> list[dict]:
    return [e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == rtype]


# Critical 1: empty filler order would make different patients' results share IDs
def test_empty_filler_order_raises():
    with pytest.raises(MappingError) as err:
        build(oru().replace("|F-5001|", "||", 1))
    assert (err.value.segment, err.value.field) == ("OBR", "3")


# Critical 2: a second PID would put every result under the last patient
def test_second_patient_in_one_message_is_refused():
    text = "\r".join([msh(), pid(), obr(), obx("1", "NM", POTASSIUM, "4.1"),
                      seg("PID", {1: "2", 3: "TP-2002^^^SYNTH^MR", 5: "Testpatient^Bo"}),
                      obr(filler="F-6001"), obx("1", "NM", POTASSIUM, "3.9")])
    with pytest.raises(ParseError, match="PID"):
        parse_oru(text)


# Critical 3: empty PID-3 would give every patient the same ID
def test_empty_patient_identifier_raises():
    with pytest.raises(MappingError) as err:
        build(oru().replace("TP-1001^^^SYNTH^MR", "", 1))
    assert (err.value.segment, err.value.field) == ("PID", "3")


# Important 1: same filler order in two OBR groups → duplicate PUTs in one transaction
def test_repeated_filler_order_across_reports_raises():
    text = "\r".join([msh(), pid(), obr(), obx("1", "NM", POTASSIUM, "4.1"),
                      obr(), obx("1", "NM", POTASSIUM, "3.9")])
    with pytest.raises(MappingError) as err:
        build(text)
    assert (err.value.segment, err.value.field) == ("OBR", "3")


# Important 2: identity must include the namespace / assigning authority
def test_identity_includes_namespace_and_assigner():
    a = build(oru().replace("|F-5001|", "|F-5001^LABA|", 1))
    b = build(oru().replace("|F-5001|", "|F-5001^LABB|", 1))
    assert of_type(a, "DiagnosticReport")[0]["id"] != of_type(b, "DiagnosticReport")[0]["id"]
    assert of_type(a, "Observation")[0]["id"] != of_type(b, "Observation")[0]["id"]
    other_mrn_authority = build(oru().replace("TP-1001^^^SYNTH^MR", "TP-1001^^^OTHER^MR", 1))
    assert of_type(a, "Patient")[0]["id"] != of_type(other_mrn_authority, "Patient")[0]["id"]
    assert of_type(a, "Patient")[0]["identifier"][0]["system"] == "urn:v2fhir:assigner:SYNTH"


def test_report_carries_filler_order_identifier():
    report = of_type(build(oru().replace("|F-5001|", "|F-5001^LABA|", 1)), "DiagnosticReport")[0]
    assert report["identifier"] == [{"system": "urn:v2fhir:assigner:LABA", "value": "F-5001"}]


# Important 3: multi-line text results must not be cut to the first line
def test_text_repetitions_are_kept_as_lines():
    note = obx("3", "TX", "48767-8^Annotation comment^LN", "line one~line two~line three")
    value = of_type(build(oru(extra_obx=(note,))), "Observation")[2]["valueString"]
    assert value == "line one\nline two\nline three"


def test_repeated_numeric_value_is_refused():
    bad = obx("3", "NM", "2075-0^Chloride^LN", "100~101")
    with pytest.raises(ParseError, match="OBX-5"):
        parse_oru(oru(extra_obx=(bad,)))


# Important 4: an empty code would produce "code": {} (invalid FHIR)
def test_empty_observation_code_raises():
    with pytest.raises(MappingError) as err:
        build(oru(extra_obx=(obx("3", "NM", "", "1"),)))
    assert (err.value.segment, err.value.field) == ("OBX", "3")


def test_empty_report_code_raises():
    text = oru().replace("51990-0^Basic metabolic panel - Blood^LN", "", 1)
    with pytest.raises(MappingError) as err:
        build(text)
    assert (err.value.segment, err.value.field) == ("OBR", "4")


# Important 5: non-UTF-8 input and unwritable output must not crash with a traceback
def test_latin1_input_converts(tmp_path, capsys):
    path = tmp_path / "latin1.hl7"
    path.write_bytes(oru().replace("Testpatient^Ana", "Testpatient^Ana\xefs").encode("latin-1"))
    assert main(["convert", str(path)]) == 0
    assert "Anaïs" in capsys.readouterr().out


def test_unwritable_out_exits_1(tmp_path, capsys):
    path = tmp_path / "m.hl7"
    path.write_text(oru())
    assert main(["convert", str(path), "--out", str(tmp_path / "no" / "such" / "dir.json")]) == 1
    assert "cannot write" in capsys.readouterr().err


# Re-graded minor 1: an escaped ^ inside a coded value must not shift components
def test_escaped_component_separator_in_coded_value():
    coded = obx("3", "CWE", "94500-6^SARS-CoV-2 RNA^LN", r"123^A\S\B^SCT")
    concept = of_type(build(oru(extra_obx=(coded,))), "Observation")[2]["valueCodeableConcept"]
    assert concept["coding"][0] == {"system": "http://snomed.info/sct", "code": "123", "display": "A^B"}


# Re-graded minor 2: impossible dates must not become invalid FHIR
@pytest.mark.parametrize("raw", ["202613010830-0500", "202612320830", "202612010830+2500", "202612012561"])
def test_impossible_dates_raise(raw):
    with pytest.raises(MappingError) as err:
        build(oru().replace("|202612010830|", f"|{raw}|", 1))
    assert (err.value.segment, err.value.field) == ("OBR", "7")


# Re-graded minor 3: JSON writer must not be spoofable, and must keep the lab's form
def test_dumps_marker_cannot_be_injected():
    text = dumps({"valueString": "__v2fhir_decimal__42"})
    assert json.loads(text)["valueString"] == "__v2fhir_decimal__42"


def test_dumps_never_uses_exponent_form():
    assert '"v": 0.0000001' in dumps({"v": Decimal("0.0000001")})


def test_nm_rejects_python_only_number_forms():
    obx_ = Obx("1", "NM", "x", "", "LN", "", "1_000", "", "", [], "F")
    with pytest.raises(MappingError):
        value_element(obx_)


# Re-graded minor 4: OBX-2 may be empty when OBX-5 is empty (e.g. cancelled)
def test_empty_type_with_empty_value_is_allowed():
    obx_ = Obx("1", "", "x", "", "LN", "", "", "", "", [], "X")
    assert value_element(obx_) == {}
