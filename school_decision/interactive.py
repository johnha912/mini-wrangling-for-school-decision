"""Plotly version of the decision-boundary chart, used by the Dash app."""

import plotly.graph_objects as go

from .pipeline import Result
from .plots import (
    GRID,
    OTHER,
    QUALIFIES,
    SURFACE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    label_below,
)

FONT = "Inter, -apple-system, Segoe UI, Roboto, sans-serif"


def decision_boundary_figure(result: Result) -> go.Figure:
    """Scatter every city with both datasets; hover shows why it passes or fails."""
    view = result.city_view()
    counts = result.candidates.groupby(["city", "state"]).size()
    view["candidates"] = [
        counts.get((c, s), 0) for c, s in zip(view["city"], view["state"], strict=True)
    ]
    view["label"] = view["city"] + ", " + view["state"]
    passing = view["is_safe"] & view["is_top_startup"]
    below = label_below(view[passing])

    x_min = view["total_crime_rate"].min() * 0.95
    x_max = view["total_crime_rate"].max() * 1.03
    y_max = view["startup_rank"].max() + 2

    fig = go.Figure()
    fig.add_shape(
        type="rect",
        x0=x_min,
        x1=result.crime_threshold,
        y0=0,
        y1=result.startup_threshold,
        fillcolor=QUALIFIES,
        opacity=0.07,
        line_width=0,
        layer="below",
    )
    fig.add_vline(
        x=result.crime_threshold,
        line_dash="dash",
        line_width=1,
        line_color=TEXT_SECONDARY,
        annotation_text=f"p{result.config.safety_percentile * 100:g} crime rate "
        f"({result.crime_threshold:,.0f})",
        annotation_position="bottom right",
        annotation_font_color=TEXT_SECONDARY,
        annotation_font_size=11,
    )
    fig.add_hline(
        y=result.startup_threshold,
        line_dash="dash",
        line_width=1,
        line_color=TEXT_SECONDARY,
        annotation_text=f"top {result.config.startup_percentile:.0%} "
        f"(rank ≤ {result.startup_threshold:g})",
        annotation_position="top right",
        annotation_font_color=TEXT_SECONDARY,
        annotation_font_size=11,
    )

    hover = (
        "<b>%{customdata[0]}</b><br>"
        "Crime rate: %{x:,.0f} per 100k<br>"
        "Startup rank: #%{y}<br>"
        "Candidate universities: %{customdata[1]}<extra></extra>"
    )
    for mask, name, color, size, show_text in (
        (~passing, "Fails at least one rule", OTHER, 9, False),
        (passing, "Safe and top startup metro", QUALIFIES, 12, True),
    ):
        part = view[mask]
        fig.add_trace(
            go.Scatter(
                x=part["total_crime_rate"],
                y=part["startup_rank"],
                mode="markers+text" if show_text else "markers",
                name=name,
                text=part["label"] if show_text else None,
                textposition=[
                    "bottom right" if below.get(i) else "middle right" for i in part.index
                ],
                textfont={"color": TEXT_PRIMARY, "size": 12},
                customdata=part[["label", "candidates"]].to_numpy(),
                hovertemplate=hover,
                marker={"color": color, "size": size, "line": {"color": SURFACE, "width": 2}},
            )
        )

    axis = {
        "gridcolor": GRID,
        "zeroline": False,
        "tickfont": {"color": TEXT_SECONDARY},
        "title_font": {"color": TEXT_SECONDARY},
    }
    fig.update_layout(
        font={"family": FONT},
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        margin={"l": 60, "r": 20, "t": 56, "b": 60},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.0,
            "xanchor": "left",
            "x": 0,
            "font": {"color": TEXT_PRIMARY},
        },
        hoverlabel={"bgcolor": "white", "font_color": TEXT_PRIMARY},
        xaxis={
            **axis,
            "title": "Crime rate per 100k (violent + property)",
            "range": [x_min, x_max],
        },
        yaxis={**axis, "title": "Startup ecosystem rank (1 = best)", "range": [y_max, 0]},
    )
    return fig
