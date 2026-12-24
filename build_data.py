"""Sum the order-level tables into the small tables this dashboard reads.

  python build_data.py --repo PATH_TO_zippto-night-owl [--overlay FOLDER ...]

Order rows are read from PATH/data/clean on this machine and are never copied here.
Only sums and counts are written. The build stops if a cell holds fewer than MIN_CELL
orders or customers, or if an order id or customer id would be written.
--overlay: folders with newer versions of files in outputs/ (the last one wins).
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
DATA, OUT = HERE / "data", HERE / "outputs"
MIN_CELL = 5
MONEY = ["gmv", "discount", "goods_margin", "delivery_fee", "net_revenue", "rider_cost", "packaging_cost",
         "night_store_cost", "refund_amount", "margin_before_refund", "margin_after_refund"]
SUMS = "count(*) AS orders, sum(on_time::INT)::BIGINT AS on_time, " + ", ".join(f"sum({c}) AS {c}" for c in MONEY)
FILTERS = "city, week_no, hour_band, is_night, experiment_group"   # the sidebar filters
RESULTS = ["answers.md", "memo_evidence/breakeven_by_city.csv", "memo_evidence/weekly_night_volume.csv",
           "experiment/effects.csv", "experiment/weekly.csv", "experiment/payback.csv", "experiment/srm.csv",
           "forecast/history.csv", "forecast/nightly.csv", "forecast/weekly.csv", "forecast/by_city.csv",
           "forecast/backtest.csv", "habits/day_orders.csv", "habits/by_night_orders.csv"]

# A repeat rate cannot be added up over weeks, so it is counted once for every week range.
# A customer has one city and one experiment group (checked below), so those two do add up.
NIGHT_REPEAT = """
WITH ranges AS (SELECT a.w AS week_lo, b.w AS week_hi FROM range(9, 17) a(w), range(9, 17) b(w) WHERE a.w <= b.w),
night AS (SELECT * FROM o WHERE is_night),
cuts AS (
    SELECT 'all' AS cut, NULL AS store_id, NULL AS order_hour, customer_id, city, experiment_group, week_no FROM night
    UNION ALL SELECT 'store', store_id, NULL, customer_id, city, experiment_group, week_no FROM night
    UNION ALL SELECT 'hour', NULL, order_hour, customer_id, city, experiment_group, week_no FROM night),
per_customer AS (
    SELECT cut, store_id, order_hour, city, experiment_group, week_lo, week_hi, customer_id, count(*) AS night_orders
    FROM cuts JOIN ranges ON week_no BETWEEN week_lo AND week_hi GROUP BY ALL)
SELECT cut, store_id, order_hour, city, experiment_group, week_lo, week_hi,
       count(*) AS customers, sum((night_orders >= 2)::INT)::BIGINT AS repeat_customers
FROM per_customer GROUP BY ALL ORDER BY ALL"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--overlay", action="append", default=[], type=Path)
    a = ap.parse_args()
    clean = (a.repo / "data" / "clean").resolve().as_posix()
    con = duckdb.connect()
    con.execute(f"CREATE VIEW o AS SELECT e.*, g.experiment_group FROM read_parquet('{clean}/order_econ.parquet') e "
                f"JOIN read_parquet('{clean}/experiment_assignment.parquet') g USING (customer_id)")

    def one(sql):
        return con.execute(sql).fetchone()[0]

    if one("SELECT count(*) FROM o") != one(f"SELECT count(*) FROM read_parquet('{clean}/order_econ.parquet')"):
        sys.exit("FAIL: some orders have no experiment group")
    if one("SELECT max(n) FROM (SELECT count(DISTINCT city) + count(DISTINCT experiment_group) AS n FROM o "
           "GROUP BY customer_id)") != 2:
        sys.exit("FAIL: a customer has more than one city or group, so repeat counts would not add up")

    tables = {"by_store": f"SELECT store_id, {FILTERS}, {SUMS} FROM o GROUP BY ALL ORDER BY ALL",
              "by_date": f"SELECT order_date, {FILTERS}, {SUMS} FROM o GROUP BY ALL ORDER BY ALL",
              "by_hour": f"SELECT order_hour, {FILTERS}, {SUMS} FROM o GROUP BY ALL ORDER BY ALL",
              "night_repeat": NIGHT_REPEAT}
    DATA.mkdir(exist_ok=True)
    for name, sql in tables.items():
        con.execute(f"CREATE TABLE {name} AS {sql}")
        cols = {r[0] for r in con.execute(f"DESCRIBE {name}").fetchall()}
        if {"order_id", "customer_id"} & cols:
            sys.exit(f"FAIL: {name} has an id column")
        size = "customers" if name == "night_repeat" else "orders"
        smallest, rows = one(f"SELECT min({size}) FROM {name}"), one(f"SELECT count(*) FROM {name}")
        if smallest < MIN_CELL:
            sys.exit(f"FAIL: {name} has a cell of {smallest} {size}")
        con.execute(f"COPY {name} TO '{(DATA / name).as_posix()}.parquet' (FORMAT parquet)")
        print(f"{name}: {rows:,} cells, smallest cell {smallest} {size}")
    delivered = one(f"SELECT count(*) FROM read_parquet('{clean}/orders_clean.parquet') WHERE status = 'DELIVERED'")
    (DATA / "totals.json").write_text(json.dumps({"delivered_orders_16_weeks": delivered}) + "\n", encoding="utf-8")

    for f in RESULTS:
        found = [p for p in (root / "outputs" / f for root in [a.repo, *a.overlay]) if p.exists()]
        if not found:
            sys.exit(f"FAIL: outputs/{f} not found")
        (OUT / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(found[-1], OUT / f)
    print(f"{len(RESULTS)} result files copied")


if __name__ == "__main__":
    main()
