import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
import requests
from storage import upsert_applications

PLANIT_URL = "https://www.planit.org.uk/api/applics/json"
PLANNING_DATA_URL = "https://www.planning.data.gov.uk/entity.json"
USER_AGENT = "UKPlanningIntelligence/0.2 (planning research; respectful public-data collection)"

DEFAULT_AUTHORITIES = [
    "North Northamptonshire", "West Northamptonshire", "Leicester", "Rutland",
    "Blaby", "Charnwood", "Harborough", "Hinckley and Bosworth", "Melton",
    "North West Leicestershire", "Oadby and Wigston",
    "Warwick", "Stratford-on-Avon", "Rugby", "Nuneaton and Bedworth", "North Warwickshire",
    "Birmingham", "Coventry", "Solihull", "Wolverhampton", "Dudley", "Walsall", "Sandwell",
    "Nottingham", "Ashfield", "Bassetlaw", "Broxtowe", "Gedling", "Mansfield", "Newark and Sherwood", "Rushcliffe",
    "Derby", "Amber Valley", "Bolsover", "Chesterfield", "Derbyshire Dales", "Erewash", "High Peak", "North East Derbyshire", "South Derbyshire",
]

KEYWORDS = [
    "warehouse", "distribution centre", "distribution center", "logistics", "storage and distribution",
    "B8", "industrial unit", "fulfilment", "fulfillment", "automated storage", "materials handling",
    "material handling", "conveyor", "shuttle", "robotic", "pallet", "cold store", "cold storage",
]
WAREHOUSE_TERMS = [
    "warehouse", "distribution", "logistics", "storage and distribution",
    "fulfilment", "fulfillment", "cold store", "cold storage", "b8",
]
AUTOMATION_TERMS = [
    "automated", "automation", "robot", "robotic", "conveyor", "shuttle",
    "sorter", "goods-to-person", "goods to person", "material handling", "materials handling",
]
GROCERY_PHARMA_TERMS = [
    "grocery", "supermarket", "food distribution", "pharma",
    "pharmaceutical", "healthcare", "medical supplies",
]


def s(v):
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v).strip()


def first(d, keys):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return ""


def extract_area_sqft(text):
    t = (text or "").lower().replace(",", "")
    patterns = [
        (r"(\d+(?:\.\d+)?)\s*(?:sq\.?\s*ft|sqft|square feet|square foot)", 1),
        (r"(\d+(?:\.\d+)?)\s*(?:sq\.?\s*m|sqm|square metres|square meters)", 10.7639),
    ]
    vals = []
    for pattern, mult in patterns:
        for m in re.findall(pattern, t):
            try:
                vals.append(float(m) * mult)
            except ValueError:
                pass
    return round(max(vals), 1) if vals else None


def score_record(description, area, use_class, applicant):
    text = " ".join([description or "", use_class or "", applicant or ""]).lower()
    score = 0
    if area:
        if area >= 200000:
            score += 25
        elif area >= 100000:
            score += 20
        elif area >= 50000:
            score += 12
    if any(x in text for x in WAREHOUSE_TERMS):
        score += 15
    if "b8" in text or "storage and distribution" in text:
        score += 15
    if any(x in text for x in AUTOMATION_TERMS):
        score += 15
    if any(x in text for x in GROCERY_PHARMA_TERMS):
        score += 15
    if any(x in text for x in ["erection", "construction", "new build", "new building", "development of"]):
        score += 10
    if applicant:
        score += 5
    return min(score, 100)


def normalise(item, source, council_hint=""):
    d = item if isinstance(item, dict) else {}
    desc = s(first(d, ["description", "proposal", "development_description", "name", "title", "details"]))
    council = s(first(d, ["authority", "council", "lpa_name", "local_planning_authority"])) or council_hint
    ref = s(first(d, ["reference", "application_reference", "app_ref", "uid", "id"]))
    address = s(first(d, ["address", "site_address", "location", "address_text", "site"]))
    submitted = s(first(d, ["received", "received_date", "valid_date", "submitted_date", "date_received", "start_date"]))
    status = s(first(d, ["status", "decision", "decision_status"]))
    applicant = s(first(d, ["applicant", "applicant_name", "applicantname"]))
    agent = s(first(d, ["agent", "agent_name", "agentname"]))
    use = s(first(d, ["use_class", "useClass", "class"]))
    url = s(first(d, ["url", "link", "application_url", "source_url", "web_url"]))
    if url.startswith("/"):
        url = "https://www.planit.org.uk" + url
    area = extract_area_sqft(" ".join([desc, address, s(d)]))
    source_id = ref or s(first(d, ["id", "url"])) or str(abs(hash(json.dumps(d, sort_keys=True, default=str))))
    matched = [k for k in KEYWORDS if k.lower() in (desc + " " + s(d)).lower()]
    return {
        "source": source,
        "source_id": source_id,
        "reference": ref,
        "council": council,
        "address": address,
        "postcode": s(first(d, ["postcode", "post_code"])),
        "description": desc,
        "applicant": applicant,
        "agent": agent,
        "status": status,
        "submitted_date": submitted,
        "decision_date": s(first(d, ["decision_date", "decided_date"])),
        "application_type": s(first(d, ["application_type", "type"])),
        "floor_area_sqft": area,
        "use_class": use,
        "source_url": url,
        "tgw_score": score_record(desc, area, use, applicant),
        "matched_keywords": ", ".join(matched),
    }


def get_list_payload(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ("applications", "results", "data", "items", "records"):
            if isinstance(data.get(k), list):
                return data[k]
    return []


def fetch_planit(council, days):
    params = {"auth": council, "recent": int(days)}
    r = requests.get(PLANIT_URL, params=params, headers={"User-Agent": USER_AGENT}, timeout=45)
    r.raise_for_status()
    return get_list_payload(r.json())


def sync_sources(sources, councils, days=30):
    records = []
    errors = []
    for council in councils:
        if "PlanIt" in sources:
            try:
                for item in fetch_planit(council, days):
                    records.append(normalise(item, "PlanIt", council))
            except Exception as e:
                errors.append(f"PlanIt / {council}: {e}")
            time.sleep(0.35)

    if "Planning Data UK" in sources:
        try:
            since = datetime.now(timezone.utc) - timedelta(days=days)
            params = [
                ("dataset", "planning-application"),
                ("start_date_year", str(since.year)),
                ("start_date_month", str(since.month)),
                ("start_date_day", str(since.day)),
                ("start_date_match", "since"),
                ("limit", "100"),
            ]
            offset = 0
            allowed = {c.lower() for c in councils}
            while offset < 10000:
                r = requests.get(
                    PLANNING_DATA_URL,
                    params=params + [("offset", str(offset))],
                    headers={"User-Agent": USER_AGENT},
                    timeout=60,
                )
                r.raise_for_status()
                entities = r.json().get("entities", [])
                if not entities:
                    break
                for e in entities:
                    auth = s(first(e, ["organisation", "local-planning-authority", "authority"]))
                    if auth and any(c in auth.lower() or auth.lower() in c for c in allowed):
                        records.append(normalise(e, "Planning Data UK", auth))
                if len(entities) < 100:
                    break
                offset += 100
                time.sleep(0.3)
        except Exception as e:
            errors.append(f"Planning Data UK: {e}")

    saved = upsert_applications(records)
    return {"fetched": len(records), "saved": saved, "errors": errors}


if __name__ == "__main__":
    lookback = int(os.getenv("LOOKBACK_DAYS", "30"))
    print(f"Starting daily UK planning scrape (lookback={lookback} days, authorities={len(DEFAULT_AUTHORITIES)})...")
    result = sync_sources(["PlanIt", "Planning Data UK"], DEFAULT_AUTHORITIES, days=lookback)
    print(f"Done. Fetched: {result['fetched']} | Saved/Updated: {result['saved']} | Errors: {len(result['errors'])}")
    if result["errors"]:
        print("Sample errors (up to 10):")
        for err in result["errors"][:10]:
            print(" -", err)
