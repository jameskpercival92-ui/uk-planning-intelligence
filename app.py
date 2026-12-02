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
        "Small (<50k sq ft)",
        "Not stated",
    ]
    selected_bands = st.multiselect("Size tier", band_order, default=[])
with s4:
    st.write("")
    st.write("")
    only_with_area = st.checkbox("Only show applications with stated sq ft", value=False)

# Apply filters
filtered = df.copy()
if query:
    mask = filtered.fillna("").astype(str).apply(lambda col: col.str.contains(query, case=False, regex=False)).any(axis=1)
    filtered = filtered[mask]
filtered = filtered[filtered["tgw_score"].fillna(0) >= min_score]
if statuses:
    filtered = filtered[filtered["status"].isin(statuses)]
if council_filter:
    filtered = filtered[filtered["council"].isin(council_filter)]
if selected_bands:
    filtered = filtered[filtered["size_band"].isin(selected_bands)]
if only_with_area or min_sqft > 0 or max_sqft > 0:
    filtered = filtered[filtered["floor_area_sqft"].notna() & (filtered["floor_area_sqft"] > 0)]
if min_sqft > 0:
    filtered = filtered[filtered["floor_area_sqft"] >= min_sqft]
if max_sqft > 0:
    filtered = filtered[filtered["floor_area_sqft"] <= max_sqft]

# Sort once so table row positions match Lead Detail indices exactly
display_df = filtered.sort_values(
    ["tgw_score", "floor_area_sqft", "submitted_date"],
    ascending=[False, False, False],
    na_position="last",
).reset_index(drop=True)

# Overall SQFT Summary Strip for filtered view
known_areas = display_df["floor_area_sqft"].dropna()
known_areas = known_areas[known_areas > 0]

total_sqft = known_areas.sum() if not known_areas.empty else 0
total_sqm = total_sqft / 10.7639 if total_sqft > 0 else 0
avg_sqft = known_areas.mean() if not known_areas.empty else 0
median_sqft = known_areas.median() if not known_areas.empty else 0
max_found_sqft = known_areas.max() if not known_areas.empty else 0

m1, m2, m3, m4 = st.columns(4)
m1.metric(
    "Total pipeline floor area",
    f"{total_sqft:,.0f} sq ft",
    delta=f"{total_sqm:,.0f} sq m" if total_sqm > 0 else None,
    delta_color="off",
)
m2.metric(
    "Average / Median size",
    f"{avg_sqft:,.0f} sq ft" if avg_sqft > 0 else "N/A",
    delta=f"Median: {median_sqft:,.0f} sq ft" if median_sqft > 0 else None,
    delta_color="off",
)
m3.metric(
    "Largest single scheme",
    f"{max_found_sqft:,.0f} sq ft" if max_found_sqft > 0 else "N/A",
)
m4.metric(
    "Applications with stated area",
    f"{len(known_areas):,} of {len(display_df):,}",
    delta=f"{(len(known_areas) / len(display_df) * 100):.0f}% coverage" if len(display_df) > 0 else None,
    delta_color="off",
)

with st.expander("View floor area breakdown by size tier", expanded=False):
    tier_summary = (
        display_df.groupby("size_band", dropna=False)
        .agg(
            applications=("reference", "count"),
            total_sqft=("floor_area_sqft", lambda s: s.dropna().sum()),
            avg_sqft=("floor_area_sqft", lambda s: s.dropna().mean() if s.dropna().any() else 0),
        )
        .reindex(band_order)
        .fillna(0)
        .reset_index()
    )
    tier_summary["applications"] = tier_summary["applications"].astype(int)
    st.dataframe(
        tier_summary,
        use_container_width=True,
        hide_index=True,
        column_config={
            "size_band": st.column_config.TextColumn("Size tier"),
            "applications": st.column_config.NumberColumn("Applications", format="%d"),
            "total_sqft": st.column_config.NumberColumn("Combined floor area (sq ft)", format="%,.0f"),
            "avg_sqft": st.column_config.NumberColumn("Average size (sq ft)", format="%,.0f"),
        },
    )

st.caption(
    f"Showing {len(display_df):,} of {len(df):,} stored applications. "
    "Click any row (or use the checkbox on the left of a row) to inspect it in Lead detail below."
)
show_cols = [
    "tgw_score", "submitted_date", "council", "reference", "address",
    "floor_area_sqft", "floor_area_sqm", "size_band",
    "description", "applicant", "status", "source_url",
]
show_cols = [c for c in show_cols if c in display_df.columns]

table_event = st.dataframe(
    display_df[show_cols],
    use_container_width=True,
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    key="pipeline_table",
    column_config={
        "source_url": st.column_config.LinkColumn("Application link", display_text="Open application"),
        "tgw_score": st.column_config.ProgressColumn("TGW score", min_value=0, max_value=100, format="%d"),
        "floor_area_sqft": st.column_config.NumberColumn("Floor area (sq ft)", format="%,.0f"),
        "floor_area_sqm": st.column_config.NumberColumn("Floor area (sq m)", format="%,.0f"),
        "size_band": st.column_config.TextColumn("Size tier"),
    },
)

csv = display_df.to_csv(index=False).encode("utf-8")
st.download_button("Download filtered applications (CSV)", csv, "uk_planning_applications.csv", "text/csv")

st.subheader("Lead detail")
if not display_df.empty:
    if "selected_lead_idx" not in st.session_state:
        st.session_state["selected_lead_idx"] = 0
    if "last_table_rows" not in st.session_state:
        st.session_state["last_table_rows"] = []

    current_table_rows = list(table_event.selection.rows) if table_event and table_event.selection else []
    if current_table_rows != st.session_state["last_table_rows"]:
        st.session_state["last_table_rows"] = current_table_rows
        if current_table_rows:
            st.session_state["selected_lead_idx"] = current_table_rows[0]

    if st.session_state["selected_lead_idx"] >= len(display_df):
        st.session_state["selected_lead_idx"] = 0

    choices = display_df.apply(
        lambda r: (
            f"{r.get('reference', '')} | {r.get('address', '')} | "
            f"{int(r['floor_area_sqft']):,} sq ft | score {r.get('tgw_score', 0)}"
            if pd.notna(r.get("floor_area_sqft")) and r.get("floor_area_sqft", 0) > 0
            else f"{r.get('reference', '')} | {r.get('address', '')} | area n/a | score {r.get('tgw_score', 0)}"
        ),
        axis=1,
    ).tolist()

    def _on_dropdown_change():
        chosen = st.session_state.get("lead_detail_dropdown")
        if chosen in choices:
            st.session_state["selected_lead_idx"] = choices.index(chosen)

    selected = st.selectbox(
        "Select an application (or click a row in the table above)",
        choices,
        index=st.session_state["selected_lead_idx"],
        key="lead_detail_dropdown",
        on_change=_on_dropdown_change,
    )
    row = display_df.iloc[choices.index(selected)]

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
        if pd.notna(area_val) and area_val > 0:
            sqm_val = area_val / 10.7639
            st.metric(
                "Extracted floor area",
                f"{area_val:,.0f} sq ft",
                delta=f"{sqm_val:,.0f} sq m · {row.get('size_band', '')}",
                delta_color="off",
            )
        else:
            st.write("Floor area: Not stated in summary text")
        if row.get("source_url"):
            st.link_button("Open original application", row["source_url"])
        st.write("Source:", row.get("source", ""))

st.caption("UK Planning Intelligence · v0.2 (Free Stack) · Verify every lead against the original council register.")
