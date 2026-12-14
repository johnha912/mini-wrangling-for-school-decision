import pandas as pd

from school_decision import Config, run
from school_decision import profile as pr
from school_decision import profile_charts as charts


def crime_raw():
    return pd.DataFrame(
        {
            "MSA": [
                "A, CA M.S.A.",
                "A-Div, CA M.D.",
                "B, TX M.S.A.",
                "C, OH M.S.A.",
                "Gap, CO M.S.A.",
                "Nowhere M.S.A.",
                "D, Puerto Rico M.S.A.",
            ],
            "ViolentCrime": [100.0, 900.0, 800.0, 300.0, 300.0, 200.0, 50.0],
            "Murder": [10.0, 90.0, 80.0, 30.0, 30.0, 20.0, 5.0],
            "Rape": [20.0, 180.0, 160.0, 60.0, 60.0, 40.0, 10.0],
            "Robbery": [30.0, 270.0, 240.0, 90.0, 90.0, 60.0, 15.0],
            "AggravatedAssault": [40.0, 360.0, 320.0, 120.0, 120.0, 80.0, 20.0],
            "PropertyCrime": [1000.0, 5000.0, 4000.0, 2000.0, None, 1500.0, 900.0],
            "Burglary": [200.0, 1000.0, 800.0, 400.0, 400.0, 300.0, 100.0],
            "Theft": [700.0, 3500.0, 3000.0, 1500.0, 1500.0, 1100.0, 700.0],
            "MotorVehicleTheft": [100.0, 500.0, 200.0, 100.0, 100.0, 100.0, 100.0],
            "State": ["CA", "CA", "TX", "OH", "CO", "IL", "D, Puerto Rico M.S.A."],
            "City": ["A", "A", "B", "C", "Gap", None, "D"],
        }
    )


def metro_raw():
    return pd.DataFrame(
        {
            "Metro Area Code": [1, 2, 3],
            "Metro Area Name": ["A Metro", "B Metro", "SanC Metro"],
            "Metro Area Main City": ["A", "B", "SanC"],
            "Metro Area States": ["California", "Texas", "Ohio-Kentucky"],
            "Startup Rank": [1, 2, 3],
        }
    )


def university_raw():
    return pd.DataFrame(
        {
            "UNITID": [1, 2, 3, 4],
            "INSTNM": ["A U", "A Rural U", "B U", "No code U"],
            "CITY": ["A", "A", "B", "B"],
            "STABBR": ["CA", "CA", "TX", "TX"],
            "INSTURL": [""] * 4,
            "LOCALE": [11, 42, 21, None],
            "PCIP11": [0.2, 0.3, 0.0, None],
            "CIP11BACHL": [1, 1, 0, None],
            "CONTROL": [1, 2, 3, 3],
        }
    )


def test_dropped_rows_have_one_reason_each():
    dropped = pr.crime_dropped_rows(crime_raw())
    assert dropped == {
        "missing violent or property rate": 1,
        "missing city or state": 1,
        "metro division duplicating a metro area": 1,
    }


def test_totals_are_derived_from_their_parts():
    derived = pr.derived_total_rows(crime_raw())
    assert derived["violent = sum of parts"] == derived["complete rows"] == 6
    assert derived["property = sum of parts"] == 6


def test_malformed_state_rows_are_found():
    assert list(pr.malformed_state_rows(crime_raw())["City"]) == ["D"]


def test_histogram_counts_every_area():
    crime = run(raw=(crime_raw(), metro_raw(), university_raw()[pr.p.UNIVERSITY_COLUMNS])).crime
    assert pr.crime_histogram(crime)["areas"].sum() == len(crime)


def test_university_groups():
    u = university_raw()
    assert pr.locale_counts(u).to_dict() == {
        "City": 1,
        "Suburb": 1,
        "Town": 0,
        "Rural": 1,
        "No code": 1,
    }
    assert pr.cs_degree_counts(u).to_dict() == {"Awards some": 2, "Awards none": 1, "Missing": 1}
    assert pr.control_counts(u).sum() == 4


def test_metro_summary_flags_lists_and_camel_case():
    m = pr.metro_summary(metro_raw())
    assert m["multi-state metros (1NF)"] == 1
    assert m["main cities written without spaces"] == 1
    assert m["ties"] == 0


def test_repeating_groups():
    cols = ["UNITID", "PCIP01", "PCIP11", "CIP11BACHL", "CIP11CERT1"]
    assert pr.repeating_groups(cols).tolist() == [2, 1]


def test_funnel_ends_at_the_shortlist():
    raw = (crime_raw(), metro_raw(), university_raw()[pr.p.UNIVERSITY_COLUMNS])
    result = run(Config(safety_percentile=1.0, startup_percentile=1.0), raw=raw)
    funnel = pr.eligibility_funnel(raw[2], result)
    assert funnel["campuses"].iloc[0] == 4
    assert funnel["campuses"].iloc[-1] == len(result.candidates)
    assert funnel["campuses"].is_monotonic_decreasing


def test_charts_build_in_both_themes():
    raw = (crime_raw(), metro_raw(), university_raw()[pr.p.UNIVERSITY_COLUMNS])
    result = run(Config(safety_percentile=1.0, startup_percentile=1.0), raw=raw)
    for theme in ("dark", "light"):
        assert charts.crime_histogram_figure(pr.crime_histogram(result.crime), 2000, theme).data
        assert charts.locale_figure(pr.locale_counts(university_raw()), theme).data
        assert charts.boundary_figure(result, theme).data
        areas = pr.crime_areas(result.crime)
        assert charts.ecdf_figure(areas, theme).data
        assert len(charts.strip_figure(areas, result, theme).data) == 3


def test_crime_areas_is_an_ecdf():
    crime = run(raw=(crime_raw(), metro_raw(), university_raw()[pr.p.UNIVERSITY_COLUMNS])).crime
    areas = pr.crime_areas(crime)
    assert len(areas) == len(crime)
    assert areas["total_crime_rate"].is_monotonic_increasing
    assert areas["share_at_or_below"].iloc[-1] == 1


def test_what_if_matches_the_pipeline():
    raw = (crime_raw(), metro_raw(), university_raw()[pr.p.UNIVERSITY_COLUMNS])
    table = pr.city_rules_table(raw[2], run(raw=raw))
    for safety in (0.3, 0.5, 0.75, 1.0):
        for startup in (0.25, 0.5, 1.0):
            result = run(Config(safety_percentile=safety, startup_percentile=startup), raw=raw)
            got = pr.what_if(table, result, safety, startup)
            expected = (result.candidates["city"] + ", " + result.candidates["state"]).unique()
            assert list(got["city"]) == list(expected)
            assert got["universities"].sum() == len(result.candidates)
