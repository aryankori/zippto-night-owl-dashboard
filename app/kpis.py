"""KPI maths for the dashboard, kept apart from the screen code so tests can import it.

The tables in data/ hold sums and counts, not orders (see build_data.py). An average is
the sum divided by the number of orders, so with no filter the dashboard shows exactly
what outputs/answers.md shows. Filters only drop cells; they never change a formula.
"""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "outputs"

BANDS = ["night 00-04", "early 06-10", "midday 10-16", "evening 16-22", "late 22-24"]


def load():
    """The summed tables by name, and the Q1 total."""
    tables = {name: pd.read_parquet(DATA / f"{name}.parquet") for name in ("by_store", "by_date", "night_repeat")}
    totals = json.loads((DATA / "totals.json").read_text(encoding="utf-8"))
    return tables, totals["delivered_orders_16_weeks"]


def apply_filters(df, cities=None, bands=None, weeks=None, groups=None):
    """Keep only cells that match every filter that is set (None = no filter)."""
    mask = pd.Series(True, index=df.index)
    if cities:
        mask &= df["city"].isin(cities)
    if bands:
        mask &= df["hour_band"].isin(bands)
    if weeks:
        mask &= df["week_no"].between(weeks[0], weeks[1])
    if groups:
        mask &= df["experiment_group"].isin(groups)
    return df[mask]


def kpis(df):
    """The headline numbers for a set of cells."""
    n = int(df["orders"].sum())
    if n == 0:
        return None
    return {
        "orders": n,
        "gmv": df["gmv"].sum(),
        "net_gmv": df["gmv"].sum() - df["refund_amount"].sum(),
        "aov": df["gmv"].sum() / n,
        "margin_per_order": df["margin_before_refund"].sum() / n,         # Q6 definition
        "margin_per_order_after_refunds": df["margin_after_refund"].sum() / n,
        "total_margin_after_refunds": df["margin_after_refund"].sum(),
        "on_time_pct": 100 * df["on_time"].sum() / n,
        "refund_rate_pct": 100 * df["refund_amount"].sum() / df["gmv"].sum(),
        "night_share_pct": 100 * df.loc[df["is_night"], "orders"].sum() / n,
    }


def night_repeat_pct(repeat, cities=None, bands=None, weeks=None, groups=None):
    """Of customers with a night order in the selection, the % with 2 or more. None if there are none."""
    if bands and BANDS[0] not in bands:
        return None
    lo, hi = weeks or (9, 16)
    part = repeat[(repeat["cut"] == "all") & (repeat["week_lo"] == lo) & (repeat["week_hi"] == hi)]
    if cities:
        part = part[part["city"].isin(cities)]
    if groups:
        part = part[part["experiment_group"].isin(groups)]
    return 100 * part["repeat_customers"].sum() / part["customers"].sum() if len(part) else None


def night_vs_day(df):
    """KPIs side by side for night and day orders."""
    return {"night": kpis(df[df["is_night"]]), "day": kpis(df[~df["is_night"]])}


def per_order(df, by, columns):
    """Average per order of each column, one row per value of `by`."""
    g = df.groupby(by)[["orders", *columns]].sum()
    return g[columns].div(g["orders"], axis=0)


def group_table(df, by):
    """Drill-down: one row per value of `by` (city, store, week, hour band, date)."""
    g = df.groupby(by)[["orders", "gmv", "margin_before_refund", "margin_after_refund", "on_time", "refund_amount"]].sum()
    out = pd.DataFrame({"orders": g["orders"], "gmv": g["gmv"], "aov": g["gmv"] / g["orders"],
                        "margin_per_order": g["margin_before_refund"] / g["orders"],
                        "margin_per_order_after_refunds": g["margin_after_refund"] / g["orders"],
                        "total_margin_after_refunds": g["margin_after_refund"],
                        "on_time_pct": 100 * g["on_time"] / g["orders"], "refunded": g["refund_amount"]})
    return out.round(2).reset_index()
