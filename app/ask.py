"""Ask the data: a question box made of fixed rules. No API key, no model, no network.

  1. Look for ONE measure (MEASURES), then filters, then a split (SPLITS).
     Every phrase that is recognised is crossed out of the question.
  2. If a word is left that is not plain filler (FILLER), refuse and name that word.
     So "orders in Pune" is refused; it is never answered as if Pune was not there.
  3. Fill the SQL template in answer_measure(). Every piece comes from the lists in this
     file or is a number checked against a range. Typed text never enters the SQL.
The tables hold sums and counts, not orders. The formulas are the ones in app/kpis.py;
tests/test_ask_the_data.py compares the two.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import duckdb
import pandas as pd

EXAMPLES = ["Are night orders making money?", "Which city has the worst margin per order at night?",
            "On-time % at night vs day", "Net GMV by city", "Night repeat rate in Mumbai", "Did free delivery work?",
            "How many orders does Hyderabad need to break even?", "Forecast night orders by city"]


@dataclass
class Answer:
    understood: bool
    reading: str                       # how the question was read, always shown
    text: str
    table: pd.DataFrame | None = None
    sql: str | None = None


class CannotAnswer(Exception):
    """Raised with a plain reason whenever a question should be refused."""


class Words:
    """The question as lower-case words. Patterns match whole words only, so "day" is
    not found in "Monday" and "late" is not found in "calculate"."""

    def __init__(self, text):
        self.left = text

    def has(self, pattern):
        return re.search(rf"(?<!\S)(?:{pattern})(?!\S)", self.left) is not None

    def take(self, pattern):
        """Return the matches and cross them out ("|" stops the words on each side joining up)."""
        found = [m.group() for m in re.finditer(rf"(?<!\S)(?:{pattern})(?!\S)", self.left)]
        self.left = re.sub(rf"(?<!\S)(?:{pattern})(?!\S)", "|", self.left)
        return found


# ---- filters and splits ---------------------------------------------------------------
CITIES = {"Bengaluru": "bengaluru|bangalore|banglore|blr", "Mumbai": "mumbai|bombay",
          "Gurugram": "gurugram|gurgaon|gurgoan", "Hyderabad": "hyderabad|hydrabad|hyd"}
BANDS = {"early 06-10": "(?:early morning|early|morning) band|early morning|morning|early 0?6 to 10",
         "midday 10-16": "(?:midday|afternoon)(?: 10 to 16)?(?: band)?",
         "evening 16-22": "evening(?: 16 to 22)?(?: band)?", "late 22-24": "late (?:22 to 24|band)"}
GROUPS = {"free_delivery": "free (?:night )?delivery(?: group| customers| users)?|free group",
          "control": "control(?: group| customers| users)?"}
PERIODS = {"night 00-04": "(?:late )?nights?(?: time)?(?: 00 to 04)?(?: band)?|nighttime|overnight",
           "day 04-24": "day(?: time)?|daytime"}
SPLITS = {  # name: (words, SQL column, sort order)
    "hour band": ("(?:hour |time )?bands?|time of day", "hour_band", "min(order_hour)"),
    "hour": ("hours?|hourly", "order_hour", "1"), "week": ("weeks?|weekly|(?:change |changed )?over time|trend", "week_no", "1"),
    "store": ("stores?", "store_id", "1"), "city": ("city|cities", "city", "1"),
    "group": ("(?:experiment )?groups?", "experiment_group", "1"),
    "period": ("periods?|night or day", "period", "min(order_hour)")}
HIGH, LOW = "highest(?: first)?|most|top|largest|biggest|busiest|peak|rank|ranked", "lowest(?: first)?|least|smallest|bottom|fewest"


# ---- measures: the first one that matches wins, so specific ones come first -------------
@dataclass
class Measure:
    name: str
    sql: str
    unit: str                          # "Rs", "%" or "" for a count
    find: Callable                     # is this measure in the question?
    uses: str                          # the words it explains, crossed out once it is chosen
    high_is_good: bool = True


AVG, PCT = "average|avg|mean", "%|percent|percentage|share|proportion|rate"
LOSS = "lose|loses|losing|lost|loss|losses|negative|unprofitable"
MARGIN = f"margins?|profits?|profitable|profitability|make(?! a| me)|makes|making|earn|earning|{LOSS}"
AFTER, PER_ORDER = "(?:after|net of) refunds?", "(?:per|each|every|a) (?:night |day )?order"
# "Share of night orders in Mumbai" is the night share. "Share of night orders that come from Mumbai" is not.
NIGHT_SHARE = (f"night (?:orders? )?share|(?:{PCT}) of (?:night orders|orders at night)(?!.* (?:are|is|were|come|from|placed))|"
               f"(?:{PCT}) of (?:all |total )?orders (?:\\S+ )*(?:are|is|were|come|placed)(?: (?:placed|at|in|during|the))* night")
MEASURES = [
    Measure("Total margin, after refunds", "sum(margin_after_refund)", "Rs", lambda w: w.has(MARGIN) and w.has(
            "total|how much (?:money|do we|did we)") and not w.has(PER_ORDER), f"{MARGIN}|{AFTER}|contribution|money|total"),
    Measure("Margin per order, after refunds", "sum(margin_after_refund) / sum(orders)", "Rs",
            lambda w: w.has(MARGIN) and w.has(AFTER), f"{MARGIN}|{AFTER}|contribution|money|{AVG}"),
    Measure("Margin per order, before refunds", "sum(margin_before_refund) / sum(orders)", "Rs",
            lambda w: w.has(MARGIN), f"{MARGIN}|before refunds?|contribution|money|positive|{AVG}"),
    Measure("Net GMV (GMV minus refunds)", "sum(gmv) - sum(refund_amount)", "Rs",
            lambda w: w.has(f"net gmv|gmv (?:{AFTER}|minus refunds)"), f"net gmv|gmv (?:{AFTER}|minus refunds)"),
    Measure("Average order value (GMV per order)", "sum(gmv) / sum(orders)", "Rs",
            lambda w: w.has(f"aov|(?:{AVG}) (?:night |day )?(?:order|gmv)(?! per (?!order))|gmv {PER_ORDER}|(?<!total )order value"),
            f"aov|{AVG}|value|(?<!and )gmv"),
    Measure("Night repeat rate (night customers with 2 or more night orders)", "100.0 * sum(repeat_customers) / sum(customers)", "%",
            lambda w: w.has("repeat") and w.has(f"customers?|{PCT}") and not w.has(f"(?:{PCT}) of (?:night )?orders"), f"repeat|night|customers?|{PCT}"),
    Measure("On-time %", "100.0 * sum(on_time) / sum(orders)", "%", lambda w: w.has("on time|ontime"), f"on time|ontime|(?:{PCT})(?! of on time)|{AVG}"),
    Measure("Refund rate (refunds as % of GMV)", "100.0 * sum(refund_amount) / sum(gmv)", "%", lambda w: w.has(
            f"refunds? (?:{PCT})|(?:{PCT}) of gmv (?:is |was )?refunded"), f"(?:{PCT}) of gmv|refunds?|refunded|{PCT}|{AVG}", False),
    Measure("GMV", "sum(gmv)", "Rs", lambda w: w.has("gmv"), "gmv"),
    Measure("Night share of orders", "100.0 * sum(orders * is_night::INT) / sum(orders)", "%", lambda w: w.has(NIGHT_SHARE), f"night|{PCT}"),
    Measure("Delivered orders", "sum(orders)::BIGINT", "", lambda w: w.has("orders|deliveries|busiest|peak"), "many|number|count|deliveries")]

# ---- words that are ignored, and questions that are refused with a reason ---------------
# "Since night delivery launched" must not be read as "night orders only", so it is crossed out first.
IGNORE = "zippto|night owl|after cleaning|across all cities|since (?:the )?(?:night delivery )?(?:launch|launched|started)"
ALL_WEEKS = "all (?:the )?(?:16 |8 )?weeks|(?:16|8) weeks"
FILLER = set("""a about all also an and any are as at be been between both breakdown by calculate can compare compared compares
    comparison could data deliver delivered delivery did difference do does during each every find for from get give got had has
    have hello hey hi higher how i in is it its itself less list look lower made me more much of on only or order ordered orders our out
    overall per place placed please rs rupees see show split table tell than that the their them there these they to too total us versus
    vs want was we were what whats where which who with worse better would you your against across""".split())
CANNOT = [  # checked first. The generic refusal would catch most of these; a clear reason is kinder
    ("not|no|never|none|dont|doesnt|didnt|isnt|arent|except|excluding|exclude|without|but|other|rest",
     'I cannot leave things out ("not", "except", "without"). Ask for what to include.'),
    ("why|reasons?|causes?|caused|because|explain", "I report figures; I cannot say why they happened."),
    ("will|next|future|predict|tomorrow|should|if", "I report what happened. For the future I only have the night order "
     "forecast for 23 Nov to 20 Dec 2026, with no what-ifs or advice. Ask for the forecast by city."),
    ("tax|taxes|(?:net|gross|operating) (?:profit|margin)|costs?|revenue|sales", "I have GMV, net GMV and contribution margin: "
     "not sales, revenue, tax, net profit or single cost lines."),
    ("today|yesterday|last|past|since|until|dates?|months?|years?|weekdays?|weekends?|(?:mon|tues|wednes|thurs|fri|satur|sun)days?|"
     "september|october|november|sep|oct|nov", "I cannot filter by date, month or weekday. Give weeks by number: week 9 "
     "starts 28 Sep 2026 and week 16 ends 22 Nov 2026."),
    # the next two would be read wrongly without a rule, because each word on its own is known
    ("(?:per|each|every|a|one|all|store) (?:night|day)(?! orders?| delivery)|by day(?! (?:and|or|vs) night)|"
     "day of (?:the )?week|daily", "I have no figures per night, per day or by day of the week. Ask for the total "
     "or split it by week."),
    ("(?:how many|number of) (?:night )?(?:customers|users|people|stores|cities|weeks|hours|days)",
     "I count orders, not customers, stores or days.")]


# ---- fixed topics: results the pipeline already wrote to outputs/ ----------------------
def interval(low, high, unit):
    """A 95% interval in words. If zero is inside it, the difference may be chance."""
    return f"95% interval {unit(low)} to {unit(high)}, zero is {'inside' if low < 0 < high else 'outside'}"


def say_experiment(df, cities):
    row = {name.split(" (")[0]: r for name, r in df.set_index("metric").iterrows()}
    o, m = row["Night orders per assigned user"], row["Night margin per user after refunds"]
    return (f"Free delivery customers placed {o.free_delivery:.4f} night orders each, control {o.control:.4f}: a lift of "
            f"{o.lift_pct:+.2f}% ({interval(o.lift_ci95_low_pct, o.lift_ci95_high_pct, '{:+.2f}%'.format)}). Night margin per "
            f"customer, after refunds and before store cost, was {money(m.free_delivery)} against {money(m.control)}: a "
            f"difference of {money(m.difference)} ({interval(m.ci95_low, m.ci95_high, money)}). For the lift week by week, ask: "
            "is the lift fading?"), df


def say_weekly_lift(df, cities):
    return ("The lift in night orders per customer, week by week: " +
            "; ".join(f"week {r.week_no} {r.lift_pct:+.2f}%" for r in df.itertuples()) + "."), df


def say_breakeven(df, cities):
    part = df[df["city"].isin(cities or ["All cities"])]
    return " ".join(f"{r.city}: needs {r.breakeven_before_refund:.1f} orders per store per night to break even before refunds "
                    f"({r.breakeven_after_refund:.1f} after refunds), and gets {r.actual_orders_per_store_night:.1f}."
                    for r in part.itertuples()), part


def say_forecast(df, cities):
    part = df[df["city"].isin(cities or ["All"])]
    return "Night orders expected from 23 Nov to 20 Dec 2026. " + " ".join(
        f"{r.case}, {r.city.replace('All', 'all cities')}: {r.forecast:,.0f} (95% range {r.lo95:,.0f} to {r.hi95:,.0f}), or "
        f"{r.per_store_night:.1f} per store per night." for r in part.itertuples()), part


def say_habits(df, cities):
    r = df.iloc[1]                     # the row for weeks 9 to 16
    return (f"Since launch, customers with a night order placed {r.night_users:.3f} day orders each and everyone else "
            f"{r.other_customers:.3f}: a difference of {r.difference:+.3f} ({interval(r.ci95_low, r.ci95_high, '{:+.3f}'.format)})."), df


FREE, EFFECT = "free (?:night )?delivery", "work|worked|working|effect|impact|increase|help|worth|results?|pay|more"
EXPERIMENT = f"experiment|a b test|lift|significant|{FREE}|control|{EFFECT}|night|many|margin|assigned|users?|customers?|groups?|%"
# To add a topic: one say_ function and one row here. "city" in the words it explains means it can be asked by city.
TOPICS = [  # (name, file in outputs/, is it asked for?, words it explains, function that writes the sentence)
    ("Free delivery lift by week", "experiment/weekly.csv", lambda w: w.has("fade|faded|fading") or
     (w.has("lift") and w.has("weeks?|weekly")), f"fade|faded|fading|weeks?|weekly|{EXPERIMENT}", say_weekly_lift),
    ("Free delivery experiment", "experiment/effects.csv", lambda w: w.has("experiment(?! groups?)|a b test|lift|night orders "
     "per (?:assigned )?user") or (w.has(FREE) and w.has(EFFECT)), EXPERIMENT, say_experiment),
    ("Break-even orders per store per night", "memo_evidence/breakeven_by_city.csv", lambda w: w.has("break even|breakeven"),
     "break even|breakeven|(?:a|per) store|night|need|needs|needed|many|city|cities|closest", say_breakeven),
    ("Night order forecast", "forecast/by_city.csv", lambda w: w.has("forecast|next (?:4|four) weeks"),
     "forecast|next (?:4|four) weeks|will|night|many|city|cities|expected", say_forecast),
    ("Day orders of night customers", "habits/day_orders.csv", lambda w: w.has("night (?:users|customers)") and w.has("day")
     and w.has("more|less|too|also") and not w.has("many"), "night|users|customers|day", say_habits)]
HELP = (f"You can ask for: {'; '.join(m.name for m in MEASURES)}. Filters: {', '.join(CITIES)}; night (00:00 to 03:59) or day; hour "
        f"band; weeks 9 to 16; free delivery or control group. Splits: {', '.join(SPLITS)}. Fixed results: "
        f"{'; '.join(t[0] for t in TOPICS)}.")


# ---- reading the question -------------------------------------------------------------
def normalise(question):
    q = question.lower().replace("\u2013", "-").replace("\u2014", "-").replace("\u2019", "'").replace("!=", " not ")
    # the definitions written out in data/raw/questions.md, so those questions can be pasted in as they are
    q = re.sub(r"\((net revenue after|refunded gmv as|delivered within|gmv minus)[^)]*\)|"
               r": of customers with at least one night order.*2 or more", " ", q)
    q = re.sub(r"(\d)\s*-\s*(\d)", r"\1 to \2", re.sub(r"'s\b|'", "", q)).replace("%", " % ")
    q = re.sub(r"\b(?:weeks?|wks?) ?(\d)", r"week \1", re.sub(r"[^\w%]+|_", " ", q))
    return Words(q)


def pick(words, options):
    return [value for value, pattern in options.items() if words.take(pattern)]


def pick_weeks(words):
    """(week numbers, is it a range). Only whole numbers from 9 to 16 get through."""
    ranges = words.take(r"(?:from )?week \d+ to (?:week )?\d+|between week \d+ and (?:week )?\d+")
    singles = words.take(r"(?<!from )week \d+(?:(?: and| or| vs)?(?: week)? \d+)*")   # "from week 12" is not clear: refuse
    weeks = sorted({int(n) for s in ranges + singles for n in re.findall(r"\d+", s)})
    if weeks and (weeks[0] < 9 or weeks[-1] > 16):
        raise CannotAnswer("This table covers weeks 9 to 16 only (28 Sep to 22 Nov 2026, since night delivery launched).")
    if ranges and (len(ranges + singles) > 1 or (words.has("compare") and " to week" in ranges[0])):
        raise CannotAnswer("Give one range, such as weeks 9 to 12, or name the weeks to compare, such as week 9 and week 16.")
    return (list(range(weeks[0], weeks[-1] + 1)), True) if ranges else (weeks, False)


def refuse_leftovers(words):
    left = dict.fromkeys(w for w in words.left.split() if w != "|" and w not in FILLER)
    if left:
        raise CannotAnswer("I do not know how to use: " + ", ".join(f'"{w}"' for w in left) + ".")


# ---- answering ------------------------------------------------------------------------
def money(v):
    return f"Rs {v:,.2f}"


def connect(data_dir):
    """In-memory DuckDB with the summed tables: by_hour, by_store (each with night or day added) and night_repeat."""
    con = duckdb.connect()
    for name in ("by_hour", "by_store", "night_repeat"):
        path = str(Path(data_dir) / f"{name}.parquet").replace("'", "''")
        period = "" if name == "night_repeat" else ", CASE WHEN is_night THEN 'night 00-04' ELSE 'day 04-24' END AS period"
        con.execute(f"CREATE TABLE {name} AS SELECT *{period} FROM read_parquet('{path}')")
    return con


def answer(question, con, out_dir):
    try:
        if len(question) > 400:
            raise CannotAnswer("Please ask a shorter question.")
        words = normalise(question)
        words.take(IGNORE)
        topic = next((t for t in TOPICS if t[2](words)), None)
        cities = pick(words, CITIES) or list(CITIES) * words.has("city|cities") if topic and "city" in topic[3] else []
        if topic:
            words.take(topic[3])
        for pattern, reason in CANNOT:
            if words.has(pattern):
                raise CannotAnswer(reason)
        return answer_topic(topic, words, cities, Path(out_dir)) if topic else answer_measure(words, con)
    except CannotAnswer as why:
        return Answer(False, "Not understood, so nothing was calculated.", f"{why} {HELP}")


def answer_topic(topic, words, cities, out_dir):
    name, file, _, _, say = topic
    refuse_leftovers(words)
    if not (out_dir / file).exists():
        raise CannotAnswer(f"outputs/{file} has not been built yet.")
    text, table = say(pd.read_csv(out_dir / file), cities)
    return Answer(True, f"Fixed result: {name}. Cities: {', '.join(cities) or 'all together'}. Source: outputs/{file}.", text, table)


def pick_measure(words, notes):
    m = next((m for m in MEASURES if m.find(words)), None)
    if m is None:
        raise CannotAnswer("I could not find a measure in the question.")
    if "margin" in m.name.lower() and not words.has("margins?"):
        notes.append("Profit or loss is read as contribution margin; tax and head office costs are not in the data.")
    words.take(m.uses)
    if words.has("many|number"):       # "how many orders lost money" is not a question about margin per order
        raise CannotAnswer(f"I can count all orders, or give this measure: {m.name}. I cannot count only some orders.")
    second = next((x for x in MEASURES[:-1] if x.find(words)), None)
    if second:
        raise CannotAnswer(f"One measure at a time, please. I found: {m.name}; {second.name}.")
    return m


def pick_filters(words, m, notes):
    """(SQL condition for each filter, the same in words, name of the split or None, first and last week)."""
    weeks, week_range = pick_weeks(words)
    if words.take(ALL_WEEKS):
        notes.append("This table starts at launch, so it holds weeks 9 to 16. The count for all 16 weeks is Q1 in outputs/answers.md.")
    bands, groups, cities = pick(words, BANDS), pick(words, GROUPS), pick(words, CITIES)
    splits = [name for name, (pattern, _, _) in SPLITS.items() if words.take(pattern)]
    periods = pick(words, PERIODS)     # after the splits, so "time of day" is not read as "day"
    if periods and (bands or m.name.startswith("Night")):
        raise CannotAnswer("Night is already an hour band. Ask for one band, or split by hour band." if bands else
                           f"{m.name} is already about night orders, so it cannot be cut by night or day.")
    if groups and not periods:
        notes.append("A group means all orders of its customers, day and night; only their night delivery was free or paid.")
    where, scope = {}, []
    for name, column, values in (("period", "period", periods), ("hour band", "hour_band", bands), ("city", "city", cities),
                                 ("group", "experiment_group", groups), ("week", "week_no", weeks)):
        if values:                     # these are entries of the lists above, or checked whole numbers
            where[name] = f"{column} IN ({', '.join(repr(v) for v in values)})"
            is_range = name == "week" and week_range
            scope.append(f"{name} {values[0]} to {values[-1]}" if is_range else f"{name} {' and '.join(map(str, values))}")
            if len(values) > 1 and not is_range and name not in splits:
                splits.append(name)    # naming two cities means "compare them"
    if len(splits) > 1:
        raise CannotAnswer(f"One split at a time, please. I found: {', '.join(splits)}.")
    return where, scope, splits[0] if splits else None, (weeks[0], weeks[-1]) if weeks else (9, 16)


def answer_measure(words, con):
    notes, loss = [], words.has(LOSS)  # noted now, because picking the measure crosses these words out
    m = pick_measure(words, notes)
    where, scope, split, (first, last) = pick_filters(words, m, notes)
    best, worst, high, low = (bool(words.take(p)) for p in ("best", "worst", HIGH, LOW))
    refuse_leftovers(words)
    _, column, order = SPLITS[split] if split else (None, "'all'", "1")
    ranking = ""
    if best or worst or high or low:   # the worst refund rate is the highest one; the biggest loss is the lowest margin
        if not split:
            raise CannotAnswer("Highest or lowest of what? Add a split, such as by city, store or week.")
        flip = loss and "margin" in m.name.lower()
        ranking = "highest" if (best == m.high_is_good if best or worst else high != flip) else "lowest"
        order = f"{m.sql} {'DESC' if ranking == 'highest' else 'ASC'}, 1"
    source, size, base = "by_store" if split == "store" else "by_hour", "orders", "delivered orders"
    if "repeat" in m.sql:              # counted beforehand for every week range, because repeats do not add up over weeks
        if "hour band" in where or split in ("hour band", "period"):
            raise CannotAnswer(f"{m.name} is already about night orders, so it cannot be cut by hour band.")
        source, size, base = "night_repeat", "customers", "customers with a night order"
        picked = where.pop("week", None)
        where["cut"] = f"cut = '{split if split in ('store', 'hour') else 'all'}'"
        if split == "week":            # one-week ranges only, and only the weeks that were asked for
            column = "week_lo"
            where["weeks"] = "week_lo = week_hi" + (f" AND {picked.replace('week_no', 'week_lo')}" if picked else "")
        else:
            where["weeks"] = f"week_lo = {first} AND week_hi = {last}"
    sql = (f"SELECT {column} AS part, round({m.sql}, 2) AS value, sum({size})::BIGINT AS n\nFROM {source}\n"
           f"WHERE {' AND '.join(where.values()) or 'true'}\nGROUP BY 1\nORDER BY {order}")
    table = con.cursor().execute(sql).df()   # one cursor per question, so two dashboard users do not share one
    reading = " ".join([f"Measure: {m.name}. Filters: {', '.join(scope) or 'none (all delivered orders, weeks 9 to 16)'}. "
                        f"Split: {split or 'none'}{f', {ranking} first' if ranking else ''}.", *notes])
    if table.empty:
        return Answer(True, reading, "No delivered orders match these filters.", None, sql)
    show = {"Rs": money, "%": "{:.2f}%".format, "": "{:,.0f}".format}[m.unit]
    title = f"{m.name}, {', '.join(scope) or 'since launch'}"
    if not split:
        count = f" (from {table['n'][0]:,} {base})" if m.unit else ""
        return Answer(True, reading, f"{title}: {show(table['value'][0])}{count}.", None, sql)
    names = [part if isinstance(part, str) else f"{split} {part}" for part in table["part"]]
    values = [show(v) for v in table["value"]]
    level = [n for n, v in zip(names, values) if v == values[0]]
    lead = f"The {ranking}: {' and '.join(level)}{' (level at the digits shown)' if len(level) > 1 else ''}. " if ranking else ""
    listed = "; ".join(f"{n}: {v}" for n, v in zip(names[:8], values)) + ("; the rest are in the table" if len(names) > 8 else "")
    table.columns = [split.capitalize(), m.name, base.capitalize()]
    return Answer(True, reading, f"{title}. {lead}{listed}.", table if m.unit else table.iloc[:, :2], sql)
