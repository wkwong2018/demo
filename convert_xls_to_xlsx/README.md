# convert_xls_to_xlsx

Convert a legacy Excel `.xls` file to modern `.xlsx` — on any operating
system, with **no Microsoft Excel installed**.

This replaces the original `convert_xls_to_xlsx.vbs`, which only ran on
Windows, required Excel (via COM automation), and had the input path
hard-coded to `C:\YourFolder\YourFile.xls`. The Python version takes the
file from the command line and reads/writes the formats directly with
[xlrd](https://pypi.org/project/xlrd/) and
[openpyxl](https://pypi.org/project/openpyxl/).

## Install

Requires Python 3.10+.

```bash
pip install -r requirements.txt
```

(`xlwt` in the requirements is only needed to regenerate the sample file;
the converter itself uses just `xlrd` and `openpyxl`.)

## Usage

```bash
# Convert sample.xls -> sample.xlsx in the same folder
python convert_xls_to_xlsx.py sample.xls

# Choose the output path
python convert_xls_to_xlsx.py sample.xls --output converted/report.xlsx

# Allow replacing an existing .xlsx (refused by default)
python convert_xls_to_xlsx.py sample.xls --overwrite
```

Behaviour:

- The source `.xls` is **never deleted**.
- An existing output `.xlsx` is **never overwritten** unless you pass
  `--overwrite`.
- Exit code `0` on success; `2` with a clear message on stderr for a
  missing file, a file that is already `.xlsx`, an unsupported extension,
  a corrupt/unreadable `.xls`, or an output path that already exists.
- The output is written to a temporary file first and moved into place, so
  a failed conversion never leaves a half-written `.xlsx` behind.

## Sample file

`sample.xls` contains only invented data (a tiny "Sales" sheet plus a
"Notes" sheet) — no real customer, employer or personal information.
Regenerate it any time with:

```bash
python make_sample.py
```

## Tests

```bash
python -m unittest discover -s tests
```

The tests drive the real command-line interface and cover successful
conversion (sheet names, text, numbers, dates and merged cells), a custom
output path, the no-overwrite default, and the already-`.xlsx` /
missing-file / unsupported-extension / corrupt-file errors.

## Limitations

- Cell **values**, sheet names, merged cells and dates are preserved.
  Formulas are converted to their last calculated values (that is all the
  `.xls` format stores for a reader like xlrd). If a file's formatting
  info cannot be read, the converter still converts the values but prints
  a warning that merged cells may not be preserved.
- Styling (fonts, colours, borders), charts, images, macros and print
  settings are **not** carried over — this is a data conversion tool, not
  a pixel-perfect re-render. For full fidelity, open the file in Excel or
  LibreOffice and use "Save As".
- Very large workbooks are loaded into memory; fine for typical legacy
  spreadsheets, not a streaming converter.
