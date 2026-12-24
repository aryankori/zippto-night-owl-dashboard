"""Open the dashboard without a browser and check that every tab, filter and example question works.

Run from the repo root:
  python tests/test_app_runs.py
Exit code 1 and a FAIL line if the page raises an error or shows a wrong number.
"""

import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
import ask as A  # noqa: E402

results = []


def check(name, app, want=None):
    """No error on the page, and each named metric shows the expected text."""
    shown = {m.label: m.value for m in app.metric}
    wrong = {k: shown.get(k) for k, v in (want or {}).items() if shown.get(k) != v}
    ok = not app.exception and not wrong
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f": {[e.value for e in app.exception]} {wrong}"))


def main():
    app = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=60).run()
    check("first view, no filters", app, {"Delivered orders": "173,726", "Night share %": "16.89", "Night repeat rate %": "85.72"})
    for case in app.radio[0].options:
        app.radio[0].set_value(case).run()
        check(f"forecast case: {case}", app)
    for i, question in enumerate(A.EXAMPLES):
        app.button(key=f"example_{i}").click().run()
        check(f"example question: {question}", app)
    app.chat_input[0].set_value("what is the weather in Paris").run()
    check("a question the data cannot answer", app)
    app.multiselect[0].set_value(["Hyderabad"])
    app.multiselect[1].set_value(["night 00-04"]).run()
    check("filters: Hyderabad at night equals question 7", app, {"Margin/order (Rs)": "-52.14"})
    app.multiselect[1].set_value(["midday 10-16"]).run()
    check("filters: a selection with no night orders", app)
    if not all(results):
        sys.exit(1)
    print(f"All {len(results)} app checks passed.")


if __name__ == "__main__":
    main()
