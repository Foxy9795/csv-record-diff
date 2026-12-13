# CSV Record Diff

Review two CSV exports by a stable key. The JSON report identifies added and removed records, names the columns that changed for matching records, and reports column additions, removals, and reordering. Row order is irrelevant.

Requires Python 3.11 or newer. There are no runtime dependencies.

## Usage

```bash
python csv_record_diff.py before.csv after.csv --key id
```

Ignore a column when detecting changed records:

```bash
python csv_record_diff.py before.csv after.csv --key id --ignore-column timestamp
```

Ignore multiple columns by repeating the option:

```bash
python csv_record_diff.py before.csv after.csv --key id --ignore-column timestamp --ignore-column updated_at
```

Repeat `--key` for a composite key. Keys and field values are compared exactly, so `001` and `1` are distinct.

Inputs must be comma-delimited UTF-8, with an optional BOM, a unique nonblank header, and one nonblank unique key per record. Malformed quotes and uneven row widths are rejected. Both snapshots are read into memory.

## Reports

The detailed report includes record keys and column names. It omits old and new cell values. Use `--summary` to omit record keys too.

Ignored columns must exist in both snapshots and cannot be key columns. Ignoring columns affects only changed-record detection. Schema differences and added or removed records are still reported.

## Exit codes

- `0` – Identical records and schema.
- `1` – Differences detected.
- `2` – Invalid input or command.

## Testing

Run the test suite with:

```bash
python -m unittest discover -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for bug reports and pull requests.