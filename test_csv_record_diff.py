
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import csv_record_diff


class CsvRecordDiffTests(unittest.TestCase):
    def run_diff(self, before, after, *options):
        with tempfile.TemporaryDirectory() as directory:
            old = Path(directory, "before.csv")
            new = Path(directory, "after.csv")
            old.write_bytes(before.encode("utf-8"))
            new.write_bytes(after.encode("utf-8"))

            output, error = io.StringIO(), io.StringIO()

            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                status = csv_record_diff.main(
                    [str(old), str(new), "--key", "id", *options]
                )

            return (
                status,
                json.loads(output.getvalue()) if output.getvalue() else None,
                error.getvalue(),
            )

    def test_ignores_requested_column(self):
        status, report, error = self.run_diff(
            "id,status,timestamp\n1,queued,10:00\n",
            "id,status,timestamp\n1,queued,10:30\n",
            "--ignore-column", "timestamp",
        )
        self.assertEqual(status, 0)
        self.assertEqual(report["changed"], [])
        self.assertEqual(error, "")

    def test_rejects_ignored_key_column(self):
        status, report, error = self.run_diff(
            "id,status\n1,queued\n",
            "id,status\n1,done\n",
            "--ignore-column", "id",
        )
        self.assertEqual(status, 2)
        self.assertIsNone(report)
        self.assertIn("cannot ignore key columns", error)

    def test_rejects_column_missing_from_one_snapshot(self):
        status, report, error = self.run_diff(
            "id,status,timestamp\n1,queued,10:00\n",
            "id,status\n1,queued\n",
            "--ignore-column", "timestamp",
        )
        self.assertEqual(status, 2)
        self.assertIsNone(report)
        self.assertIn("unknown columns", error)

    def test_ignored_column_does_not_hide_schema_changes(self):
        status, report, error = self.run_diff(
            "id,status,timestamp\n1,queued,10:00\n",
            "id,status,timestamp,priority\n1,queued,10:30,high\n",
            "--ignore-column", "timestamp",
        )
        self.assertEqual(status, 1)
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["added_columns"], ["priority"])
        self.assertEqual(error, "")

    def test_added_removed_and_changed(self):
        status, report, _ = self.run_diff(
            "id,status,note\r\n001,queued,\"line\nbreak\"\r\n002,done,x\r\n",
            "note,id,status,priority\r\n\"line\nbreak\",001,done,high\r\ny,003,queued,low\r\n",
        )
        self.assertEqual(status, 1)
        self.assertEqual(report["added"], [["003"]])
        self.assertEqual(report["removed"], [["002"]])
        self.assertEqual(report["changed"], [{"key": ["001"], "columns": ["status"]}])
        self.assertEqual(report["added_columns"], ["priority"])
        self.assertTrue(report["column_order_changed"])

    def test_row_order_and_bom_do_not_change_result(self):
        status, report, _ = self.run_diff(
            "\ufeffid,code\n1,a\n2,a\n", "id,code\n2,a\n1,a\n", "--key", "code"
        )
        self.assertEqual(status, 0)
        self.assertEqual(report["counts"], {"added": 0, "removed": 0, "changed": 0})

    def test_summary_omits_record_keys(self):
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
        status, report, _ = self.run_diff("id,old\n", "id,new\n")
        self.assertEqual(status, 1)
        self.assertEqual(report["removed_columns"], ["old"])
        self.assertEqual(report["added_columns"], ["new"])
        self.assertFalse(report["column_order_changed"])

    def test_rejects_invalid_data_instead_of_guessing(self):
        for invalid in (
            "id,id\n1,2\n",
            "code\n1\n",
            "id,x\n1\n",
            "id,x\n,blank\n",
            "id,x\n1,a\n1,b\n",
            'id,x\n1,"unfinished',
        ):
            with self.subTest(invalid=invalid):
                status, report, error = self.run_diff("id,x\n1,a\n", invalid)
                self.assertEqual(status, 2)
                self.assertIsNone(report)
                self.assertTrue(error)


if __name__ == "__main__":
    unittest.main()
