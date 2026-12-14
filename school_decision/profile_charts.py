"""Plotly charts for the situational analysis (see `profile.py` and the notebook).

The palette follows johnha.info, where the case study is published: emerald for the group
that passes a rule, crema for the contrast case, neutral grey for everything else.
"""

import pandas as pd
import plotly.graph_objects as go

from .pipeline import Result

THEMES = {
    "dark": {
        "bg": "#0a0a0b",
        "text": "#f4f4f5",
        "muted": "#a8a8b1",
        "grid": "rgba(255,255,255,0.08)",
        "accent": "#34d399",
        "crema": "#e9a35b",
        "bar": "rgba(168,168,177,0.42)",
    },
    "light": {
        "bg": "#ffffff",
        "text": "#111113",
        "muted": "#4f4f57",
        "grid": "rgba(0,0,0,0.08)",
        "accent": "#047857",
        "crema": "#a3561a",
        "bar": "rgba(79,79,87,0.3)",
    },
}
FONT = "Google Sans, system-ui, sans-serif"


def _layout(fig: go.Figure, t: dict, title: str, height: int, **extra) -> go.Figure:
    axis = {"gridcolor": t["grid"], "zeroline": False, "tickfont": {"color": t["muted"]}}
    fig.update_layout(
        title={"text": title, "font": {"color": t["text"], "size": 16}, "x": 0, "xanchor": "left"},
        font={"family": FONT, "color": t["muted"], "size": 12},
        paper_bgcolor=t["bg"],
        plot_bgcolor=t["bg"],
        height=height,
        margin={"l": 60, "r": 24, "t": 72, "b": 48},
        legend={"orientation": "h", "x": 0, "y": 1, "yanchor": "bottom", "traceorder": "normal"},
        xaxis=axis,
        yaxis=axis,
        **extra,
    )
    return fig


def _hbar(rows: pd.Series, keys: set, t: dict, title: str, unit: str) -> go.Figure:
    fig = go.Figure(
        go.Bar(
            y=rows.index,
            x=rows.values,
            orientation="h",
            marker_color=[t["accent"] if k in keys else t["bar"] for k in rows.index],
            text=[f"{v:,}" for v in rows.values],
            textposition="outside",
            cliponaxis=False,
            hovertemplate=f"%{{y}}: %{{x:,}} {unit}<extra></extra>",
        )
    )
    _layout(fig, t, title, 120 + 36 * len(rows))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showticklabels=False, showgrid=False)
    return fig


def crime_histogram_figure(histogram: pd.DataFrame, median: float, theme="dark") -> go.Figure:
    t = THEMES[theme]
    in_median = (histogram["from"] <= median) & (median <= histogram["to"])
    fig = go.Figure(
        go.Bar(
            x=histogram["from"] + (histogram["to"] + 1 - histogram["from"]) / 2,
            y=histogram["areas"],
            width=histogram["to"] + 1 - histogram["from"],
            marker={
                "color": [t["accent"] if m else t["bar"] for m in in_median],
                "line": {"color": t["bg"], "width": 1},
            },
            customdata=histogram["from"].map("{:,}".format)
            + "–"
            + histogram["to"].map("{:,}".format),
            hovertemplate="%{customdata} per 100k: %{y} areas<extra></extra>",
        )
    )
    fig.add_vline(
        x=median,
        line_dash="dash",
        line_width=1,
        line_color=t["text"],
        annotation_text=f"median {median:,.0f}",
        annotation_font_color=t["muted"],
    )
    _layout(fig, t, "Areas by total crime rate (violent + property per 100k)", 380, bargap=0.08)
    fig.update_xaxes(title="total crime rate per 100k residents", tickformat=",d", showgrid=False)
    fig.update_yaxes(title="areas")
    return fig


def locale_figure(locale: pd.Series, theme="dark") -> go.Figure:
    return _hbar(
        locale,
        {"City", "Suburb", "Town"},
        THEMES[theme],
        "Campuses by setting (LOCALE)",
        "campuses",
    )


def cs_degree_figure(counts: pd.Series, theme="dark") -> go.Figure:
    return _hbar(
        counts, {"Awards some"}, THEMES[theme], "Campuses by CS / IT degrees (PCIP11)", "campuses"
    )


def funnel_figure(funnel: pd.DataFrame, theme="dark") -> go.Figure:
    rows = funnel.set_index("step")["campuses"]
    return _hbar(rows, {rows.index[-1]}, THEMES[theme], "Campuses left after each step", "campuses")


def join_key_figure(check: pd.Series, theme="dark") -> go.Figure:
    t = THEMES[theme]
    y = ["City only", "City and state"]
    right = check["city and state"]
    fig = go.Figure(
        [
            go.Bar(
                y=y, x=[right, right], orientation="h", name="Right state", marker_color=t["accent"]
            ),
            go.Bar(
                y=y,
                x=[check["wrong matches"], 0],
                orientation="h",
                name="Wrong state, same city name",
                marker_color=t["crema"],
            ),
        ]
    )
    _layout(fig, t, "Joining eligible campuses to the crime table", 260, barmode="stack")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(title="rows")
    return fig


def boundary_figure(result: Result, theme="dark") -> go.Figure:
    """The decision scatter, with top startup metros above the median in crema."""
    t = THEMES[theme]
    view = result.city_view()
    view["label"] = view["city"] + ", " + view["state"]
    passing = view["is_safe"] & view["is_top_startup"]
    unsafe_top = ~view["is_safe"] & view["is_top_startup"]
    fig = go.Figure()
    fig.add_shape(
        type="rect",
        x0=view["total_crime_rate"].min() * 0.95,
        x1=result.crime_threshold,
        y0=0,
        y1=result.startup_threshold,
        fillcolor=t["accent"],
        opacity=0.08,
        line_width=0,
        layer="below",
    )
    fig.add_vline(x=result.crime_threshold, line_dash="dash", line_width=1, line_color=t["muted"])
    fig.add_hline(y=result.startup_threshold, line_dash="dash", line_width=1, line_color=t["muted"])
    groups = (
        (~passing & ~unsafe_top, "Fails a rule", t["bar"], 9, "markers"),
        (unsafe_top, "Top startup metro, above the median", t["crema"], 11, "markers"),
        (passing, "Safe and top startup metro", t["accent"], 13, "markers+text"),
    )
    for mask, name, color, size, mode in groups:
        part = view[mask]
        fig.add_trace(
            go.Scatter(
                x=part["total_crime_rate"],
                y=part["startup_rank"],
                mode=mode,
                name=name,
                text=part["label"],
                textposition="middle right",
                textfont={"color": t["text"]},
                marker={"color": color, "size": size},
                hovertemplate="<b>%{text}</b><br>%{x:,.0f} per 100k<br>rank #%{y}<extra></extra>",
            )
        )
    _layout(fig, t, "Safety against startup rank", 520)
    fig.update_xaxes(title="total crime rate per 100k residents", tickformat=",d")
    fig.update_yaxes(title="startup rank (1 = best)", autorange="reversed")
    return fig


def top_metros_figure(status: pd.DataFrame, threshold: float, theme="dark") -> go.Figure:
    t = THEMES[theme]
    status = status.assign(label="#" + status["startup_rank"].astype(str) + " " + status["city"])
    fig = go.Figure()
    for name, color in (
        ("Passes both rules", t["accent"]),
        ("Above the median crime rate", t["crema"]),
    ):
        part = status[status["status"] == name]
        fig.add_trace(
            go.Bar(
                y=part["label"],
                x=part["total_crime_rate"],
                orientation="h",
                name=name,
                marker_color=color,
            )
        )
    for label in status.loc[status["status"] == "No usable crime row", "label"]:
        fig.add_annotation(
            x=0,
            y=label,
            xanchor="left",
            showarrow=False,
            text="no usable crime row",
            font={"color": t["muted"], "size": 11},
        )
    fig.add_vline(x=threshold, line_dash="dash", line_width=1, line_color=t["text"])
    _layout(fig, t, "Top startup metros by crime rate", 440)
    fig.update_yaxes(
        categoryorder="array", categoryarray=list(status["label"])[::-1], showgrid=False
    )
    fig.update_xaxes(title="total crime rate per 100k residents", tickformat=",d")
    return fig


def composite_figure(parts: pd.DataFrame, theme="dark") -> go.Figure:
    t = THEMES[theme]
    fig = go.Figure(
        [
            go.Bar(
                y=parts["city"],
                x=parts["startup part"],
                orientation="h",
                name="Startup, 60% weight",
                marker_color=t["accent"],
            ),
            go.Bar(
                y=parts["city"],
                x=parts["safety part"],
                orientation="h",
                name="Safety, 40% weight",
                marker_color=t["crema"],
            ),
        ]
    )
    for _, r in parts.iterrows():
        fig.add_annotation(
            x=r["composite"],
            y=r["city"],
            xanchor="left",
            xshift=6,
            showarrow=False,
            text=f"{r['composite']:.3f}",
            font={"color": t["text"]},
        )
    _layout(fig, t, "Composite score by candidate city", 300, barmode="stack")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(range=[0, 0.92])
    return fig


def sensitivity_figure(sens: pd.DataFrame, percentiles=None, theme="dark") -> go.Figure:
    """Dots per city and cutoff. Pass the percentiles tried, so cutoffs with no city still show."""
    t = THEMES[theme]
    pcts = sorted(percentiles if percentiles is not None else sens["safety_percentile"].unique())
    cities = list(sens.groupby("city")["safety_percentile"].min().sort_values().index)
    on = set(zip(sens["city"], sens["safety_percentile"], strict=True))
    grid = pd.DataFrame(
        [(c, q, (c, q) in on) for c in cities for q in pcts], columns=["city", "pct", "on"]
    )
    fig = go.Figure()
    for flag, name, marker in (
        (True, "On the shortlist", {"color": t["accent"], "size": 12}),
        (
            False,
            "Off the list",
            {"color": "rgba(0,0,0,0)", "size": 9, "line": {"color": t["muted"], "width": 1.2}},
        ),
    ):
        part = grid[grid["on"] == flag]
        fig.add_trace(
            go.Scatter(
                x=part["pct"] * 100, y=part["city"], mode="markers", name=name, marker=marker
            )
        )
    fig.add_vline(x=50, line_dash="dash", line_width=1, line_color=t["text"])
    _layout(fig, t, "Shortlist by safety cutoff (startup rule fixed)", 320)
    fig.update_xaxes(title="safety cutoff, percentile of all cities", ticksuffix="%", dtick=5)
    fig.update_yaxes(categoryorder="array", categoryarray=cities[::-1], showgrid=False)
    return fig


def ecdf_figure(areas: pd.DataFrame, theme="dark") -> go.Figure:
    """Share of areas at or below each crime rate, with the quartile cutoffs marked."""
    t = THEMES[theme]
    fig = go.Figure(
        go.Scatter(
            x=areas["total_crime_rate"],
            y=areas["share_at_or_below"] * 100,
            mode="lines",
            line={"color": t["accent"], "width": 2, "shape": "hv"},
            text=areas["area"],
            hovertemplate="<b>%{text}</b><br>%{x:,.1f} per 100k"
            "<br>%{y:.0f}% at or below<extra></extra>",
            showlegend=False,
        )
    )
    for q in (0.25, 0.5, 0.75):
        cut = float(areas["total_crime_rate"].quantile(q))
        color = t["text"] if q == 0.5 else t["muted"]
        fig.add_shape(
            type="line",
            x0=0,
            x1=cut,
            y0=q * 100,
            y1=q * 100,
            xref="x",
            line={"color": color, "width": 1, "dash": "dot"},
        )
        fig.add_shape(
            type="line",
            x0=cut,
            x1=cut,
            y0=0,
            y1=q * 100,
            line={"color": color, "width": 1, "dash": "dot"},
        )
        label = "median" if q == 0.5 else f"p{int(q * 100)}"
        fig.add_annotation(
            x=cut,
            y=q * 100,
            text=f"{label} {cut:,.0f}",
            showarrow=False,
            xanchor="right",
            yanchor="bottom",
            xshift=-6,
            font={"color": color, "size": 11},
        )
    _layout(fig, t, "Share of areas at or below each crime rate", 380)
    fig.update_xaxes(
        title="total crime rate per 100k residents",
        tickformat=",d",
        range=[0, areas["total_crime_rate"].max() * 1.03],
    )
    fig.update_yaxes(title="areas at or below", ticksuffix="%", range=[0, 102], dtick=25)
    return fig


def strip_figure(areas: pd.DataFrame, result: Result, theme="dark") -> go.Figure:
    """Every area on one crime-rate axis, candidates and unsafe top startup metros highlighted.

    The vertical spread is a fixed jitter so dots do not cover each other; it carries no value.
    """
    t = THEMES[theme]
    view = result.city_view()
    label = view["city"] + ", " + view["state"]
    picks = set(label[view["is_safe"] & view["is_top_startup"] & view["has_candidate"]])
    unsafe = set(label[~view["is_safe"] & view["is_top_startup"]])
    rest = areas[~areas["area"].isin(picks | unsafe)].reset_index(drop=True)
    jitter = ((rest.index.to_numpy() * 0.6180339887) % 1 - 0.5) * 1.1
    fig = go.Figure()
    unsafe_part, picks_part = areas[areas["area"].isin(unsafe)], areas[areas["area"].isin(picks)]
    groups = (
        (rest, jitter, "Other areas", t["bar"], 6),
        (
            unsafe_part,
            [0] * len(unsafe_part),
            "Top startup metro, above the median",
            t["crema"],
            12,
        ),
        (picks_part, [0] * len(picks_part), "Candidate city", t["accent"], 13),
    )
    for part, y, name, color, size in groups:
        fig.add_trace(
            go.Scatter(
                x=part["total_crime_rate"],
                y=y,
                mode="markers",
                name=name,
                text=part["area"],
                marker={"color": color, "size": size},
                hovertemplate="<b>%{text}</b><br>%{x:,.1f} per 100k<extra></extra>",
            )
        )
    fig.add_vline(x=result.crime_threshold, line_dash="dash", line_width=1, line_color=t["text"])
    _layout(fig, t, "Where the candidate cities sit among all areas", 300)
    fig.update_xaxes(title="total crime rate per 100k residents", tickformat=",d")
    fig.update_yaxes(visible=False, range=[-1.7, 1.7])
    return fig
