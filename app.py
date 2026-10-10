"""Interactive explorer built with Plotly Dash.

Run locally:   python app.py            (then open http://127.0.0.1:8050)
Deploy:        gunicorn app:server
"""

import os
from functools import cache

import dash_ag_grid as dag
from dash import Dash, Input, Output, Patch, State, dcc, html

from school_decision import Config, Result, run
from school_decision.interactive import decision_boundary_figure
from school_decision.pipeline import load_all


@cache
def raw_data():
    # The .xlsb file takes ~20s to read, so load it once per process.
    return load_all()


def compute(safety_pct, startup_pct, require_bachelors, safety_weight, raw=None) -> Result:
    config = Config(
        safety_percentile=safety_pct,
        startup_percentile=startup_pct,
        require_bachelors=bool(require_bachelors),
        safety_weight=safety_weight,
        startup_weight=round(1 - safety_weight, 10),
    )
    return run(config, raw=raw if raw is not None else raw_data())


# --------------------------------------------------------------------------- #
# Layout
# --------------------------------------------------------------------------- #
def control(label, component, help_text=None):
    children = [html.Label(label, className="control-label"), component]
    if help_text:
        children.append(html.P(help_text, className="control-help"))
    return html.Div(children, className="control")


def percent_marks(values):
    return {v: f"{v:.0%}" for v in values}


def kpi(kpi_id, label):
    return html.Div(
        [html.Div(label, className="kpi-label"), html.Div(id=kpi_id, className="kpi-value")],
        className="kpi",
    )


def number(column, header, fmt=None, width=None):
    col = {"field": column, "headerName": header, "type": "rightAligned"}
    if fmt:
        col["valueFormatter"] = {"function": f"d3.format('{fmt}')(params.value)"}
    if width:
        col["maxWidth"] = width
    return col


TABLE_COLUMNS = [
    number("rank", "Rank", width=80),
    {
        "field": "university",
        "headerName": "University",
        "cellRenderer": "UniversityLink",
        "minWidth": 240,
        "flex": 3,
    },
    {"field": "city", "headerName": "City", "minWidth": 120},
    {"field": "state", "headerName": "State", "maxWidth": 80},
    number("pcip11", "CS/IT share", ".3f"),
    number("total_crime_rate", "Crime rate", ",.0f"),
    number("startup_rank", "Startup rank"),
    number("safety_score", "Safety", ".3f"),
    number("startup_score", "Startup", ".3f"),
    number("composite_score", "Score", ".3f"),
]

app = Dash(__name__, title="School Decision Explorer")
server = app.server

app.layout = html.Div(
    [
        html.Aside(
            [
                html.H2("Decision rules"),
                control(
                    "Safety: crime-rate percentile cutoff",
                    dcc.Slider(
                        0.1,
                        1.0,
                        0.05,
                        value=0.5,
                        id="safety-pct",
                        marks=percent_marks([0.1, 0.25, 0.5, 0.75, 1.0]),
                    ),
                    "Keep cities whose crime rate is below this percentile of all cities.",
                ),
                control(
                    "Entrepreneurship: top share of startup metros",
                    dcc.Slider(
                        0.05,
                        1.0,
                        0.05,
                        value=0.25,
                        id="startup-pct",
                        marks=percent_marks([0.05, 0.25, 0.5, 0.75, 1.0]),
                    ),
                ),
                dcc.Checklist(
                    options=[{"label": " Require a CS/IT bachelor's degree", "value": "yes"}],
                    value=["yes"],
                    id="require-bachelors",
                    className="control",
                ),
                html.H2("Composite score"),
                control(
                    "Weight on safety",
                    dcc.Slider(
                        0,
                        1,
                        0.05,
                        value=0.4,
                        id="safety-weight",
                        marks=percent_marks([0, 0.25, 0.5, 0.75, 1.0]),
                    ),
                    "The rest of the weight goes to startup rank.",
                ),
            ],
            className="sidebar",
        ),
        html.Main(
            [
                html.H1("School Decision Explorer"),
                html.P(
                    "Shortlist urban universities with Computer & Information Science "
                    "programs in cities that are safe and have strong startup ecosystems.",
                    className="subtitle",
                ),
                html.Div(
                    [
                        kpi("kpi-crime", "Crime threshold (per 100k)"),
                        kpi("kpi-startup", "Startup threshold"),
                        kpi("kpi-universities", "Candidate universities"),
                        kpi("kpi-cities", "Candidate cities"),
                    ],
                    className="kpi-row",
                ),
                dcc.Loading(
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.H3("Which startup metros are also safe?"),
                                    dcc.Graph(id="boundary", config={"displaylogo": False}),
                                ],
                                className="card chart",
                            ),
                            html.Div(
                                [html.H3("Funnel"), html.Div(id="funnel")], className="card funnel"
                            ),
                        ],
                        className="grid",
                    ),
                ),
                html.Div(
                    [
                        html.H3("Ranked candidates"),
                        html.Div(
                            [
                                dcc.Input(
                                    id="search",
                                    type="search",
                                    placeholder="Search school or city",
                                    debounce=False,
                                    className="search",
                                ),
                                html.Button("Download CSV", id="download-btn", className="button"),
                            ],
                            className="table-actions",
                        ),
                    ],
                    className="table-header",
                ),
                dag.AgGrid(
                    id="candidates",
                    columnDefs=TABLE_COLUMNS,
                    defaultColDef={
                        "sortable": True,
                        "resizable": True,
                        "minWidth": 80,
                        "flex": 1,
                        "wrapHeaderText": True,
                        "autoHeaderHeight": True,
                    },
                    dashGridOptions={
                        "pagination": True,
                        "paginationPageSize": 15,
                        "paginationPageSizeSelector": False,
                        "domLayout": "autoHeight",
                    },
                    style={"height": None},
                    className="ag-theme-quartz",
                ),
                dcc.Download(id="download"),
            ],
            className="content",
        ),
    ],
    className="page",
)


# --------------------------------------------------------------------------- #
# Callbacks
# --------------------------------------------------------------------------- #
RULE_INPUTS = [
    Input("safety-pct", "value"),
    Input("startup-pct", "value"),
    Input("require-bachelors", "value"),
    Input("safety-weight", "value"),
]


def table_rows(result: Result) -> list[dict]:
    df = result.candidates.drop(columns="unitid")
    df["url"] = [
        "https://" + url.removeprefix("https://").removeprefix("http://")
        if isinstance(url, str) and url
        else None
        for url in df["url"]
    ]
    return df.to_dict("records")


def funnel_table(result: Result):
    return html.Table(
        html.Tbody(
            [
                html.Tr([html.Td(stage), html.Td(f"{count:,}", className="num")])
                for stage, count in result.funnel.items()
            ]
        ),
        className="funnel-table",
    )


@app.callback(
    Output("kpi-crime", "children"),
    Output("kpi-startup", "children"),
    Output("kpi-universities", "children"),
    Output("kpi-cities", "children"),
    Output("boundary", "figure"),
    Output("funnel", "children"),
    Output("candidates", "rowData"),
    *RULE_INPUTS,
)
def update(safety_pct, startup_pct, require_bachelors, safety_weight):
    result = compute(safety_pct, startup_pct, require_bachelors, safety_weight)
    return (
        f"< {result.crime_threshold:,.0f}",
        f"rank ≤ {result.startup_threshold:g}",
        f"{len(result.candidates):,}",
        f"{result.funnel['Final candidate cities']:,}",
        decision_boundary_figure(result),
        funnel_table(result),
        table_rows(result),
    )


@app.callback(Output("candidates", "dashGridOptions"), Input("search", "value"))
def search(text):
    options = Patch()
    options["quickFilterText"] = text or ""
    return options


@app.callback(
    Output("download", "data"),
    Input("download-btn", "n_clicks"),
    *[State(i.component_id, i.component_property) for i in RULE_INPUTS],
    prevent_initial_call=True,
)
def download(_, safety_pct, startup_pct, require_bachelors, safety_weight):
    result = compute(safety_pct, startup_pct, require_bachelors, safety_weight)
    return dcc.send_data_frame(result.candidates.to_csv, "final_candidates.csv", index=False)


if __name__ == "__main__":
    raw_data()  # load before the first request so the page doesn't time out
    app.run(debug=False, port=int(os.environ.get("PORT", 8050)))
