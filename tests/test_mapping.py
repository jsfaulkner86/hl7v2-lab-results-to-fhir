from decimal import Decimal

import pytest

from v2fhir.mapping import (
    MappingError, code_concept, interpretation, observation_status, report_status, value_element,
)
from v2fhir.parse import Obx

UCUM = "http://unitsofmeasure.org"


def make_obx(value_type: str, value: str, units: str = "", units_system: str = "") -> Obx:
    return Obx(set_id="1", value_type=value_type, code="2823-3", code_text="Potassium",
               code_system="LN", sub_id="", value=value, units=units, ref_range="",
               abnormal_flags=[], status="F", units_system=units_system)


@pytest.mark.parametrize("v2,fhir", [
    ("P", "preliminary"), ("F", "final"), ("C", "corrected"), ("X", "cancelled"),
    ("A", "partial"), ("I", "registered"), ("O", "registered"), ("S", "registered"),
])
def test_report_status_table(v2, fhir):
    assert report_status(v2) == fhir


@pytest.mark.parametrize("v2,fhir", [
    ("P", "preliminary"), ("F", "final"), ("C", "corrected"), ("X", "cancelled"),
    ("D", "entered-in-error"), ("W", "entered-in-error"),
])
def test_observation_status_table(v2, fhir):
    assert observation_status(v2) == fhir


def test_unknown_status_raises():
    with pytest.raises(MappingError) as err:
        report_status("Z")
    assert (err.value.segment, err.value.field, err.value.value) == ("OBR", "25", "Z")
    assert str(err.value) == 'OBR-25: unsupported value "Z"'
    with pytest.raises(MappingError) as err:
        observation_status("Z")
    assert (err.value.segment, err.value.field) == ("OBX", "11")


def test_nm_value_is_quantity_with_ucum():
    assert value_element(make_obx("NM", "4.1", "mmol/L", "UCUM")) == {"valueQuantity": {
        "value": Decimal("4.1"), "unit": "mmol/L", "system": UCUM, "code": "mmol/L"}}


def test_nm_keeps_trailing_zero_precision():
    assert str(value_element(make_obx("NM", "1.50"))["valueQuantity"]["value"]) == "1.50"


def test_units_not_marked_ucum_are_shown_but_not_coded():
    assert value_element(make_obx("NM", "4.1", "mEq/L")) == {"valueQuantity": {
        "value": Decimal("4.1"), "unit": "mEq/L"}}


def test_nm_value_without_units_has_no_unit_keys():
    assert value_element(make_obx("NM", "4.1")) == {"valueQuantity": {"value": Decimal("4.1")}}


def test_nm_value_that_is_not_a_number_raises():
    with pytest.raises(MappingError) as err:
        value_element(make_obx("NM", "high"))
    assert (err.value.segment, err.value.field) == ("OBX", "5")


def test_empty_value_gives_no_value_element():
    assert value_element(make_obx("NM", "")) == {}


@pytest.mark.parametrize("raw,comparator,num", [
    ("<^0.5", "<", "0.5"), (">^100", ">", "100"), ("<=^2", "<=", "2"), (">=^7.0", ">=", "7.0"),
])
def test_sn_comparator(raw, comparator, num):
    q = value_element(make_obx("SN", raw, "ng/mL", "UCUM"))["valueQuantity"]
    assert q["comparator"] == comparator
    assert q["value"] == Decimal(num)
    assert q["unit"] == "ng/mL"


def test_sn_without_comparator():
    assert value_element(make_obx("SN", "^5"))["valueQuantity"] == {"value": Decimal("5")}


def test_sn_ratio_or_range_raises():
    with pytest.raises(MappingError):
        value_element(make_obx("SN", "^1^:^2"))


@pytest.mark.parametrize("vtype", ["ST", "TX", "FT"])
def test_text_value_is_string(vtype):
    assert value_element(make_obx(vtype, "Hemolyzed & recollect")) == {
        "valueString": "Hemolyzed & recollect"}


@pytest.mark.parametrize("vtype", ["CE", "CWE"])
def test_coded_value_is_codeable_concept(vtype):
    concept = value_element(make_obx(vtype, "260385009^Negative^SCT"))["valueCodeableConcept"]
    assert concept["text"] == "Negative"
    assert concept["coding"] == [
        {"system": "http://snomed.info/sct", "code": "260385009", "display": "Negative"}]


def test_unknown_value_type_raises():
    with pytest.raises(MappingError) as err:
        value_element(make_obx("ED", "x"))
    assert (err.value.segment, err.value.field, err.value.value) == ("OBX", "2", "ED")


def test_loinc_code():
    assert code_concept("2823-3", "Potassium", "LN") == {
        "coding": [{"system": "http://loinc.org", "code": "2823-3", "display": "Potassium"}],
        "text": "Potassium"}


def test_local_code_kept():
    concept = code_concept("K-LOCAL", "Potassium", "99LAB")
    assert concept["coding"][0] == {
        "system": "urn:v2fhir:local:99LAB", "code": "K-LOCAL", "display": "Potassium"}
    assert concept["text"] == "Potassium"


def test_text_only_code():
    assert code_concept("", "Free-text test", "") == {"text": "Free-text test"}


def test_interpretation_flags():
    assert interpretation(["H"]) == [{"coding": [{
        "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
        "code": "H"}]}]
    assert interpretation([]) == []
    with pytest.raises(MappingError) as err:
        interpretation(["Q"])
    assert (err.value.segment, err.value.field) == ("OBX", "8")
