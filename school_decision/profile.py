"""Situational analysis: descriptive statistics and data-model checks for the three raw files.

The pipeline answers Robert's question; this module describes the data it answers it with:
what one row stands for, what is missing, how the numbers spread out, where the files break
normal form, and how each join behaves. Nothing here changes the pipeline's result.

Run `python -m school_decision.profile` for a text report, or open
`notebooks/situational_analysis.ipynb` for the same numbers with charts.
"""

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import pipeline as p
from .config import CRIME_FILE, DATA_DIR, METRO_FILE, RURAL_LOCALES, UNIVERSITY_FILE, Config

# IPEDS LOCALE codes by tens digit, and CONTROL codes, from the data dictionary.
LOCALE_GROUPS = {1: "City", 2: "Suburb", 3: "Town", 4: "Rural"}
CONTROL_LABELS = {1: "Public", 2: "Private nonprofit", 3: "Private for-profit"}
VIOLENT_PARTS = ["Murder", "Rape", "Robbery", "AggravatedAssault"]
PROPERTY_PARTS = ["Burglary", "Theft", "MotorVehicleTheft"]


# --------------------------------------------------------------------------- #
# Load: the raw files as they are
# --------------------------------------------------------------------------- #
def university_header(path: Path = DATA_DIR / UNIVERSITY_FILE) -> list[str]:
    """Column names of the College Scorecard extract (reads the header row only)."""
    from pyxlsb import open_workbook

    with open_workbook(str(path)) as wb, wb.get_sheet(1) as sheet:
        return [cell.v for cell in next(sheet.rows())]


def load_university_profile(path: Path = DATA_DIR / UNIVERSITY_FILE) -> pd.DataFrame:
    """The pipeline's university columns plus CONTROL (public / nonprofit / for-profit)."""
    return pd.read_excel(path, engine="pyxlsb", usecols=[*p.UNIVERSITY_COLUMNS, "CONTROL"])


# --------------------------------------------------------------------------- #
# Crime.csv
# --------------------------------------------------------------------------- #
def crime_dropped_rows(crime_raw: pd.DataFrame) -> dict[str, int]:
    """Why rows of Crime.csv do not reach the cleaned table, one reason per row."""
    missing_rate = crime_raw[["ViolentCrime", "PropertyCrime"]].isna().any(axis=1)
    missing_place = ~missing_rate & crime_raw[["City", "State"]].isna().any(axis=1)
    kept = crime_raw[~missing_rate & ~missing_place]
    duplicates = len(kept) - len(p.clean_crime(crime_raw))
    return {
        "missing violent or property rate": int(missing_rate.sum()),
        "missing city or state": int(missing_place.sum()),
        "metro division duplicating a metro area": int(duplicates),
    }


def crime_summary(crime_raw: pd.DataFrame) -> pd.Series:
    """Spread of the total crime rate (violent + property per 100k) over the cleaned areas."""
    crime = p.clean_crime(crime_raw)
    total = crime["total_crime_rate"]
    return pd.Series(
        {
            "areas": len(total),
            "mean": total.mean(),
            "std": total.std(),
            "min": total.min(),
            "25%": total.quantile(0.25),
            "median": total.median(),
            "75%": total.quantile(0.75),
            "max": total.max(),
            "skew": total.skew(),
            "violent share of total (median)": (crime["violent_crime_rate"] / total).median(),
        }
    )


def crime_histogram(crime: pd.DataFrame, width: int = 500) -> pd.DataFrame:
    """Number of cleaned areas per band of total crime rate."""
    total = crime["total_crime_rate"]
    start = int(total.min() // width * width)
    stop = int(total.max() // width * width + width)
    counts, edges = np.histogram(total, bins=range(start, stop + 1, width))
    return pd.DataFrame({"from": edges[:-1], "to": edges[1:] - 1, "areas": counts})


def derived_total_rows(crime_raw: pd.DataFrame, tolerance: float = 0.15) -> dict[str, int]:
    """Rows where a total equals the sum of its parts: the totals are derived columns (3NF)."""
    df = crime_raw.dropna(subset=["ViolentCrime", "PropertyCrime"])
    violent = (df[VIOLENT_PARTS].sum(axis=1) - df["ViolentCrime"]).abs() <= tolerance
    prop = (df[PROPERTY_PARTS].sum(axis=1) - df["PropertyCrime"]).abs() <= tolerance
    return {
        "complete rows": len(df),
        "violent = sum of parts": int(violent.sum()),
        "property = sum of parts": int(prop.sum()),
    }


def malformed_state_rows(crime_raw: pd.DataFrame) -> pd.DataFrame:
    """Rows whose State column is not a two-letter code (the Puerto Rico rows)."""
    bad = crime_raw["State"].notna() & ~crime_raw["State"].str.fullmatch(r"[A-Z]{2}")
    return crime_raw.loc[bad, ["MSA", "City", "State"]]


def shared_city_names(crime: pd.DataFrame) -> list[str]:
    """City names that belong to more than one state in the cleaned crime table."""
    states = crime.groupby("city")["state"].nunique()
    return sorted(states[states > 1].index)


# --------------------------------------------------------------------------- #
# University_info.xlsb
# --------------------------------------------------------------------------- #
def locale_counts(university: pd.DataFrame) -> pd.Series:
    groups = (university["LOCALE"] // 10).map(LOCALE_GROUPS).fillna("No code")
    return groups.value_counts().reindex([*LOCALE_GROUPS.values(), "No code"], fill_value=0)


def cs_degree_counts(university: pd.DataFrame) -> pd.Series:
    pcip = university["PCIP11"]
    return pd.Series(
        {
            "Awards some": int((pcip > 0).sum()),
            "Awards none": int((pcip == 0).sum()),
            "Missing": int(pcip.isna().sum()),
        }
    )


def control_counts(university: pd.DataFrame) -> pd.Series:
    return university["CONTROL"].map(CONTROL_LABELS).value_counts()


# --------------------------------------------------------------------------- #
# metro_startup_ranking.csv
# --------------------------------------------------------------------------- #
def metro_summary(metro_raw: pd.DataFrame) -> pd.Series:
    rank = metro_raw["Startup Rank"]
    return pd.Series(
        {
            "metros": len(metro_raw),
            "rank range": f"{rank.min()}–{rank.max()}",
            "ties": int(rank.duplicated().sum()),
            "missing cells": int(metro_raw.isna().sum().sum()),
            "multi-state metros (1NF)": int(metro_raw["Metro Area States"].str.contains("-").sum()),
            "main cities written without spaces": int(
                metro_raw["Metro Area Main City"].str.contains(r"[a-z][A-Z]").sum()
            ),
        }
    )


# --------------------------------------------------------------------------- #
# Model-level checks: shapes, keys, normal form
# --------------------------------------------------------------------------- #
def shape_table(
    crime_raw, metro_raw, university_columns: int, university_rows: int
) -> pd.DataFrame:
    return pd.DataFrame(
        [
            ("Crime.csv", len(crime_raw), crime_raw.shape[1], "metro area or division", "MSA"),
            ("University_info.xlsb", university_rows, university_columns, "campus", "UNITID"),
            (
                "metro_startup_ranking.csv",
                len(metro_raw),
                metro_raw.shape[1],
                "metro area",
                "Metro Area Code",
            ),
        ],
        columns=["file", "rows", "columns", "one row is a", "primary key"],
    ).set_index("file")


def repeating_groups(columns: list[str]) -> pd.Series:
    """Column families that repeat one idea per field of study (a 1NF smell in a wide extract)."""
    return pd.Series(
        {
            "PCIP## (share of degrees per field)": sum(
                bool(re.fullmatch(r"PCIP\d+", c)) for c in columns
            ),
            "CIP##BACHL (bachelor's offered per field)": sum(
                bool(re.fullmatch(r"CIP\d+BACHL", c)) for c in columns
            ),
        }
    )


# --------------------------------------------------------------------------- #
# Joins and criteria
# --------------------------------------------------------------------------- #
def eligibility_funnel(university_raw: pd.DataFrame, result: p.Result) -> pd.DataFrame:
    """Campuses left after each rule, campus rules first, then the joins."""
    u = p.clean_university(university_raw)
    urban = u["locale"].notna() & ~u["locale"].isin(RURAL_LOCALES)
    cs = urban & (u["pcip11"].fillna(0) > 0)
    eligible = p.filter_universities(u, result.config)
    safe, _ = p.filter_safe_cities(result.crime, result.config.safety_percentile)
    in_safe = eligible.merge(safe, on=["city", "state"])
    return pd.DataFrame(
        {
            "step": [
                "In the dataset",
                "Urban",
                "… with CS / IT degrees",
                "… and a CS / IT bachelor's",
                "… in a safe city",
                "… that is a top startup metro",
            ],
            "campuses": [
                len(u),
                int(urban.sum()),
                int(cs.sum()),
                len(eligible),
                in_safe["unitid"].nunique(),
                len(result.candidates),
            ],
        }
    )


def join_key_check(university_raw: pd.DataFrame, result: p.Result) -> pd.Series:
    """Rows from joining eligible campuses to the crime table on city only vs city and state."""
    eligible = p.filter_universities(p.clean_university(university_raw), result.config)
    city_only = eligible.merge(result.crime.drop(columns="state"), on="city")
    city_state = eligible.merge(result.crime, on=["city", "state"])
    return pd.Series(
        {
            "city only": len(city_only),
            "city and state": len(city_state),
            "wrong matches": len(city_only) - len(city_state),
            "city names in several states": len(shared_city_names(result.crime)),
        }
    )


def top_metro_status(result: p.Result) -> pd.DataFrame:
    """Every top startup metro and why it does or doesn't reach the shortlist."""
    top = result.metro.drop_duplicates("metro_area")
    top = top[top["startup_rank"] <= result.startup_threshold].sort_values("startup_rank")
    view = result.city_view().set_index("metro_area")
    rows = []
    for _, m in top.iterrows():
        rate = view["total_crime_rate"].get(m["metro_area"], np.nan)
        if np.isnan(rate):
            status = "No usable crime row"
        elif rate >= result.crime_threshold:
            status = "Above the median crime rate"
        else:
            status = "Passes both rules"
        rows.append((m["city"], m["state"], m["startup_rank"], rate, status))
    return pd.DataFrame(
        rows, columns=["city", "state", "startup_rank", "total_crime_rate", "status"]
    )


def composite_parts(result: p.Result) -> pd.DataFrame:
    """Each candidate city's composite score split into its weighted safety and startup parts."""
    c = result.candidates.drop_duplicates(["city", "state"])
    cfg = result.config
    return pd.DataFrame(
        {
            "city": c["city"] + ", " + c["state"],
            "safety part": cfg.safety_weight * c["safety_score"],
            "startup part": cfg.startup_weight * c["startup_score"],
            "composite": c["composite_score"],
            "universities": c["city"].map(result.candidates["city"].value_counts()),
        }
    ).reset_index(drop=True)


def crime_startup_correlation(result: p.Result) -> pd.Series:
    view = result.city_view()
    x, y = view["total_crime_rate"], view["startup_rank"]
    return pd.Series(
        {"cities": len(view), "pearson r": x.corr(y), "spearman rho": x.rank().corr(y.rank())}
    )


def safety_sensitivity(raw, percentiles=None) -> pd.DataFrame:
    """Which cities make the shortlist as the safety cutoff moves (startup rule at its default)."""
    if percentiles is None:
        percentiles = np.round(np.arange(0.2, 0.751, 0.05), 2)
    rows = []
    for pct in percentiles:
        r = p.run(Config(safety_percentile=float(pct)), raw=raw)
        for (city, state), group in r.candidates.groupby(["city", "state"]):
            rows.append((float(pct), f"{city}, {state}", len(group)))
    return pd.DataFrame(rows, columns=["safety_percentile", "city", "universities"])


def crime_areas(crime: pd.DataFrame) -> pd.DataFrame:
    """Every cleaned area, safest first, with the share of areas at or below its rate (the ECDF).

    Reading it from the share back to the rate is what the safety rule does: the cutoff at the
    p-th percentile is `crime["total_crime_rate"].quantile(p)`.
    """
    df = crime.sort_values("total_crime_rate", kind="stable").reset_index(drop=True)
    return pd.DataFrame(
        {
            "area": df["city"] + ", " + df["state"],
            "total_crime_rate": df["total_crime_rate"],
            "share_at_or_below": np.arange(1, len(df) + 1) / len(df),
        }
    )


def city_rules_table(university_raw: pd.DataFrame, result: p.Result) -> pd.DataFrame:
    """One row per city with both a crime rate and a startup rank: what each place rule reads.

    The universities column counts the campuses that pass the campus rules (urban, CS / IT,
    bachelor's) in that city and state; best_pcip11 is the highest CS / IT share among them.
    `what_if()` applies any cutoffs and weight to this table without redoing the joins; the
    case study's What-if panel does the same in the browser.
    """
    eligible = p.filter_universities(p.clean_university(university_raw), result.config)
    by_city = eligible.groupby(["city", "state"])
    counts, best = by_city.size(), by_city["pcip11"].max()
    view = result.city_view()
    keys = list(zip(view["city"], view["state"], strict=True))
    return (
        pd.DataFrame(
            {
                "city": view["city"] + ", " + view["state"],
                "total_crime_rate": view["total_crime_rate"],
                "crime_percentile": view["crime_percentile"],
                "startup_rank": view["startup_rank"],
                "startup_score": view["startup_score"],
                "universities": [int(counts.get(k, 0)) for k in keys],
                "best_pcip11": [float(best.get(k, 0)) for k in keys],
            }
        )
        .sort_values("startup_rank")
        .reset_index(drop=True)
    )


def what_if(
    table: pd.DataFrame,
    result: p.Result,
    safety_percentile: float = 0.5,
    startup_percentile: float = 0.25,
    safety_weight: float = 0.4,
) -> pd.DataFrame:
    """The shortlist of cities for any cutoffs and safety weight, best composite score first.

    Same rules as `pipeline.run()`, applied to `city_rules_table()`; a city needs at least one
    eligible university to make the list. Ties on the score (two cities with the same crime rate
    when all the weight is on safety) go to the higher `PCIP11`, as in `score_candidates()`.
    """
    _, crime_cut = p.filter_safe_cities(result.crime, safety_percentile)
    _, rank_cut = p.filter_top_metros(result.metro, startup_percentile)
    keep = table[
        (table["total_crime_rate"] < crime_cut)
        & (table["startup_rank"] <= rank_cut)
        & (table["universities"] > 0)
    ].copy()
    keep["safety part"] = safety_weight * (1 - keep["crime_percentile"])
    keep["startup part"] = (1 - safety_weight) * keep["startup_score"]
    keep["composite"] = keep["safety part"] + keep["startup part"]
    order = keep.sort_values(["composite", "best_pcip11"], ascending=False, kind="stable")
    return order.reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
@dataclass
class Profile:
    shapes: pd.DataFrame
    dropped: dict
    crime: pd.Series
    histogram: pd.DataFrame
    derived: dict
    malformed: pd.DataFrame
    locale: pd.Series
    cs_degrees: pd.Series
    control: pd.Series
    repeating: pd.Series
    metro: pd.Series
    funnel: pd.DataFrame
    join_check: pd.Series
    top_metros: pd.DataFrame
    composite: pd.DataFrame
    correlation: pd.Series
    areas: pd.DataFrame
    rules: pd.DataFrame


def build(data_dir: Path = DATA_DIR) -> Profile:
    data_dir = Path(data_dir)
    crime_raw = p.load_crime(data_dir / CRIME_FILE)
    metro_raw = p.load_metro(data_dir / METRO_FILE)
    university = load_university_profile(data_dir / UNIVERSITY_FILE)
    header = university_header(data_dir / UNIVERSITY_FILE)
    raw = (crime_raw, metro_raw, university[p.UNIVERSITY_COLUMNS])
    result = p.run(raw=raw)
    return Profile(
        shapes=shape_table(crime_raw, metro_raw, len(header), len(university)),
        dropped=crime_dropped_rows(crime_raw),
        crime=crime_summary(crime_raw),
        histogram=crime_histogram(result.crime),
        derived=derived_total_rows(crime_raw),
        malformed=malformed_state_rows(crime_raw),
        locale=locale_counts(university),
        cs_degrees=cs_degree_counts(university),
        control=control_counts(university),
        repeating=repeating_groups(header),
        metro=metro_summary(metro_raw),
        funnel=eligibility_funnel(raw[2], result),
        join_check=join_key_check(raw[2], result),
        top_metros=top_metro_status(result),
        composite=composite_parts(result),
        correlation=crime_startup_correlation(result),
        areas=crime_areas(result.crime),
        rules=city_rules_table(raw[2], result),
    )


def main() -> None:
    prof = build()
    pd.set_option("display.width", 120)
    sections = [
        ("Files", prof.shapes),
        ("Crime rows dropped while cleaning", pd.Series(prof.dropped)),
        ("Total crime rate per 100k, cleaned areas", prof.crime.round(2)),
        ("Areas per band of total crime rate", prof.histogram.to_string(index=False)),
        ("Derived totals (3NF)", pd.Series(prof.derived)),
        ("State column not a two-letter code", prof.malformed.to_string(index=False)),
        ("Campuses by LOCALE", prof.locale),
        ("Campuses by CS / IT degrees (PCIP11)", prof.cs_degrees),
        ("Campuses by control", prof.control),
        ("Repeating column groups in the university file (1NF)", prof.repeating),
        ("Startup ranking", prof.metro),
        ("Eligibility funnel", prof.funnel.to_string(index=False)),
        ("Join key check (eligible campuses x crime)", prof.join_check),
        ("Top startup metros", prof.top_metros.to_string(index=False)),
        ("Composite score by candidate city", prof.composite.round(3).to_string(index=False)),
        ("Crime rate vs startup rank", prof.correlation.round(3)),
        (
            "Crime-rate cutoff by percentile",
            prof.areas["total_crime_rate"].quantile([0.25, 0.5, 0.75]),
        ),
        ("Cities with both datasets (what-if input)", prof.rules.round(3).to_string(index=False)),
    ]
    for title, body in sections:
        print(f"\n== {title} ==\n{body}")


if __name__ == "__main__":
    main()
