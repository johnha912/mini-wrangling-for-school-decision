import pandas as pd
import pytest

from school_decision import Config, run
from school_decision.pipeline import (
    clean_crime,
    clean_metro,
    clean_university,
    filter_safe_cities,
    filter_top_metros,
    filter_universities,
    normalize_city,
)


# --------------------------------------------------------------------------- #
# Small synthetic inputs shaped like the real files
# --------------------------------------------------------------------------- #
def crime_raw():
    return pd.DataFrame(
        {
            "MSA": [
                "Safeville, CA M.S.A.",
                "Safeville-Div, CA M.D.",
                "Risky, TX M.S.A.",
                "Midtown, OH M.S.A.",
                "Gap, CO M.S.A.",
                "Twin, OR M.S.A.",
                "Twin, ME M.S.A.",
            ],
            "ViolentCrime": [100.0, 900.0, 800.0, 300.0, 300.0, 200.0, 100.0],
            "Murder": [1.0, 9.0, 8.0, 3.0, 3.0, 2.0, 1.0],
            "PropertyCrime": [1000.0, 5000.0, 4000.0, 2000.0, None, 1500.0, 1200.0],
            "Burglary": [200.0, 900.0, 800.0, 400.0, 400.0, 300.0, 200.0],
            "Theft": [700.0, 3500.0, 3000.0, 1500.0, 1500.0, 1100.0, 900.0],
            "State": ["CA", "CA", "TX", "OH", "CO", "OR", "ME"],
            "City": ["Safeville", "Safeville", "Risky", "Midtown", "Gap", "Twin", "Twin"],
        }
    )


def metro_raw():
    return pd.DataFrame(
        {
            "Metro Area Code": [1, 2, 3, 4],
            "Metro Area Name": ["Safeville Metro", "Risky Metro", "Midtown Metro", "Twin Metro"],
            "Metro Area Main City": ["Safeville", "Risky", "Midtown", "Twin"],
            "Metro Area States": ["California", "Texas", "Ohio", "Oregon-Washington"],
            "Startup Rank": [1, 2, 3, 4],
        }
    )


def university_raw():
    return pd.DataFrame(
        {
            "UNITID": [1, 2, 3, 4, 5, 6],
            "INSTNM": ["Safe U", "Rural Safe U", "No CS U", "Risky U", "Twin U", "Twin Maine U"],
            "CITY": ["Safeville", "Safeville", "Safeville", "Risky", "Twin", "Twin"],
            "STABBR": ["CA", "CA", "CA", "TX", "OR", "ME"],
            "INSTURL": [""] * 6,
            "LOCALE": [11, 42, 11, 11, 12, 12],
            "PCIP11": [0.2, 0.3, 0.0, 0.5, 0.1, 0.1],
            "CIP11BACHL": [1, 1, 0, 1, 1, 1],
        }
    )


# --------------------------------------------------------------------------- #
# Unit tests
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("LosAngeles", "Los Angeles"),
        ("StLouis", "St. Louis"),
        ("St. Louis", "St. Louis"),
        ("  San  Jose ", "San Jose"),
        ("Boston", "Boston"),
    ],
)
def test_normalize_city(raw, expected):
    assert normalize_city(raw) == expected


def test_total_crime_is_violent_plus_property_only():
    crime = clean_crime(crime_raw()).set_index("city")
    # Sub-columns (Murder, Burglary, Theft) must not be double counted.
    assert crime.loc["Midtown", "total_crime_rate"] == 2300.0


def test_missing_crime_values_are_dropped_not_zeroed():
    # 'Gap' has no PropertyCrime; treating it as 0 would make it look safe.
    assert "Gap" not in clean_crime(crime_raw())["city"].values


def test_metro_division_duplicate_prefers_msa_row():
    crime = clean_crime(crime_raw())
    safeville = crime[crime["city"] == "Safeville"]
    assert len(safeville) == 1
    assert safeville["total_crime_rate"].item() == 1100.0


def test_safe_filter_uses_percentile_of_data():
    crime = clean_crime(crime_raw())
    safe, threshold = filter_safe_cities(crime, 0.5)
    assert threshold == crime["total_crime_rate"].median()
    assert (safe["total_crime_rate"] < threshold).all()


def test_metro_states_are_exploded_to_abbreviations():
    metro = clean_metro(metro_raw())
    twin = metro[metro["city"] == "Twin"]
    assert sorted(twin["state"]) == ["OR", "WA"]


def test_top_metro_percentile_counts_each_metro_once():
    metro = clean_metro(metro_raw())
    top, threshold = filter_top_metros(metro, 0.25)
    assert threshold == pd.Series([1, 2, 3, 4]).quantile(0.25)
    assert set(top["city"]) == {"Safeville"}


def test_university_filters():
    universities = clean_university(university_raw())
    kept = filter_universities(universities, Config())
    assert "Rural Safe U" not in kept["university"].values  # rural locale
    assert "No CS U" not in kept["university"].values  # no CS/IT degrees


def test_join_requires_matching_state():
    result = run(
        Config(safety_percentile=1.0, startup_percentile=1.0),
        raw=(crime_raw(), metro_raw(), university_raw()),
    )
    names = set(result.candidates["university"])
    # Twin, ME has the safe crime row but the Twin metro is in OR/WA only.
    assert "Twin Maine U" not in names
    assert "Twin U" in names


def test_end_to_end_on_synthetic_data():
    result = run(Config(), raw=(crime_raw(), metro_raw(), university_raw()))
    assert list(result.candidates["university"]) == ["Safe U"]
    assert result.candidates["rank"].tolist() == [1]
    assert result.funnel["Final candidate universities"] == 1


def test_composite_score_respects_weights():
    raw = (crime_raw(), metro_raw(), university_raw())
    safety_only = run(
        Config(
            safety_percentile=1.0, startup_percentile=1.0, safety_weight=1.0, startup_weight=0.0
        ),
        raw=raw,
    ).candidates
    assert (safety_only["composite_score"] == safety_only["safety_score"]).all()
    assert safety_only["composite_score"].is_monotonic_decreasing


@pytest.mark.parametrize(
    "kwargs",
    [
        {"safety_percentile": 0},
        {"startup_percentile": 1.5},
        {"safety_weight": 0.5, "startup_weight": 0.6},
    ],
)
def test_config_validation(kwargs):
    with pytest.raises(ValueError):
        Config(**kwargs)


# --------------------------------------------------------------------------- #
# Integration test on the real datasets
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def real_result():
    return run()


def test_real_data_has_no_duplicate_universities(real_result):
    assert real_result.candidates["unitid"].is_unique


def test_real_data_candidates_pass_every_rule(real_result):
    c = real_result.candidates
    assert (c["total_crime_rate"] < real_result.crime_threshold).all()
    assert (c["startup_rank"] <= real_result.startup_threshold).all()
    assert (c["pcip11"] > 0).all()


def test_real_data_shortlist(real_result):
    cities = set(zip(real_result.candidates["city"], real_result.candidates["state"], strict=True))
    assert cities == {
        ("San Jose", "CA"),
        ("Austin", "TX"),
        ("Los Angeles", "CA"),
        ("San Diego", "CA"),
    }


def test_real_data_what_if_matches_the_pipeline(real_result):
    """The browser What-if panel runs profile.what_if()'s rules; check them on the real data."""
    from school_decision import profile as pr

    raw = pr.p.load_all()
    table = pr.city_rules_table(raw[2], real_result)
    for safety in (0.2, 0.35, 0.5, 0.75, 1.0):
        for startup in (0.05, 0.25, 0.5, 1.0):
            for weight in (0.0, 0.4, 1.0):
                cfg = Config(safety, startup, True, weight, 1 - weight)
                result = run(cfg, raw=raw)
                got = pr.what_if(table, result, safety, startup, weight)
                c = result.candidates
                assert got["universities"].sum() == len(c)
                assert list(got["city"]) == list((c["city"] + ", " + c["state"]).unique())
