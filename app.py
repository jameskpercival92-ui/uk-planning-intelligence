import pandas as pd
import streamlit as st
from storage import init_storage, get_applications, get_stats
from scraper import sync_sources, DEFAULT_AUTHORITIES

st.set_page_config(page_title="UK Planning Intelligence", page_icon="🏗️", layout="wide")
init_storage()


def classify_size_band(sqft) -> str:
    if pd.isna(sqft) or sqft <= 0:
        return "Not stated"
    if sqft >= 200000:
        return "XL (200k+ sq ft)"
    if sqft >= 100000:
        return "Large (100k–199k sq ft)"
    if sqft >= 50000:
        return "Mid (50k–99k sq ft)"
    return "Small (<50k sq ft)"


st.title("UK Planning Intelligence")
st.caption("Planning application monitoring for warehouse, logistics and industrial development")

with st.sidebar:
    st.header("Data & Refresh")
    st.caption("Daily collection runs automatically at 06:00 UTC via GitHub Actions and saves to `data/planning_applications.csv`.")
    if st.button("Reload latest CSV", use_container_width=True):
        st.rerun()

    st.divider()
    with st.expander("Run ad-hoc collection (session only)", expanded=False):
        st.caption(
            "Useful for testing locally or checking new councils immediately. "
            "On Streamlit Community Cloud, manual runs are temporary—GitHub Actions handles permanent daily saves."
        )
        source = st.multiselect("Data sources", ["PlanIt", "Planning Data UK"], default=["PlanIt", "Planning Data UK"])
        days = st.slider("Look back (days)", 7, 365, 30, 7)
        councils_text = st.text_area("Planning authorities (one per line)", "\n".join(DEFAULT_AUTHORITIES), height=200)
        councils = [x.strip() for x in councils_text.splitlines() if x.strip()]
        if st.button("Run collection now", type="primary", use_container_width=True):
            if not source:
                st.error("Select at least one source.")
            else:
                with st.spinner("Collecting planning applications. This may take several minutes..."):
                    try:
                        result = sync_sources(source, councils, days)
                        st.success(f"Collection complete. Retrieved {result['fetched']} records; saved {result['saved']}.")
                        if result["errors"]:
                            st.warning(f"{len(result['errors'])} authority/source requests returned errors.")
                    except Exception as e:
                        st.error(f"Collection failed: {e}")

stats = get_stats()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Applications stored", f"{stats['total']:,}")
c2.metric("Potential warehouse leads", f"{stats['warehouse']:,}")
c3.metric("High-priority leads", f"{stats['high']:,}")
c4.metric("Last collected", stats["last_sync"] or "Not yet")

st.divider()
df = get_applications()
if df.empty:
    st.info(
        "No applications stored yet. Trigger the **Daily UK Planning Scrape** workflow in your GitHub repository's "
        "**Actions** tab, or open **Run ad-hoc collection** in the sidebar to test immediately."
    )
    st.stop()

df["floor_area_sqft"] = pd.to_numeric(df["floor_area_sqft"], errors="coerce")
df["floor_area_sqm"] = (df["floor_area_sqft"] / 10.7639).round(0)
df["size_band"] = df["floor_area_sqft"].apply(classify_size_band)

st.subheader("Application pipeline")

# Row 1: Text, Score, Status, Council
f1, f2, f3, f4 = st.columns(4)
with f1:
    query = st.text_input("Search", placeholder="Warehouse, applicant, location...")
with f2:
    min_score = st.slider("Minimum TGW score", 0, 100, 0)
with f3:
    status_values = sorted([x for x in df["status"].dropna().unique() if str(x).strip()])
    statuses = st.multiselect("Status", status_values, default=[])
with f4:
    councils_available = sorted([x for x in df["council"].dropna().unique() if str(x).strip()])
    council_filter = st.multiselect("Council", councils_available, default=[])

# Row 2: Floor Area (SQFT) filter boxes
s1, s2, s3, s4 = st.columns(4)
with s1:
    min_sqft = st.number_input(
        "Min floor area (sq ft)",
        min_value=0,
        value=0,
        step=10000,
        help="Filter applications with extracted floor area at or above this size.",
    )
with s2:
    max_sqft = st.number_input(
        "Max floor area (sq ft, 0 = no limit)",
        min_value=0,
        value=0,
        step=25000,
        help="Set above 0 to cap maximum floor area.",
    )
with s3:
    band_order = [
        "XL (200k+ sq ft)",
        "Large (100k–199k sq ft)",
        "Mid (50k–99k sq ft)",
        "Small (<50k sq ft
