import json
from decimal import Decimal
from pathlib import Path

from conftest import oru
from v2fhir.cli import dumps, main

SAMPLES = Path(__file__).parent.parent / "samples"


def test_cli_writes_json(tmp_path):
    out = tmp_path / "bundle.json"
    assert main(["convert", str(SAMPLES / "01-final-basic-metabolic.hl7"), "--out", str(out)]) == 0
    bundle = json.loads(out.read_text())
    assert bundle["resourceType"] == "Bundle" and bundle["type"] == "transaction"


def test_cli_prints_to_stdout_without_out(capsys):
    assert main(["convert", str(SAMPLES / "01-final-basic-metabolic.hl7")]) == 0
    assert json.loads(capsys.readouterr().out)["resourceType"] == "Bundle"


def test_cli_tz_offset_option(tmp_path, capsys):
    msg = tmp_path / "m.hl7"
    msg.write_text(oru())  # OBR-7 has no offset
    assert main(["convert", str(msg), "--tz-offset", "-05:00"]) == 0
    bundle = json.loads(capsys.readouterr().out)
    report = [e["resource"] for e in bundle["entry"]
              if e["resource"]["resourceType"] == "DiagnosticReport"][0]
    assert report["effectiveDateTime"] == "2026-12-01T08:30:00-05:00"


def test_cli_rejects_bad_tz_offset(tmp_path, capsys):
    msg = tmp_path / "m.hl7"
    msg.write_text(oru())
    assert main(["convert", str(msg), "--tz-offset", "EST"]) == 2
    assert "--tz-offset" in capsys.readouterr().err


def test_cli_unknown_status_exits_2(tmp_path, capsys):
    msg = tmp_path / "bad.hl7"
    msg.write_text(oru(obs_status="Z"))
    assert main(["convert", str(msg)]) == 2
    err = capsys.readouterr().err
    assert 'OBX-11: unsupported value "Z"' in err


def test_cli_parse_error_exits_2(tmp_path, capsys):
    msg = tmp_path / "adt.hl7"
    msg.write_text("MSH|^~\\&|A|B|C|D|202612010900||ADT^A01|1|P|2.5.1\rPID|1||X\r")
    assert main(["convert", str(msg)]) == 2
    assert "MSH-9" in capsys.readouterr().err


def test_cli_missing_file_exits_1(tmp_path, capsys):
    assert main(["convert", str(tmp_path / "nope.hl7")]) == 1
    assert "not found" in capsys.readouterr().err


def test_dumps_keeps_decimal_precision():
    text = dumps({"value": Decimal("1.50"), "other": Decimal("4"), "s": "1.50"})
    assert '"value": 1.50' in text and '"other": 4' in text and '"s": "1.50"' in text
    assert json.loads(text)["value"] == 1.5
