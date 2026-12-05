"""Builds presentation/demo/Orders.xlsx, the workbook for the live Excel demo and the professor's fresh case.

Run from the repo root:  cd gnomon && uv run python ../presentation/make_demo_xlsx.py

150 orders, deliberately plain (no bold header, no number formats, no frozen panes, no table,
no validation) so the obvious requests all have something to do: freeze the header, restrict
Status to a list, highlight big orders, chart sales by region, sum, sort, filter, format.
Fictional data, fixed seed: the file is the same every time.
"""
import random
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

random.seed(503)
OUT = Path(__file__).resolve().parent / "demo" / "Orders.xlsx"

customers = ["Blue Harbor Cafe", "Kestrel Studio", "Olive Street Books", "Summit Dental", "Atlas Print Shop",
             "Maple Grove School", "Riverside Gym", "Lumen Design", "Cobalt Bikes", "Juniper Florists"]
regions = ["North", "South", "East", "West"]
products = {"Desk": 240, "Chair": 95, "Monitor": 180, "Keyboard": 45, "Lamp": 30, "Bookshelf": 130}
status = ["Delivered"] * 6 + ["Shipped"] * 3 + ["Pending"] * 2

wb = Workbook()
ws = wb.active
ws.title = "Orders"
ws.append(["Order ID", "Date", "Customer", "Region", "Product", "Qty", "Unit price", "Total", "Status"])
d = date(2026, 9, 1)
for i in range(150):
    d += timedelta(days=random.choice([0, 0, 1, 1, 2]))
    prod = random.choice(list(products))
    r = i + 2
    ws.append([1001 + i, d, random.choice(customers), random.choice(regions), prod,
               random.choice([1, 1, 2, 2, 3, 4, 5, 8, 10]), products[prod], f"=F{r}*G{r}", random.choice(status)])
    ws.cell(row=r, column=2).number_format = "yyyy-mm-dd"

for col, w in zip("ABCDEFGHI", [10, 12, 20, 9, 12, 6, 11, 10, 11]):
    ws.column_dimensions[col].width = w

OUT.parent.mkdir(parents=True, exist_ok=True)
wb.save(OUT)
print(f"wrote {OUT} ({ws.max_row - 1} orders)")
