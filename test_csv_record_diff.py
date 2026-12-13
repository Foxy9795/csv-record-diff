
"""Tests for CSV snapshot comparison."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import csv_record_diff


class CsvRecordDiffTests(unittest.TestCase):
    """Test CSV snapshot comparison and command-line behavior."""

    def run_diff(self, before, after, *options):
        """Run the CLI against temporary CSV files and capture its output."""
        with tempfile.TemporaryDirectory() as directory:
            old = Path(directory, "before.csv")
            new = Path(directory, "after.csv")

            old.write_bytes(before.encode("utf-8"))
            new.write_bytes(after.encode("utf-8"))

            output = io.StringIO()
            error = io.StringIO()

            with (
                contextlib.redirect_stdout(output),
                contextlib.redirect_stderr(error),
            ):
                try:
                    status = csv_record_diff.main([
                        str(old),
                        str(new),
                        "--key",
                        "id",
                        *options,
                    ])
                except SystemExit as exception:
                    status = exception.code

            report = (
                json.loads(output.getvalue())
                if output.getvalue()
                else None
            )

            return status, report, error.getvalue()

    def test_added_removed_and_changed(self):
        """Report added, removed, changed records and schema differences."""
        status, report, _ = self.run_diff(
            "id,status,note\r\n001,queued,\"line\nbreak\"\r\n002,done,x\r\n",
            "note,id,status,priority\r\n"
            "\"line\nbreak\",001,done,high\r\ny,003,queued,low\r\n",
        )

        self.assertEqual(status, 1)
        self.assertEqual(report["added"], [["003"]])
        self.assertEqual(report["removed"], [["002"]])
        self.assertEqual(
            report["changed"],
            [{"key": ["001"], "columns": ["status"]}],
        )
        self.assertEqual(report["added_columns"], ["priority"])
        self.assertTrue(report["column_order_changed"])

    def test_row_order_and_bom_do_not_change_result(self):
        """Ignore row ordering and UTF-8 BOM differences."""
        status, report, _ = self.run_diff(
            "\ufeffid,code\n1,a\n2,a\n",
            "id,code\n2,a\n1,a\n",
            "--key",
            "code",
        )

        self.assertEqual(status, 0)
        self.assertEqual(
            report["counts"],
            {"added": 0, "removed": 0, "changed": 0},
        )

    def test_summary_omits_record_keys(self):
        """Ensure summary output does not reveal record keys."""
        status, report, _ = self.run_diff(
            "id,label\nsecret,old\n",
            "id,label\nsecret,new\n",
            "--summary",
        )

        self.assertEqual(status, 1)
        self.assertEqual(report["counts"]["changed"], 1)
        self.assertNotIn("secret", json.dumps(report))
        self.assertNotIn("changed", report)

    def test_header_changes_reported_for_empty_snapshots(self):
        """Report schema changes even when snapshots contain no records."""
        status, report, _ = self.run_diff(
            "id,old\n",
            "id,new\n",
        )

        self.assertEqual(status, 1)
        self.assertEqual(report["removed_columns"], ["old"])
        self.assertEqual(report["added_columns"], ["new"])
        self.assertFalse(report["column_order_changed"])

    def test_rejects_invalid_data_instead_of_guessing(self):
        """Reject malformed CSV data and invalid record keys."""
        invalid_snapshots = (
            "id,id\n1,2\n",
            "code\n1\n",
            "id,x\n1\n",
            "id,x\n,blank\n",
            "id,x\n1,a\n1,b\n",
            'id,x\n1,"unfinished',
        )

        for invalid in invalid_snapshots:
            with self.subTest(invalid=invalid):
                status, report, error = self.run_diff(
                    "id,x\n1,a\n",
                    invalid,
                )

                self.assertEqual(status, 2)
                self.assertIsNone(report)
                self.assertTrue(error)

    def test_ignores_volatile_column(self):
        """Ignore timestamp-only changes."""
        status, report, _ = self.run_diff(
            "id,status,updated_at\n1,active,2026-01-01\n",
            "id,status,updated_at\n1,active,2026-01-02\n",
            "--ignore-column",
            "updated_at",
        )

        self.assertEqual(status, 0)
        self.assertEqual(report["changed"], [])

    def test_reports_business_changes_when_volatile_column_is_ignored(self):
        """Report business changes while ignoring timestamp changes."""
        status, report, _ = self.run_diff(
            "id,status,updated_at\n1,active,2026-01-01\n",
            "id,status,updated_at\n1,inactive,2026-01-02\n",
            "--ignore-column",
            "updated_at",
        )

        self.assertEqual(status, 1)
        self.assertEqual(
            report["changed"],
            [{"key": ["1"], "columns": ["status"]}],
        )

    def test_accepts_multiple_ignored_columns(self):
        """Allow multiple repeatable ignore-column arguments."""
        status, report, _ = self.run_diff(
            "id,status,updated_at,exported_at\n1,active,old,old\n",
            "id,status,updated_at,exported_at\n1,active,new,new\n",
            "--ignore-column",
            "updated_at",
            "--ignore-column",
            "exported_at",
        )

        self.assertEqual(status, 0)
        self.assertEqual(report["changed"], [])

    def test_rejects_ignored_key_column(self):
        """Reject attempts to ignore a key column."""
        status, report, error = self.run_diff(
            "id,status\n1,active\n",
            "id,status\n1,active\n",
            "--ignore-column",
            "id",
        )

        self.assertEqual(status, 2)
        self.assertIsNone(report)
        self.assertIn("key", error.lower())

    def test_rejects_missing_ignored_column(self):
        """Reject ignored column names absent from both snapshots."""
        status, report, error = self.run_diff(
            "id,status\n1,active\n",
            "id,status\n1,active\n",
            "--ignore-column",
            "unknown",
        )

        self.assertEqual(status, 2)
        self.assertIsNone(report)
        self.assertTrue(error)

    def test_rejects_ignored_column_missing_from_one_snapshot(self):
        """Require ignored columns to exist in both snapshots."""
        status, report, error = self.run_diff(
            "id,status,updated_at\n1,active,old\n",
            "id,status\n1,active\n",
            "--ignore-column",
            "updated_at",
        )

        self.assertEqual(status, 2)
        self.assertIsNone(report)
        self.assertIn("missing ignored columns", error)

    def test_ignored_column_does_not_hide_schema_changes(self):
        """Keep schema differences visible when a column is ignored."""
        status, report, _ = self.run_diff(
            "id,status,updated_at\n1,active,old\n",
            "id,status\n1,active\n",
            "--ignore-column",
            "status",
        )

        self.assertEqual(status, 1)
        self.assertEqual(report["removed_columns"], ["updated_at"])

    def test_ignored_column_does_not_hide_added_or_removed_records(self):
        """Keep added and removed records visible when ignoring a column."""
        status, report, _ = self.run_diff(
            "id,status,updated_at\n1,active,old\n2,active,old\n",
            "id,status,updated_at\n1,active,new\n3,active,new\n",
            "--ignore-column",
            "updated_at",
        )

        self.assertEqual(status, 1)
        self.assertEqual(report["added"], [["3"]])
        self.assertEqual(report["removed"], [["2"]])
        self.assertEqual(report["changed"], [])

    def test_rejects_duplicate_ignored_columns(self):
        """Reject repeated occurrences of the same ignored column."""
        status, report, error = self.run_diff(
            "id,status\n1,active\n",
            "id,status\n1,active\n",
            "--ignore-column",
            "status",
            "--ignore-column",
            "status",
        )

        self.assertEqual(status, 2)
        self.assertIsNone(report)
        self.assertIn("distinct", error.lower())


if __name__ == "__main__":
    unittest.main()
