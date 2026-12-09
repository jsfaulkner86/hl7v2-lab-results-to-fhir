"""Builders for synthetic HL7 v2 ORU^R01 messages. No real patient data."""


def seg(name: str, fields: dict[int, str]) -> str:
    """Build a segment from {field number: value}; unset fields are empty."""
    last = max(fields)
    return "|".join([name] + [fields.get(i, "") for i in range(1, last + 1)])


def msh(control_id: str = "MSG0001", msg_type: str = "ORU^R01") -> str:
    # MSH-1 is the field separator itself, so MSH is written out by hand.
    return f"MSH|^~\\&|LABSYS|SYNTHLAB|EHR|DEMO|202612010900||{msg_type}|{control_id}|P|2.5.1"


def pid(birth: str = "19800214", sex: str = "F") -> str:
    return seg("PID", {1: "1", 3: "TP-1001^^^SYNTH^MR", 5: "Testpatient^Ana", 7: birth, 8: sex})


def obr(status: str = "F", filler: str = "F-5001") -> str:
    return seg("OBR", {1: "1", 2: "P-4001", 3: filler, 4: "51990-0^Basic metabolic panel - Blood^LN",
                       7: "202612010830", 25: status})


def obx(set_id: str, vtype: str, code: str, value: str, units: str = "", rng: str = "",
        flags: str = "", status: str = "F", sub_id: str = "") -> str:
    return seg("OBX", {1: set_id, 2: vtype, 3: code, 4: sub_id, 5: value, 6: units, 7: rng,
                       8: flags, 11: status})


POTASSIUM = "2823-3^Potassium [Moles/volume] in Serum or Plasma^LN"
SODIUM = "2951-2^Sodium [Moles/volume] in Serum or Plasma^LN"


def spm() -> str:
    return seg("SPM", {1: "1", 2: "S-77", 4: "BLD^Whole blood^HL70487", 17: "202612010830"})


def oru(*, report_status: str = "F", obs_status: str = "F", k_set: str = "1", na_set: str = "2",
        k_value: str = "4.1", sep: str = "\r", birth: str = "19800214", sex: str = "F",
        extra_obx: tuple[str, ...] = (), control_id: str = "MSG0001") -> str:
    segments = [
        msh(control_id), pid(birth, sex), obr(report_status),
        obx(k_set, "NM", POTASSIUM, k_value, "mmol/L^mmol/L^UCUM", "3.5-5.1", "", obs_status),
        obx(na_set, "NM", SODIUM, "147", "mmol/L^mmol/L^UCUM", "136-145", "H", obs_status),
        *extra_obx,
        spm(),
    ]
    return sep.join(segments) + sep
