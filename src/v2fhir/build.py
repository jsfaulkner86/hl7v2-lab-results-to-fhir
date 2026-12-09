"""Assemble a FHIR R4 transaction Bundle from a parsed ORU^R01 message.

Resource IDs are derived from the result's identity, not its position, so the same
result always lands on the same resource: a corrected message updates it in place.
  Observation       = filler order (OBR-3) + code (OBX-3) + sub-ID (OBX-4); never OBX-1
  DiagnosticReport  = filler order (OBR-3)
"""

from __future__ import annotations

import hashlib
import re

from v2fhir.mapping import (
    MappingError, code_concept, interpretation, observation_status, report_status, value_element,
)
from v2fhir.parse import Obr, Obx, OruMessage, Pid, Spm

OBSERVATION_CATEGORY = {"coding": [{
    "system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "laboratory"}]}
REPORT_CATEGORY = {"coding": [{
    "system": "http://terminology.hl7.org/CodeSystem/v2-0074", "code": "LAB"}]}

# PID-8 (HL7 table 0001) -> Patient.gender
_GENDER = {"F": "female", "M": "male", "O": "other", "A": "other", "U": "unknown", "N": "unknown"}

_DTM = re.compile(r"^(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?(?:\.\d+)?([+-]\d{4})?$")


def stable_id(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def observation_id(filler_order: str, code: str, sub_id: str) -> str:
    return "obs-" + stable_id(filler_order, code, sub_id)


def report_id(filler_order: str) -> str:
    return "dr-" + stable_id(filler_order)


def patient_id(identifier: str) -> str:
    return "pt-" + stable_id(identifier)


def specimen_id(spm_id: str) -> str:
    return "sp-" + stable_id(spm_id)


def _date(raw: str, segment: str, field: str) -> str:
    m = _DTM.match(raw)
    if not m:
        raise MappingError(segment, field, raw)
    return "-".join(p for p in m.groups()[:3] if p)


def _date_time(raw: str, segment: str, field: str, default_offset: str | None) -> str:
    """v2 DTM -> FHIR dateTime. FHIR requires a time zone whenever a time is given, so a
    time with no offset (in the message or from default_offset) is kept at date precision
    rather than guessing the zone."""
    m = _DTM.match(raw)
    if not m:
        raise MappingError(segment, field, raw)
    year, month, day, hour, minute, second, offset = m.groups()
    date = "-".join(p for p in (year, month, day) if p)
    if not (hour and day):
        return date
    if offset:
        zone = f"{offset[:3]}:{offset[3:]}"
    elif default_offset:
        zone = default_offset
    else:
        return date
    return f"{date}T{hour}:{minute or '00'}:{second or '00'}{zone}"


def _ref(rtype: str, rid: str) -> dict:
    return {"reference": f"{rtype}/{rid}"}


def _patient(pid: Pid) -> dict:
    res: dict = {"resourceType": "Patient", "id": patient_id(pid.identifier)}
    if pid.identifier:
        res["identifier"] = [{"value": pid.identifier}]
    name: dict = {}
    if pid.family:
        name["family"] = pid.family
    if pid.given:
        name["given"] = [pid.given]
    if name:
        res["name"] = [name]
    if pid.sex:
        if pid.sex not in _GENDER:
            raise MappingError("PID", "8", pid.sex)
        res["gender"] = _GENDER[pid.sex]
    if pid.birth_date:
        res["birthDate"] = _date(pid.birth_date, "PID", "7")
    return res


def _specimen(spm: Spm, subject: dict, offset: str | None) -> dict:
    res: dict = {"resourceType": "Specimen", "id": specimen_id(spm.specimen_id),
                 "identifier": [{"value": spm.specimen_id}], "subject": subject}
    concept = code_concept(spm.type_code, spm.type_text, "HL70487" if spm.type_code else "")
    if concept:
        res["type"] = concept
    if spm.collected_at:
        res["collection"] = {"collectedDateTime": _date_time(spm.collected_at, "SPM", "17", offset)}
    return res


def _observation(obr: Obr, obx: Obx, subject: dict, specimen: dict | None,
                 offset: str | None) -> dict:
    res: dict = {
        "resourceType": "Observation",
        "id": observation_id(obr.filler_order, obx.code, obx.sub_id),
        "status": observation_status(obx.status),
        "category": [OBSERVATION_CATEGORY],
        "code": code_concept(obx.code, obx.code_text, obx.code_system),
        "subject": subject,
    }
    if obr.observed_at:
        res["effectiveDateTime"] = _date_time(obr.observed_at, "OBR", "7", offset)
    res.update(value_element(obx))
    if obx.ref_range:
        res["referenceRange"] = [{"text": obx.ref_range}]
    flags = interpretation(obx.abnormal_flags)
    if flags:
        res["interpretation"] = flags
    if specimen:
        res["specimen"] = specimen
    return res


def _report(obr: Obr, results: list[dict], subject: dict, specimen: dict | None,
            offset: str | None) -> dict:
    res: dict = {
        "resourceType": "DiagnosticReport",
        "id": report_id(obr.filler_order),
        "status": report_status(obr.result_status),
        "category": [REPORT_CATEGORY],
        "code": code_concept(obr.code, obr.code_text, obr.code_system),
        "subject": subject,
    }
    if obr.observed_at:
        res["effectiveDateTime"] = _date_time(obr.observed_at, "OBR", "7", offset)
    if specimen:
        res["specimen"] = [specimen]
    res["result"] = [_ref("Observation", o["id"]) for o in results]
    return res


def build_bundle(msg: OruMessage, default_offset: str | None = None) -> dict:
    """A FHIR R4 transaction Bundle of PUTs: Patient, Specimen(s), Observation(s),
    DiagnosticReport(s). default_offset (e.g. "-05:00") is used for times with no offset."""
    patient = _patient(msg.patient)
    subject = _ref("Patient", patient["id"])
    specimens = [_specimen(s, subject, default_offset) for s in msg.specimens]
    # Link a specimen only when the message has exactly one; otherwise the pairing is unknown.
    specimen_ref = _ref("Specimen", specimens[0]["id"]) if len(specimens) == 1 else None

    observations: list[dict] = []
    reports: list[dict] = []
    for obr in msg.reports:
        mine: list[dict] = []
        seen: set[str] = set()
        for obx in obr.observations:
            obs = _observation(obr, obx, subject, specimen_ref, default_offset)
            if obs["id"] in seen:
                # Same code twice with no distinguishing sub-ID: identity would collide.
                raise MappingError("OBX", "4", f"{obx.code} repeated without a distinct sub-ID")
            seen.add(obs["id"])
            mine.append(obs)
        observations.extend(mine)
        reports.append(_report(obr, mine, subject, specimen_ref, default_offset))

    entries = [patient, *specimens, *observations, *reports]
    return {
        "resourceType": "Bundle",
        "type": "transaction",
        "entry": [{"resource": r, "request": {"method": "PUT", "url": f"{r['resourceType']}/{r['id']}"}}
                  for r in entries],
    }
