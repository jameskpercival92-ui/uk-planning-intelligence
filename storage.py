import os
from pathlib import Path
import pandas as pd

CSV_PATH = os.getenv("CSV_PATH", os.path.join("data", "planning_applications.csv"))

COLUMNS = [
    "source", "source_id", "reference", "council", "address", "postcode", "description",
    "applicant", "agent", "status", "submitted_date", "decision_date", "application_type",
    "floor_area_sqft", "use_class", "source_url", "tgw_score", "matched_keywords",
    "first_seen", "last_seen",
]


def init_storage():
    path = Path(CSV_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        pd.DataFrame(columns=COLUMNS).to_csv(path, index=False)


def get_applications() -> pd.DataFrame:
    init_storage()
    if os.path.getsize(CSV_PATH) == 0:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.read_csv(CSV_PATH, dtype=str)
    for col in COLUMNS:
        if col not in df.columns:
            df[col] = ""
    df = df[COLUMNS]
    df["tgw_score"] = pd.to_numeric(df["tgw_score"], errors="coerce").fillna(0).astype(int)
    df["floor_area_sqft"] = pd.to_numeric(df["floor_area_sqft"], errors="coerce")
    df = df.sort_values(["tgw_score", "submitted_date"], ascending=[False, False], na_position="last")
    return df.reset_index(drop=True)


def upsert_applications(records) -> int:
    if not records:
        init_storage()
        return 0

    init_storage()
    now = pd.Timestamp.utcnow().isoformat()
    existing = get_applications()

    # Build lookup of existing first_seen timestamps by (source, source_id)
    first_seen_map = {}
    if not existing.empty:
        for _, row in existing.iterrows():
            key = (str(row.get("source", "")), str(row.get("source_id", "")))
            if row.get("first_seen"):
                first_seen_map[key] = row["first_seen"]

    cleaned = []
    for r in records:
        key = (str(r.get("source", "")), str(r.get("source_id", "")))
        row = {col: r.get(col, "") for col in COLUMNS}
        row["first_seen"] = first_seen_map.get(key) or r.get("first_seen") or now
        row["last_seen"] = now
        cleaned.append(row)

    new_df = pd.DataFrame(cleaned, columns=COLUMNS)
    combined = pd.concat([existing, new_df], ignore_index=True)

    # Deduplicate by (source, source_id), keeping the latest record
    combined["source"] = combined["source"].fillna("").astype(str)
    combined["source_id"] = combined["source_id"].fillna("").astype(str)
    combined = combined.drop_duplicates(subset=["source", "source_id"], keep="last")

    combined["tgw_score"] = pd.to_numeric(combined["tgw_score"], errors="coerce").fillna(0).astype(int)
    combined["floor_area_sqft"] = pd.to_numeric(combined["floor_area_sqft"], errors="coerce")
    combined = combined.sort_values(["tgw_score", "submitted_date"], ascending=[False, False], na_position="last")

    combined.to_csv(CSV_PATH, index=False)
    return len(cleaned)


def get_stats() -> dict:
    df = get_applications()
    if df.empty:
        return {"total": 0, "warehouse": 0, "high": 0, "last_sync": None}

    total = len(df)
    warehouse = int((df["tgw_score"] >= 25).sum())
    high = int((df["tgw_score"] >= 60).sum())
    last_vals = df["last_seen"].dropna().astype(str)
    last_vals = last_vals[last_vals.str.strip() != ""]
    last = last_vals.max() if not last_vals.empty else None
    last_sync = last[:16].replace("T", " ") + " UTC" if last else None
    return {"total": total, "warehouse": warehouse, "high": high, "last_sync": last_sync}
