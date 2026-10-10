"""Command-line entry point: `python -m school_decision`."""

import argparse
from pathlib import Path

import pandas as pd

from .config import DATA_DIR, OUTPUT_DIR, Config
from .pipeline import run


def parse_args(argv=None) -> argparse.Namespace:
    defaults = Config()
    p = argparse.ArgumentParser(
        prog="python -m school_decision",
        description="Shortlist safe, urban universities with CS/IT programs in top startup metros.",
    )
    p.add_argument(
        "--safety-percentile",
        type=float,
        default=defaults.safety_percentile,
        help="keep cities with crime rate below this percentile (default: %(default)s)",
    )
    p.add_argument(
        "--startup-percentile",
        type=float,
        default=defaults.startup_percentile,
        help="keep metros ranked within this top share (default: %(default)s)",
    )
    p.add_argument(
        "--safety-weight",
        type=float,
        default=defaults.safety_weight,
        help="composite weight for safety; startup weight is 1 minus this (default: %(default)s)",
    )
    p.add_argument(
        "--include-sub-bachelors",
        action="store_true",
        help="also keep schools without a CS/IT bachelor's degree",
    )
    p.add_argument("--top", type=int, default=10, help="rows to print (default: %(default)s)")
    p.add_argument("--data-dir", type=Path, default=DATA_DIR)
    p.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    p.add_argument("--no-plot", action="store_true", help="skip writing the chart")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    config = Config(
        safety_percentile=args.safety_percentile,
        startup_percentile=args.startup_percentile,
        require_bachelors=not args.include_sub_bachelors,
        safety_weight=args.safety_weight,
        startup_weight=round(1 - args.safety_weight, 10),
    )
    result = run(config, data_dir=args.data_dir)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / "final_candidates.csv"
    result.candidates.to_csv(csv_path, index=False, float_format="%.4f")

    print(
        f"Crime threshold  : total rate < {result.crime_threshold:,.1f} "
        f"(p{config.safety_percentile * 100:g} of all cities)"
    )
    print(
        f"Startup threshold: rank <= {result.startup_threshold:g} "
        f"(top {config.startup_percentile:.0%})"
    )
    print()
    for stage, count in result.funnel.items():
        print(f"  {stage:<42}{count:>6,}")
    print()
    with pd.option_context("display.width", 200, "display.max_colwidth", 45):
        cols = [
            "rank",
            "university",
            "city",
            "state",
            "pcip11",
            "total_crime_rate",
            "startup_rank",
            "composite_score",
        ]
        print(result.candidates[cols].head(args.top).to_string(index=False))
    print(f"\nWrote {csv_path}")

    if not args.no_plot:
        from .plots import decision_boundary

        png_path = args.output_dir / "decision_boundary.png"
        decision_boundary(result, png_path)
        print(f"Wrote {png_path}")
    return 0
