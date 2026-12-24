"""Check the question box (app/ask.py): right answers, and a refusal when it cannot answer.

Run from the repo root:
  python tests/test_ask_the_data.py
Three parts:
  1. The challenge questions, typed as they were asked, give the numbers in outputs/answers.md.
  2. Every measure, for every city, night and day, equals the same cut made by app/kpis.py.
  3. Questions outside the data are refused and nothing is calculated.
Exit code 1 and a FAIL line if any check fails.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tests")]
import ask as A  # noqa: E402
import kpis as K  # noqa: E402
from test_dashboard_numbers import detail  # noqa: E402

results = []


def check(name, ok, info=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f": {info}"))


def rs(v):
    return f"Rs {v:,.2f}"


def challenge_questions(md):
    """(question as asked, the pieces of text its answer must contain)."""
    q3, q8, q12 = detail(md, 3)[0], detail(md, 8)[0], detail(md, 12)[0]
    worst = detail(md, 7)[0]
    both = {q: {r["period"]: r for r in detail(md, q)} for q in (4, 5, 6, 9)}
    return [
        ("What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.",
         [f"The highest: {detail(md, 2)[0]['city']}"] + [f"{r['city']}: {rs(r['net_gmv'])}" for r in detail(md, 2)]),
        ("What share of orders since launch are night orders (%)?", [f"{q3['night_share_pct']:.2f}%"]),
        ("What is the average order value (GMV) of night orders and of day orders since launch?",
         [rs(both[4][p]["aov_gmv"]) for p in ("night", "day")]),
        ("What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?",
         [f"{both[5][p]['on_time_pct']:.2f}%" for p in ("night", "day")]),
        ("What is the contribution margin per order for night and for day orders since launch (net revenue after "
         "discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?",
         [rs(both[6][p]["margin_per_order"]) for p in ("night", "day")]),
        ("Which city has the most negative contribution margin per night order?",
         [f"The lowest: {worst['city']}", rs(worst["margin_per_night_order"])]),
        ("What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?",
         [f"{q8['night_repeat_rate_pct']:.2f}%"]),
        ("What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?",
         [f"{both[9][p]['refund_rate_pct']:.2f}%" for p in ("night", "day")]),
        ("Experiment: how many night orders per assigned user did the free-delivery group and the control group place "
         "since launch, and what is the % lift?",
         [f"{q12['free_per_user']:.4f}", f"{q12['control_per_user']:.4f}", f"{q12['lift_pct']:+.2f}%"]),
    ]


# question words: (key in kpis.py, how the answer prints it)
SAME_AS_KPIS = {
    "delivered orders": ("orders", "{:,.0f}".format), "gmv": ("gmv", rs), "net gmv": ("net_gmv", rs),
    "average order value": ("aov", rs), "margin per order": ("margin_per_order", rs),
    "margin per order after refunds": ("margin_per_order_after_refunds", rs),
    "total margin after refunds": ("total_margin_after_refunds", rs),
    "on-time %": ("on_time_pct", "{:.2f}%".format), "refund rate": ("refund_rate_pct", "{:.2f}%".format)}

REFUSED = [  # (question, a piece of the reason that must be given)
    ("orders in Pune", '"pune"'), ("orders in week 20", "weeks 9 to 16"), ("orders on Monday", "date, month or weekday"),
    ("margin at night excluding Mumbai", "leave things out"), ("why is night margin negative?", "why"),
    ("should we stop night delivery", "advice"), ("net profit", "not sales"), ("AOV and GMV by city", "One measure"),
    ("night vs day margin by city", "One split"), ("orders per night", "per night"), ("nigth orders in mumbai", '"nigth"'),
    ("how many customers order at night", "not customers"), ("What is the capital of France?", "measure"), ("", "measure"),
    ("Did free delivery work in Mumbai?", '"mumbai"'), ("x" * 401, "shorter"),
    ("orders'; drop table orders; --", '"drop"'), ("orders by city; delete from orders where 1=1", '"delete"')]


def main():
    cells = K.load()[0]["by_store"]
    con = A.connect(K.DATA)
    orders_before = con.execute("SELECT sum(orders)::BIGINT FROM by_hour").fetchone()[0]

    # ---- 1. the challenge questions
    for question, want in challenge_questions((K.OUT / "answers.md").read_text(encoding="utf-8")):
        got = A.answer(question, con, K.OUT)
        missing = [w for w in want if w not in got.text]
        check(f"as asked: {question[:70]}", got.understood and not missing, f"missing {missing} in {got.text[:200]}")

    # ---- 2. the same cut two ways: DuckDB in ask.py, pandas in kpis.py
    for words, (key, show) in SAME_AS_KPIS.items():
        wrong = []
        for city in sorted(cells["city"].unique()):
            for when, is_night in (("at night", True), ("in the daytime", False)):
                want = show(K.kpis(cells[(cells["city"] == city) & (cells["is_night"] == is_night)])[key])
                got = A.answer(f"{words} in {city} {when}", con, K.OUT)
                if not got.understood or f": {want}" not in got.text:
                    wrong.append((city, when, want, got.text[:120]))
        check(f"{words}: 4 cities, night and day, equal to kpis.py", not wrong, wrong[:2])
    part = K.apply_filters(cells, ["Mumbai"], None, (10, 12), ["control"])
    got = A.answer("GMV in Mumbai for the control group in weeks 10 to 12", con, K.OUT)
    check("city, group and week filters together", rs(K.kpis(part)["gmv"]) in got.text, got.text[:200])

    # ---- the repeat rate comes from its own table, so check its cuts as well
    repeat = K.load()[0]["night_repeat"]
    for words, cut in (("in Mumbai", (["Mumbai"], None, None, None)), ("in weeks 10 to 13", (None, None, (10, 13), None)),
                       ("in Hyderabad in week 12 for the control group", (["Hyderabad"], None, (12, 12), ["control"]))):
        got = A.answer(f"night repeat rate {words}", con, K.OUT)
        check(f"night repeat rate {words}, equal to kpis.py", f"{K.night_repeat_pct(repeat, *cut):.2f}%" in got.text, got.text[:200])

    # ---- 3. refusals, and typed text never reaches the database
    for question, reason in REFUSED:
        got = A.answer(question, con, K.OUT)
        check(f"refused: {question[:45] or '(empty)'}", not got.understood and got.sql is None and reason in got.text,
              got.text[:200])
    orders_after = con.execute("SELECT sum(orders)::BIGINT FROM by_hour").fetchone()[0]
    check("the summed table is unchanged after all questions", orders_before == orders_after == cells["orders"].sum(), orders_after)

    # ---- the buttons on the page
    for question in A.EXAMPLES:
        check(f"example button: {question}", A.answer(question, con, K.OUT).understood)

    if not all(results):
        sys.exit(1)
    print(f"All {len(results)} question box checks passed.")


if __name__ == "__main__":
    main()
