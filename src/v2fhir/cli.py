"""Command line: v2fhir convert <file.hl7> [--out bundle.json] [--tz-offset -05:00]

Exit codes: 0 converted, 1 file not found or output can't be written, 2 message could not be parsed or mapped.
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import sys
from decimal import Decimal
from pathlib import Path

from v2fhir.build import build_bundle
from v2fhir.mapping import MappingError
from v2fhir.parse import ParseError, parse_oru

_OFFSET = re.compile(r"^[+-](0\d|1[0-4]):[0-5]\d$")


def dumps(bundle: dict) -> str:
    """JSON with numbers written exactly as the lab sent them (1.50 stays 1.50).
    The json module can only write floats, which drop trailing zeros, so Decimals
    are written as strings carrying a random per-call marker (so no input text can
    imitate it) and then unquoted. Plain notation only: never 1E-7."""
    marker = f"__decimal_{secrets.token_hex(8)}__"

    def mark(obj):
        if isinstance(obj, Decimal):
            return f"{marker}{format(obj, 'f')}"
        raise TypeError(f"Not JSON serializable: {type(obj).__name__}")
    text = json.dumps(bundle, indent=2, default=mark, ensure_ascii=False)
    return re.sub(rf'"{marker}(-?[0-9.]+)"', r"\1", text)


def _read(path: Path) -> str:
    """HL7 v2 feeds are often ASCII or ISO-8859-1 rather than UTF-8."""
    data = path.read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="v2fhir", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    convert = sub.add_parser("convert", help="Convert one ORU^R01 message to a FHIR transaction Bundle")
    convert.add_argument("file", type=Path)
    convert.add_argument("--out", type=Path, help="write JSON here instead of standard output")
    convert.add_argument("--tz-offset", help='offset for times sent without one, e.g. "-05:00"')
    argv = list(sys.argv[1:] if argv is None else argv)
    # argparse reads "-05:00" as an option; join it to its flag so both spellings work.
    for i, arg in enumerate(argv[:-1]):
        if arg == "--tz-offset":
            argv[i:i + 2] = [f"--tz-offset={argv[i + 1]}"]
            break
    args = parser.parse_args(argv)

    if args.tz_offset is not None and not _OFFSET.match(args.tz_offset):
        print(f'--tz-offset: expected a form like "-05:00", got "{args.tz_offset}"', file=sys.stderr)
        return 2
    if not args.file.is_file():
        print(f"{args.file}: file not found", file=sys.stderr)
        return 1
    try:
        bundle = build_bundle(parse_oru(_read(args.file)), default_offset=args.tz_offset)
    except (ParseError, MappingError) as exc:
        print(f"{args.file}: {exc}", file=sys.stderr)
        return 2

    text = dumps(bundle) + "\n"
    if args.out:
        try:
            args.out.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"{args.out}: cannot write ({exc.strerror})", file=sys.stderr)
            return 1
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
