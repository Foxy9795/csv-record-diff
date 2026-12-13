"""Compare two UTF-8 CSV snapshots by one or more exact key columns."""

import argparse
import csv
import json
import sys
from pathlib import Path


def read_snapshot(path, keys):
    records = {}

    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        header = next(reader, [])

        if not header or any(not name.strip() for name in header):
            raise ValueError(f"{path}: expected nonblank column names")

        if len(header) != len(set(header)):
            raise ValueError(f"{path}: duplicate column names")

        missing = [key for key in keys if key not in header]
        if missing:
            raise ValueError(
                f"{path}: missing key columns: {', '.join(missing)}"
            )

        positions = [header.index(key) for key in keys]

        for number, cells in enumerate(reader, start=2):
            if len(cells) != len(header):
                raise ValueError(
                    f"{path}: record {number} has {len(cells)} cells, "
                    f"expected {len(header)}"
                )

            key = tuple(cells[index] for index in positions)

            if any(not value.strip() for value in key):
                raise ValueError(
                    f"{path}: blank key component in record {number}"
                )

            if key in records:
                raise ValueError(
                    f"{path}: duplicate key in record {number}"
                )

            records[key] = dict(zip(header, cells, strict=True))

    return header, records


def compare(before, after, keys, ignore_columns=None):
    ignore_columns = set(ignore_columns or [])

    old_header, old = read_snapshot(before, keys)
    new_header, new = read_snapshot(after, keys)

    # An ignored column must exist in BOTH snapshots.
    shared_columns = set(old_header) & set(new_header)
    invalid = ignore_columns - shared_columns

    if invalid:
        raise ValueError(
            f"unknown columns to ignore: {', '.join(sorted(invalid))}"
        )

    # Key columns must never be ignored.
    key_columns = ignore_columns & set(keys)

    if key_columns:
        raise ValueError(
            f"cannot ignore key columns: {', '.join(sorted(key_columns))}"
        )

    # Compare only shared, non-key, non-ignored columns.
    common_columns = sorted(
        shared_columns - set(keys) - ignore_columns
    )

    changed = []

    for key in sorted(old.keys() & new.keys()):
        columns = [
            name
            for name in common_columns
            if old[key][name] != new[key][name]
        ]

        if columns:
            changed.append({"key": key, "columns": columns})

    # Schema differences are reported independently of ignored columns.
    old_order = [name for name in old_header if name in shared_columns]
    new_order = [name for name in new_header if name in shared_columns]

    return {
        "key_columns": keys,
        "added_columns": sorted(set(new_header) - set(old_header)),
        "removed_columns": sorted(set(old_header) - set(new_header)),
        "column_order_changed": old_order != new_order,
        "added": sorted(new.keys() - old.keys()),
        "removed": sorted(old.keys() - new.keys()),
        "changed": changed,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)

    parser.add_argument(
        "--key",
        action="append",
        required=True,
        help="Column name; repeat for a composite key",
    )

    parser.add_argument(
        "--ignore-column",
        action="append",
        default=[],
        help=(
            "Column name to ignore when detecting changed records; "
            "repeat to ignore multiple columns"
        ),
    )

    parser.add_argument(
        "--summary",
        action="store_true",
        help="Omit record keys from the report",
    )

    args = parser.parse_args(argv)

    if len(args.key) != len(set(args.key)):
        parser.error("--key column names must be distinct")

    if len(args.ignore_column) != len(set(args.ignore_column)):
        parser.error("--ignore-column names must be distinct")

    try:
        report = compare(
            args.before,
            args.after,
            args.key,
            args.ignore_column,
        )
    except (OSError, ValueError, csv.Error) as error:
        print(error, file=sys.stderr)
        return 2

    counts = {
        name: len(report[name])
        for name in ("added", "removed", "changed")
    }

    report["counts"] = counts

    if args.summary:
        for name in counts:
            del report[name]

    print(json.dumps(report, indent=2))

    header_changed = (
        report["added_columns"]
        or report["removed_columns"]
        or report["column_order_changed"]
    )

    return int(bool(any(counts.values()) or header_changed))


if __name__ == "__main__":
    raise SystemExit(main())