# Mini Wrangling for a School Decision

[![CI](https://github.com/johnha912/mini-wrangling-for-school-decision/actions/workflows/ci.yml/badge.svg)](https://github.com/johnha912/mini-wrangling-for-school-decision/actions/workflows/ci.yml)

A **data-driven decision support project** that combines crime statistics, university program and location data, and startup ecosystem rankings to shortlist universities for a military veteran pursuing **IT / MIS programs**.

**Result:** 7,804 universities → **23 candidates in 4 cities** (San Jose, Austin, Los Angeles, San Diego), using transparent, percentile-based decision rules. Every rule can be changed from one command-line option or one slider.

![Decision boundary](output/decision_boundary.png)

---

## Project Overview

**Scenario**
Robert has completed military service and is applying to universities with **Management Information Systems (MIS) / Information Technology (IT)** programs. He prefers:

- **Safe cities**
- **Metropolitan (urban) environments**
- **Strong entrepreneurship ecosystems**

This project builds a **reproducible data wrangling pipeline** that supports that decision with objective, explainable criteria.

---

## Decision Criteria

| Rule | Implementation | Default |
|---|---|---|
| **Safety** | Total crime rate (violent + property, per 100k residents) **below the 50th percentile** of all 357 cities | `< 2,979.4` |
| **Entrepreneurship** | Metro startup rank in the **top 25%** of the 40 ranked metros | `rank ≤ 10.75` |
| **Urban** | IPEDS `LOCALE` is city, suburb or town (not 41/42/43 rural, not missing) | |
| **IT/MIS program** | `PCIP11 > 0` (awards Computer & Information Sciences degrees) and `CIP11BACHL ≥ 1` (offers a CS/IT bachelor's) | |
| **Location match** | University, crime row and metro must agree on **city and state** | |

Thresholds are computed from the data (`quantile()`), never hard-coded.

**Composite score** (used for ranking):

```text
composite = 0.4 × safety_score + 0.6 × startup_score
safety_score  = 1 − (city's crime-rate percentile among all cities)
startup_score = 1 for the #1 metro … 0 for the last-ranked metro
```

Both scores are on a 0–1 scale, so the weights mean what they say. The composite score is the same for every school in a city, so within a city schools are ordered by `PCIP11`, the share of degrees awarded in CS/IT.

---

## Results

| Funnel stage | Count |
|---|---:|
| Cities with crime data | 357 |
| Safe cities | 178 |
| Ranked startup metros | 40 |
| Top startup metros | 10 |
| Universities in dataset | 7,804 |
| Urban universities with CS/IT bachelor's programs | 1,682 |
| **Final candidate universities** | **23** |
| **Final candidate cities** | **4** |

**Candidate cities**

| City | Crime rate / 100k | Startup rank | Composite | Universities |
|---|---:|---:|---:|---:|
| San Jose, CA | 2,568 | 3 | 0.831 | 2 |
| Austin, TX | 2,961 | 1 | 0.801 | 8 |
| Los Angeles, CA | 2,740 | 4 | 0.794 | 5 |
| San Diego, CA | 2,254 | 9 | 0.782 | 8 |

**Notable universities on the shortlist:** San Jose State University, The University of Texas at Austin, UCLA, USC, Cal State LA, Loyola Marymount, San Diego State University and University of San Diego. The full ranked list is in [`output/final_candidates.csv`](output/final_candidates.csv).

**Sensitivity:** Austin, San Jose and Los Angeles stay on the list whenever the safety rule is at the median or looser. San Diego is the only city that survives a stricter 25th-percentile safety rule. See section 7 of the notebook.

---

## Quick Start

```bash
pip install -r requirements.txt

# Run the pipeline: prints the funnel and top candidates, writes output/
python -m school_decision

# Try different rules
python -m school_decision --safety-percentile 0.25 --startup-percentile 0.5 --safety-weight 0.7

# Interactive Dash app with sliders, then open http://127.0.0.1:8050
python app.py

# Describe the raw data first: shapes, missing values, spread, normal-form checks, joins
python -m school_decision.profile

# Step-by-step walkthroughs
jupyter lab notebooks/situational_analysis.ipynb   # the data before any rule
jupyter lab notebooks/analysis.ipynb               # the pipeline, rule by rule

# Tests and lint
pip install -r requirements-dev.txt
pytest
ruff check .
```

The **Dash app** has sliders for every rule and the score weights, an interactive chart (hover a city to see why it passes or fails), a sortable and searchable table with links to each school's website, and a CSV download. Because Dash is a standard Flask app, it can be deployed for free on services like Render with `gunicorn app:server`.

The first load takes about 20 seconds because `University_info.xlsb` is a 1,700-column College Scorecard extract. Only 8 of those columns are read.

---

## Project Structure

```text
├── school_decision/
│   ├── config.py      # every tunable rule (percentiles, weights) in one dataclass
│   ├── pipeline.py    # load → clean → filter → join → score, as small pure functions
│   ├── plots.py       # static decision-boundary chart (Matplotlib, for the README)
│   ├── interactive.py # interactive version of the chart (Plotly, for the app)
│   ├── profile.py     # situational analysis: descriptive stats, key and normal-form checks
│   ├── profile_charts.py # Plotly charts for the situational analysis
│   └── cli.py         # `python -m school_decision`
├── app.py             # Plotly Dash explorer
├── assets/            # app stylesheet and the table's link renderer
├── notebooks/
│   ├── situational_analysis.ipynb
│   └── analysis.ipynb
├── tests/             # pipeline and app tests
├── datasets/          # raw inputs (unchanged)
└── output/            # final_candidates.csv, decision_boundary.png
```

## Datasets

| File | Key fields | Purpose |
|---|---|---|
| `Crime.csv` | `City`, `State`, `ViolentCrime`, `PropertyCrime` (rates per 100k) | Safety rule |
| `University_info.xlsb` | `UNITID`, `INSTNM`, `CITY`, `STABBR`, `LOCALE`, `PCIP11`, `CIP11BACHL` | Urban + IT/MIS rule |
| `Dictionary for University_info.csv` | Code definitions | Meaning of `LOCALE`, `CIP11BACHL`, ... |
| `metro_startup_ranking.csv` | `Metro Area Main City`, `Metro Area States`, `Startup Rank` | Entrepreneurship rule |

```text
University (CITY, STABBR) ⋈ Crime (City, State) ⋈ Metro (Main City, each of its States)
```

---

## Situational Analysis

`school_decision/profile.py` describes the raw files before any rule runs, and
`notebooks/situational_analysis.ipynb` charts the same numbers.

| File | Rows × columns | One row is a | Key |
|---|---:|---|---|
| `Crime.csv` | 378 × 12 | metro area or metro division | `MSA` |
| `University_info.xlsb` | 7,804 × 1,729 | campus | `UNITID` |
| `metro_startup_ranking.csv` | 40 × 5 | metro area | `Metro Area Code` |

- **Crime:** 357 areas survive cleaning (7 rows miss a rate, 5 miss a city, 9 metro divisions duplicate a metro area). The total rate per 100k averages 2,986 (SD 944, median 2,979, range 512 to 5,862). A quarter of the areas are below 2,295 and three quarters below 3,616 (`crime_areas()` gives the full ECDF).
- **Universities:** 3,585 campuses are in a city, 2,298 in a suburb, 927 in a town, 570 rural and 424 have no code. Only 2,954 award any CS / IT degree.
- **Normal form:** multi-state metros are stored as one string (1NF), `ViolentCrime` and `PropertyCrime` are sums of other columns (3NF), and `(City, State)` is not unique in the crime file until metro divisions are dropped.
- **Joins:** joining the 1,682 eligible campuses to the crime table on city alone gives 867 rows; on city and state, 653.
- **Sensitivity:** San Diego stays on the list from the 25th-percentile safety cutoff up, San Jose from the 35th, Los Angeles from the 40th and Austin only from the 50th.
- **What if:** `city_rules_table()` keeps one row per city with everything the place rules read, and `what_if()` applies any cutoffs and safety weight to it without redoing the joins. A test checks that it returns the same cities, in the same order, as `pipeline.run()`.
- **Open issue:** seven Puerto Rico rows hold the whole area name in `State`. They never join, but they count toward the median; dropping them moves it from 2,979.4 to 3,006 and leaves the shortlist unchanged.

## Data-Quality Fixes in This Version

The original `wrangling-code.py` did not match this README. Running it returned 60 rows (with duplicates) from Los Angeles, Denver, Houston, San Diego and San Jose. MIT and Carnegie Mellon were not among them: in this dataset Boston is ranked #22 and Pittsburgh #40, and Boston has no crime data. The rewrite fixes these issues:

| Issue | Fix |
|---|---|
| File paths pointed to the repo root and to `University_info.csv` | Paths are resolved from `datasets/`, and the `.xlsb` file is read |
| Thresholds hard-coded (`5871.1`, `10.75`) | Computed with `quantile()` from config |
| Total crime summed every numeric column: sub-crimes were counted twice and the metro code was included | `ViolentCrime + PropertyCrime` only |
| Missing `PropertyCrime` treated as 0, which made **Denver and Houston** look safe | Rows with missing values are dropped |
| Joined on city name only | Joined on city **and** state; multi-state metros match any of their states |
| City names fixed by row index (`.loc[17, ...]`) | Normalized by text (`LosAngeles` → `Los Angeles`, `StLouis` → `St. Louis`) |
| Cities listed as both metro area and metro division were counted twice | Keep the metro-area (M.S.A.) row |
| Cleaned university table (`final_u`) created but never used | Single filtered table feeds the join |
| Duplicate universities in the output | De-duplicated on `UNITID` |
| Composite score and chart described but not implemented | Implemented, tested and rendered |

## Limitations

- Universities are matched to a metro's **main city** only. Schools in suburbs (for example Cambridge, MA or Palo Alto, CA) are not matched.
- Boston, New York, Charlotte, Denver and Houston are top-ranked startup metros, but they have no usable crime row, so they cannot pass the safety rule.
- The university data is a 2013 College Scorecard snapshot. Some schools on the list have since closed or changed (for example ITT Technical Institute, Westwood College and Coleman University). Verify a school's current status before applying.
- `PCIP11` measures the *share* of degrees in CS/IT, not program quality, so small specialised schools score high on it.

## Skills Demonstrated

- **Python / pandas**: cleaning, type normalization, multi-table joins, ranking
- **Statistical reasoning**: percentile thresholds and normalized composite scoring
- **Software practice**: modular package, CLI, unit and integration tests (pytest), linting (ruff), CI with GitHub Actions
- **Communication**: Matplotlib and Plotly charts, Jupyter walkthrough, interactive Plotly Dash app

---

## AI Disclosure

This project was developed with help from **Claude Code**, Anthropic's AI coding assistant.

- **Author:** chose the scenario, datasets and decision criteria, wrote the original analysis (`wrangling-code.py`, still in the git history), and directed the upgrade.
- **AI-assisted:** reviewing the original script and finding its bugs; refactoring it into the `school_decision` package; the CLI, charts, Dash app, notebook, tests and CI workflow; and rewriting this README to report the results the corrected code actually produces.

All numbers in this README come from running the code in this repository on the included datasets. They were not written by hand or generated by the AI.
