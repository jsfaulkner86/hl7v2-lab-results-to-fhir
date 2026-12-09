"""Map HL7 v2 codes and values to FHIR R4 elements.

Every table is explicit. A code that isn't in a table raises MappingError: the
converter never guesses what a status, flag or value type means.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from v2fhir.parse import Obx


class MappingError(ValueError):
    """A v2 value has no FHIR mapping. Names the segment, field and value."""

    def __init__(self, segment: str, field: str, value: str):
        self.segment, self.field, self.value = segment, field, value
        super().__init__(f'{segment}-{field}: unsupported value "{value}"')


# OBR-25 (HL7 table 0123) -> DiagnosticReport.status
_REPORT_STATUS = {
    "P": "preliminary", "F": "final", "C": "corrected", "X": "cancelled", "A": "partial",
    "I": "registered", "O": "registered", "S": "registered",
}

# OBX-11 (HL7 table 0085) -> Observation.status
_OBSERVATION_STATUS = {
    "P": "preliminary", "F": "final", "C": "corrected", "X": "cancelled",
    "D": "entered-in-error", "W": "entered-in-error",
}

# OBX-8 (HL7 table 0078) flags passed through as-is; never re-derived.
_INTERPRETATION_SYSTEM = "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation"
_INTERPRETATION_FLAGS = {"H", "L", "HH", "LL", "N", "A", "AA"}

# v2 coding-system names -> FHIR system URIs
_CODE_SYSTEMS = {
    "LN": "http://loinc.org",
    "SCT": "http://snomed.info/sct",
    "HL70487": "http://terminology.hl7.org/CodeSystem/v2-0487",  # specimen type
}
_LOCAL_SYSTEM_PREFIX = "urn:v2fhir:local:"

UCUM_SYSTEM = "http://unitsofmeasure.org"
_V2_NUMBER = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)$")  # HL7 NM: digits, optional sign and point
_SN_COMPARATORS = {"<", ">", "<=", ">="}
_TEXT_TYPES = {"ST", "TX", "FT"}
_CODED_TYPES = {"CE", "CWE"}


def report_status(code: str) -> str:
    try:
        return _REPORT_STATUS[code]
    except KeyError:
        raise MappingError("OBR", "25", code) from None


def observation_status(code: str) -> str:
    try:
        return _OBSERVATION_STATUS[code]
    except KeyError:
        raise MappingError("OBX", "11", code) from None


def interpretation(flags: list[str]) -> list[dict]:
    out = []
    for flag in flags:
        if flag not in _INTERPRETATION_FLAGS:
            raise MappingError("OBX", "8", flag)
        out.append({"coding": [{"system": _INTERPRETATION_SYSTEM, "code": flag}]})
    return out


def code_concept(code: str, text: str, system: str) -> dict:
    """A CodeableConcept. Local (non-standard) codes are kept, under a visible local system."""
    if not code:
        return {"text": text} if text else {}
    coding: dict = {}
    if system:
        coding["system"] = _CODE_SYSTEMS.get(system, _LOCAL_SYSTEM_PREFIX + system)
    coding["code"] = code
    if text:
        coding["display"] = text
    concept: dict = {"coding": [coding]}
    if text:
        concept["text"] = text
    return concept


def _number(raw: str) -> Decimal:
    if not _V2_NUMBER.match(raw):
        raise MappingError("OBX", "5", raw)
    try:
        return Decimal(raw)
    except InvalidOperation:  # pragma: no cover - the pattern already excludes these
        raise MappingError("OBX", "5", raw) from None


def _quantity(obx: Obx, value: Decimal, comparator: str = "") -> dict:
    quantity: dict = {}
    if comparator:
        quantity["comparator"] = comparator
    quantity["value"] = value
    if obx.units:
        quantity["unit"] = obx.units
        # Code the unit as UCUM only when the lab said so (OBX-6.3); never guess.
        if obx.units_system == "UCUM":
            quantity["system"] = UCUM_SYSTEM
            quantity["code"] = obx.units
    return {"valueQuantity": quantity}


def value_element(obx: Obx) -> dict:
    """The Observation.value[x] element chosen by OBX-2. Empty OBX-5 -> {} (no value)."""
    vtype = obx.value_type
    if obx.value == "":
        return {}  # no result (e.g. cancelled); v2 allows OBX-2 to be empty then too
    if vtype not in {"NM", "SN"} | _TEXT_TYPES | _CODED_TYPES:
        raise MappingError("OBX", "2", vtype)
    parts = list(obx.value_parts) or obx.value.split("^")
    if vtype == "NM":
        return _quantity(obx, _number(obx.value.strip()))
    if vtype == "SN":
        comparator, num = (parts + ["", ""])[:2]
        if any(p for p in parts[2:]):  # ratio (1:2) or range (1-2): out of scope, so loud
            raise MappingError("OBX", "5", obx.value)
        if comparator in ("", "="):
            comparator = ""
        elif comparator not in _SN_COMPARATORS:
            raise MappingError("OBX", "5", obx.value)
        return _quantity(obx, _number(num), comparator)
    if vtype in _TEXT_TYPES:
        return {"valueString": obx.value}
    code, text, system = (parts + ["", "", ""])[:3]
    return {"valueCodeableConcept": code_concept(code, text, system)}
