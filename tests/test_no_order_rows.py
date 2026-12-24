"""Check that no order row or customer row is in this repo or in anything the app shows.

Run from the repo root:  python tests/test_no_order_rows.py
  1. Every file git would publish is searched for order ids (O + 7 digits) and customer
     ids (C + 6 digits). Parquet files are read as tables, because their bytes are packed.
  2. Every cell of the summed tables covers at least 5 orders or customers.
  3. The app is opened without a browser. Every table on every tab, for every drill-down
     view, is searched for the same ids and columns.
Exit code 1 and a FAIL line if any check fails.
"""

import re
import subprocess
import sys
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
IDS = re.compile(r"(?<![A-Za-z0-9])(O\d{7}|C\d{6})(?![A-Za-z0-9])")
ID_COLUMNS = {"order_id", "customer_id"}
MIN_CELL = 5
results = []


def check(name, ok, info=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f": {info}"))


def clean(df):
    return not ID_COLUMNS & set(map(str, df.columns)) and not IDS.search(df.to_csv())


def main():
    listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--cached", "--others", "--exclude-standard"],
                            capture_output=True, text=True, check=True).stdout.splitlines()
    bad = []
    for f in listed:
        path = ROOT / f
        if path.suffix == ".parquet":
            ok = clean(pd.read_parquet(path))
        else:
            ok = not IDS.search(path.read_bytes().decode("utf-8", errors="ignore"))
        if not ok:
            bad.append(f)
    check(f"no order or customer id in {len(listed)} files", bool(listed) and not bad, bad)

    for path in sorted((ROOT / "data").glob("*.parquet")):
        df = pd.read_parquet(path)
        size = "customers" if "customers" in df else "orders"
        check(f"{path.name}: every cell covers {MIN_CELL} or more {size}", df[size].min() >= MIN_CELL, df[size].min())

    app = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=60).run()
    drill = next(s for s in app.selectbox if s.label == "Group by")
    for by in drill.options:
        next(s for s in app.selectbox if s.label == "Group by").set_value(by).run()
        shown = [d.value for d in app.dataframe]
        wrong = [list(d.columns) for d in shown if not clean(d)]
        check(f"drill-down by {by}: {len(shown)} tables on the page, no order rows", not app.exception and shown and not wrong, wrong)
    if not all(results):
        sys.exit(1)
    print(f"All {len(results)} privacy checks passed.")


if __name__ == "__main__":
    main()
