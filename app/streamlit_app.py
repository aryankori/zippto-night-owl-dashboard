"""Zippto Night Owl dashboard. Run from the repo root:  streamlit run app/streamlit_app.py

Reads the summed tables in data/ (built by build_data.py) and the small result tables
in outputs/. There are no order rows in this app or in the files it reads.
This file is the page, top to bottom. Colours, CSS and charts are in look.py.
"""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ask as A  # noqa: E402
import kpis as K  # noqa: E402
import look as L  # noqa: E402

st.set_page_config(page_title="Zippto Night Owl", layout="wide")


@st.cache_data
def get_data():
    """The summed tables, read once."""
    return K.load()


@st.cache_resource
def get_questions_db():
    """The database behind Ask the data, opened once."""
    return A.connect(K.DATA)


# ---- first screen ---------------------------------------------------------------
def date_range(dates):
    """First and last order date in words, for example 28 Sep to 22 Nov 2026."""
    first, last = dates.min(), dates.max()
    return f"{first.day} {first:%b} to {last.day} {last:%b %Y}"


def showing(cities, bands, weeks, groups):
    """One line that says which filters are on."""
    week_text = f"week {weeks[0]}" if weeks[0] == weeks[1] else f"weeks {weeks[0]} to {weeks[1]}"
    parts = [", ".join(cities) or "all cities", ", ".join(bands) or "all hour bands", week_text,
             ", ".join(groups) or "both experiment groups"]
    return "Showing: " + " | ".join(parts)


def breakeven_number(night, cities):
    """Night orders per store a night against break-even, as (label, value, note, is it a loss)."""
    label = "Night orders per store per night"
    if night is None or len(cities) in (2, 3):     # the file has one row per city and one for all four
        return label, "n/a", "Shown for night orders, for one city or all of them.", False
    breakeven = pd.read_csv(K.OUT / "memo_evidence" / "breakeven_by_city.csv").set_index("city")
    scope = cities[0] if len(cities) == 1 else "All cities"
    row = breakeven.loc[scope]
    note = (f"Break-even is {row['breakeven_before_refund']:.1f} before refunds, {row['breakeven_after_refund']:.1f} "
            f"after, at today's fees. {scope}, all weeks since launch; hour, week and group filters do not change it.")
    short = row["actual_orders_per_store_night"] < row["breakeven_before_refund"]
    return label, f"{row['actual_orders_per_store_night']:.1f}", note, short


def headline_numbers(night, day, cities):
    """The three big numbers, as (label, value, note, is it a loss)."""
    day_margin = L.rupees(day["margin_per_order"]) if day else "n/a"
    total = night["total_margin_after_refunds"] if night else None
    if total is None:
        total_text = "n/a"
    elif abs(total) < 100_000:                     # small selections: millions would show Rs -0.00 m
        total_text = f"Rs {total:,.0f}"
    else:
        total_text = f"Rs {total / 1e6:,.2f} m"
    return [
        ("Night margin per order",
         L.rupees(night["margin_per_order"]) if night else "n/a",
         f"Average, before refunds. A day order: {day_margin}.",
         night is not None and night["margin_per_order"] < 0),
        breakeven_number(night, cities),
        ("Total night margin after refunds",
         total_text,
         "All night orders in this selection.",
         total is not None and total < 0),
    ]


def first_screen(view, cities, bands, weeks, groups):
    """The answer, what to do about it, and three big numbers."""
    nd = K.night_vs_day(view)
    night, day = nd["night"], nd["day"]
    dates = K.apply_filters(tables["by_date"], cities, bands, weeks, groups)["order_date"]
    headline, sentence = L.verdict(night, day)
    st.html(L.hero(date_range(dates), headline, sentence)
            + L.decision()
            + L.big_numbers(headline_numbers(night, day, cities))
            + f'<p class="no-shown">{showing(cities, bands, weeks, groups)}</p>')


def all_numbers(k, night_repeat):
    """The twelve headline numbers, folded away."""
    with st.container(key="headline"), st.expander("All headline numbers for this selection"):
        st.caption("Delivered orders. Night = 00:00 to 03:59 IST. Margin = net revenue - rider - packaging - "
                   "night store cost; refunds shown separately.")
        c = st.columns(6)
        c[0].metric("Delivered orders", f"{k['orders']:,}")
        c[1].metric("GMV (Rs m)", f"{k['gmv'] / 1e6:,.2f}")
        c[2].metric("Order value, avg (Rs)", f"{k['aov']:,.2f}")
        c[3].metric("Margin/order (Rs)", f"{k['margin_per_order']:,.2f}",
                    help="Before refunds, as defined in question 6.")
        c[4].metric("On time %", f"{k['on_time_pct']:.2f}")
        c[5].metric("Refund rate %", f"{k['refund_rate_pct']:.2f}")
        c = st.columns(6)
        c[0].metric("Night share %", f"{k['night_share_pct']:.2f}")
        c[1].metric("Night repeat rate %", "n/a" if night_repeat is None else f"{night_repeat:.2f}",
                    help="Of customers with a night order in this selection, % with 2 or more.")
        c[2].metric("Net GMV (Rs m)", f"{k['net_gmv'] / 1e6:,.2f}")
        c[3].metric("Margin/order after refunds", f"{k['margin_per_order_after_refunds']:,.2f}")
        c[4].metric("Total margin (Rs m)", f"{k['total_margin_after_refunds'] / 1e6:,.2f}", help="After refunds.")
        c[5].metric("Delivered, 16 wks (Q1)", f"{delivered_all_weeks:,}")


# ---- tab 1: night vs day ----------------------------------------------------------
def band_section(view):
    """Chart: margin per order by hour band, before and after refunds."""
    by_band = K.per_order(view, "hour_band", ["margin_before_refund", "margin_after_refund"]).reindex(
        [b for b in K.BANDS if b in view["hour_band"].unique()])
    losing = [band for band, value in by_band["margin_before_refund"].items() if value < 0]
    if not losing:
        title = "The average order makes money in every hour band shown"
    elif losing == [K.BANDS[0]]:
        only = "Only midnight" if len(by_band) > 1 else "Midnight"
        title = f"{only} to 4 AM loses money on the average order"
    else:
        title = "The average order loses money in: " + ", ".join(losing)
    rows = []
    for band, values in by_band.iterrows():
        for kind, column in (("Before refunds", "margin_before_refund"), ("After refunds", "margin_after_refund")):
            rows.append({"band": band, "kind": kind, "value": values[column], "label": f"{values[column]:,.2f}",
                         "colour": L.RED if values[column] < 0 else L.BLUE})
    L.heading(title, "Margin per order by hour band (Rs). Solid: before refunds. Faded: after refunds. "
                     "Red: loses money.")
    L.show(L.band_chart(pd.DataFrame(rows)), 44 * len(by_band) + 100)


def money_steps(row):
    """The waterfall rows for one average order: what comes in, what goes out, what is left."""
    plan = [("Goods margin", "goods_margin", 1), ("Delivery fee", "delivery_fee", 1), ("Rider", "rider_cost", -1),
            ("Packaging", "packaging_cost", -1), ("Night store", "night_store_cost", -1),
            ("Before refunds", "margin_before_refund", 0), ("Refunds", "refund_amount", -1),
            ("After refunds", "margin_after_refund", 0)]
    steps, running = [], 0.0
    for name, column, sign in plan:
        value = row[column]
        if sign == 0:                      # a total: the bar starts at zero
            start, end, colour, label = 0.0, value, L.INK, f"{value:,.2f}"
        else:                              # a step: the bar starts where the last one ended
            start, end = running, running + sign * value
            colour = L.BLUE if sign > 0 else L.RED
            label = f"{sign * value:+,.2f}" if value else "0.00"
        running = end
        low, high = min(start, end), max(start, end)
        below = low < 0 and high <= 0      # a bar wholly below zero gets its number on the left
        steps.append({"step": name, "start": start, "end": end, "below": below, "at": low if below else high,
                      "colour": colour, "label": label})
    return pd.DataFrame(steps)


def waterfall_section(view):
    """Charts: where an order's money goes, night beside day."""
    per = K.per_order(view, "is_night", ["goods_margin", "delivery_fee", "net_revenue", "rider_cost",
                                         "packaging_cost", "night_store_cost", "margin_before_refund",
                                         "refund_amount", "margin_after_refund"])
    if True in per.index:
        night = per.loc[True]
        cost = night["rider_cost"] + night["packaging_cost"] + night["night_store_cost"]
        title = (f"An average night order brings in Rs {night['net_revenue']:,.2f}; "
                 f"rider, packaging and night store take Rs {cost:,.2f}")
    else:
        title = "Where a day order's money goes"
    L.heading(title, "Average per order (Rs). Blue comes in, red goes out, black is what is left.")
    charts = [("Night order" if is_night else "Day order", money_steps(per.loc[is_night]))
              for is_night in sorted(per.index, reverse=True)]
    ends = []
    for _, steps in charts:
        ends += list(steps["start"]) + list(steps["end"])
    domain = L.roomy(ends, 0.22)           # both charts share one axis, so bar lengths compare
    for column, (name, steps) in zip(st.columns(len(charts)), charts):
        with column:
            L.show(L.waterfall(steps, domain, name), 300)


def night_day_tables(view):
    """The night and day table, and the margin build-up behind an expander."""
    nd = K.night_vs_day(view)
    rows = [("Orders", "orders", "{:,.0f}"), ("Average order value (Rs)", "aov", "{:,.2f}"),
            ("Margin per order, before refunds (Rs)", "margin_per_order", "{:,.2f}"),
            ("Margin per order, after refunds (Rs)", "margin_per_order_after_refunds", "{:,.2f}"),
            ("Total margin after refunds (Rs)", "total_margin_after_refunds", "{:,.0f}"),
            ("On time %", "on_time_pct", "{:.2f}"), ("Refund rate %", "refund_rate_pct", "{:.2f}")]
    table = pd.DataFrame({"Measure": [r[0] for r in rows]})
    for label in ("night", "day"):
        table[label.title()] = [(r[2].format(nd[label][r[1]]) if nd[label] else "n/a") for r in rows]
    st.table(table, hide_index=True)              # st.table wraps long names, so Day stays visible on a phone
    lines = {"gmv": "GMV", "discount": "Discount", "goods_margin": "Goods margin 22%", "delivery_fee": "Delivery fee",
             "net_revenue": "Net revenue", "rider_cost": "Rider cost", "packaging_cost": "Packaging",
             "night_store_cost": "Night store cost", "margin_before_refund": "Margin before refunds",
             "refund_amount": "Refund", "margin_after_refund": "Margin after refunds"}
    wf = K.per_order(view, view["is_night"].map({True: "Night", False: "Day"}), list(lines)).rename(columns=lines).round(2).T
    with st.expander("Margin build-up per order (Rs), every line"):
        st.dataframe(wf)


def night_day_tab(view):
    """Tab 1: hour bands, then the money waterfall, then the tables."""
    band_section(view)
    waterfall_section(view)
    night_day_tables(view)


# ---- tab 2: break-even and volume ---------------------------------------------------
def breakeven_tab():
    """Tab 2: actual night orders per store against break-even, by city and by week."""
    be = pd.read_csv(K.OUT / "memo_evidence" / "breakeven_by_city.csv")
    wk = pd.read_csv(K.OUT / "memo_evidence" / "weekly_night_volume.csv")

    below = be["actual_orders_per_store_night"] < be["breakeven_before_refund"]
    one_city = be["city"] != "All cities"
    L.heading(f"{(below & one_city).sum()} of {one_city.sum()} cities are short of break-even at night",
              "A night-enabled store costs Rs 2,300 a night. Break-even = 2,300 / contribution per order "
              "(before refunds and after). Not affected by the filters.")
    bars = be.assign(value=be["actual_orders_per_store_night"],
                     kind=["Below break-even" if low else "Covers the store" for low in below])
    names = {"breakeven_before_refund": "Break-even before refunds",
             "breakeven_after_refund": "Break-even after refunds"}
    marks = be.melt(id_vars="city", value_vars=list(names), var_name="kind", value_name="value").replace(names)
    L.show(L.breakeven_chart(bars[["city", "kind", "value"]], marks), 320)

    overall = be.set_index("city").loc["All cities"]
    last = wk.iloc[-1]
    L.heading(f"Week {last['week_no']:.0f}: {last['orders_per_store_night']:.1f} night orders per store a night, "
              f"break-even needs {overall['breakeven_before_refund']:.1f}",
              "All cities, by week since launch. Dashed lines: break-even before and after refunds.")
    lines = pd.DataFrame({"value": [overall["breakeven_before_refund"], overall["breakeven_after_refund"]]})
    lines["name"] = [f"Break-even before refunds {lines['value'][0]:.1f}",
                     f"Break-even after refunds {lines['value'][1]:.1f}"]
    L.show(L.weekly_chart(wk, lines), 320)

    with st.expander("Break-even by city, as a table"):
        st.dataframe(be, hide_index=True)


# ---- tab 3: experiment --------------------------------------------------------------
def experiment_tab():
    """Tab 3: what free night delivery did, in one line, then the evidence."""
    eff = pd.read_csv(K.OUT / "experiment" / "effects.csv")
    wkl = pd.read_csv(K.OUT / "experiment" / "weekly.csv")
    pay = pd.read_csv(K.OUT / "experiment" / "payback.csv")
    srm = pd.read_csv(K.OUT / "experiment" / "srm.csv")
    q = eff.iloc[0]                                   # night orders per user
    margin = eff.iloc[3]                              # night margin per user after refunds

    orders_word = "raised" if q["lift_pct"] > 0 else "cut"
    margin_word = "but night margin per user after refunds fell" if margin["difference"] < 0 \
        else "and night margin per user after refunds rose"
    L.finding(f"Free night delivery {orders_word} night orders per user by {abs(q['lift_pct']):.2f}%, "
              f"{margin_word} by Rs {abs(margin['difference']):.2f}.")
    st.caption("Users were split into two groups: one got free night delivery, the control group kept paying "
               "the Rs 25 fee. This is the whole experiment; the filters do not change this tab.")
    c = st.columns(4)
    c[0].metric("Night orders per user, control", f"{q['control']:.4f}")
    c[1].metric("Night orders per user, free delivery", f"{q['free_delivery']:.4f}")
    c[2].metric("Lift", f"{q['lift_pct']:+.2f}%", help=f"95% CI {q['lift_ci95_low_pct']:+.2f}% to {q['lift_ci95_high_pct']:+.2f}%")
    c[3].metric("Margin per user, free minus control (Rs)", f"{margin['difference']:+.2f}")

    first, last = wkl.iloc[0], wkl.iloc[-1]
    L.heading(f"The lift went from {first['lift_pct']:+.2f}% in week {first['week_no']:.0f} "
              f"to {last['lift_pct']:+.2f}% in week {last['week_no']:.0f}",
              "Extra night orders from free delivery, by week. Shaded: 95% range. Where the range touches "
              "the zero line, the lift may be chance.")
    L.show(L.lift_chart(wkl), 320)

    left, right = st.columns(2)
    with left:
        payback_chart(pay)
    with right:
        margin_chart(margin)

    everyone = srm.set_index("scope").loc["All cities"]
    fair = "no sign the group sizes are uneven" if everyone["chi2_p_value"] >= 0.05 else "the group sizes look uneven"
    st.markdown(f"**Split check.** {everyone['free_users']:,.0f} users got free delivery and "
                f"{everyone['control_users']:,.0f} were control ({100 * everyone['free_share']:.2f}% free). "
                f"Chi-square p = {everyone['chi2_p_value']:.2f}: {fair}. This tests sizes only: the groups still "
                "differed a little before launch (see the CFO memo in the analysis repo).")
    for title, table in (("Effects per assigned user (95% intervals)", eff), ("Lift by week", wkl),
                         ("Does the extra volume pay for the fee?", pay), ("Sample ratio check by city", srm)):
        with st.expander(title):
            st.dataframe(table, hide_index=True)


def payback_chart(pay):
    """Chart: extra orders needed to pay back the fee against extra orders gained."""
    value = pay.set_index("item")["value"]
    needed = value["Extra orders needed to pay back the fee lost"]
    gained = value["Extra orders actually gained"]
    data = pd.DataFrame({"row": ["Needed", "Gained"], "orders": [needed, gained], "colour": [L.GREY, L.BLUE],
                         "label": [f"{needed:,.0f}", f"{gained:,.0f}"]})
    L.heading(f"The lost fee needed {needed:,.0f} extra orders; {gained:,.0f} came",
              "Extra night orders, free delivery group. Needed: to earn back the Rs 25 fee given up, after refunds.")
    L.show(L.bar_chart(data, "row", "orders", "Extra night orders"), 170)


def margin_chart(margin):
    """Chart: night margin per user, control against free delivery, after refunds."""
    values = [margin["control"], margin["free_delivery"]]
    data = pd.DataFrame({"group": ["Control", "Free delivery"], "rs": values, "colour": [L.GREY, L.BLUE],
                         "label": [f"{v:,.2f}" for v in values]})
    less = "less" if margin["difference"] < 0 else "more"
    L.heading(f"A free-delivery user left Rs {abs(margin['difference']):.2f} {less} night margin",
              "Night margin per user after refunds (Rs).")
    L.show(L.bar_chart(data, "group", "rs", "Rs per user"), 170)


# ---- tab 4: assumptions and sensitivity -----------------------------------------------
def sensitivity_tab(view):
    """Tab 4: move the costs and see the night margin, then the fixed grid and the assumptions."""
    st.subheader("Sensitivity: night margin per order", anchor=False)
    st.caption("Move the inputs and see the night margin per order (current filters apply). "
               "Changes are applied on top of the cost sheet figures.")
    c = st.columns(4)
    rider = c[0].slider("Rider cost change (Rs per night order)", -30, 30, 0)
    store = c[1].slider("Night store cost change (%)", -100, 50, 0)
    refund_share = c[2].slider("Share of refunds counted (%)", 0, 100, 100)
    fee = c[3].slider("Night delivery fee (Rs, all customers)", -1, 40, -1,
                      help="-1 keeps the real fees (Rs 0 free group, Rs 25 control).")
    nights = view[view["is_night"]]
    if len(nights):
        nt = nights.select_dtypes("number").sum() / nights["orders"].sum()     # average per night order, line by line
        fee_line = nt["delivery_fee"] if fee < 0 else fee
        margin = (nt["goods_margin"] + fee_line - (nt["rider_cost"] + rider) - nt["packaging_cost"]
                  - nt["night_store_cost"] * (1 + store / 100) - nt["refund_amount"] * refund_share / 100)
        with st.container(key="result"):                # the key lets the CSS show it big
            st.metric("Night margin per order (Rs)", f"{margin:,.2f}",
                      delta=f"{margin - nt['margin_after_refund']:+,.2f} vs as built (after refunds)")
        sensitivity_grid(nt)
    else:
        st.info("No night orders in this selection.")
    assumptions()


def sensitivity_grid(nt):
    """Six fixed cases (rider cost and store cost) as a coloured grid."""
    rider_col, store_col, margin_col = "Rider cost change (Rs)", "Store cost change (%)", "Margin per order (Rs)"
    grid = []
    for r in (-10, 0, 10):
        for s in (-50, 0):
            m = (nt["goods_margin"] + nt["delivery_fee"] - (nt["rider_cost"] + r) - nt["packaging_cost"]
                 - nt["night_store_cost"] * (1 + s / 100) - nt["refund_amount"])
            grid.append({rider_col: r, store_col: s, margin_col: round(m, 2)})
    grid = pd.DataFrame(grid)
    good = (grid[margin_col] > 0).sum()
    title = f"Night orders lose money in all {len(grid)} cases" if (grid[margin_col] < 0).all() \
        else f"Night orders make money in {good} of {len(grid)} cases"
    L.heading(title, "Night margin per order after refunds (Rs). Down: rider cost change in Rs. Across: store "
                     "cost change in %. The sliders above do not move this grid; the filters do.")
    L.show(L.heatmap(grid, rider_col, store_col, margin_col), 260)
    with st.expander("The six cases as a table"):
        st.dataframe(grid, hide_index=True)


def assumptions():
    """The cost sheet figures and the choices behind the margin."""
    st.subheader("Assumptions", anchor=False)
    st.markdown(
        "| Item | Value | Source |\n|---|---|---|\n"
        "| Gross margin on goods | 22% of (GMV - discount) | `cost_sheet.json` |\n"
        "| Packaging | Rs 7 per order | `cost_sheet.json` |\n"
        "| Night store cost | Rs 2,300 per night-enabled store per night, 16 stores x 56 nights | `cost_sheet.json` |\n"
        "| Rider cost | Rs 58 at night, Rs 34 to 42 by day, by IST hour | `cost_rider_by_hour.csv` |\n"
        "| Refunds | full refund subtracted from the order it belongs to | my choice, `03_order_economics.sql` |\n"
        "| Empty store-nights | cost spread over the city's night orders (none occur) | my choice, `02_night_store_cost.sql` |\n"
        "| Orders counted | delivered only | `questions.md` |\n")


# ---- tab 5: drill-down -----------------------------------------------------------------
def drill_tab(view, chosen):
    """Tab 5: margin per order for one grouping, as a chart and then a table."""
    by = st.selectbox("Group by", ["city", "store_id", "week_no", "hour_band", "order_date", "experiment_group"])
    source = K.apply_filters(tables["by_date"], *chosen) if by == "order_date" else view
    table = K.group_table(source, by)

    names = table[by].astype(str)
    if by == "week_no":
        names = "week " + names
    data = pd.DataFrame({"name": names, "margin_per_order": table["margin_per_order"]})
    data["colour"] = [L.RED if v < 0 else L.BLUE for v in data["margin_per_order"]]
    data["label"] = [f"{v:,.2f}" for v in data["margin_per_order"]]
    low = data.loc[data["margin_per_order"].idxmin()]
    high = data.loc[data["margin_per_order"].idxmax()]
    if len(data) == 1:
        title = f"{low['name']}: margin per order is Rs {low['label']}"
    else:
        title = f"Margin per order runs from Rs {low['label']} ({low['name']}) to Rs {high['label']} ({high['name']})"
    L.heading(title, "Before refunds, current filters. Red means the order loses money.")
    if by == "order_date":
        L.show(L.date_chart(table.assign(order_date=pd.to_datetime(table["order_date"]))), 320)
    else:
        if by == "hour_band":                     # time of day, not alphabetical
            data = data.sort_values("name", key=lambda s: s.map(K.BANDS.index))
        L.show(L.bar_chart(data, "name", "margin_per_order", "Margin per order (Rs)"), 32 * len(data) + 60)
    plain = {"city": "City", "store_id": "Store", "week_no": "Week", "hour_band": "Hour band", "order_date": "Date",
             "experiment_group": "Group", "orders": "Orders", "gmv": "GMV (Rs)", "aov": "Order value (Rs)",
             "margin_per_order": "Margin/order before refunds", "margin_per_order_after_refunds": "Margin/order after",
             "total_margin_after_refunds": "Total margin after", "on_time_pct": "On time %", "refunded": "Refunded (Rs)"}
    st.dataframe(table.rename(columns=plain), hide_index=True)
    st.caption("The drill-down stops at totals and averages. It does not list orders. \"after\" = after refunds.")


# ---- tab 6: forecast and habits ----------------------------------------------------------
def forecast_tab():
    """Tab 6, first half: the night order forecast."""
    st.caption("Not affected by the filters. Built by pipeline/run_forecast.py and pipeline/run_habits.py; "
               "the method and its limits are in outputs/forecast.md and outputs/habits.md.")
    hist = pd.read_csv(K.OUT / "forecast" / "history.csv", parse_dates=["order_date"])
    fc = pd.read_csv(K.OUT / "forecast" / "nightly.csv", parse_dates=["order_date"])
    by_city = pd.read_csv(K.OUT / "forecast" / "by_city.csv").set_index(["case", "city"])
    c = st.columns(2)
    case = c[0].radio("Case", sorted(fc["case"].unique()), horizontal=True)
    place = c[1].selectbox("City", ["All"] + sorted(x for x in fc["city"].unique() if x != "All"))
    past, ahead = hist[hist["city"] == place], fc[(fc["city"] == place) & (fc["case"] == case)]

    mine = by_city.loc[(case, place)]
    where = "All cities" if place == "All" else place
    L.heading(f"{where}: {mine['per_store_night']:.1f} night orders per store a night forecast; break-even is "
              f"{mine['breakeven_before_refunds']:.1f} before refunds, {mine['breakeven_after_refunds']:.1f} after",
              "Night orders for the 4 weeks after the data ends. Grey: actual. Blue: forecast, with its 95% "
              "range for a single night.")
    L.show(L.forecast_chart(past, ahead), 320)

    wk_fc = pd.read_csv(K.OUT / "forecast" / "weekly.csv")
    names = {"week_no": "Week", "week_start": "Starts", "forecast": "Night orders", "lo80": "80% low", "hi80": "80% high",
             "lo95": "95% low", "hi95": "95% high", "per_store_night": "Per store-night"}
    bar = by_city.loc[(case, "All")]
    st.caption(f"Table: all cities together. Break-even in this case: {bar['breakeven_before_refunds']:.1f} orders per "
               f"store-night before refunds, {bar['breakeven_after_refunds']:.1f} with refunds counted in full.")
    st.dataframe(wk_fc[wk_fc["case"] == case][list(names)].rename(columns=names), hide_index=True)
    with st.expander("How well did the method do on weeks it had not seen?"):
        st.dataframe(pd.read_csv(K.OUT / "forecast" / "backtest.csv"), hide_index=True)


def habits_section():
    """Tab 6, second half: do night users also order more by day?"""
    hab = pd.read_csv(K.OUT / "habits" / "day_orders.csv")
    since = hab.iloc[1]
    if since["ci95_low"] <= 0 <= since["ci95_high"]:
        title = "Night users do not clearly order more by day than other customers"
    else:
        more = "more" if since["difference"] > 0 else "less"
        title = f"Night users order {more} by day than other customers"
    L.heading(title, "Day orders per customer, before launch (weeks 1 to 8) and since (weeks 9 to 16).")
    rows = []
    for _, row in hab.iloc[:2].iterrows():
        period = row["day_orders_per_customer"].split(" (")[0]
        rows.append({"period": period, "who": "Night users", "value": row["night_users"]})
        rows.append({"period": period, "who": "Other customers", "value": row["other_customers"]})
    L.show(L.habits_chart(pd.DataFrame(rows)), 220)

    c = st.columns(3)
    c[0].metric("Day orders per night user", f"{since['night_users']:.3f}")
    c[1].metric("Day orders per other customer", f"{since['other_customers']:.3f}")
    c[2].metric("Difference", f"{since['difference']:+.3f}",
                help=f"95% CI {since['ci95_low']:+.3f} to {since['ci95_high']:+.3f}, p = {since['p_value']:.2f}")
    with st.expander("Day orders before and since launch, as a table"):
        st.dataframe(hab.round(4), hide_index=True)
    with st.expander("Day orders by number of night orders"):
        st.dataframe(pd.read_csv(K.OUT / "habits" / "by_night_orders.csv").round(3), hide_index=True)


# ---- tab 7: ask the data -------------------------------------------------------------------
def ask_tab():
    """Tab 7: the question box with fixed rules."""
    st.subheader("Ask the data", anchor=False)
    st.caption("Fixed rules match the question to one measure, filters and a split, then run a query. No AI model and no "
               "API key. Each reply shows how the question was read. The sidebar filters do not apply here.")
    asked = None
    for i, example in enumerate(A.EXAMPLES):
        if i % 2 == 0:
            cols = st.columns(2)
        if cols[i % 2].button(example, key=f"example_{i}", width="stretch"):
            asked = example
    asked = st.chat_input("For example: margin per night order by city") or asked
    log = st.session_state.setdefault("ask_log", [])
    if asked:
        log.append((asked, A.answer(asked, get_questions_db(), K.OUT)))
    for question, reply in reversed(log[-10:]):         # newest first, under the input box
        with st.chat_message("user"):
            st.text(question)                            # plain text: typed input is never rendered as markdown
        with st.chat_message("assistant"):
            st.write(reply.text)
            if reply.reading:
                st.caption(f"Read as: {reply.reading}")
            if reply.table is not None:
                st.dataframe(reply.table, hide_index=True)
            if reply.sql:
                with st.expander("Query"):
                    st.code(reply.sql, language="sql")


# ---- the page ----------------------------------------------------------------------------
st.html(L.CSS)
tables, delivered_all_weeks = get_data()
cells = tables["by_store"]

st.sidebar.header("Filters", anchor=False)
cities = st.sidebar.multiselect("City", sorted(cells["city"].unique()))
bands = st.sidebar.multiselect("Hour band", K.BANDS)
weeks = st.sidebar.slider("Week (9 = launch week)", 9, 16, (9, 16))
groups = st.sidebar.multiselect("Experiment group", ["free_delivery", "control"])
st.sidebar.caption("No selection means all. With every filter at its default the numbers equal outputs/answers.md.")
st.sidebar.caption("Totals and averages only. Single orders are not part of this app. "
                   "Method and queries: [GitHub](https://github.com/aryankori/zippto-night-owl)")

chosen = (cities or None, bands or None, weeks, groups or None)
view = K.apply_filters(cells, *chosen)
k = K.kpis(view)
if k is None:
    st.warning("No orders match these filters.")
    st.stop()

first_screen(view, cities, bands, weeks, groups)
all_numbers(k, K.night_repeat_pct(tables["night_repeat"], *chosen))

t1, t2, t3, t4, t5, t6, t7 = st.tabs(["Night vs day", "Break-even and volume", "Experiment",
                                      "Assumptions and sensitivity", "Drill-down", "Forecast and habits",
                                      "Ask the data"])
with t1:
    night_day_tab(view)
with t2:
    breakeven_tab()
with t3:
    experiment_tab()
with t4:
    sensitivity_tab(view)
with t5:
    drill_tab(view, chosen)
with t6:
    forecast_tab()
    habits_section()
with t7:
    ask_tab()
