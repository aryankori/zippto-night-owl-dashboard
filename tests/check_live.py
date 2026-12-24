"""Open the running dashboard as a stranger would: a fresh browser with no cookies and no login.

  uv run --no-project --with playwright python tests/check_live.py URL [--shot docs/dashboard.png] [--browser PATH]

  1. The page opens without a login, and the first numbers equal outputs/answers.md.
  2. A filter works: Hyderabad at night gives the Q7 answer.
  3. Every tab and every drill-down view is opened. Everything the server sends to the
     browser is recorded and searched for order ids and customer ids.
  4. The data files are requested by address, and none of them may come back.
Exit code 1 and a FAIL line if any check fails.
"""

import argparse
import re
import sys

from playwright.sync_api import sync_playwright

IDS = re.compile(rb"O\d{7}|C\d{6}")
FIRST = {"Delivered orders": "173,726", "Night share %": "16.89", "Night repeat rate %": "85.72", "Refund rate %": "1.94"}
PATHS = ["data/by_store.parquet", "data/by_date.parquet", "data/by_hour.parquet", "data/night_repeat.parquet",
         "data/clean/order_econ.parquet", "app/static/data/by_store.parquet", "static/data/by_store.parquet",
         "media/by_store.parquet", "build_data.py", "app/kpis.py", ".git/config", ".streamlit/config.toml"]
results = []


def check(name, ok, info=""):
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f": {info}"), flush=True)


def app_frame(page):
    """The frame that holds the app: the page itself when local, an inner frame on streamlit.app."""
    for _ in range(180):
        for frame in page.frames:
            try:
                if frame.locator('[data-testid="stMetric"]').count():
                    return frame
            except Exception:          # a frame can go away while the page is loading
                pass
        page.wait_for_timeout(500)
    sys.exit(f"FAIL: no dashboard at {page.url}, title {page.title()!r}, text {page.inner_text('body')[:300]!r}")


def settle(page, frame):
    page.wait_for_timeout(400)
    frame.locator('[data-testid="stApp"][data-test-script-state="notRunning"]').wait_for(timeout=60000)
    page.wait_for_timeout(300)


def metrics(frame):
    out = {}
    for m in frame.locator('[data-testid="stMetric"]').all():
        label = m.locator('[data-testid="stMetricLabel"]').inner_text().strip()
        out.setdefault(label, m.locator('[data-testid="stMetricValue"]').inner_text().strip())
    return out


def pick(page, frame, box, option):
    field = frame.locator('[data-testid="stMultiSelect"]').filter(has_text=box).locator("input")
    field.click()
    field.fill(option)
    field.press("Enter")
    field.press("Escape")
    settle(page, frame)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--shot")
    ap.add_argument("--browser")
    a = ap.parse_args()
    received = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=a.browser)
        context = browser.new_context(viewport={"width": 1400, "height": 830}, device_scale_factor=2)
        page = context.new_page()
        page.on("websocket", lambda ws: ws.on(
            "framereceived", lambda data: received.append(data if isinstance(data, bytes) else data.encode())))
        page.goto(a.url, wait_until="domcontentloaded", timeout=90000)
        frame = app_frame(page)
        settle(page, frame)
        shown = metrics(frame)
        wrong = {k: shown.get(k) for k, v in FIRST.items() if shown.get(k) != v}
        check("opens without a login and shows the numbers in answers.md", not wrong, wrong)
        if a.shot:
            page.screenshot(path=a.shot)

        pick(page, frame, "City", "Hyderabad")
        pick(page, frame, "Hour band", "night 00-04")
        shown = metrics(frame)
        check("filter Hyderabad at night gives -52.14 (Q7) and 5,061 orders",
              shown.get("Margin/order (Rs)") == "-52.14" and shown.get("Delivered orders") == "5,061", shown)

        tabs = [t.inner_text().strip() for t in frame.locator('[data-testid="stTab"]').all()]
        for name in tabs:
            frame.locator('[data-testid="stTab"]').filter(has_text=name).click()
            settle(page, frame)
        check(f"{len(tabs)} tabs open without an error", len(tabs) == 7 and not frame.locator('[data-testid="stException"]').count(), tabs)

        frame.locator('[data-testid="stTab"]').filter(has_text="Drill-down").click()
        views = ["city", "store_id", "week_no", "hour_band", "order_date", "experiment_group"]
        for view in views:
            box = frame.locator('[data-testid="stSelectbox"]').filter(has_text="Group by").locator("input")
            box.click()
            frame.get_by_role("option", name=view, exact=True).click()
            settle(page, frame)
        data = b"\n".join(received)
        hits = sorted({m.decode() for m in IDS.findall(data)})
        check(f"no order or customer id in {len(received)} messages ({len(data) / 1e6:.1f} MB) from the server, "
              f"{len(views)} drill-down views opened", len(received) > 10 and not hits, f"{len(hits)} ids, such as {hits[:3]}")

        base, leaks = frame.url.split("?")[0].rstrip("/"), []
        roots = {base, "/".join(a.url.split("/")[:3])}
        for root in roots:
            for path in PATHS:
                r = context.request.get(f"{root}/{path}", max_redirects=3)
                body = r.body()
                is_page = b"<html" in body[:2000].lower() or b"<!doctype" in body[:2000].lower()
                if r.ok and body and not is_page:
                    leaks.append((root, path, r.status, body[:20]))
        check(f"{len(PATHS)} file addresses under {len(roots)} roots return no file", not leaks, leaks)
        browser.close()
    if not all(results):
        sys.exit(1)
    print(f"All {len(results)} live checks passed.")


if __name__ == "__main__":
    main()
