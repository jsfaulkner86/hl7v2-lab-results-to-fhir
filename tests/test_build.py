import hashlib

import pytest
from fhir.resources.R4B import get_fhir_model_class

from conftest import POTASSIUM, obx, oru
from v2fhir.build import build_bundle, observation_id, report_id, stable_id
from v2fhir.mapping import MappingError
from v2fhir.parse import parse_oru


def bundle_of(text: str, **kw) -> dict:
    return build_bundle(parse_oru(text), **kw)


def resources(bundle: dict, rtype: str) -> list[dict]:
    return [e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == rtype]


def validate(bundle: dict) -> None:
    for entry in bundle["entry"]:
        res = entry["resource"]
        get_fhir_model_class(res["resourceType"]).model_validate(res)
    get_fhir_model_class("Bundle").model_validate(bundle)


def test_stable_id_is_sha256_prefix():
    assert stable_id("a", "b") == hashlib.sha256(b"a|b").hexdigest()[:16]
    assert observation_id("F-5001", "2823-3", "", "LAB") == "obs-" + stable_id("LAB", "F-5001", "2823-3", "")
    assert report_id("F-5001", "LAB") == "dr-" + stable_id("LAB", "F-5001")


def test_bundle_validates():
    bundle = bundle_of(oru())
    assert bundle["resourceType"] == "Bundle" and bundle["type"] == "transaction"
    validate(bundle)


def test_entries_are_puts_in_dependency_order():
    bundle = bundle_of(oru())
    order = [e["resource"]["resourceType"] for e in bundle["entry"]]
    assert order == ["Patient", "Specimen", "Observation", "Observation", "DiagnosticReport"]
    for e in bundle["entry"]:
        r = e["resource"]
        assert e["request"] == {"method": "PUT", "url": f"{r['resourceType']}/{r['id']}"}


def test_report_references_its_observations_and_patient():
    bundle = bundle_of(oru())
    patient = resources(bundle, "Patient")[0]
    obs_ids = [o["id"] for o in resources(bundle, "Observation")]
    report = resources(bundle, "DiagnosticReport")[0]
    assert report["result"] == [{"reference": f"Observation/{i}"} for i in obs_ids]
    for r in resources(bundle, "Observation") + [report]:
        assert r["subject"] == {"reference": f"Patient/{patient['id']}"}
    assert report["category"][0]["coding"][0] == {
        "system": "http://terminology.hl7.org/CodeSystem/v2-0074", "code": "LAB"}


def test_observation_has_lab_category_and_loinc():
    k = resources(bundle_of(oru()), "Observation")[0]
    assert k["category"][0]["coding"][0] == {
        "system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "laboratory"}
    assert k["code"]["coding"][0]["system"] == "http://loinc.org"
    assert k["code"]["coding"][0]["code"] == "2823-3"


def test_ids_ignore_obx_set_id():
    first = [o["id"] for o in resources(bundle_of(oru(k_set="1", na_set="2")), "Observation")]
    renumbered = [o["id"] for o in resources(bundle_of(oru(k_set="2", na_set="1")), "Observation")]
    assert first == renumbered


def test_corrected_message_updates_same_resources():
    final = bundle_of(oru(report_status="F", obs_status="F", k_value="6.8"))
    corrected = bundle_of(oru(report_status="C", obs_status="C", k_value="4.1",
                              k_set="2", na_set="1", control_id="MSG0002"))
    for rtype in ("Observation", "DiagnosticReport", "Patient"):
        assert sorted(r["id"] for r in resources(final, rtype)) == \
            sorted(r["id"] for r in resources(corrected, rtype))
    assert {o["status"] for o in resources(corrected, "Observation")} == {"corrected"}
    assert resources(corrected, "DiagnosticReport")[0]["status"] == "corrected"


def test_reference_range_and_flags_pass_through():
    na = resources(bundle_of(oru()), "Observation")[1]
    assert na["referenceRange"] == [{"text": "136-145"}]
    assert na["interpretation"][0]["coding"][0]["code"] == "H"
    k = resources(bundle_of(oru()), "Observation")[0]
    assert "interpretation" not in k


def test_patient_without_birthdate_or_sex():
    bundle = bundle_of(oru(birth="", sex=""))
    patient = resources(bundle, "Patient")[0]
    assert "birthDate" not in patient and "gender" not in patient
    validate(bundle)


@pytest.mark.parametrize("v2,fhir", [("F", "female"), ("M", "male"), ("O", "other"),
                                     ("U", "unknown"), ("A", "other"), ("N", "unknown")])
def test_gender_mapping(v2, fhir):
    assert resources(bundle_of(oru(sex=v2)), "Patient")[0]["gender"] == fhir


def test_unknown_gender_raises():
    with pytest.raises(MappingError) as err:
        bundle_of(oru(sex="Q"))
    assert (err.value.segment, err.value.field) == ("PID", "8")


def test_birth_date_is_fhir_date():
    assert resources(bundle_of(oru()), "Patient")[0]["birthDate"] == "1980-02-14"


def test_time_without_offset_is_kept_at_date_precision():
    report = resources(bundle_of(oru()), "DiagnosticReport")[0]
    assert report["effectiveDateTime"] == "2026-12-01"


def test_time_with_offset_option_keeps_full_time():
    bundle = bundle_of(oru(), default_offset="-05:00")
    assert resources(bundle, "DiagnosticReport")[0]["effectiveDateTime"] == "2026-12-01T08:30:00-05:00"
    validate(bundle)


def test_time_with_offset_in_message_is_used():
    text = oru().replace("|202612010830|", "|202612010830-0600|", 1)
    assert resources(bundle_of(text), "DiagnosticReport")[0]["effectiveDateTime"] == \
        "2026-12-01T08:30:00-06:00"


def test_duplicate_code_without_sub_id_raises():
    dup = obx("3", "NM", POTASSIUM, "4.0", "mmol/L")
    with pytest.raises(MappingError) as err:
        bundle_of(oru(extra_obx=(dup,)))
    assert (err.value.segment, err.value.field) == ("OBX", "4")


def test_sub_id_distinguishes_repeated_codes():
    a = obx("3", "TX", "8251-1^Comment^LN", "first", sub_id="1")
    b = obx("4", "TX", "8251-1^Comment^LN", "second", sub_id="2")
    bundle = bundle_of(oru(extra_obx=(a, b)))
    assert len({o["id"] for o in resources(bundle, "Observation")}) == 4
    validate(bundle)


def test_specimen_is_linked():
    bundle = bundle_of(oru())
    sp = resources(bundle, "Specimen")[0]
    assert sp["type"]["coding"][0]["code"] == "BLD"
    assert resources(bundle, "Observation")[0]["specimen"] == {"reference": f"Specimen/{sp['id']}"}
    assert resources(bundle, "DiagnosticReport")[0]["specimen"] == [{"reference": f"Specimen/{sp['id']}"}]
