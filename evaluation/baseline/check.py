"""Checks the final state of a baseline task from the saved workbook: no judgment, no model.

    cd gnomon
    uv run python ../evaluation/baseline/check.py            # every workbook in baseline/workbooks
    uv run python ../evaluation/baseline/check.py A1 path/to/A1.xlsx

Tasks (on copies of presentation/demo/Orders.xlsx: A1:I151, Total in H, Qty in F, Region in D):
  A1  conditional formatting on the Total column (H) that highlights values above 1000
  A2  conditional formatting on the Qty column (F) that highlights values of 10 or more
  B1  a PivotTable on another sheet: Total summed by Region
  B2  a PivotTable on another sheet: Qty summed by Product
Fresh cases (evaluation/fresh-cases.md), same workbook:
  F1  filter buttons on the header row (AutoFilter on A1:I151)
  F2  the header row frozen (panes frozen at A2)
  F3  =AVERAGE(G2:G151) in a cell below the table
"""
import sys
from pathlib import Path

from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent


def cf_rules(ws, col):
    out = []
    for rng in ws.conditional_formatting:
        if any(str(r).startswith(col) or f":{col}" in str(r) or str(r).startswith(f"{col}1") for r in rng.sqref.ranges):
            out += [(str(rng.sqref), r.type, r.operator, list(r.formula or [])) for r in rng.rules]
    return out


def check_cf(path, col, op_ok, value):
    ws = load_workbook(path)["Orders"]
    for sq, typ, op, f in cf_rules(ws, col):
        if typ == "cellIs" and op in op_ok and f and f[0].strip() == str(value):
            return True, f"{sq}: {op} {f[0]}"
    return False, f"rules on {col}: {cf_rules(ws, col) or 'none'}"


def check_pivot(path, field_rows, field_data):
    wb = load_workbook(path)
    for ws in wb.worksheets:
        if ws.title == "Orders":
            continue
        for p in getattr(ws, "_pivots", []):
            names = [f.name for f in p.cache.cacheFields]
            rows = [names[i.x] for i in (p.rowFields or []) if i.x is not None and i.x >= 0]
            data = [names[d.fld] for d in (p.dataFields or [])]
            if field_rows in rows and field_data in data:
                return True, f"{ws.title}: rows {rows}, values {data}"
            return False, f"{ws.title}: rows {rows}, values {data}"
    return False, "no PivotTable on another sheet"


def check_filter_buttons(path):
    ref = load_workbook(path)["Orders"].auto_filter.ref
    return bool(ref) and ref.startswith("A1") and ref.endswith("151"), f"auto_filter = {ref}"


def check_frozen_header(path):
    fp = load_workbook(path)["Orders"].freeze_panes
    return fp == "A2", f"freeze_panes = {fp}"


def check_average_price(path):
    ws = load_workbook(path)["Orders"]
    for row in ws.iter_rows(min_row=152, max_row=160):
        for c in row:
            if isinstance(c.value, str) and c.value.upper().replace(" ", "").startswith("=AVERAGE(G2:G151"):
                return True, f"{c.coordinate}: {c.value}"
    return False, "no =AVERAGE(G2:G151) below the table"


CHECKS = {
    "F1": check_filter_buttons,
    "F2": check_frozen_header,
    "F3": check_average_price,
    "A1": lambda p: check_cf(p, "H", ("greaterThan",), 1000),
    "A2": lambda p: check_cf(p, "F", ("greaterThanOrEqual",), 10),
    "B1": lambda p: check_pivot(p, "Region", "Total"),
    "B2": lambda p: check_pivot(p, "Product", "Qty"),
}


def main():
    if len(sys.argv) == 3:
        jobs = [(sys.argv[1], Path(sys.argv[2]))]
    else:
        jobs = [(p.stem.split("_")[0], p) for p in sorted((HERE / "workbooks").glob("*.xlsx"))]
    for task, path in jobs:
        ok, why = CHECKS[task](path)
        print(f"{path.name:28} {task}  {'PASS' if ok else 'FAIL'}  {why}")


if __name__ == "__main__":
    main()
