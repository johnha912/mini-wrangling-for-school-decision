"""Interactive explorer: `streamlit run app.py`."""

import streamlit as st

from school_decision import Config, run
from school_decision.pipeline import load_all
from school_decision.plots import decision_boundary

st.set_page_config(page_title="School Decision Explorer", layout="wide")


@st.cache_data(show_spinner="Loading datasets (the .xlsb takes ~20s the first time)...")
def raw_data():
    return load_all()


st.title("School Decision Explorer")
st.caption(
    "Shortlist urban universities with Computer & Information Science programs "
    "in cities that are safe and have strong startup ecosystems."
)

with st.sidebar:
    st.header("Decision rules")
    safety_pct = st.slider("Safety: keep cities below crime percentile", 0.10, 1.0, 0.50, 0.05)
    startup_pct = st.slider(
        "Entrepreneurship: keep top share of startup metros", 0.05, 1.0, 0.25, 0.05
    )
    require_bachelors = st.checkbox("Require a CS/IT bachelor's degree", value=True)
    st.header("Composite score")
    safety_weight = st.slider("Weight on safety (rest goes to startup rank)", 0.0, 1.0, 0.4, 0.05)

config = Config(
    safety_percentile=safety_pct,
    startup_percentile=startup_pct,
    require_bachelors=require_bachelors,
    safety_weight=safety_weight,
    startup_weight=round(1 - safety_weight, 10),
)
result = run(config, raw=raw_data())
candidates = result.candidates

cols = st.columns(4)
cols[0].metric("Crime threshold", f"< {result.crime_threshold:,.0f}", help="per 100k residents")
cols[1].metric("Startup threshold", f"rank ≤ {result.startup_threshold:g}")
cols[2].metric("Candidate universities", len(candidates))
cols[3].metric("Candidate cities", result.funnel["Final candidate cities"])

left, right = st.columns([3, 2])
with left:
    st.pyplot(decision_boundary(result), clear_figure=True)
with right:
    st.subheader("Funnel")
    st.dataframe(
        {"Stage": list(result.funnel), "Count": list(result.funnel.values())},
        hide_index=True,
        width="stretch",
    )

st.subheader("Ranked candidates")
st.dataframe(
    candidates.drop(columns=["unitid"]),
    hide_index=True,
    width="stretch",
    column_config={
        "url": st.column_config.LinkColumn("Website"),
        "pcip11": st.column_config.NumberColumn("CS/IT share", format="%.3f"),
        "total_crime_rate": st.column_config.NumberColumn("Crime rate", format="%.0f"),
        "startup_rank": st.column_config.NumberColumn("Startup rank"),
        "safety_score": st.column_config.NumberColumn("Safety", format="%.3f"),
        "startup_score": st.column_config.NumberColumn("Startup", format="%.3f"),
        "composite_score": st.column_config.ProgressColumn(
            "Composite", min_value=0, max_value=1, format="%.3f"
        ),
    },
)
st.download_button(
    "Download CSV", candidates.to_csv(index=False), "final_candidates.csv", "text/csv"
)
