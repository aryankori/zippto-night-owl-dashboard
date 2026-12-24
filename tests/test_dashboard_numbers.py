"""Check that the dashboard maths equals outputs/answers.md, with no filter.

Run from the repo root:  python tests/test_dashboard_numbers.py
Reads the detail tables in outputs/answers.md and compares them with app/kpis.py.
Exit code 1 and a FAIL line if any number differs.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import kpis as K  # noqa: E402


def detail(md, q):
    """Rows of the detail table for question q, as a list of dicts (numbers parsed)."""
    block = re.search(rf"### Q{q}\. .*?\n\n(.*?)(?=\n### Q|\Z)", md, re.S).group(1).strip().splitlines()
    cols = [c.strip() for c in block[0].strip("|").split("|")]
    rows = []
    for line in block[2:]:
        vals = [v.strip().replace(",", "") for v in line.strip("|").split("|")]
        rows.append({c: (float(v) if re.fullmatch(r"-?\d+(\.\d+)?", v) else v) for c, v in zip(cols, vals)})
    return rows


def main():
    md = (K.OUT / "answers.md").read_text(encoding="utf-8")
    tables, delivered_all = K.load()
    cells = tables["by_store"]
    nd = K.night_vs_day(cells)
    results = []

    def check(name, expected, actual, tol=0.006):
        ok = abs(expected - actual) <= tol
        results.append(ok)
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: answers.md {expected:,.2f}, dashboard {actual:,.2f}")

    check("Q1 delivered orders, all 16 weeks", detail(md, 1)[0]["delivered_orders"], delivered_all)
    for r in detail(md, 2):
        part = K.kpis(cells[cells["city"] == r["city"]])
        check(f"Q2 net GMV {r['city']}", r["net_gmv"], part["net_gmv"])
    check("Q3 night share %", detail(md, 3)[0]["night_share_pct"], K.kpis(cells)["night_share_pct"])
    for r in detail(md, 4):
        check(f"Q4 AOV {r['period']}", r["aov_gmv"], nd[r["period"]]["aov"])
    for r in detail(md, 5):
        check(f"Q5 on-time % {r['period']}", r["on_time_pct"], nd[r["period"]]["on_time_pct"])
    for r in detail(md, 6):
        check(f"Q6 margin per order {r['period']}", r["margin_per_order"], nd[r["period"]]["margin_per_order"])
        check(f"Q6 margin after refunds {r['period']}", r["margin_per_order_after_refunds"],
              nd[r["period"]]["margin_per_order_after_refunds"])
    for r in detail(md, 7):
        part = K.kpis(cells[(cells["city"] == r["city"]) & cells["is_night"]])
        check(f"Q7 night margin {r['city']}", r["margin_per_night_order"], part["margin_per_order"])
    check("Q8 night repeat rate %", detail(md, 8)[0]["night_repeat_rate_pct"], K.night_repeat_pct(tables["night_repeat"]))
    for r in detail(md, 9):
        check(f"Q9 refund rate % {r['period']}", r["refund_rate_pct"], nd[r["period"]]["refund_rate_pct"])
    # by_date feeds one drill-down view, so it has to hold the same totals
    for col in ("orders", "gmv", "margin_after_refund"):
        check(f"by_date and by_store hold the same {col}", cells[col].sum(), tables["by_date"][col].sum())
    if not all(results):
        sys.exit(1)
    print(f"All {len(results)} dashboard numbers match.")


if __name__ == "__main__":
    main()
