import base64
from datetime import date
import json
import os
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from storage import CSV_PATH, init_storage, get_applications, get_stats
from scraper import sync_sources, DEFAULT_AUTHORITIES, get_all_uk_authorities

st.set_page_config(page_title="UK Planning Intelligence", page_icon="🏗️", layout="wide")
init_storage()

DEFAULT_GITHUB_REPO = "jameskpercival92-ui/uk-planning-intelligence"
DEFAULT_GITHUB_BRANCH = "main"

SORT_OPTIONS = ["Submitted date", "Area (sq ft)", "Area (sq m)"]
DIR_OPTIONS = ["Descending (newest / largest first)", "Ascending (oldest / smallest first)"]


def get_github_token() -> str:
    try:
        token = st.secrets.get("GITHUB_TOKEN", "")
        if token:
            return str(token).strip()
    except Exception:
        pass
    return os.getenv("GITHUB_TOKEN", "").strip()


def push_csv_to_github() -> tuple[bool, str]:
    token = get_github_token()
    if not token:
        return False, "No GITHUB_TOKEN found in Streamlit Secrets."

    if not os.path.exists(CSV_PATH):
        return False, f"Local CSV not found at {CSV_PATH}."

    try:
        repo = str(st.secrets.get("GITHUB_REPO", DEFAULT_GITHUB_REPO)).strip()
    except Exception:
        repo = DEFAULT_GITHUB_REPO

    try:
        branch = str(st.secrets.get("GITHUB_BRANCH", DEFAULT_GITHUB_BRANCH)).strip()
    except Exception:
        branch = DEFAULT_GITHUB_BRANCH

    api_url = f"https://api.github.com/repos/{repo}/contents/data/planning_applications.csv"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    try:
        sha = None
        get_resp = requests.get(api_url, headers=headers, params={"ref": branch}, timeout=20)
        if get_resp.status_code == 200:
            sha = get_resp.json().get("sha")
        elif get_resp.status_code != 404:
            return False, f"GitHub lookup failed ({get_resp.status_code}): {get_resp.text[:200]}"

        with open(CSV_PATH, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("utf-8")

        payload = {
            "message": "chore: save planning applications from Streamlit [skip ci]",
            "content": encoded,
            "branch": branch,
        }
        if sha:
            payload["sha"] = sha

        put_resp = requests.put(api_url, headers=headers, json=payload, timeout=30)
        if put_resp.status_code in (200, 201):
            return True, f"Saved to GitHub (`{repo}` → `data/planning_applications.csv`)."
        return False, f"GitHub save failed ({put_resp.status_code}): {put_resp.text[:200]}"
    except Exception as exc:
        return False, f"GitHub sync error: {exc}"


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


def clear_core_filters():
    st.session_state["filter_query"] = ""
    st.session_state["filter_statuses"] = []
    st.session_state["filter_councils"] = []


def clear_area_filters():
    st.session_state["filter_min_sqft"] = 0
    st.session_state["filter_max_sqft"] = 0
    st.session_state["filter_size_bands"] = []
    st.session_state["filter_only_with_area"] = False


def clear_date_filters(min_dt: date, max_dt: date):
    st.session_state["filter_date_from"] = min_dt
    st.session_state["filter_date_to"] = max_dt


def reset_whole_page(min_dt: date, max_dt: date):
    clear_core_filters()
    clear_area_filters()
    clear_date_filters(min_dt, max_dt)
    st.session_state["sort_by"] = "Submitted date"
    st.session_state["sort_dir"] = "Descending (newest / largest first)"
    st.session_state["selected_lead_idx"] = 0
    st.session_state["last_table_rows"] = []
    st.session_state["last_qp_lead"] = None
    st.session_state["last_qp_sort"] = None
    st.session_state.pop("pipeline_table", None)
    st.session_state.pop("lead_detail_dropdown", None)
    st.query_params.pop("lead", None)
    st.query_params.pop("sort", None)
    st.query_params.pop("dir", None)


def render_hover_table(df_rows: pd.DataFrame, active_idx: int, sort_by: str, is_ascending: bool):
    max_render = 500
    subset = df_rows.head(max_render)

    records = []
    for idx, r in subset.iterrows():
        area_sqft = r.get("floor_area_sqft")
        area_sqm = r.get("floor_area_sqm")
        has_area = pd.notna(area_sqft) and float(area_sqft) > 0
        records.append(
            {
                "idx": int(idx),
                "submitted": str(r.get("submitted_date", "") or ""),
                "council": str(r.get("council", "") or ""),
                "reference": str(r.get("reference", "") or ""),
                "address": str(r.get("address", "") or ""),
                "sqft": f"{float(area_sqft):,.0f}" if has_area else "—",
                "sqm": f"{float(area_sqm):,.0f}" if has_area and pd.notna(area_sqm) else "—",
                "tier": str(r.get("size_band", "Not stated") or "Not stated"),
                "description": str(r.get("description", "") or "No description provided."),
                "status": str(r.get("status", "") or ""),
                "url": str(r.get("source_url", "") or ""),
            }
        )

    safe_json = json.dumps(records, ensure_ascii=False).replace("</", "<\\/")
    table_height = min(560, max(160, 44 + len(records) * 38))
    arrow = "▲" if is_ascending else "▼"

    sub_label = f"Submitted {arrow}" if sort_by == "Submitted date" else "Submitted ⇅"
    sqft_label = f"Area (sq ft) {arrow}" if sort_by == "Area (sq ft)" else "Area (sq ft) ⇅"
    sqm_label = f"Area (sq m) {arrow}" if sort_by == "Area (sq m)" else "Area (sq m) ⇅"

    sub_cls = "sortable active-sort" if sort_by == "Submitted date" else "sortable"
    sqft_cls = "num sortable active-sort" if sort_by == "Area (sq ft)" else "num sortable"
    sqm_cls = "num sortable active-sort" if sort_by == "Area (sq m)" else "num sortable"

    html_template = f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }}
  body {{
    font-family: "Source Sans Pro", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 13.5px;
    color: #1f2937;
    background: #ffffff;
    overflow: hidden;
  }}
  .table-wrap {{
    width: 100%;
    height: {table_height}px;
    overflow: auto;
    border: 1px solid #e5e7eb;
    border-radius: 8px;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
  }}
  thead th {{
    position: sticky;
    top: 0;
    z-index: 5;
    background: #f8fafc;
    color: #475569;
    font-weight: 600;
    font-size: 12px;
    text-align: left;
    padding: 9px 10px;
    border-bottom: 1px solid #e2e8f0;
    white-space: nowrap;
    user-select: none;
  }}
  thead th.sortable {{
    cursor: pointer;
    transition: background-color 0.1s ease, color 0.1s ease;
  }}
  thead th.sortable:hover {{
    background: #eef2ff;
    color: #1d4ed8;
  }}
  thead th.active-sort {{
    color: #1d4ed8;
    background: #eff6ff;
  }}
  tbody tr {{
    border-bottom: 1px solid #f1f5f9;
    cursor: pointer;
    transition: background-color 0.08s ease;
  }}
  tbody tr:hover {{
    background-color: #f0f6ff;
  }}
  tbody tr.selected {{
    background-color: #e0edff;
    box-shadow: inset 3px 0 0 #2563eb;
  }}
  td {{
    padding: 8px 10px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    vertical-align: middle;
  }}
  .num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
  }}
  a.ext-link {{
    color: #2563eb;
    text-decoration: none;
    font-weight: 500;
  }}
  a.ext-link:hover {{
    text-decoration: underline;
  }}

  /* Floating hover box near mouse */
  #hover-tooltip {{
    position: fixed;
    display: none;
    pointer-events: none;
    z-index: 99999;
    width: 440px;
    max-width: calc(100vw - 24px);
    background: #ffffff;
    color: #111827;
    border: 1px solid #cbd5e1;
    border-left: 4px solid #2563eb;
    border-radius: 8px;
    padding: 11px 14px;
    box-shadow: 0 12px 28px rgba(15, 23, 42, 0.18);
    line-height: 1.45;
  }}
  #tt-meta {{
    font-size: 11.5px;
    font-weight: 600;
    color: #475569;
    margin-bottom: 5px;
    display: flex;
    justify-content: space-between;
    gap: 8px;
  }}
  #tt-address {{
    font-size: 12px;
    color: #64748b;
    margin-bottom: 6px;
  }}
  #tt-desc {{
    font-size: 13px;
    color: #0f172a;
    white-space: normal;
    word-wrap: break-word;
    max-height: 220px;
    overflow: hidden;
  }}
</style>
</head>
<body>
  <div class="table-wrap" id="table-wrap">
    <table>
      <colgroup>
        <col style="width: 110px;" />
        <col style="width: 160px;" />
        <col style="width: 130px;" />
        <col style="width: 240px;" />
        <col style="width: 115px;" />
        <col style="width: 105px;" />
        <col style="width: 145px;" />
        <col style="width: 250px;" />
        <col style="width: 125px;" />
        <col style="width: 68px;" />
      </colgroup>
      <thead>
        <tr>
          <th id="th-submitted" class="{sub_cls}" title="Click to sort by Submitted date">{sub_label}</th>
          <th>Council</th>
          <th>Reference</th>
          <th>Address</th>
          <th id="th-sqft" class="{sqft_cls}" title="Click to sort by Floor area (sq ft)">{sqft_label}</th>
          <th id="th-sqm" class="{sqm_cls}" title="Click to sort by Floor area (sq m)">{sqm_label}</th>
          <th>Size tier</th>
          <th>Description</th>
          <th>Status</th>
          <th>Link</th>
        </tr>
      </thead>
      <tbody id="tbody"></tbody>
    </table>
  </div>

  <div id="hover-tooltip">
    <div id="tt-meta">
      <span id="tt-ref"></span>
      <span id="tt-badge"></span>
    </div>
    <div id="tt-address"></div>
    <div id="tt-desc"></div>
  </div>

  <script id="rows-data" type="application/json">{safe_json}</script>
  <script>
    const rows = JSON.parse(document.getElementById("rows-data").textContent);
    const activeIdx = {int(active_idx)};
    const currentSort = {json.dumps(sort_by)};
    const currentAsc = {json.dumps(is_ascending)};
    const tbody = document.getElementById("tbody");
    const tooltip = document.getElementById("hover-tooltip");
    const ttRef = document.getElementById("tt-ref");
    const ttBadge = document.getElementById("tt-badge");
    const ttAddress = document.getElementById("tt-address");
    const ttDesc = document.getElementById("tt-desc");

    function positionTooltip(e) {{
      const offset = 16;
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const rect = tooltip.getBoundingClientRect();

      let x = e.clientX + offset;
      let y = e.clientY + offset;

      if (x + rect.width > vw - 10) {{
        x = Math.max(8, e.clientX - rect.width - offset);
      }}
      if (y + rect.height > vh - 10) {{
        y = Math.max(8, e.clientY - rect.height - offset);
      }}

      tooltip.style.left = x + "px";
      tooltip.style.top = y + "px";
    }}

    function updateParentParams(paramsObj) {{
      try {{
        const url = new URL(window.parent.location.href);
        Object.entries(paramsObj).forEach(([k, v]) => {{
          if (v === null || v === undefined) {{
            url.searchParams.delete(k);
          }} else {{
            url.searchParams.set(k, String(v));
          }}
        }});
        window.parent.history.pushState({{}}, "", url.toString());
        window.parent.dispatchEvent(new PopStateEvent("popstate"));
      }} catch (err) {{
        console.warn("Could not update parent query params:", err);
      }}
    }}

    function toggleSortColumn(colName) {{
      const nextAsc = (currentSort === colName) ? !currentAsc : false;
      updateParentParams({{
        sort: colName,
        dir: nextAsc ? "asc" : "desc",
        lead: "0"
      }});
    }}

    document.getElementById("th-submitted").addEventListener("click", () => toggleSortColumn("Submitted date"));
    document.getElementById("th-sqft").addEventListener("click", () => toggleSortColumn("Area (sq ft)"));
    document.getElementById("th-sqm").addEventListener("click", () => toggleSortColumn("Area (sq m)"));

    rows.forEach((r) => {{
      const tr = document.createElement("tr");
      if (r.idx === activeIdx) {{
        tr.classList.add("selected");
      }}

      const textCols = [
        {{ val: r.submitted, cls: "" }},
        {{ val: r.council, cls: "" }},
        {{ val: r.reference, cls: "" }},
        {{ val: r.address, cls: "" }},
        {{ val: r.sqft, cls: "num" }},
        {{ val: r.sqm, cls: "num" }},
        {{ val: r.tier, cls: "" }},
        {{ val: r.description, cls: "" }},
        {{ val: r.status, cls: "" }},
      ];

      textCols.forEach((c) => {{
        const td = document.createElement("td");
        if (c.cls) td.className = c.cls;
        td.textContent = c.val;
        tr.appendChild(td);
      }});

      const tdLink = document.createElement("td");
      if (r.url) {{
        const a = document.createElement("a");
        a.href = r.url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.className = "ext-link";
        a.textContent = "Open ↗";
        a.addEventListener("click", (ev) => ev.stopPropagation());
        tdLink.appendChild(a);
      }} else {{
        tdLink.textContent = "—";
      }}
      tr.appendChild(tdLink);

      tr.addEventListener("mouseenter", (e) => {{
        ttRef.textContent = (r.reference ? r.reference + " · " : "") + r.council;
        ttBadge.textContent = r.sqft !== "—" ? r.sqft + " sq ft" : r.submitted;
        ttAddress.textContent = r.address;
        ttDesc.textContent = r.description;
        tooltip.style.display = "block";
        positionTooltip(e);
      }});

      tr.addEventListener("mousemove", (e) => {{
        positionTooltip(e);
      }});

      tr.addEventListener("mouseleave", () => {{
        tooltip.style.display = "none";
      }});

      tr.addEventListener("click", () => {{
        document.querySelectorAll("tbody tr.selected").forEach((el) => el.classList.remove("selected"));
        tr.classList.add("selected");
        updateParentParams({{ lead: String(r.idx) }});
      }});

      tbody.appendChild(tr);
    }});
  </script>
</body>
</html>
"""
    components.html(html_template, height=table_height + 6, scrolling=False)
    if len(df_rows) > max_render:
        st.caption(f"Showing top {max_render:,} rows in hover table. Narrow your filters or switch to Standard grid to browse all {len(df_rows):,}.")


st.title("UK Planning Intelligence")
st.caption("Planning application monitoring for warehouse, logistics and industrial development")

has_gh_token = bool(get_github_token())

with st.sidebar:
    st.header("Data & Refresh")
    st.caption("Daily collection runs automatically at 06:00 UTC via GitHub Actions (covering all ~417 UK authorities) and saves to `data/planning_applications.csv`.")
    if st.button("Reload latest CSV", use_container_width=True):
        st.rerun()

    if has_gh_token:
        if st.button("Push current CSV to GitHub", use_container_width=True):
            with st.spinner("Uploading CSV to GitHub..."):
                ok, msg = push_csv_to_github()
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)
    else:
        st.info("Tip: Add `GITHUB_TOKEN` in Streamlit Secrets to save manual scrapes permanently to GitHub.")

    st.divider()
    with st.expander("Run ad-hoc collection", expanded=False):
        if has_gh_token:
            st.caption("GitHub sync is **enabled** — collected records will automatically commit to GitHub when finished.")
        else:
            st.caption("GitHub sync is **not configured** — results stay in this session until `GITHUB_TOKEN` is added to Secrets.")

        if "sidebar_councils_text" not in st.session_state:
            st.session_state["sidebar_councils_text"] = "\n".join(DEFAULT_AUTHORITIES)

        if st.button("Fetch all ~417 live PlanIt authorities", use_container_width=True):
            with st.spinner("Loading full UK authority directory from PlanIt..."):
                live_list = get_all_uk_authorities()
                st.session_state["sidebar_councils_text"] = "\n".join(live_list)
                st.success(f"Loaded {len(live_list)} UK planning authorities.")

        source = st.multiselect("Data sources", ["PlanIt", "Planning Data UK"], default=["PlanIt", "Planning Data UK"])
        days = st.slider("Look back (days — up to 5 years)", 7, 1825, 30, 7)
        councils_text = st.text_area("Planning authorities (one per line)", height=200, key="sidebar_councils_text")
        councils = [x.strip() for x in councils_text.splitlines() if x.strip()]
        st.caption(f"{len(councils):,} planning authorities selected.")
        if st.button("Run collection now", type="primary", use_container_width=True):
            if not source:
                st.error("Select at least one source.")
            else:
                with st.spinner(f"Collecting from {len(councils):,} authorities. Multi-year or UK-wide pulls may take several minutes..."):
                    try:
                        result = sync_sources(source, councils, days)
                        st.success(f"Collection complete. Retrieved {result['fetched']:,} records across {result['authorities_queried']:,} authorities; saved {result['saved']:,}.")
                        if result["errors"]:
                            st.warning(f"{len(result['errors'])} authority/source requests returned errors.")
                        if has_gh_token:
                            with st.spinner("Saving updated CSV permanently to GitHub..."):
                                ok, msg = push_csv_to_github()
                                if ok:
                                    st.success(msg)
                                else:
                                    st.error(msg)
                    except Exception as e:
                        st.error(f"Collection failed: {e}")

stats = get_stats()
df = get_applications()

if df.empty:
    c1, c2 = st.columns(2)
    c1.metric("Applications stored", "0")
    c2.metric("Last collected", stats["last_sync"] or "Not yet")
    st.divider()
    st.info(
        "No applications stored yet. Trigger the **Daily UK Planning Scrape** workflow in your GitHub repository's "
        "**Actions** tab, or open **Run ad-hoc collection** in the sidebar to test immediately."
    )
    st.stop()

df["floor_area_sqft"] = pd.to_numeric(df["floor_area_sqft"], errors="coerce")
df["floor_area_sqm"] = (df["floor_area_sqft"] / 10.7639).round(0)
df["size_band"] = df["floor_area_sqft"].apply(classify_size_band)
df["_submitted_ts"] = pd.to_datetime(df["submitted_date"], errors="coerce")
df["_submitted_dt"] = df["_submitted_ts"].dt.date

councils_total = int(df["council"].dropna().nunique())
c1, c2, c3 = st.columns(3)
c1.metric("Applications stored", f"{len(df):,}")
c2.metric("Planning authorities", f"{councils_total:,}")
c3.metric("Last collected", stats["last_sync"] or "Not yet")

st.divider()

valid_dates = df["_submitted_dt"].dropna()
today = date.today()
default_min_date = min(valid_dates.min(), today) if not valid_dates.empty else today
default_max_date = max(valid_dates.max(), today) if not valid_dates.empty else today

if "filter_query" not in st.session_state:
    st.session_state["filter_query"] = ""
if "filter_statuses" not in st.session_state:
    st.session_state["filter_statuses"] = []
if "filter_councils" not in st.session_state:
    st.session_state["filter_councils"] = []
if "filter_min_sqft" not in st.session_state:
    st.session_state["filter_min_sqft"] = 0
if "filter_max_sqft" not in st.session_state:
    st.session_state["filter_max_sqft"] = 0
if "filter_size_bands" not in st.session_state:
    st.session_state["filter_size_bands"] = []
if "filter_only_with_area" not in st.session_state:
    st.session_state["filter_only_with_area"] = False
if "sort_by" not in st.session_state:
    st.session_state["sort_by"] = SORT_OPTIONS[0]
if "sort_dir" not in st.session_state:
    st.session_state["sort_dir"] = DIR_OPTIONS[0]
if "last_qp_sort" not in st.session_state:
    st.session_state["last_qp_sort"] = None

if (
    "filter_date_from" not in st.session_state
    or st.session_state.get("_prev_default_min") != default_min_date
):
    st.session_state["filter_date_from"] = default_min_date
    st.session_state["_prev_default_min"] = default_min_date

if (
    "filter_date_to" not in st.session_state
    or st.session_state.get("_prev_default_max") != default_max_date
):
    st.session_state["filter_date_to"] = default_max_date
    st.session_state["_prev_default_max"] = default_max_date

# Handle column header sort clicks from the HTML table via query params
qp_sort = st.query_params.get("sort")
qp_dir = st.query_params.get("dir")
if qp_sort is not None:
    sort_sig = f"{qp_sort}|{qp_dir}"
    if sort_sig != st.session_state["last_qp_sort"]:
        st.session_state["last_qp_sort"] = sort_sig
        if qp_sort in SORT_OPTIONS:
            st.session_state["sort_by"] = qp_sort
        st.session_state["sort_dir"] = DIR_OPTIONS[1] if qp_dir == "asc" else DIR_OPTIONS[0]
        st.session_state["selected_lead_idx"] = 0
        st.session_state.pop("lead_detail_dropdown", None)

hdr_left, hdr_right = st.columns([4, 1])
with hdr_left:
    st.subheader("Application pipeline")
with hdr_right:
    st.button(
        "🔄 Reset page to default",
        key="btn_reset_whole_page",
        on_click=reset_whole_page,
        args=(default_min_date, default_max_date),
        use_container_width=True,
        help="Clear all search, status, council, floor area, date filters, and reset sorting & selected lead.",
    )

f1, f2, f3, f_btn = st.columns([3, 2, 2, 1])
with f1:
    query = st.text_input("Search", placeholder="Warehouse, location, ref...", key="filter_query")
with f2:
    status_values = sorted([x for x in df["status"].dropna().unique() if str(x).strip()])
    statuses = st.multiselect("Status", status_values, key="filter_statuses")
with f3:
    councils_available = sorted([x for x in df["council"].dropna().unique() if str(x).strip()])
    council_filter = st.multiselect("Council", councils_available, key="filter_councils")
with f_btn:
    st.write("")
    st.write("")
    st.button(
        "Clear filters",
        key="btn_clear_core",
        on_click=clear_core_filters,
        use_container_width=True,
        help="Clear Search, Status, and Council filters.",
    )

s1, s2, s3, s4, s_btn = st.columns([2, 2, 2, 2, 1])
with s1:
    min_sqft = st.number_input(
        "Min floor area (sq ft)",
        min_value=0,
        step=10000,
        key="filter_min_sqft",
        help="Applies to applications with stated floor area; applications without stated floor area remain included.",
    )
with s2:
    max_sqft = st.number_input(
        "Max floor area (sq ft, 0 = no limit)",
        min_value=0,
        step=25000,
        key="filter_max_sqft",
        help="Applies to applications with stated floor area; applications without stated floor area remain included.",
    )
with s3:
    band_order = [
        "XL (200k+ sq ft)",
        "Large (100k–199k sq ft)",
        "Mid (50k–99k sq ft)",
        "Small (<50k sq ft)",
        "Not stated",
    ]
    selected_bands = st.multiselect("Size tier", band_order, key="filter_size_bands")
with s4:
    st.write("")
    st.write("")
    only_with_area = st.checkbox("Only show applications with stated sq ft", key="filter_only_with_area")
with s_btn:
    st.write("")
    st.write("")
    st.button(
        "Clear area",
        key="btn_clear_area",
        on_click=clear_area_filters,
        use_container_width=True,
        help="Reset Min/Max floor area, Size tier, and Stated sq ft checkbox.",
    )

d1, d2, d3, d_btn = st.columns([2, 2, 4, 1])
with d1:
    date_from = st.date_input(
        "Submitted from",
        min_value=date(2000, 1, 1),
        max_value=default_max_date,
        key="filter_date_from",
    )
with d2:
    date_to = st.date_input(
        "Submitted to",
        min_value=date(2000, 1, 1),
        max_value=default_max_date,
        key="filter_date_to",
    )
with d3:
    st.write("")
    st.write("")
    st.caption(
        f"Stored date span: **{default_min_date.isoformat()}** to **{default_max_date.isoformat()}**. "
        "Adjust dates to narrow the window."
    )
with d_btn:
    st.write("")
    st.write("")
    st.button(
        "Clear dates",
        key="btn_clear_dates",
        on_click=clear_date_filters,
        args=(default_min_date, default_max_date),
        use_container_width=True,
        help="Reset Submitted from and Submitted to back to full stored date span.",
    )

filtered = df.copy()
if query:
    mask = filtered.fillna("").astype(str).apply(lambda col: col.str.contains(query, case=False, regex=False)).any(axis=1)
    filtered = filtered[mask]
if statuses:
    filtered = filtered[filtered["status"].isin(statuses)]
if council_filter:
    filtered = filtered[filtered["council"].isin(council_filter)]

if date_from > date_to:
    st.warning("'Submitted from' date is after 'Submitted to' date — adjust dates or click Clear dates.")
elif date_from > default_min_date or date_to < default_max_date:
    filtered = filtered[
        filtered["_submitted_dt"].notna()
        & (filtered["_submitted_dt"] >= date_from)
        & (filtered["_submitted_dt"] <= date_to)
    ]

has_area = filtered["floor_area_sqft"].notna() & (filtered["floor_area_sqft"] > 0)

if only_with_area:
    filtered = filtered[has_area]
    has_area = pd.Series(True, index=filtered.index)

area_match = pd.Series(True, index=filtered.index)
if selected_bands:
    area_match &= filtered["size_band"].isin(selected_bands)
if min_sqft > 0:
    area_match &= filtered["floor_area_sqft"] >= min_sqft
if max_sqft > 0:
    area_match &= filtered["floor_area_sqft"] <= max_sqft

filtered = filtered[(~has_area) | area_match]


def _on_sort_widget_change():
    st.query_params.pop("sort", None)
    st.query_params.pop("dir", None)
    st.query_params.pop("lead", None)
    st.session_state["last_qp_sort"] = None
    st.session_state["last_qp_lead"] = None
    st.session_state["selected_lead_idx"] = 0
    st.session_state.pop("lead_detail_dropdown", None)


# Sort controls bar (works alongside clickable Submitted / Area sq ft / Area sq m column headers)
sort_col1, sort_col2, sort_col3 = st.columns([2, 2, 2])
with sort_col1:
    sort_by = st.selectbox("Sort table by", SORT_OPTIONS, key="sort_by", on_change=_on_sort_widget_change)
with sort_col2:
    sort_dir = st.selectbox("Sort order", DIR_OPTIONS, key="sort_dir", on_change=_on_sort_widget_change)
with sort_col3:
    st.write("")
    st.write("")
    use_standard_grid = st.checkbox(
        "Standard grid",
        value=False,
        help="Switch to Streamlit's built-in grid without hover tooltips.",
    )

is_ascending = sort_dir == DIR_OPTIONS[1]
sort_col_map = {
    "Submitted date": ["_submitted_ts", "floor_area_sqft"],
    "Area (sq ft)": ["floor_area_sqft", "_submitted_ts"],
    "Area (sq m)": ["floor_area_sqm", "_submitted_ts"],
}
sort_cols = sort_col_map.get(sort_by, ["_submitted_ts", "floor_area_sqft"])
sort_asc_list = [is_ascending, False]

display_df = (
    filtered.sort_values(sort_cols, ascending=sort_asc_list, na_position="last")
    .drop(columns=["_submitted_dt", "_submitted_ts", "tgw_score"], errors="ignore")
    .reset_index(drop=True)
)

known_areas = display_df["floor_area_sqft"].dropna()
known_areas = known_areas[known_areas > 0]

c_area, c_info = st.columns([1, 3])
c_area.metric(
    "Applications with stated area",
    f"{len(known_areas):,} of {len(display_df):,}",
    delta=f"{(len(known_areas) / len(display_df) * 100):.0f}% coverage" if len(display_df) > 0 else None,
    delta_color="off",
)
with c_info:
    st.write("")
    st.write("")
    st.caption(
        f"Showing **{len(display_df):,}** of **{len(df):,}** stored applications · "
        f"Sorted by **{sort_by}** ({'ascending' if is_ascending else 'descending'}). "
        "Click **Submitted**, **Area (sq ft)**, or **Area (sq m)** headers (or use the dropdowns above) to re-sort; "
        "hover any row for full description; click a row to inspect in **Lead detail** below."
    )

if "selected_lead_idx" not in st.session_state:
    st.session_state["selected_lead_idx"] = 0
if "last_table_rows" not in st.session_state:
    st.session_state["last_table_rows"] = []
if "last_qp_lead" not in st.session_state:
    st.session_state["last_qp_lead"] = None

choices = [
    (
        f"#{idx + 1} | {r.get('reference', '')} | {r.get('address', '')} | {int(r['floor_area_sqft']):,} sq ft"
        if pd.notna(r.get("floor_area_sqft")) and r.get("floor_area_sqft", 0) > 0
        else f"#{idx + 1} | {r.get('reference', '')} | {r.get('address', '')} | area n/a"
    )
    for idx, r in display_df.iterrows()
]

qp_lead = st.query_params.get("lead")
if qp_lead is not None and qp_lead != st.session_state["last_qp_lead"]:
    st.session_state["last_qp_lead"] = qp_lead
    try:
        parsed_idx = int(qp_lead)
        if 0 <= parsed_idx < len(display_df):
            st.session_state["selected_lead_idx"] = parsed_idx
            if choices:
                st.session_state["lead_detail_dropdown"] = choices[parsed_idx]
    except ValueError:
        pass

if not display_df.empty:
    if st.session_state["selected_lead_idx"] >= len(display_df):
        st.session_state["selected_lead_idx"] = 0

    if not use_standard_grid:
        render_hover_table(display_df, st.session_state["selected_lead_idx"], sort_by, is_ascending)
    else:
        show_cols = [
            "submitted_date", "council", "reference", "address",
            "floor_area_sqft", "floor_area_sqm", "size_band",
            "description", "status", "source_url",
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
                "floor_area_sqft": st.column_config.NumberColumn("Floor area (sq ft)", format="%,.0f"),
                "floor_area_sqm": st.column_config.NumberColumn("Floor area (sq m)", format="%,.0f"),
                "size_band": st.column_config.TextColumn("Size tier"),
            },
        )

        current_table_rows = list(table_event.selection.rows) if table_event and table_event.selection else []
        if current_table_rows != st.session_state["last_table_rows"]:
            st.session_state["last_table_rows"] = current_table_rows
            new_idx = current_table_rows[0] if current_table_rows else 0
            if new_idx >= len(display_df):
                new_idx = 0
            st.session_state["selected_lead_idx"] = new_idx
            st.session_state["lead_detail_dropdown"] = choices[new_idx]

csv = display_df.to_csv(index=False).encode("utf-8")
st.download_button("Download filtered applications (CSV)", csv, "uk_planning_applications.csv", "text/csv")

st.subheader("Lead detail")
if not display_df.empty:
    if st.session_state.get("lead_detail_dropdown") not in choices:
        st.session_state["lead_detail_dropdown"] = choices[st.session_state["selected_lead_idx"]]

    def _on_dropdown_change():
        chosen = st.session_state.get("lead_detail_dropdown")
        if chosen in choices:
            st.session_state["selected_lead_idx"] = choices.index(chosen)
            st.query_params.pop("lead", None)
            st.session_state["last_qp_lead"] = None

    st.selectbox(
        "Selected application (click any row in the table above or choose here)",
        choices,
        key="lead_detail_dropdown",
        on_change=_on_dropdown_change,
    )

    active_idx = st.session_state["selected_lead_idx"]
    row = display_df.iloc[active_idx]

    st.caption(
        f"Showing row **#{active_idx + 1}** of **{len(display_df):,}** · Reference: **{row.get('reference', 'N/A')}**"
    )

    left, right = st.columns(2)
    with left:
        st.markdown(f"**{row.get('description', '')}**")
        st.write("Council:", row.get("council", ""))
        st.write("Submitted:", row.get("submitted_date", ""))
        st.write("Status:", row.get("status", ""))
        st.write("Matched keywords:", row.get("matched_keywords", ""))
    with right:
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

st.caption("UK Planning Intelligence · v0.3 (Nationwide UK Coverage) · Verify every lead against the original council register.")
