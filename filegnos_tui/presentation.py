"""Presentation helpers; all classifications come from API responses."""

import json
import unicodedata


def clean(value):
    """Keep terminal controls and directional overrides out of labels."""
    return "".join(char if not unicodedata.category(char).startswith("C") else "�"
                   for char in str(value))


def size(value):
    if value is None:
        return "unknown"
    amount = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if abs(amount) < 1024 or unit == "PiB":
            return f"{amount:,.0f} {unit}" if unit == "B" else f"{amount:,.1f} {unit}"
        amount /= 1024


def dump(value):
    # Escaped controls also make the raw evidence safe to render in a terminal.
    return json.dumps(value, indent=2, ensure_ascii=True, sort_keys=True)


def accounting_note(report):
    flags = []
    if not report.get("coverage_complete", False):
        flags.append(f"PARTIAL COVERAGE ({report.get('gap_count', '?')} gaps)")
    if not report.get("measurement_complete", False):
        flags.append("INCOMPLETE MEASUREMENT")
    for field, label in (("unknown_identities", "unknown identities"),
                         ("inconsistent_identities", "inconsistent identities"),
                         ("unavailable_blocks", "files with unavailable allocation")):
        if report.get(field):
            flags.append(f"{report[field]} {label}")
    if report.get("shared_bytes"):
        flags.append(f"{size(report['shared_bytes'])} shared across branches (not extra bytes)")
    return " · ".join(flags) or "Coverage and measurement complete for the saved checkpoint"
