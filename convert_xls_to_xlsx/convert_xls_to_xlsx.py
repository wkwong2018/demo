#!/usr/bin/env python3
"""Convert a legacy Excel .xls file to .xlsx, without needing Excel.

Reads the .xls workbook with xlrd and writes .xlsx with openpyxl, so it
runs on Windows, macOS and Linux with no Microsoft Excel installed.

Safety defaults: an existing .xlsx is never overwritten (pass --overwrite
to allow it) and the source .xls is never deleted.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

import xlrd
from openpyxl import Workbook
from openpyxl.utils import get_column_letter


class ConversionError(Exception):
    """An expected, user-facing conversion problem."""


def _cell_value(book: xlrd.Book, cell: xlrd.sheet.Cell):
    """Translate one xlrd cell into a value openpyxl can write."""
    if cell.ctype == xlrd.XL_CELL_EMPTY or cell.ctype == xlrd.XL_CELL_BLANK:
        return None
    if cell.ctype == xlrd.XL_CELL_DATE:
        # xlrd stores dates as serial numbers; convert to a real datetime
        # so the .xlsx keeps a date, not a bare number.
        return xlrd.xldate_as_datetime(cell.value, book.datemode)
    if cell.ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(cell.value)
    if cell.ctype == xlrd.XL_CELL_ERROR:
        # Keep the error visible as text (e.g. "#DIV/0!") instead of
        # silently dropping it.
        return xlrd.error_text_from_code.get(cell.value, "#ERROR!")
    return cell.value  # text or number


def _open_workbook(input_path: Path) -> xlrd.Book:
    """Open the .xls with formatting info so merged cells are loaded.

    xlrd only populates ``sheet.merged_cells`` when ``formatting_info=True``;
    without it merged ranges are silently empty. If a particular file cannot
    be read with formatting info but reads fine without it, fall back and
    warn loudly on stderr that merged cells may be lost, rather than
    silently dropping them or failing the whole conversion unexplained.
    A file that cannot be read either way is a clear ConversionError.
    """
    try:
        return xlrd.open_workbook(str(input_path), formatting_info=True)
    except Exception as formatting_exc:
        try:
            book = xlrd.open_workbook(str(input_path))
        except Exception as exc:  # corrupt file, or not really an .xls
            raise ConversionError(
                f"cannot read {input_path.name} as .xls: {exc}"
            ) from exc
        print(
            f"warning: could not read formatting info from "
            f"{input_path.name} ({formatting_exc}); converting cell values "
            f"only, merged cells may not be preserved",
            file=sys.stderr,
        )
        return book


def convert(input_path: Path, output_path: Path, overwrite: bool = False) -> Path:
    """Convert input_path (.xls) to output_path (.xlsx). Returns output_path."""
    if not input_path.exists():
        raise ConversionError(f"input file not found: {input_path}")
    if not input_path.is_file():
        raise ConversionError(f"input is not a file: {input_path}")

    suffix = input_path.suffix.lower()
    if suffix == ".xlsx":
        raise ConversionError(
            f"{input_path.name} is already .xlsx; no conversion needed"
        )
    if suffix != ".xls":
        raise ConversionError(
            f"unsupported file type '{suffix or '(none)'}': only .xls can be converted"
        )
    if output_path.suffix.lower() != ".xlsx":
        raise ConversionError(f"output must end in .xlsx: {output_path}")
    if output_path.resolve() == input_path.resolve():
        raise ConversionError("output path must differ from the input path")
    if output_path.exists() and not overwrite:
        raise ConversionError(
            f"output already exists: {output_path} (use --overwrite to replace it)"
        )
    if not output_path.parent.exists():
        raise ConversionError(f"output folder does not exist: {output_path.parent}")

    book = _open_workbook(input_path)

    if book.nsheets == 0:
        raise ConversionError(f"{input_path.name} contains no sheets")

    workbook = Workbook()
    workbook.remove(workbook.active)  # drop the default sheet; add real ones
    for sheet in book.sheets():
        ws = workbook.create_sheet(title=sheet.name)
        # Only the top-left cell of a merged range holds the value; the
        # rest become read-only MergedCells in openpyxl once merged, so
        # never try to write into them.
        merged_secondary = {
            (r, c)
            for rlo, rhi, clo, chi in sheet.merged_cells
            for r in range(rlo, rhi)
            for c in range(clo, chi)
            if (r, c) != (rlo, clo)
        }
        for row_idx in range(sheet.nrows):
            for col_idx in range(sheet.ncols):
                if (row_idx, col_idx) in merged_secondary:
                    continue
                value = _cell_value(book, sheet.cell(row_idx, col_idx))
                if value is not None:
                    ws.cell(row=row_idx + 1, column=col_idx + 1, value=value)
        for rlo, rhi, clo, chi in sheet.merged_cells:
            ws.merge_cells(
                start_row=rlo + 1,
                start_column=clo + 1,
                end_row=rhi,
                end_column=chi,
            )
        # Keep columns readable instead of the narrow default width.
        for col_idx in range(sheet.ncols):
            ws.column_dimensions[get_column_letter(col_idx + 1)].width = 16

    # Write to a temp file in the same folder, then move into place, so a
    # failure mid-write never leaves a half-written .xlsx behind (and with
    # --overwrite, the old file survives a failed conversion).
    fd, tmp_name = tempfile.mkstemp(
        dir=output_path.parent, prefix=output_path.stem + ".", suffix=".tmp"
    )
    os.close(fd)
    try:
        workbook.save(tmp_name)
        os.replace(tmp_name, output_path)
    except Exception as exc:
        Path(tmp_name).unlink(missing_ok=True)
        raise ConversionError(f"cannot write {output_path}: {exc}") from exc
    return output_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Convert a legacy Excel .xls file to .xlsx (no Excel needed)."
    )
    parser.add_argument("input", help="path to the .xls file to convert")
    parser.add_argument(
        "-o",
        "--output",
        help="output .xlsx path (default: input name with .xlsx extension)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace the output file if it already exists",
    )
    args = parser.parse_args(argv)

    input_path = Path(args.input)
    output_path = (
        Path(args.output) if args.output else input_path.with_suffix(".xlsx")
    )
    try:
        result = convert(input_path, output_path, overwrite=args.overwrite)
    except ConversionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"converted: {input_path} -> {result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
