import pytest

from conftest import msh, obx, oru, pid
from v2fhir.parse import Obx, ParseError, Pid, Spm, parse_oru


def test_parses_patient():
    msg = parse_oru(oru())
    assert msg.patient == Pid("TP-1001", "Testpatient", "Ana", "19800214", "F", assigner="SYNTH")
    assert msg.control_id == "MSG0001"


def test_parses_report_and_observations():
    msg = parse_oru(oru())
    assert len(msg.reports) == 1
    report = msg.reports[0]
    assert report.filler_order == "F-5001"
    assert report.placer_order == "P-4001"
    assert report.code == "51990-0" and report.code_system == "LN"
    assert report.observed_at == "202612010830"
    assert report.result_status == "F"
    assert len(report.observations) == 2
    k = report.observations[0]
    assert isinstance(k, Obx)
    assert (k.code, k.code_system, k.value_type) == ("2823-3", "LN", "NM")
    assert (k.value, k.units, k.ref_range, k.status) == ("4.1", "mmol/L", "3.5-5.1", "F")
    assert report.observations[1].abnormal_flags == ["H"]
    assert k.abnormal_flags == []


@pytest.mark.parametrize("sep", ["\n", "\r\n"])
def test_accepts_lf_and_crlf_separators(sep):
    assert parse_oru(oru(sep=sep)) == parse_oru(oru())


def test_unescapes_text_values():
    comment = obx("3", "TX", "8251-1^Comment^LN", r"Hemolyzed \T\ recollect", rng=r"see\S\note")
    msg = parse_oru(oru(extra_obx=(comment,)))
    c = msg.reports[0].observations[2]
    assert c.value == "Hemolyzed & recollect"
    assert c.ref_range == "see^note"


def test_rejects_non_oru():
    with pytest.raises(ParseError):
        parse_oru("\r".join([msh(msg_type="ADT^A01"), pid()]))


def test_rejects_missing_pid():
    with pytest.raises(ParseError):
        parse_oru(msh() + "\r")


def test_parses_specimen():
    msg = parse_oru(oru())
    assert msg.specimens == [Spm(specimen_id="S-77", type_code="BLD", type_text="Whole blood",
                                 collected_at="202612010830")]


def test_keeps_units_coding_system():
    k = parse_oru(oru()).reports[0].observations[0]
    assert (k.units, k.units_system) == ("mmol/L", "UCUM")
