"""Load -> clean -> filter -> join -> score.

Each stage is a small pure function on DataFrames so it can be tested in
isolation; `run()` wires them together and records how many rows survive each
step.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .config import (
    CRIME_FILE,
    DATA_DIR,
    METRO_FILE,
    RURAL_LOCALES,
    UNIVERSITY_FILE,
    Config,
)

# fmt: off
STATE_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR",
    "California": "CA", "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE",
    "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI",
    "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS",
    "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
    "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS",
    "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK",
    "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI",
    "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX",
    "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}
# fmt: on

UNIVERSITY_COLUMNS = [
    "UNITID",
    "INSTNM",
    "CITY",
    "STABBR",
    "INSTURL",
    "LOCALE",
    "PCIP11",
    "CIP11BACHL",
]


# --------------------------------------------------------------------------- #
# Load
# --------------------------------------------------------------------------- #
def load_crime(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, thousands=",")


def load_metro(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


def load_university(path: Path) -> pd.DataFrame:
    # The College Scorecard extract has ~1,700 columns; only read what we use.
    return pd.read_excel(path, engine="pyxlsb", usecols=UNIVERSITY_COLUMNS)


# --------------------------------------------------------------------------- #
# Clean
# --------------------------------------------------------------------------- #
def normalize_city(name: str) -> str:
    """'LosAngeles' -> 'Los Angeles', 'StLouis' -> 'St. Louis', trims spaces."""
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(name).strip())
    name = re.sub(r"^St\.?\s+", "St. ", name)
    return re.sub(r"\s+", " ", name)


def clean_crime(crime: pd.DataFrame) -> pd.DataFrame:
    """One row per (city, state) with a total crime rate per 100k residents.

    Total = ViolentCrime + PropertyCrime. The sub-columns (Murder, Burglary,
    Theft, ...) are components of those two and are not added again.
    Where a city appears as both a metro area (M.S.A.) and a metro division
    (M.D.), the M.S.A. row is kept so every city is measured at the same scale.
    """
    df = crime.dropna(subset=["City", "State", "ViolentCrime", "PropertyCrime"]).copy()
    df["city"] = df["City"].map(normalize_city)
    df["state"] = df["State"].str.strip().str.upper()
    df["total_crime_rate"] = df["ViolentCrime"] + df["PropertyCrime"]
    df["is_division"] = df["MSA"].str.contains(r"M\.D\.", regex=True)
    df = (
        df.sort_values("is_division")
        .drop_duplicates(subset=["city", "state"], keep="first")
        .rename(
            columns={
                "MSA": "msa",
                "ViolentCrime": "violent_crime_rate",
                "PropertyCrime": "property_crime_rate",
            }
        )
    )
    # Share of cities with a lower-or-equal crime rate (0 = safest, 1 = least safe).
    df["crime_percentile"] = df["total_crime_rate"].rank(pct=True)
    cols = [
        "city",
        "state",
        "msa",
        "violent_crime_rate",
        "property_crime_rate",
        "total_crime_rate",
        "crime_percentile",
    ]
    return df[cols].sort_values(["state", "city"]).reset_index(drop=True)


def clean_metro(metro: pd.DataFrame) -> pd.DataFrame:
    """One row per (metro, state) so multi-state metros join on any of their states."""
    df = metro.rename(
        columns={
            "Metro Area Name": "metro_area",
            "Metro Area Main City": "city",
            "Metro Area States": "metro_states",
            "Startup Rank": "startup_rank",
        }
    )[["metro_area", "city", "metro_states", "startup_rank"]].copy()
    df["city"] = df["city"].map(normalize_city)
    best, worst = df["startup_rank"].min(), df["startup_rank"].max()
    # 1 for the best-ranked metro, 0 for the worst.
    df["startup_score"] = (worst - df["startup_rank"]) / (worst - best) if worst > best else 1.0
    df["state"] = df["metro_states"].str.split("-")
    df = df.explode("state")
    unknown = sorted(set(df["state"]) - set(STATE_ABBR))
    if unknown:
        raise ValueError(f"Unrecognised state names in metro file: {unknown}")
    df["state"] = df["state"].map(STATE_ABBR)
    return df.reset_index(drop=True)


def clean_university(university: pd.DataFrame) -> pd.DataFrame:
    df = university.rename(
        columns={
            "UNITID": "unitid",
            "INSTNM": "university",
            "CITY": "city",
            "STABBR": "state",
            "INSTURL": "url",
            "LOCALE": "locale",
            "PCIP11": "pcip11",
            "CIP11BACHL": "cip11_bachelors",
        }
    ).copy()
    df["city"] = df["city"].map(normalize_city)
    df["state"] = df["state"].str.strip().str.upper()
    df["locale"] = df["locale"].astype("Int64")
    return df.drop_duplicates(subset="unitid")


# --------------------------------------------------------------------------- #
# Filter
# --------------------------------------------------------------------------- #
def filter_safe_cities(crime: pd.DataFrame, percentile: float) -> tuple[pd.DataFrame, float]:
    threshold = float(crime["total_crime_rate"].quantile(percentile))
    return crime[crime["total_crime_rate"] < threshold], threshold


def filter_top_metros(metro: pd.DataFrame, percentile: float) -> tuple[pd.DataFrame, float]:
    # Percentile over metros, not over the exploded (metro, state) rows.
    ranks = metro.drop_duplicates("metro_area")["startup_rank"]
    threshold = float(ranks.quantile(percentile))
    return metro[metro["startup_rank"] <= threshold], threshold


def filter_universities(university: pd.DataFrame, config: Config) -> pd.DataFrame:
    keep = (
        (university["pcip11"].fillna(0) > 0)
        & university["locale"].notna()
        & ~university["locale"].isin(RURAL_LOCALES)
    )
    if config.require_bachelors:
        keep &= university["cip11_bachelors"].fillna(0) >= 1
    return university[keep]


# --------------------------------------------------------------------------- #
# Join + score
# --------------------------------------------------------------------------- #
def build_candidates(
    universities: pd.DataFrame, safe_cities: pd.DataFrame, top_metros: pd.DataFrame
) -> pd.DataFrame:
    """Universities located in a city that is both safe and a top startup metro."""
    with_crime = universities.merge(safe_cities, on=["city", "state"], how="inner")
    with_metro = with_crime.merge(top_metros, on=["city", "state"], how="inner")
    return with_metro.drop_duplicates(subset="unitid")


def score_candidates(candidates: pd.DataFrame, config: Config) -> pd.DataFrame:
    df = candidates.copy()
    df["safety_score"] = 1 - df["crime_percentile"]
    df["composite_score"] = (
        config.safety_weight * df["safety_score"] + config.startup_weight * df["startup_score"]
    )
    df = df.sort_values(
        ["composite_score", "pcip11", "university"], ascending=[False, False, True]
    ).reset_index(drop=True)
    df.insert(0, "rank", range(1, len(df) + 1))
    cols = [
        "rank",
        "university",
        "city",
        "state",
        "pcip11",
        "total_crime_rate",
        "startup_rank",
        "safety_score",
        "startup_score",
        "composite_score",
        "unitid",
        "url",
    ]
    return df[cols]


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
@dataclass
class Result:
    config: Config
    candidates: pd.DataFrame
    crime: pd.DataFrame
    metro: pd.DataFrame
    crime_threshold: float
    startup_threshold: float
    funnel: dict[str, int] = field(default_factory=dict)

    def city_view(self) -> pd.DataFrame:
        """Every city that has both a crime rate and a startup rank, with pass/fail flags."""
        view = self.crime.merge(
            self.metro.drop(columns="metro_states"), on=["city", "state"], how="inner"
        ).drop_duplicates("metro_area")
        view["is_safe"] = view["total_crime_rate"] < self.crime_threshold
        view["is_top_startup"] = view["startup_rank"] <= self.startup_threshold
        view["has_candidate"] = view["city"].isin(self.candidates["city"])
        return view.reset_index(drop=True)


def load_all(data_dir: Path = DATA_DIR) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    data_dir = Path(data_dir)
    return (
        load_crime(data_dir / CRIME_FILE),
        load_metro(data_dir / METRO_FILE),
        load_university(data_dir / UNIVERSITY_FILE),
    )


def run(config: Config | None = None, data_dir: Path = DATA_DIR, raw=None) -> Result:
    """Run the full pipeline. Pass `raw=(crime, metro, university)` to skip loading."""
    config = config or Config()
    crime_raw, metro_raw, university_raw = raw if raw is not None else load_all(data_dir)

    crime = clean_crime(crime_raw)
    metro = clean_metro(metro_raw)
    university = clean_university(university_raw)

    safe_cities, crime_threshold = filter_safe_cities(crime, config.safety_percentile)
    top_metros, startup_threshold = filter_top_metros(metro, config.startup_percentile)
    eligible = filter_universities(university, config)

    candidates = score_candidates(build_candidates(eligible, safe_cities, top_metros), config)

    funnel = {
        "Cities with crime data": len(crime),
        "Safe cities": len(safe_cities),
        "Ranked startup metros": metro["metro_area"].nunique(),
        "Top startup metros": top_metros["metro_area"].nunique(),
        "Universities in dataset": len(university),
        "Urban universities with CS/IT programs": len(eligible),
        "Final candidate universities": len(candidates),
        "Final candidate cities": candidates[["city", "state"]].drop_duplicates().shape[0],
    }
    return Result(config, candidates, crime, metro, crime_threshold, startup_threshold, funnel)
