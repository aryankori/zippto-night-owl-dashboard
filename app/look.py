"""How the dashboard looks: colours, CSS, the HTML blocks on the first screen and the charts.

No numbers are worked out here. streamlit_app.py passes them in, from kpis.py and outputs/.
"""

import base64
from functools import lru_cache
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

# ---- colours ------------------------------------------------------------------
BRAND = "#1D2BC4"   # the portfolio blue: page accents
BLUE = "#2434CC"    # chart blue (a touch lighter, passes the colour-blind check): earns money, day
RED = "#D9381E"     # loses money, night
GREY = "#8C8D99"    # context
INK = "#0B0C14"
PAPER = "#FBFBF7"
PALE = "#E9E9E2"    # gridlines and the middle of the heatmap
FONT = "Archivo"

WAVE = Path(__file__).resolve().parent / "art" / "great-wave.webp"

CSS = """<style>
/* less empty space above and beside the page */
header[data-testid="stHeader"] { height: 2.75rem; background: transparent; }
.stMainBlockContainer { padding: 2.75rem 2.5rem 3rem; }   /* top: clear of Streamlit's own buttons */
.stMainBlockContainer > [data-testid="stVerticalBlock"] { gap: 0.6rem; }

/* headings: wide and heavy, like the portfolio */
h2, h3 { font-stretch: 115%; }
[data-testid="stMain"] h3 { font-size: 1.4rem; padding-bottom: 0.25rem; }
section[data-testid="stSidebar"] h2 { text-transform: uppercase; font-stretch: 125%;
  border-bottom: 2px solid #FBFBF7; margin-bottom: 0.75rem; }

/* small labels: narrow, bold, blue */
[data-testid="stMetricLabel"] p { font-stretch: 70%; font-weight: 700; font-size: 1rem; color: #1D2BC4; }
[data-testid="stTab"] p { font-stretch: 70%; font-weight: 800; font-size: 0.95rem; text-transform: uppercase; }

/* the folded headline numbers: hide them with display none, so a browser can still read their text
   (Chrome's own way of hiding a closed fold reads as empty, and tests/check_live.py needs the numbers) */
.st-key-headline details:not([open])::details-content { content-visibility: visible; display: none; }

/* the sensitivity result is shown big */
.st-key-result [data-testid="stMetricValue"] { font-size: 4rem; font-stretch: 115%; }

/* question box faces in our colours */
[data-testid="stChatMessageAvatarUser"] { background: #0B0C14; }
[data-testid="stChatMessageAvatarAssistant"] { background: #1D2BC4; }

/* blue band with the answer: a rule across the top, words on the left, the print on the right */
.no-hero { display: grid; grid-template-columns: 1fr 19rem; column-gap: 1rem; background: #1D2BC4;
  color: #FBFBF7; padding: 0 1.5rem; }
.no-kicker { grid-column: 1 / -1; display: flex; justify-content: space-between; flex-wrap: wrap;
  font-stretch: 70%; font-weight: 700; border-bottom: 2px solid #FBFBF7; padding: 0.4rem 0 0.2rem; }
.no-words { padding-bottom: 0.6rem; }
.no-hero h1 { color: #FBFBF7; text-transform: uppercase; font-weight: 900; font-stretch: 125%;
  font-size: clamp(1.7rem, 3.3vw, 3rem); line-height: 1; margin: 0; padding: 0.6rem 0 0.5rem !important;
  text-wrap: balance; }
.no-hero p { margin: 0; font-size: 1.05rem; line-height: 1.35; }
.no-hero .no-credit { font-size: 0.7rem; margin-top: 0.3rem; }
.no-art { position: relative; overflow: hidden; margin-right: -1.5rem; }
/* screen: the black of the print turns into the blue behind it; mask: its left edge fades in */
.no-art img { position: absolute; right: 0; bottom: 0; height: 100%; mix-blend-mode: screen;
  mask-image: linear-gradient(to right, transparent, black 20%); }

/* what to do: three columns under a heavy rule */
.no-rule { display: flex; flex-wrap: wrap; gap: 0 1rem; align-items: baseline; margin-top: 0.6rem;
  border-bottom: 2px solid #0B0C14; }
.no-title { text-transform: uppercase; font-weight: 900; font-stretch: 125%; font-size: 1.15rem; }
.no-note { font-stretch: 70%; font-weight: 700; color: #1D2BC4; }
.no-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0 1.5rem; }
.no-steps { grid-template-columns: 2fr 3fr 4fr; }
.no-step { display: flex; gap: 0.6rem; padding-top: 0.35rem; line-height: 1.25; font-size: 0.95rem; }
.no-step b { font-size: 2rem; line-height: 1; font-weight: 900; font-stretch: 125%; color: #1D2BC4; }

/* three big numbers */
.no-big { margin-top: 0.6rem; border-top: 2px solid #0B0C14; }
.no-big > div { padding-top: 0.3rem; }
.no-value { font-size: clamp(1.75rem, 2.8vw, 2.75rem); line-height: 1.1; font-weight: 900; font-stretch: 115%;
  white-space: nowrap; }
.no-loss { color: #D9381E; }
.no-small { font-size: 0.8rem; line-height: 1.3; }
.no-shown { margin: 0.5rem 0 0; font-stretch: 80%; font-weight: 600; border-top: 2px solid #0B0C14;
  padding-top: 0.2rem; }

/* one-line finding at the top of a tab */
.no-finding { font-size: 1.45rem; font-weight: 800; font-stretch: 112%; line-height: 1.25;
  border-top: 6px solid #0B0C14; padding-top: 0.5rem; }

/* narrow window: no print, and the columns stack */
@media (max-width: 1100px) {
  .no-hero { grid-template-columns: 1fr; }
  .no-art, .no-hero .no-credit { display: none; }
}
@media (max-width: 1000px) {
  .no-grid { grid-template-columns: 1fr; }
}
/* phone: room at the top for the sidebar button, and long words may wrap */
@media (max-width: 640px) {
  .stMainBlockContainer { padding: 2.75rem 1rem 3rem; }
  .no-hero { padding: 0 1rem; }
  [data-testid="stMain"] table { font-size: 0.8rem; }
  [data-testid="stMain"] td code { white-space: normal; word-break: break-all; }
  [data-testid="stButton"] button * { white-space: normal; }
}
</style>"""


# ---- words ---------------------------------------------------------------------
def rupees(value):
    """A rupee amount with two decimals, for example Rs -21.52."""
    return f"Rs {value:,.2f}"


def earns(value):
    """Say in words whether an order earns or loses the amount."""
    return f"loses Rs {-value:,.2f}" if value < 0 else f"earns Rs {value:,.2f}"


def verdict(night, day):
    """Headline and one sentence for the blue band, from the night and day KPIs (None = no orders)."""
    if night is None:
        return ("No night orders in this selection.",
                f"Before refunds, the average day order {earns(day['margin_per_order'])}. "
                "Add the night 00-04 hour band to see the night verdict.")
    other = "Day orders are not in this selection."
    if day is not None:
        other = f"The average day order {earns(day['margin_per_order'])}."
    sentence = f"Before refunds, the average night order {earns(night['margin_per_order'])}. {other}"
    if night["margin_per_order"] < 0:
        return "Night orders lose money.", sentence
    after = f" After refunds it {earns(night['margin_per_order_after_refunds'])}."
    return "Night orders make money here, before refunds.", sentence + after


# ---- HTML blocks ----------------------------------------------------------------
@lru_cache
def wave_data():
    """The wave print as text, so it can sit inside the HTML (the app serves no files)."""
    return base64.b64encode(WAVE.read_bytes()).decode()


def hero(dates, headline, sentence):
    """The blue band: project and dates, the answer, one sentence and the print."""
    return f"""<div class="no-hero">
    <div class="no-kicker"><span>Zippto Night Owl</span><span>{dates}</span></div>
    <div class="no-words">
      <h1>{headline}</h1>
      <p>{sentence}</p>
      <p class="no-credit">The Great Wave, after Hokusai, about 1831</p>
    </div>
    <div class="no-art"><img src="data:image/webp;base64,{wave_data()}" alt="The Great Wave"></div></div>"""


def decision():
    """The three decisions from the CFO memo. They are words, and filters do not change them."""
    steps = ["<strong>End free night delivery now.</strong>",
             "<strong>Stop night service in Hyderabad and Gurugram.</strong>",
             "<strong>Test Bengaluru and Mumbai for 4 more weeks with the Rs 25 fee back.</strong> "
             "Pass mark: 47 orders per store per night, break-even with full refunds and that fee. "
             "A city that misses it stops at night too."]
    columns = "".join(f'<div class="no-step"><b>{number}</b><span>{text}</span></div>'
                      for number, text in enumerate(steps, start=1))
    return f"""<div class="no-rule"><span class="no-title">What to do</span>
      <span class="no-note">Whole data set; filters do not change it</span></div>
      <div class="no-grid no-steps">{columns}</div>"""


def big_numbers(items):
    """The big numbers. Each item is (label, value, note, is it a loss)."""
    columns = "".join(
        f'<div><div class="no-note">{label}</div>'
        f'<div class="no-value {"no-loss" if loss else ""}">{value}</div>'
        f'<div class="no-small">{note}</div></div>'
        for label, value, note, loss in items)
    return f'<div class="no-grid no-big">{columns}</div>'


def finding(text):
    """One sentence in large type under a heavy rule."""
    st.html(f'<div class="no-finding">{text}</div>')


# ---- chart helpers ------------------------------------------------------------
def heading(text, note=None):
    """A chart heading that states the takeaway, with an optional line under it."""
    st.subheader(text, anchor=False)
    if note:
        st.caption(note)


def show(chart, height):
    """Draw a chart with the same style everywhere."""
    chart = (chart.properties(height=height, background="transparent")
             .configure(font=FONT)
             .configure_view(strokeWidth=0)
             .configure_axis(labelColor=INK, titleColor=INK, gridColor=PALE, domainColor=INK, tickColor=INK,
                             labelFontSize=12, titleFontSize=12, labelLimit=170, tickCount=6)
             .configure_legend(orient="top", title=None, labelColor=INK, labelFontSize=12, labelLimit=260,
                               columns=2, symbolOpacity=1)
             .configure_title(color=INK, fontSize=15, fontWeight=800, anchor="start"))
    st.altair_chart(chart, theme=None, width="stretch")


def roomy(values, room=0.2):
    """An axis range from zero with space at the ends for the number labels."""
    low, high = min(0, min(values)), max(0, max(values))
    space = (high - low) * room or 1
    return [low - space if low < 0 else 0, high + space]


def end_labels(base, value):
    """Number labels just past the end of horizontal bars, on the left for negative bars."""
    right = base.transform_filter(alt.datum[value] >= 0).mark_text(align="left", dx=4, color=INK)
    left = base.transform_filter(alt.datum[value] < 0).mark_text(align="right", dx=-4, color=INK)
    return right.encode(text="label:N") + left.encode(text="label:N")


def zero_line(channel="x"):
    """A solid ink line at zero."""
    rule = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color=INK, strokeWidth=1.5)
    return rule.encode(x="zero:Q") if channel == "x" else rule.encode(y="zero:Q")


# ---- charts ---------------------------------------------------------------------
def bar_chart(data, category, value, title):
    """Horizontal bars, one per category. `data` has a colour and a label for each row."""
    base = alt.Chart(data).encode(
        y=alt.Y(f"{category}:N", sort=None, title=None),
        x=alt.X(f"{value}:Q", title=title, scale=alt.Scale(domain=roomy(data[value]))))
    bars = base.mark_bar(size=20).encode(color=alt.Color("colour:N", scale=None),
                                         tooltip=[category, alt.Tooltip("label:N", title=title)])
    return bars + end_labels(base, value) + zero_line()


def band_chart(data):
    """Margin per order by hour band: night red, others blue; after refunds is the lighter bar."""
    kinds = ["Before refunds", "After refunds"]
    base = alt.Chart(data).encode(
        y=alt.Y("band:N", sort=None, title=None),
        yOffset=alt.YOffset("kind:N", sort=kinds),
        x=alt.X("value:Q", title="Margin per order (Rs)", scale=alt.Scale(domain=roomy(data["value"]))))
    bars = base.mark_bar().encode(
        color=alt.Color("colour:N", scale=None),
        opacity=alt.Opacity("kind:N", sort=kinds, scale=alt.Scale(domain=kinds, range=[1, 0.45]), legend=None),
        tooltip=["band", "kind", alt.Tooltip("value:Q", format=".2f", title="Rs per order")])
    return bars + end_labels(base, "value") + zero_line()


def waterfall(steps, domain, title):
    """Where one order's money goes, step by step. `steps` has start, end, colour and label."""
    base = alt.Chart(steps, title=title).encode(y=alt.Y("step:N", sort=None, title=None))
    scale = alt.Scale(domain=domain)
    bars = base.mark_bar(size=18).encode(
        x=alt.X("start:Q", title="Rs per order", scale=scale), x2="end:Q",
        color=alt.Color("colour:N", scale=None),
        tooltip=["step", alt.Tooltip("label:N", title="Rs per order")])
    at = alt.X("at:Q", scale=scale)
    right = base.transform_filter(~alt.datum.below).mark_text(align="left", dx=4, color=INK)
    left = base.transform_filter(alt.datum.below).mark_text(align="right", dx=-4, color=INK)
    return bars + zero_line() + right.encode(x=at, text="label:N") + left.encode(x=at, text="label:N")


def breakeven_chart(cities, marks):
    """Actual night orders per store (bars) against the break-even before and after refunds (ticks)."""
    names = list(cities["kind"].unique()) + list(marks["kind"].unique())
    colours = {"Below break-even": RED, "Covers the store": BLUE, "Break-even before refunds": INK,
               "Break-even after refunds": GREY}
    colour = alt.Color("kind:N", scale=alt.Scale(domain=names, range=[colours[n] for n in names]),
                       legend=alt.Legend(columns=1))          # one per line, so a phone does not cut them
    y = alt.Y("city:N", sort=None, title=None)
    scale = alt.Scale(domain=roomy(marks["value"], 0.15))
    x = alt.X("value:Q", title="Night orders per store per night", scale=scale)
    bars = alt.Chart(cities).mark_bar(size=20).encode(y=y, x=x, color=colour, tooltip=["city", "kind", "value"])
    inside = alt.Chart(cities).mark_text(align="right", dx=-4, color="white", fontWeight=700).encode(
        y=y, x=x, text=alt.Text("value:Q", format=".1f"))
    ticks = alt.Chart(marks).mark_tick(thickness=3, size=30).encode(
        y=y, x=x, color=colour, tooltip=["city", "kind", "value"])
    numbers = alt.Chart(marks).mark_text(align="left", dx=5, color=INK).encode(
        y=y, x=x, text=alt.Text("value:Q", format=".1f"))
    return bars + inside + ticks + numbers


def weekly_chart(weeks, lines):
    """Night orders per store by week, with the all-cities break-even as dashed lines."""
    x = alt.X("week_no:O", title="Week (9 = launch week)", axis=alt.Axis(labelAngle=0))
    scale = alt.Scale(domain=roomy(lines["value"], 0.15))
    y = alt.Y("orders_per_store_night:Q", title="Orders per store per night", scale=scale)
    actual = alt.Chart(weeks).mark_line(color=RED, strokeWidth=2.5, point=alt.OverlayMarkDef(color=RED, size=70))
    labels = alt.Chart(weeks).mark_text(dy=-12, color=INK).encode(
        x=x, y=y, text=alt.Text("orders_per_store_night:Q", format=".1f"))
    level = alt.Y("value:Q", scale=scale)
    rules = alt.Chart(lines).mark_rule(color=INK, strokeDash=[6, 4], strokeWidth=1.5).encode(y=level)
    names = alt.Chart(lines).mark_text(align="left", baseline="bottom", dx=4, dy=-3, color=INK).encode(
        x=alt.value(0), y=level, text="name:N")
    return rules + names + actual.encode(x=x, y=y, tooltip=["week_no", "orders_per_store_night"]) + labels


def lift_chart(weeks):
    """Lift in night orders by week, with its 95% band and a zero line."""
    x = alt.X("week_no:O", title="Week (9 = launch week)", axis=alt.Axis(labelAngle=0))
    y_title = "Lift in night orders (%)"
    base = alt.Chart(weeks).encode(x=x)
    band = base.mark_area(color=BLUE, opacity=0.15).encode(
        y=alt.Y("lift_ci95_low_pct:Q", title=y_title), y2="lift_ci95_high_pct:Q")
    line = base.mark_line(color=BLUE, strokeWidth=2.5, point=alt.OverlayMarkDef(color=BLUE, size=70)).encode(
        y=alt.Y("lift_pct:Q", title=y_title),
        tooltip=["week_no", alt.Tooltip("lift_pct:Q", format="+.2f"),
                 alt.Tooltip("lift_ci95_low_pct:Q", format="+.2f"),
                 alt.Tooltip("lift_ci95_high_pct:Q", format="+.2f")])
    ends = alt.Chart(weeks.iloc[[0, -1]]).mark_text(dy=-12, color=INK, fontWeight=700).encode(
        x=x, y=alt.Y("lift_pct:Q", title=y_title), text=alt.Text("lift_pct:Q", format="+.2f"))
    return band + zero_line("y") + line + ends


def heatmap(grid, rider, store, margin):
    """The six sensitivity cases as coloured squares with the number in each."""
    biggest = max(abs(grid[margin])) or 1
    base = alt.Chart(grid).encode(
        x=alt.X(f"{store}:O", axis=alt.Axis(labelAngle=0, orient="top")),
        y=alt.Y(f"{rider}:O"))
    squares = base.mark_rect(stroke=PAPER, strokeWidth=3).encode(
        color=alt.Color(f"{margin}:Q", legend=None,
                        scale=alt.Scale(domain=[-biggest, 0, biggest], range=[RED, PALE, BLUE], interpolate="rgb")),
        tooltip=list(grid.columns))
    text = base.mark_text(fontSize=18, fontWeight=800).encode(
        text=alt.Text(f"{margin}:Q", format=".2f"),
        color=alt.condition(abs(alt.datum[margin]) > 0.55 * biggest, alt.value("white"), alt.value(INK)))
    return squares + text


def date_chart(table):
    """Margin per order by date, as a line with a zero line."""
    base = alt.Chart(table).encode(x=alt.X("order_date:T", title=None, axis=alt.Axis(format="%d %b")))
    y = alt.Y("margin_per_order:Q", title="Margin per order, before refunds (Rs)")
    line = base.mark_line(color=BLUE, strokeWidth=2).encode(y=y)
    dots = base.mark_circle(size=45, opacity=1).encode(
        y=y, color=alt.condition(alt.datum.margin_per_order < 0, alt.value(RED), alt.value(BLUE)),
        tooltip=["order_date:T", "margin_per_order:Q", "orders:Q"])
    return zero_line("y") + line + dots


def forecast_chart(past, ahead):
    """Actual night orders, then the forecast with its 95% range."""
    colour = alt.Color("series:N", scale=alt.Scale(domain=["Actual", "Forecast"], range=[GREY, BLUE]))
    x = alt.X("order_date:T", title=None, axis=alt.Axis(format="%d %b"))
    y_title = "Night orders per night"
    band = alt.Chart(ahead).mark_area(opacity=0.18, color=BLUE).encode(
        x=x, y=alt.Y("lo95:Q", title=y_title), y2="hi95:Q")
    actual = alt.Chart(past.assign(series="Actual")).mark_line(strokeWidth=2).encode(
        x=x, y=alt.Y("night_orders:Q", title=y_title), color=colour, tooltip=["order_date:T", "night_orders:Q"])
    forecast = alt.Chart(ahead.assign(series="Forecast")).mark_line(strokeWidth=2.5).encode(
        x=x, y=alt.Y("forecast:Q", title=y_title), color=colour,
        tooltip=["order_date:T", alt.Tooltip("forecast:Q", format=".0f"), alt.Tooltip("lo95:Q", format=".0f"),
                 alt.Tooltip("hi95:Q", format=".0f")])
    return band + actual + forecast


def habits_chart(data):
    """Day orders per person, night users beside everyone else, before and since launch."""
    who = ["Night users", "Other customers"]
    base = alt.Chart(data).encode(
        y=alt.Y("period:N", sort=None, title=None),
        yOffset=alt.YOffset("who:N", sort=who),
        x=alt.X("value:Q", title="Day orders per customer", scale=alt.Scale(domain=roomy(data["value"]))))
    bars = base.mark_bar().encode(color=alt.Color("who:N", scale=alt.Scale(domain=who, range=[BLUE, GREY])),
                                  tooltip=["period", "who", alt.Tooltip("value:Q", format=".3f")])
    text = base.mark_text(align="left", dx=4, color=INK).encode(text=alt.Text("value:Q", format=".3f"))
    return bars + text
