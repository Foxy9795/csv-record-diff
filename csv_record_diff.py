
import argparse
import csv
import json
import sys
from pathlib import Path


def read_snapshot(path, keys):
    """Read a CSV snapshot and index its records by the specified key columns."""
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
    """Compare two CSV snapshots while excluding selected columns from change detection."""
    ignore_columns = ignore_columns or []

    old_header, old = read_snapshot(before, keys)
    new_header, new = read_snapshot(after, keys)

    if set(keys) & set(ignore_columns):
        raise ValueError("--ignore-column cannot include key columns")

    for path, header in (
        (before, old_header),
        (after, new_header),
    ):
        missing = [
            name for name in ignore_columns
            if name not in header
        ]

        if missing:
            raise ValueError(
                f"{path}: missing ignored columns: {', '.join(missing)}"
            )

    common_columns = sorted(
        (set(old_header) & set(new_header))
        - set(keys)
        - set(ignore_columns)
    )

    changed = []

    for key in sorted(old.keys() & new.keys()):
        columns = [
            name for name in common_columns
            if old[key][name] != new[key][name]
        ]

        if columns:
            changed.append({
                "key": key,
                "columns": columns,
            })

    shared = set(old_header) & set(new_header)

    old_order = [name for name in old_header if name in shared]
    new_order = [name for name in new_header if name in shared]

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
    """Parse command-line arguments, compare snapshots, and print the report."""
    argument_parser = argparse.ArgumentParser(description=__doc__)

    argument_parser.add_argument("before", type=Path)
    argument_parser.add_argument("after", type=Path)

    argument_parser.add_argument(
        "--key",
        action="append",
        required=True,
        help="Column name; repeat for a composite key",
    )

    argument_parser.add_argument(
        "--ignore-column",
        action="append",
        default=[],
        help=(
            "Column to exclude when detecting changed records; "
            "repeat to ignore multiple columns"
        ),
    )

    argument_parser.add_argument(
        "--summary",
        action="store_true",
        help="Omit record keys from the report",
    )

    args = argument_parser.parse_args(argv)

    if len(args.key) != len(set(args.key)):
        argument_parser.error("--key column names must be distinct")

    if len(args.ignore_column) != len(set(args.ignore_column)):
        argument_parser.error(
            "--ignore-column names must be distinct"
        )

    if set(args.key) & set(args.ignore_column):
        argument_parser.error(
            "--ignore-column cannot include key columns"
        )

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
