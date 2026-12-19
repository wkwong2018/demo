#!/usr/bin/env python3
"""Generate the synthetic sample.xls used by the README and the tests.

All data is invented; there is no real customer, employer or personal
information in it. Run this if sample.xls is missing:

    python make_sample.py            # writes sample.xls next to this script
    python make_sample.py out.xls    # or to a path you choose
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import xlwt


def make_sample(output_path: Path) -> Path:
    book = xlwt.Workbook()

    sales = book.add_sheet("Sales")
    headers = ["Product", "Quantity", "Unit price", "Order date"]
    for col, header in enumerate(headers):
        sales.write(0, col, header)
    rows = [
        ("Notebook", 12, 4.50, date(2026, 1, 5)),
        ("Pen set", 30, 2.25, date(2026, 1, 6)),
        ("Desk lamp", 4, 18.90, date(2026, 1, 7)),
    ]
    date_style = xlwt.XFStyle()
    date_style.num_format_str = "YYYY-MM-DD"
    for row_idx, (product, qty, price, ordered) in enumerate(rows, start=1):
        sales.write(row_idx, 0, product)
        sales.write(row_idx, 1, qty)
        sales.write(row_idx, 2, price)
        sales.write(row_idx, 3, ordered, date_style)

    notes = book.add_sheet("Notes")
    notes.write(0, 0, "Synthetic sample data for convert_xls_to_xlsx.")
    notes.write(1, 0, "Safe to delete; regenerate with make_sample.py.")

    book.save(str(output_path))
    return output_path


if __name__ == "__main__":
    target = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else Path(__file__).with_name("sample.xls")
    )
    print(f"wrote {make_sample(target)}")
