"""Decision parameters and dataset locations."""

from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "datasets"
OUTPUT_DIR = REPO_ROOT / "output"

CRIME_FILE = "Crime.csv"
UNIVERSITY_FILE = "University_info.xlsb"
METRO_FILE = "metro_startup_ranking.csv"

# IPEDS LOCALE codes 41-43 are "Rural: Fringe / Distant / Remote".
RURAL_LOCALES = (41, 42, 43)


@dataclass(frozen=True)
class Config:
    """Every tunable rule in the decision, in one place.

    safety_percentile:  keep cities whose total crime rate is strictly below
                        this percentile of all cities in Crime.csv.
    startup_percentile: keep metros whose startup rank is at or better than
                        this percentile of all ranked metros (rank 1 = best).
    require_bachelors:  only keep schools that award a bachelor's degree in
                        Computer & Information Sciences (CIP 11).
    safety_weight / startup_weight: composite score weights (must sum to 1).
    """

    safety_percentile: float = 0.50
    startup_percentile: float = 0.25
    require_bachelors: bool = True
    safety_weight: float = 0.4
    startup_weight: float = 0.6

    def __post_init__(self):
        for name in ("safety_percentile", "startup_percentile"):
            value = getattr(self, name)
            if not 0 < value <= 1:
                raise ValueError(f"{name} must be in (0, 1], got {value}")
        if self.safety_weight < 0 or self.startup_weight < 0:
            raise ValueError("weights must be non-negative")
        if abs(self.safety_weight + self.startup_weight - 1) > 1e-9:
            raise ValueError(
                "safety_weight + startup_weight must equal 1, got "
                f"{self.safety_weight + self.startup_weight}"
            )
