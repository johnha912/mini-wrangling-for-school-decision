from test_pipeline import crime_raw, metro_raw, university_raw

import app
from school_decision.interactive import decision_boundary_figure

RAW = (crime_raw(), metro_raw(), university_raw())


def test_compute_maps_controls_to_config():
    result = app.compute(0.5, 0.25, ["yes"], 0.7, raw=RAW)
    assert result.config.require_bachelors is True
    assert result.config.startup_weight == 0.3
    assert app.compute(0.5, 0.25, [], 0.4, raw=RAW).config.require_bachelors is False


def test_figure_splits_passing_and_failing_cities():
    fig = decision_boundary_figure(app.compute(0.5, 0.25, ["yes"], 0.4, raw=RAW))
    failing, passing = fig.data
    assert list(passing.text) == ["Safeville, CA"]
    assert len(failing.x) + len(passing.x) == 4


def test_table_rows_normalize_urls():
    result = app.compute(0.5, 0.25, ["yes"], 0.4, raw=RAW)
    result.candidates.loc[0, "url"] = "www.safe.edu/"
    rows = app.table_rows(result)
    assert rows[0]["university"] == "Safe U"
    assert rows[0]["url"] == "https://www.safe.edu/"
    assert "unitid" not in rows[0]


def test_layout_has_every_callback_target():
    ids = {
        "kpi-crime",
        "kpi-startup",
        "kpi-universities",
        "kpi-cities",
        "boundary",
        "funnel",
        "candidates",
        "download",
        "download-btn",
        "safety-pct",
        "startup-pct",
        "require-bachelors",
        "safety-weight",
    }
    found = set()

    def walk(node):
        if getattr(node, "id", None):
            found.add(node.id)
        children = getattr(node, "children", None)
        for child in children if isinstance(children, list) else [children]:
            if child is not None and not isinstance(child, str):
                walk(child)

    walk(app.app.layout)
    assert ids <= found
