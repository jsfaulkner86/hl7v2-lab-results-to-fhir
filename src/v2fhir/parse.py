"""Parse an HL7 v2 ORU^R01 message into typed, immutable segments.

Only the fields the FHIR mapping needs are kept. Empty fields become "", never None.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import hl7


class ParseError(ValueError):
    """The text is not a usable ORU^R01 message."""


@dataclass(frozen=True)
class Obx:
    set_id: str
    value_type: str
    code: str
    code_text: str
    code_system: str
    sub_id: str
    value: str
    units: str
    ref_range: str
    abnormal_flags: list[str]
    status: str
    units_system: str = ""  # OBX-6.3, e.g. "UCUM"


@dataclass(frozen=True)
class Obr:
    placer_order: str
    filler_order: str
    code: str
    code_text: str
    code_system: str
    observed_at: str
    result_status: str
    observations: list[Obx] = field(default_factory=list)


@dataclass(frozen=True)
class Pid:
    identifier: str
    family: str
    given: str
    birth_date: str
    sex: str


@dataclass(frozen=True)
class Spm:
    specimen_id: str
    type_code: str
    type_text: str
    collected_at: str


@dataclass(frozen=True)
class OruMessage:
    control_id: str
    sent_at: str
    patient: Pid
    reports: list[Obr]
    specimens: list[Spm]


def _normalize(text: str) -> str:
    """Accept \\r, \\n or \\r\\n between segments; drop blank lines."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\r".join(line for line in lines if line.strip())


class _Reader:
    def __init__(self, message: hl7.Message):
        self._message = message

    def raw(self, segment: hl7.Segment, number: int) -> str:
        """The field's raw text (first repetition), or "" if absent."""
        try:
            return str(segment[number])
        except IndexError:
            return ""

    def repetitions(self, segment: hl7.Segment, number: int) -> list[str]:
        raw = self.raw(segment, number)
        return [self._message.unescape(r) for r in raw.split("~") if r]

    def comp(self, segment: hl7.Segment, number: int, component: int = 1) -> str:
        """One component of a field, unescaped. Split before unescaping so \\S\\ stays a literal ^."""
        first = self.raw(segment, number).split("~")[0]
        parts = first.split("^")
        if component > len(parts):
            return ""
        return self._message.unescape(parts[component - 1])


def parse_oru(text: str) -> OruMessage:
    normalized = _normalize(text)
    if not normalized.startswith("MSH"):
        raise ParseError("Message must start with an MSH segment")
    try:
        message = hl7.parse(normalized)
    except Exception as exc:  # python-hl7 raises several types on malformed input
        raise ParseError(f"Not a valid HL7 v2 message: {exc}") from exc
    r = _Reader(message)

    msh = message.segment("MSH")
    msg_type = f"{r.comp(msh, 9, 1)}^{r.comp(msh, 9, 2)}"
    if msg_type != "ORU^R01":
        raise ParseError(f"MSH-9: expected ORU^R01, got {msg_type!r}")

    patient: Pid | None = None
    reports: list[Obr] = []
    specimens: list[Spm] = []

    for segment in message:
        name = str(segment[0])
        if name == "PID":
            patient = Pid(
                identifier=r.comp(segment, 3),
                family=r.comp(segment, 5, 1),
                given=r.comp(segment, 5, 2),
                birth_date=r.comp(segment, 7),
                sex=r.comp(segment, 8),
            )
        elif name == "OBR":
            reports.append(Obr(
                placer_order=r.comp(segment, 2),
                filler_order=r.comp(segment, 3),
                code=r.comp(segment, 4, 1),
                code_text=r.comp(segment, 4, 2),
                code_system=r.comp(segment, 4, 3),
                observed_at=r.comp(segment, 7),
                result_status=r.comp(segment, 25),
                observations=[],
            ))
        elif name == "OBX":
            if not reports:
                raise ParseError("OBX segment appears before any OBR segment")
            reports[-1].observations.append(Obx(
                set_id=r.comp(segment, 1),
                value_type=r.comp(segment, 2),
                code=r.comp(segment, 3, 1),
                code_text=r.comp(segment, 3, 2),
                code_system=r.comp(segment, 3, 3),
                sub_id=r.comp(segment, 4),
                # OBX-5 keeps its components (CWE values, SN comparators); unescape the whole.
                value=message.unescape(r.raw(segment, 5).split("~")[0]),
                units=r.comp(segment, 6, 1),
                ref_range=r.comp(segment, 7),
                abnormal_flags=r.repetitions(segment, 8),
                status=r.comp(segment, 11),
                units_system=r.comp(segment, 6, 3),
            ))
        elif name == "SPM":
            specimens.append(Spm(
                specimen_id=r.comp(segment, 2),
                type_code=r.comp(segment, 4, 1),
                type_text=r.comp(segment, 4, 2),
                collected_at=r.comp(segment, 17),
            ))

    if patient is None:
        raise ParseError("PID segment is missing")

    return OruMessage(
        control_id=r.comp(msh, 10),
        sent_at=r.comp(msh, 7),
        patient=patient,
        reports=reports,
        specimens=specimens,
    )
