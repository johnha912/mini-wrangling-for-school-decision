"""Decision-boundary chart: crime rate vs startup rank for every ranked metro."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .pipeline import Result  # noqa: E402

SURFACE = "#fcfcfb"
TEXT_PRIMARY = "#0b0b0b"
TEXT_SECONDARY = "#52514e"
GRID = "#e4e3df"
QUALIFIES = "#2a78d6"
OTHER = "#b5b3ad"


def label_below(passing_cities) -> dict:
    """Index -> True for city labels that would collide with the label of a
    nearby, better-ranked city and so should sit below the point instead."""
    below, placed = {}, []
    for idx, row in passing_cities.sort_values("startup_rank").iterrows():
        x, y = row["total_crime_rate"], row["startup_rank"]
        below[idx] = any(abs(y - py) <= 1.5 and abs(x - px) <= 400 for px, py in placed)
        placed.append((x, y))
    return below


def decision_boundary(result: Result, path: Path | None = None):
    """Scatter every city with both datasets; shade the region that passes both rules."""
    view = result.city_view()
    passing = view["is_safe"] & view["is_top_startup"]

    fig, ax = plt.subplots(figsize=(9, 6), dpi=150)
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)

    x_min = view["total_crime_rate"].min() * 0.95
    y_max = view["startup_rank"].max() + 2
    ax.fill_between(
        [x_min, result.crime_threshold],
        0,
        result.startup_threshold,
        color=QUALIFIES,
        alpha=0.07,
        lw=0,
    )
    ax.axvline(result.crime_threshold, color=TEXT_SECONDARY, lw=1, ls="--")
    ax.axhline(result.startup_threshold, color=TEXT_SECONDARY, lw=1, ls="--")

    ax.scatter(
        view.loc[~passing, "total_crime_rate"],
        view.loc[~passing, "startup_rank"],
        s=48,
        color=OTHER,
        edgecolor=SURFACE,
        linewidth=2,
        zorder=3,
        label="Fails at least one rule",
    )
    ax.scatter(
        view.loc[passing, "total_crime_rate"],
        view.loc[passing, "startup_rank"],
        s=72,
        color=QUALIFIES,
        edgecolor=SURFACE,
        linewidth=2,
        zorder=4,
        label="Safe and top startup metro",
    )

    below = label_below(view[passing])
    for idx, row in view[passing].iterrows():
        ax.annotate(
            f"{row['city']}, {row['state']}",
            (row["total_crime_rate"], row["startup_rank"]),
            xytext=(6, -14) if below[idx] else (8, -3),
            textcoords="offset points",
            fontsize=9,
            color=TEXT_PRIMARY,
            zorder=5,
        )

    ax.text(
        result.crime_threshold,
        y_max - 0.8,
        f"  p{result.config.safety_percentile * 100:g} crime rate of all "
        f"{len(result.crime)} cities ({result.crime_threshold:,.0f})",
        fontsize=8,
        color=TEXT_SECONDARY,
        va="top",
    )
    ax.text(
        view["total_crime_rate"].max(),
        result.startup_threshold,
        f"top {result.config.startup_percentile:.0%} (rank ≤ {result.startup_threshold:g})  ",
        fontsize=8,
        color=TEXT_SECONDARY,
        ha="right",
        va="bottom",
    )

    ax.set_xlim(left=x_min)
    ax.set_ylim(y_max, 0)  # rank 1 at the top
    ax.set_xlabel("Total crime rate (violent + property, per 100k residents)", color=TEXT_SECONDARY)
    ax.set_ylabel("Startup ecosystem rank (1 = best)", color=TEXT_SECONDARY)
    ax.set_title(
        "Which startup metros are also safe?", loc="left", fontsize=13, color=TEXT_PRIMARY, pad=12
    )
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=TEXT_SECONDARY, length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.legend(loc="lower right", frameon=False, labelcolor=TEXT_PRIMARY, fontsize=9)
    fig.tight_layout()

    if path is not None:
        fig.savefig(path, facecolor=SURFACE)
        plt.close(fig)
    return fig
