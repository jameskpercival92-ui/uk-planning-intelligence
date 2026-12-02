import streamlit as st
from storage import init_storage, get_applications, get_stats
from scraper import sync_sources, DEFAULT_AUTHORITIES

st.set_page_config(page_title="UK Planning Intelligence", page_icon="🏗️", layout="wide")
init_storage()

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

st.subheader("Application pipeline")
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

filtered = df.copy()
if query:
    mask = filtered.fillna("").astype(str).apply(lambda col: col.str.contains(query, case=False, regex=False)).any(axis=1)
    filtered = filtered[mask]
filtered = filtered[filtered["tgw_score"].fillna(0) >= min_score]
if statuses:
    filtered = filtered[filtered["status"].isin(statuses)]
if council_filter:
    filtered = filtered[filtered["council"].isin(council_filter)]

st.caption(
    f"Showing {len(filtered):,} of {len(df):,} stored applications. "
    "Scores are indicative screening signals, not qualified sales opportunities."
)
show_cols = [
    "tgw_score", "submitted_date", "council", "reference", "address",
    "description", "floor_area_sqft", "applicant", "status", "source_url",
]
show_cols = [c for c in show_cols if c in filtered.columns]

st.dataframe(
    filtered[show_cols].sort_values(["tgw_score", "submitted_date"], ascending=[False, False]),
    use_container_width=True,
    hide_index=True,
    column_config={
        "source_url": st.column_config.LinkColumn("Application link", display_text="Open application"),
        "tgw_score": st.column_config.ProgressColumn("TGW score", min_value=0, max_value=100, format="%d"),
        "floor_area_sqft": st.column_config.NumberColumn("Floor area (sq ft)", format="%d"),
    },
)

csv = filtered.to_csv(index=False).encode("utf-8")
st.download_button("Download filtered applications (CSV)", csv, "uk_planning_applications.csv", "text/csv")

st.subheader("Lead detail")
if not filtered.empty:
    choices = filtered.apply(
        lambda r: f"{r.get('reference', '')} | {r.get('address', '')} | score {r.get('tgw_score', 0)}",
        axis=1,
    ).tolist()
    selected = st.selectbox("Select an application", choices)
    row = filtered.iloc[choices.index(selected)]
    left, right = st.columns(2)
    with left:
        st.markdown(f"**{row.get('description', '')}**")
        st.write("Council:", row.get("council", ""))
        st.write("Applicant:", row.get("applicant", ""))
        st.write("Submitted:", row.get("submitted_date", ""))
        st.write("Status:", row.get("status", ""))
        st.write("Matched keywords:", row.get("matched_keywords", ""))
    with right:
        st.metric("TGW opportunity score", int(row.get("tgw_score", 0) or 0))
        area_val = row.get("floor_area_sqft")
        st.write("Floor area:", f"{int(area_val):,} sq ft" if area_val and area_val == area_val else "Not extracted")
        if row.get("source_url"):
            st.link_button("Open original application", row["source_url"])
        st.write("Source:", row.get("source", ""))

st.caption("UK Planning Intelligence · v0.2 (Free Stack) · Verify every lead against the original council register.")
