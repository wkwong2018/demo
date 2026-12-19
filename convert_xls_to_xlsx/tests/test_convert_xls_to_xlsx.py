"""Tests for convert_xls_to_xlsx.py, run through its real CLI.

    python -m unittest discover -s tests
"""

import contextlib
import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import xlrd
import xlwt
from openpyxl import load_workbook

SCRIPT = Path(__file__).resolve().parent.parent / "convert_xls_to_xlsx.py"


def make_xls(path: Path) -> Path:
    """Write a small synthetic .xls (two sheets, text/number/date cells)."""
    book = xlwt.Workbook()
    sales = book.add_sheet("Sales")
    sales.write(0, 0, "Product")
    sales.write(0, 1, "Quantity")
    sales.write(0, 2, "Order date")
    sales.write(1, 0, "Notebook")
    sales.write(1, 1, 12)
    style = xlwt.XFStyle()
    style.num_format_str = "YYYY-MM-DD"
    sales.write(1, 2, date(2026, 1, 5), style)
    book.add_sheet("Notes").write(0, 0, "Synthetic test data.")
    book.save(str(path))
    return path


class ConvertXlsToXlsxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
        )

    def test_successful_conversion(self):
        source = make_xls(self.dir / "sales.xls")
        result = self.run_cli(str(source))
        self.assertEqual(result.returncode, 0, result.stderr)

        output = self.dir / "sales.xlsx"
        self.assertTrue(output.exists())
        self.assertTrue(source.exists(), "source .xls must not be deleted")

        book = load_workbook(output)
        self.assertEqual(book.sheetnames, ["Sales", "Notes"])
        sales = book["Sales"]
        self.assertEqual(sales["A1"].value, "Product")
        self.assertEqual(sales["A2"].value, "Notebook")
        self.assertEqual(sales["B2"].value, 12)
        self.assertEqual(sales["C2"].value, datetime(2026, 1, 5))
        self.assertEqual(book["Notes"]["A1"].value, "Synthetic test data.")

    def test_custom_output_path(self):
        source = make_xls(self.dir / "sales.xls")
        output = self.dir / "renamed.xlsx"
        result = self.run_cli(str(source), "--output", str(output))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(output.exists())
        self.assertFalse((self.dir / "sales.xlsx").exists())

    def test_existing_output_is_not_overwritten_by_default(self):
        source = make_xls(self.dir / "sales.xls")
        self.assertEqual(self.run_cli(str(source)).returncode, 0)
        again = self.run_cli(str(source))
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("already exists", again.stderr)
        forced = self.run_cli(str(source), "--overwrite")
        self.assertEqual(forced.returncode, 0, forced.stderr)

    def test_already_xlsx_is_rejected(self):
        already = self.dir / "done.xlsx"
        already.write_bytes(b"not really a workbook")
        result = self.run_cli(str(already))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already .xlsx", result.stderr)

    def test_missing_file_is_rejected(self):
        result = self.run_cli(str(self.dir / "nope.xls"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not found", result.stderr)

    def test_unsupported_extension_is_rejected(self):
        csv_file = self.dir / "data.csv"
        csv_file.write_text("a,b\n1,2\n", encoding="utf-8")
        result = self.run_cli(str(csv_file))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsupported", result.stderr)

    def test_merged_cells_are_preserved(self):
        source = self.dir / "merged.xls"
        book = xlwt.Workbook()
        sheet = book.add_sheet("Report")
        sheet.write_merge(0, 1, 0, 2, "Merged title")
        sheet.write(2, 0, "below")
        book.save(str(source))

        result = self.run_cli(str(source))
        self.assertEqual(result.returncode, 0, result.stderr)

        converted = load_workbook(self.dir / "merged.xlsx")["Report"]
        self.assertEqual(
            [str(rng) for rng in converted.merged_cells.ranges], ["A1:C2"]
        )
        self.assertEqual(converted["A1"].value, "Merged title")
        self.assertEqual(converted["A3"].value, "below")

    def test_formatting_info_failure_warns_instead_of_silent_loss(self):
        # If formatting_info=True fails for a file that otherwise reads,
        # conversion still succeeds but must warn that merged cells may
        # be lost -- never drop them silently.
        source = make_xls(self.dir / "sales.xls")
        output = self.dir / "sales.xlsx"
        spec = importlib.util.spec_from_file_location("converter", SCRIPT)
        converter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(converter)

        real_open = xlrd.open_workbook

        def flaky_open(path, formatting_info=False):
            if formatting_info:
                raise RuntimeError("formatting info unavailable")
            return real_open(path)

        stderr = io.StringIO()
        with mock.patch.object(
            converter.xlrd, "open_workbook", side_effect=flaky_open
        ), contextlib.redirect_stderr(stderr):
            converter.convert(source, output)

        self.assertTrue(output.exists())
        self.assertIn("warning", stderr.getvalue())
        self.assertIn("merged cells may not be preserved", stderr.getvalue())

    def test_corrupt_xls_is_rejected(self):
        corrupt = self.dir / "broken.xls"
        corrupt.write_bytes(b"this is not an Excel file at all")
        result = self.run_cli(str(corrupt))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cannot read", result.stderr)
        self.assertFalse((self.dir / "broken.xlsx").exists())


if __name__ == "__main__":
    unittest.main()
