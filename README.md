# zippto-night-owl-dashboard

The hosted version of the Zippto Night Owl dashboard, which shows whether midnight to 4 AM grocery orders make or lose money.

## Why it exists

The analysis itself is in the public repo [zippto-night-owl](https://github.com/aryankori/zippto-night-owl). Its dashboard reads one row per order, and those rows must not be put online. This repo holds a version of the same dashboard that runs on sums and counts only, so there are no order rows on the server for a visitor to find.

## Screenshot or sample output

![Dashboard home tab](docs/dashboard.png)

## Install

Requirements: Python 3.13.

```sh
git clone https://github.com/aryankori/zippto-night-owl-dashboard.git
cd zippto-night-owl-dashboard
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS or Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Usage

```sh
streamlit run app/streamlit_app.py
```

The page opens at http://localhost:8501. The first screen gives the answer (night orders lose money), the decision and three numbers. With no filter, "All headline numbers for this selection" shows 173,726 delivered orders, a night share of 16.89% and a refund rate of 1.94%.

To rebuild the tables in `data/` after the analysis changes, run the pipeline in the public repo first, then:

```sh
python build_data.py --repo ../zippto-night-owl
```

```text
by_store: 2,048 cells, smallest cell 7 orders
by_date: 2,240 cells, smallest cell 10 orders
by_hour: 1,408 cells, smallest cell 10 orders
night_repeat: 2,592 cells, smallest cell 23 customers
14 result files copied
```

The script stops if a cell would cover fewer than 5 orders or customers, or if an id of an order or a customer would be written.

## Project structure

```text
app/            the page (streamlit_app.py), its look and charts (look.py), maths (kpis.py) and question box (ask.py)
app/art/        the print in the top band: The Great Wave, after Hokusai, about 1831 (public domain work, the copy my portfolio uses)
data/           summed tables: by store, by date, by hour, and night repeat customers
outputs/        small result tables and the 12 answers, copied from the public repo
build_data.py   turns the order rows on my machine into the tables in data/
tests/          number checks, question box checks, app checks, privacy checks
.streamlit/     app settings and the colour and font theme
```

## Tests

```sh
python tests/test_dashboard_numbers.py   # 24 numbers equal outputs/answers.md
python tests/test_ask_the_data.py        # 49 checks on the question box
python tests/test_app_runs.py            # 14 checks: tabs, filters and example questions
python tests/test_no_order_rows.py       # 11 checks: no order rows in the files or on the page
```

`tests/check_live.py URL` opens a running copy in a fresh browser, reads everything the server sends and tries to fetch the data files. It needs Playwright with Chromium:

```sh
uv run --no-project --with playwright python tests/check_live.py http://localhost:8501/
```

## Tech stack

- Python 3.13
- Streamlit, pandas, DuckDB, Altair, PyArrow (versions pinned in `requirements.txt`)
- Streamlit Community Cloud
- Archivo font (SIL Open Font License), loaded by the viewer's browser from Google Fonts

## Status

Active. All tabs work on summed data. The hosted app has to stay up until 31 January 2027.

## Licence

No licence: all rights reserved.
