"""Zippto Night Owl dashboard. Run from the repo root:  streamlit run app/streamlit_app.py

Reads the summed tables in data/ (built by build_data.py) and the small result tables
in outputs/. There are no order rows in this app or in the files it reads.
"""

import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ask as A  # noqa: E402
import kpis as K  # noqa: E402

st.set_page_config(page_title="Zippto Night Owl", layout="wide")


@st.cache_data
def get_data():
    return K.load()


@st.cache_resource
def get_questions_db():
    return A.connect(K.DATA)


tables, delivered_all_weeks = get_data()
cells = tables["by_store"]

st.title("Zippto Night Owl: are late-night orders making money?")
st.caption("Delivered orders since launch (28 Sep to 22 Nov 2026). Night = 00:00 to 03:59 IST. "
           "Margin = net revenue - rider - packaging - night store cost; refunds shown separately.")

# ---- sidebar filters ----------------------------------------------------------
st.sidebar.header("Filters")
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

# ---- KPI row -------------------------------------------------------------------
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
rr = K.night_repeat_pct(tables["night_repeat"], *chosen)
c[1].metric("Night repeat rate %", "n/a" if rr is None else f"{rr:.2f}",
            help="Of customers with a night order in this selection, % with 2 or more.")
c[2].metric("Net GMV (Rs m)", f"{k['net_gmv'] / 1e6:,.2f}")
c[3].metric("Margin/order after refunds", f"{k['margin_per_order_after_refunds']:,.2f}")
c[4].metric("Total margin (Rs m)", f"{k['total_margin_after_refunds'] / 1e6:,.2f}", help="After refunds.")
c[5].metric("Delivered, 16 wks (Q1)", f"{delivered_all_weeks:,}")

# ---- tabs ----------------------------------------------------------------------
t1, t2, t3, t4, t5, t6, t7 = st.tabs(["Night vs day", "Break-even and volume", "Experiment",
                                      "Assumptions and sensitivity", "Drill-down", "Forecast and habits",
                                      "Ask the data"])

with t1:
    nd = K.night_vs_day(view)
    rows = [("Orders", "orders", "{:,.0f}"), ("Average order value (Rs)", "aov", "{:,.2f}"),
            ("Margin per order, before refunds (Rs)", "margin_per_order", "{:,.2f}"),
            ("Margin per order, after refunds (Rs)", "margin_per_order_after_refunds", "{:,.2f}"),
            ("Total margin after refunds (Rs)", "total_margin_after_refunds", "{:,.0f}"),
            ("On time %", "on_time_pct", "{:.2f}"), ("Refund rate %", "refund_rate_pct", "{:.2f}")]
    table = pd.DataFrame({"Measure": [r[0] for r in rows]})
    for label in ("night", "day"):
        table[label.title()] = [(r[2].format(nd[label][r[1]]) if nd[label] else "n/a") for r in rows]
    st.dataframe(table, hide_index=True)
    lines = {"gmv": "GMV", "discount": "Discount", "goods_margin": "Goods margin 22%", "delivery_fee": "Delivery fee",
             "net_revenue": "Net revenue", "rider_cost": "Rider cost", "packaging_cost": "Packaging",
             "night_store_cost": "Night store cost", "margin_before_refund": "Margin before refunds",
             "refund_amount": "Refund", "margin_after_refund": "Margin after refunds"}
    wf = K.per_order(view, view["is_night"].map({True: "Night", False: "Day"}), list(lines)).rename(columns=lines).round(2).T
    st.subheader("Margin build-up per order (Rs)")
    st.dataframe(wf)
    st.subheader("Margin per order by hour band (Rs)")
    by_band = K.per_order(view, "hour_band", ["margin_before_refund", "margin_after_refund"]).reindex(
        [b for b in K.BANDS if b in view["hour_band"].unique()])
    by_band.columns = ["Before refunds", "After refunds"]
    st.bar_chart(by_band, stack=False, sort=False)   # side by side: these two must not add up

with t2:
    be = pd.read_csv(K.OUT / "memo_evidence" / "breakeven_by_city.csv")
    wk = pd.read_csv(K.OUT / "memo_evidence" / "weekly_night_volume.csv")
    st.subheader("Orders per store-night: actual against break-even")
    st.caption("A night-enabled store costs Rs 2,300 a night. Break-even = 2,300 / contribution per order "
               "(before refunds and after). Not affected by the filters above.")
    chart = be.set_index("city")[["actual_orders_per_store_night", "breakeven_before_refund", "breakeven_after_refund"]]
    chart.columns = ["Actual", "Break-even before refunds", "Break-even after refunds"]
    st.bar_chart(chart, stack=False)   # side by side: actual is compared with break-even, not added to it
    st.dataframe(be, hide_index=True)
    st.subheader("Night orders per store-night by week")
    st.line_chart(wk.set_index("week_no")[["orders_per_store_night"]])

with t3:
    eff = pd.read_csv(K.OUT / "experiment" / "effects.csv")
    wkl = pd.read_csv(K.OUT / "experiment" / "weekly.csv")
    pay = pd.read_csv(K.OUT / "experiment" / "payback.csv")
    srm = pd.read_csv(K.OUT / "experiment" / "srm.csv")
    q = eff.iloc[0]
    c = st.columns(4)
    c[0].metric("Night orders per user, control", f"{q['control']:.4f}")
    c[1].metric("Night orders per user, free delivery", f"{q['free_delivery']:.4f}")
    c[2].metric("Lift", f"{q['lift_pct']:+.2f}%", help=f"95% CI {q['lift_ci95_low_pct']:+.2f}% to {q['lift_ci95_high_pct']:+.2f}%")
    c[3].metric("Margin per user, free minus control (Rs)", f"{eff.iloc[3]['difference']:+.2f}")
    st.subheader("Is the lift fading? Lift % by week")
    st.line_chart(wkl.set_index("week_no")[["lift_pct", "lift_ci95_low_pct", "lift_ci95_high_pct"]])
    st.subheader("Effects per assigned user (95% intervals)")
    st.dataframe(eff, hide_index=True)
    st.subheader("Does the extra volume pay for the fee?")
    st.dataframe(pay, hide_index=True)
    st.subheader("Sample ratio check (split fairness)")
    st.dataframe(srm, hide_index=True)

with t4:
    st.subheader("Assumptions")
    st.markdown(
        "| Item | Value | Source |\n|---|---|---|\n"
        "| Gross margin on goods | 22% of (GMV - discount) | `cost_sheet.json` |\n"
        "| Packaging | Rs 7 per order | `cost_sheet.json` |\n"
        "| Night store cost | Rs 2,300 per night-enabled store per night, 16 stores x 56 nights | `cost_sheet.json` |\n"
        "| Rider cost | Rs 58 at night, Rs 34 to 42 by day, by IST hour | `cost_rider_by_hour.csv` |\n"
        "| Refunds | full refund subtracted from the order it belongs to | my choice, `03_order_economics.sql` |\n"
        "| Empty store-nights | cost spread over the city's night orders (none occur) | my choice, `02_night_store_cost.sql` |\n"
        "| Orders counted | delivered only | `questions.md` |\n")
    st.subheader("Sensitivity: night margin per order")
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
        st.metric("Night margin per order (Rs)", f"{margin:,.2f}",
                  delta=f"{margin - nt['margin_after_refund']:+,.2f} vs as built (after refunds)")
        grid = []
        for r in (-10, 0, 10):
            for s in (-50, 0):
                m = (nt["goods_margin"] + nt["delivery_fee"] - (nt["rider_cost"] + r) - nt["packaging_cost"]
                     - nt["night_store_cost"] * (1 + s / 100) - nt["refund_amount"])
                grid.append({"Rider cost change (Rs)": r, "Store cost change (%)": s, "Margin per order (Rs)": round(m, 2)})
        st.dataframe(pd.DataFrame(grid), hide_index=True)
    else:
        st.info("No night orders in this selection.")

with t5:
    by = st.selectbox("Group by", ["city", "store_id", "week_no", "hour_band", "order_date", "experiment_group"])
    source = K.apply_filters(tables["by_date"], *chosen) if by == "order_date" else view
    st.dataframe(K.group_table(source, by), hide_index=True)
    st.caption("The drill-down stops at totals and averages. It does not list orders.")

with t6:
    st.caption("Not affected by the filters. Built by pipeline/run_forecast.py and pipeline/run_habits.py; "
               "the method and its limits are in outputs/forecast.md and outputs/habits.md.")
    st.subheader("Night orders for the 4 weeks after the data ends")
    hist = pd.read_csv(K.OUT / "forecast" / "history.csv", parse_dates=["order_date"])
    fc = pd.read_csv(K.OUT / "forecast" / "nightly.csv", parse_dates=["order_date"])
    c = st.columns(2)
    case = c[0].radio("Case", sorted(fc["case"].unique()), horizontal=True)
    place = c[1].selectbox("City", ["All"] + sorted(x for x in fc["city"].unique() if x != "All"))
    past, ahead = hist[hist["city"] == place], fc[(fc["city"] == place) & (fc["case"] == case)]
    x = alt.X("order_date:T", title=None)
    y_title = "Night orders per night"
    chart = (alt.Chart(ahead).mark_area(opacity=0.2, color="#257de0").encode(
                 x=x, y=alt.Y("lo95:Q", title=y_title), y2="hi95:Q")
             + alt.Chart(past).mark_line(color="#666666").encode(
                 x=x, y=alt.Y("night_orders:Q", title=y_title), tooltip=["order_date:T", "night_orders:Q"])
             + alt.Chart(ahead).mark_line(color="#257de0").encode(
                 x=x, y=alt.Y("forecast:Q", title=y_title),
                 tooltip=["order_date:T", alt.Tooltip("forecast:Q", format=".0f"), alt.Tooltip("lo95:Q", format=".0f"),
                          alt.Tooltip("hi95:Q", format=".0f")]))
    st.altair_chart(chart)
    st.caption("Grey: actual. Blue: forecast, with its 95% range for a single night.")
    wk_fc = pd.read_csv(K.OUT / "forecast" / "weekly.csv")
    names = {"week_no": "Week", "week_start": "Starts", "forecast": "Night orders", "lo80": "80% low", "hi80": "80% high",
             "lo95": "95% low", "hi95": "95% high", "per_store_night": "Per store-night"}
    st.dataframe(wk_fc[wk_fc["case"] == case][list(names)].rename(columns=names), hide_index=True)
    bar = pd.read_csv(K.OUT / "forecast" / "by_city.csv").set_index(["case", "city"]).loc[(case, "All")]
    st.caption(f"All cities together. Break-even in this case: {bar['breakeven_before_refunds']:.1f} orders per store-night "
               f"before refunds, {bar['breakeven_after_refunds']:.1f} with refunds counted in full.")
    with st.expander("How well did the method do on weeks it had not seen?"):
        st.dataframe(pd.read_csv(K.OUT / "forecast" / "backtest.csv"), hide_index=True)

    st.subheader("Do night users order more during the day too?")
    hab = pd.read_csv(K.OUT / "habits" / "day_orders.csv")
    since = hab.iloc[1]
    c = st.columns(3)
    c[0].metric("Day orders per night user", f"{since['night_users']:.3f}")
    c[1].metric("Day orders per other customer", f"{since['other_customers']:.3f}")
    c[2].metric("Difference", f"{since['difference']:+.3f}",
                help=f"95% CI {since['ci95_low']:+.3f} to {since['ci95_high']:+.3f}, p = {since['p_value']:.2f}")
    st.dataframe(hab.round(4), hide_index=True)
    st.dataframe(pd.read_csv(K.OUT / "habits" / "by_night_orders.csv").round(3), hide_index=True)

with t7:
    st.subheader("Ask the data")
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
