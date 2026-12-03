"""Compare two synthetic timing-manifest exports without hiding analysis drift."""

import argparse
from decimal import Decimal
import json
from pathlib import Path
import re
import sys

UNITS = {"ps": Decimal("1"), "ns": Decimal("1000")}
METADATA = ("design", "corner", "mode", "constraints_id")
PATH_FIELDS = ("start", "end", "check", "slack")
VALUE = re.compile(r"[+-]?[0-9]{1,12}(?:\.[0-9]{1,12})?")
MAX_BYTES = 1_000_000


def no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def reject_constant(token):
    raise ValueError(f"invalid JSON constant: {token}")


def validate_fields(value, expected, label):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise ValueError(f"{label} must have exactly these fields: {', '.join(expected)}")


def atom(value, label):
    if not isinstance(value, str) or not value or len(value) > 200 or value.strip() != value:
        raise ValueError(f"{label} must be a nonempty, unpadded string of at most 200 characters")
    if any(not c.isprintable() for c in value):
        raise ValueError(f"{label} must contain only printable characters")
    return value


def load(file):
    with file.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"{file.name}: manifest exceeds {MAX_BYTES} bytes")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates, parse_constant=reject_constant)
    validate_fields(data, (*METADATA, "unit", "paths"), "manifest")
    meta = {name: atom(data[name], name) for name in METADATA}
    unit = atom(data["unit"], "unit")
    if unit not in UNITS:
        raise ValueError("unit must be ps or ns")
    if not isinstance(data["paths"], list) or not data["paths"]:
        raise ValueError("paths must be a nonempty list")
    paths = {}
    for idx, row in enumerate(data["paths"]):
        validate_fields(row, PATH_FIELDS, f"paths[{idx}]")
        key = tuple(atom(row[field], field) for field in PATH_FIELDS[:-1])
        if key[2] not in ("setup", "hold"):
            raise ValueError("check must be setup or hold")
        if key in paths:
            raise ValueError(f"duplicate path: {key!r}")
        slack = row["slack"]
        if not isinstance(slack, str) or not VALUE.fullmatch(slack):
            raise ValueError("slack must be a decimal string with at most 12 digits on either side")
        paths[key] = Decimal(slack) * UNITS[unit]
    return meta, paths


def ps(number):
    return format(number.normalize() if number else Decimal(0), "f")


def path_name(key):
    return dict(zip(PATH_FIELDS[:-1], key))


def compare(baseline, candidate):
    b_meta, b_paths = baseline
    c_meta, c_paths = candidate
    changes = [
        {"field": field, "baseline": b_meta[field], "candidate": c_meta[field]}
        for field in METADATA if b_meta[field] != c_meta[field]
    ]
    missing = sorted(b_paths.keys() - c_paths.keys())
    added = sorted(c_paths.keys() - b_paths.keys())
    if changes or missing or added:
        return {
            "status": "withheld",
            "metadata_changes": changes,
            "missing_paths": [path_name(key) for key in missing],
            "added_paths": [path_name(key) for key in added],
        }
    return {
        "status": "comparable",
        "unit": "ps",
        "paths": [
            {
                **path_name(key),
                "baseline_slack": ps(b_paths[key]),
                "candidate_slack": ps(c_paths[key]),
                "delta": ps(c_paths[key] - b_paths[key]),
            }
            for key in sorted(b_paths)
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        result = compare(load(args.baseline), load(args.candidate))
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 64
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "comparable" else 2


if __name__ == "__main__":
    raise SystemExit(main())
