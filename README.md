
# CSV Record Diff

Review two CSV exports by a stable key. The JSON report identifies added and removed records, names the columns that changed for matching records, and reports column additions, removals, and reordering. Row order is irrelevant.

Requires Python 3.11 or newer. There are no runtime dependencies.

```sh
python csv_record_diff.py examples/before.csv examples/after.csv --key order_id
python csv_record_diff.py examples/before.csv examples/after.csv --key order_id --summary
```

Repeat `--key` for a composite key. Keys and field values are compared exactly, so `001` and `1` are distinct. Inputs must be comma-delimited UTF-8, with an optional BOM, a unique nonblank header, and one nonblank unique key per record. Malformed quotes and uneven row widths are rejected. Both snapshots are read into memory.

Use `--ignore-column` to exclude columns that change frequently but do not represent meaningful record changes, such as timestamps. Repeat the option to ignore multiple columns:

```sh
python csv_record_diff.py examples/before.csv examples/after.csv --key order_id --ignore-column updated_at
python csv_record_diff.py examples/before.csv examples/after.csv --key order_id --ignore-column updated_at --ignore-column exported_at
```

Ignored columns must exist in both snapshots, and key columns cannot be ignored. Ignoring a column affects only changed-record detection; schema differences and added or removed records are still reported.

The detailed report includes record keys and column names. It omits old and new cell values. Use `--summary` to omit record keys too.

Exit codes are **0** for identical records and schema, **1** for differences, and **2** for an invalid input or command. Run `python -m unittest discover -v` to test changes. See [CONTRIBUTING.md](CONTRIBUTING.md) for bug reports and pull requests.
