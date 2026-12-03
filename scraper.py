import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
import requests
from storage import upsert_applications

PLANIT_URL = "https://www.planit.org.uk/api/applics/json"
PLANIT_AREAS_URL = "https://www.planit.org.uk/api/areas/json"
PLANNING_DATA_URL = "https://www.planning.data.gov.uk/entity.json"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
MAX_LOOKBACK_DAYS = 1825

FALLBACK_UK_AUTHORITIES = [
    "Amber Valley", "Ashfield", "Bassetlaw", "Blaby", "Bolsover", "Boston", "Broxtowe",
    "Charnwood", "Chesterfield", "Derby", "Derbyshire Dales", "East Lindsey", "Erewash",
    "Gedling", "Harborough", "High Peak", "Hinckley and Bosworth", "Leicester", "Lincoln",
    "Mansfield", "Melton", "Newark and Sherwood", "North East Derbyshire", "North Kesteven",
    "North Northamptonshire", "North West Leicestershire", "Nottingham", "Oadby and Wigston",
    "Rushcliffe", "Rutland", "South Derbyshire", "South Holland", "South Kesteven",
    "West Lindsey", "West Northamptonshire",
    "Birmingham", "Bromsgrove", "Cannock Chase", "Coventry", "Dudley", "East Staffordshire",
    "Herefordshire", "Lichfield", "Malvern Hills", "Newcastle-under-Lyme", "North Warwickshire",
    "Nuneaton and Bedworth", "Redditch", "Rugby", "Sandwell", "Shropshire", "Solihull",
    "South Staffordshire", "Stafford", "Staffordshire Moorlands", "Stoke-on-Trent",
    "Stratford-on-Avon", "Tamworth", "Telford and Wrekin", "Walsall", "Warwick",
    "Wolverhampton", "Worcester", "Wychavon", "Wyre Forest",
    "Babergh", "Basildon", "Bedford", "Braintree", "Breckland", "Brentwood", "Broadland",
    "Broxbourne", "Cambridge", "Castle Point", "Central Bedfordshire", "Chelmsford",
    "Colchester", "Dacorum", "East Cambridgeshire", "East Hertfordshire", "East Suffolk",
    "Epping Forest", "Fenland", "Great Yarmouth", "Harlow", "Hertsmere", "Huntingdonshire",
    "Ipswich", "King's Lynn and West Norfolk", "Luton", "Maldon", "Mid Suffolk",
    "North Hertfordshire", "North Norfolk", "Norwich", "Peterborough", "Rochford",
    "South Cambridgeshire", "South Norfolk", "Southend-on-Sea", "St Albans", "Stevenage",
    "Tendring", "Three Rivers", "Thurrock", "Uttlesford", "Watford", "Welwyn Hatfield",
    "West Suffolk",
    "Barnsley", "Bradford", "Calderdale", "Craven", "Doncaster", "East Riding of Yorkshire",
    "Hambleton", "Harrogate", "Hull", "Kirklees", "Leeds", "North East Lincolnshire",
    "North Lincolnshire", "North Yorkshire", "Richmondshire", "Rotherham", "Ryedale",
    "Scarborough", "Selby", "Sheffield", "Wakefield", "York",
    "Blackburn with Darwen", "Blackpool", "Bolton", "Burnley", "Bury", "Cheshire East",
    "Cheshire West and Chester", "Chorley", "Cumberland", "Fylde", "Halton", "Hyndburn",
    "Knowsley", "Lancaster", "Liverpool", "Manchester", "Oldham", "Pendle", "Preston",
    "Ribble Valley", "Rochdale", "Rossendale", "Salford", "Sefton", "South Ribble",
    "St Helens", "Stockport", "Tameside", "Trafford", "Warrington", "West Lancashire",
    "Westmorland and Furness", "Wigan", "Wirral", "Wyre",
    "County Durham", "Darlington", "Gateshead", "Hartlepool", "Middlesbrough",
    "Newcastle upon Tyne", "North Tyneside", "Northumberland", "Redcar and Cleveland",
    "South Tyneside", "Stockton-on-Tees", "Sunderland",
    "Adur", "Arun", "Ashford", "Basingstoke and Deane", "Bracknell Forest",
    "Brighton and Hove", "Buckinghamshire", "Canterbury", "Cherwell", "Chichester",
    "Crawley", "Dartford", "Dover", "East Hampshire", "Eastbourne", "Eastleigh",
    "Elmbridge", "Epsom and Ewell", "Fareham", "Folkestone and Hythe", "Gosport",
    "Gravesham", "Guildford", "Hart", "Hastings", "Havant", "Horsham", "Isle of Wight",
    "Lewes", "Maidstone", "Medway", "Mid Sussex", "Milton Keynes", "Mole Valley",
    "New Forest", "Oxford", "Portsmouth", "Reading", "Reigate and Banstead", "Rother",
    "Runnymede", "Rushmoor", "Sevenoaks", "Slough", "South Oxfordshire", "Southampton",
    "Spelthorne", "Surrey Heath", "Swale", "Tandridge", "Test Valley", "Thanet",
    "Tonbridge and Malling", "Tunbridge Wells", "Vale of White Horse", "Waverley",
    "Wealden", "West Berkshire", "West Oxfordshire", "Winchester", "Windsor and Maidenhead",
    "Woking", "Wokingham", "Worthing",
    "Bath and North East Somerset", "Bournemouth, Christchurch and Poole", "Bristol",
    "Cheltenham", "Cornwall", "Cotswold", "Dorset", "East Devon", "Exeter",
    "Forest of Dean", "Gloucester", "Isles of Scilly", "Mid Devon", "North Devon",
    "North Somerset", "Plymouth", "Somerset", "South Gloucestershire", "South Hams",
    "Stroud", "Swindon", "Teignbridge", "Tewkesbury", "Torbay", "Torridge",
    "West Devon", "Wiltshire",
    "Barking and Dagenham", "Barnet", "Bexley", "Brent", "Bromley", "Camden",
    "City of London", "Croydon", "Ealing", "Enfield", "Greenwich", "Hackney",
    "Hammersmith and Fulham", "Haringey", "Harrow", "Havering", "Hillingdon",
    "Hounslow", "Islington", "Kensington and Chelsea", "Kingston upon Thames",
    "Lambeth", "Lewisham", "Merton", "Newham", "Old Oak and Park Royal",
    "Redbridge", "Richmond upon Thames", "Southwark", "Sutton", "Tower Hamlets",
    "Waltham Forest", "Wandsworth", "Westminster",
    "Blaenau Gwent", "Bridgend", "Caerphilly", "Cardiff", "Carmarthenshire",
    "Ceredigion", "Conwy", "Denbighshire", "Flintshire", "Gwynedd", "Isle of Anglesey",
    "Merthyr Tydfil", "Monmouthshire", "Neath Port Talbot", "Newport", "Pembrokeshire",
    "Powys", "Rhondda Cynon Taf", "Swansea", "Torfaen", "Vale of Glamorgan", "Wrexham",
    "Aberdeen", "Aberdeenshire", "Angus", "Argyll and Bute", "Clackmannanshire",
    "Dumfries and Galloway", "Dundee", "East Ayrshire", "East Dunbartonshire",
    "East Lothian", "East Renfrewshire", "Edinburgh", "Falkirk", "Fife", "Glasgow",
    "Highland", "Inverclyde", "Midlothian", "Moray", "Na h-Eileanan Siar",
    "North Ayrshire", "North Lanarkshire", "Orkney", "Perth and Kinross",
    "Renfrewshire", "Scottish Borders", "Shetland", "South Ayrshire",
    "South Lanarkshire", "Stirling", "West Dunbartonshire", "West Lothian",
    "Antrim and Newtownabbey", "Ards and North Down", "Armagh City, Banbridge and Craigavon",
    "Belfast", "Causeway Coast and Glens", "Derry City and Strabane",
    "Fermanagh and Omagh", "Lisburn and Castlereagh", "Mid and East Antrim",
    "Mid Ulster", "Newry, Mourne and Down",
]

DEFAULT_AUTHORITIES = FALLBACK_UK_AUTHORITIES

KEYWORDS = [
    "warehouse", "distribution centre", "distribution center", "logistics", "storage and distribution",
    "B8", "industrial unit", "fulfilment", "fulfillment", "automated storage", "materials handling",
    "material handling", "conveyor", "shuttle", "robotic", "pallet", "cold store", "cold storage",
    "as/rs", "high-bay", "high bay", "mezzanine", "sortation", "sorter", "goods-to-person", "amr", "agv",
]

HIGH_INTENT_AUTOMATION_TERMS = [
    "automated storage", "as/rs", "shuttle", "conveyor", "robotic", "robotics",
    "amr", "agv", "fulfilment", "fulfillment", "distribution centre", "distribution center",
    "high-bay", "high bay", "mezzanine", "sortation", "sorter", "goods-to-person", "gtp",
]

CORE_LOGISTICS_TERMS = [
    "warehouse", "logistics", "storage and distribution", "b8",
    "industrial unit", "materials handling", "material handling",
    "pallet", "cold store", "cold storage", "parcel", "depot", "hub",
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

def get_list_payload(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ("applications", "results", "data", "items", "records", "areas", "features"):
            if isinstance(data.get(k), list):
                return data[k]
    return []

def request_headers():
    return {"User-Agent": USER_AGENT, "Accept": "application/json, text/plain, */*"}

def get_all_uk_authorities() -> list[str]:
    names = []
    seen = set()
    page = 1
    page_size = 500
    try:
        while page <= 5:
            r = requests.get(PLANIT_AREAS_URL, params={"pg_sz": page_size, "page": page}, headers=request_headers(), timeout=30)
            r.raise_for_status()
            items = get_list_payload(r.json())
            if not items:
                break
            added = 0
            for item in items:
                if not isinstance(item, dict):
                    continue
                props = item.get("properties") if isinstance(item.get("properties"), dict) else item
                name = s(first(props, ["name", "area_name", "title", "authority"]))
                if name and name.lower() not in seen:
                    seen.add(name.lower())
                    names.append(name)
                    added += 1
            if len(items) < page_size or added == 0:
                break
            page += 1
    except Exception as exc:
        print(f"[scraper] Warning fetching PlanIt areas directory: {exc}")
    return sorted(names) if len(names) >= 100 else list(FALLBACK_UK_AUTHORITIES)

def extract_area_sqft(text):
    t = (text or "").lower().replace(",", "")
    patterns = [
        (r"(\d+(?:\.\d+)?)\s*(?:sq\.?\s*ft|sqft|square feet|square foot)", 1),
        (r"(\d+(?:\.\d+)?)\s*(?:sq\.?\s*m|sqm|square metres|square meters|m2|m²)", 10.7639),
    ]
    vals = []
    for pattern, mult in patterns:
        for m in re.findall(pattern, t):
            try:
                vals.append(float(m) * mult)
            except ValueError:
                pass
    return round(max(vals), 1) if vals else None

def calculate_tgw_score(text: str, area_sqft) -> int:
    t = (text or "").lower()
    score = 0
    if any(term in t for term in HIGH_INTENT_AUTOMATION_TERMS):
        score += 40
    elif any(term in t for term in CORE_LOGISTICS_TERMS):
        score += 25
    all_terms = HIGH_INTENT_AUTOMATION_TERMS + CORE_LOGISTICS_TERMS
    term_hits = sum(1 for term in all_terms if term in t)
    score += min(term_hits * 5, 20)
    if area_sqft is not None and area_sqft != "":
        try:
            sqft = float(area_sqft)
            if sqft > 0:
                if sqft >= 200000:
                    score += 30
                elif sqft >= 100000:
                    score += 22
                elif sqft >= 50000:
                    score += 15
                else:
                    score += 8
        except (TypeError, ValueError):
            pass
    if any(w in t for w in ["new build", "erection of", "construction of", "extension", "fit-out", "fit out", "change of use"]):
        score += 10
    return min(int(score), 100)

def normalise(item, source, council_hint=""):
    raw = item if isinstance(item, dict) else {}
    d = dict(raw)
    if isinstance(raw.get("other_fields"), dict):
        for k, v in raw["other_fields"].items():
            if k not in d or d[k] in (None, ""):
                d[k] = v
    desc = s(first(d, ["description", "proposal", "development_description", "name", "title", "details"]))
    council = s(first(d, ["area_name", "authority", "council", "lpa_name", "local_planning_authority"])) or council_hint
    ref = s(first(d, ["reference", "application_reference", "app_ref", "uid", "name", "id"]))
    address = s(first(d, ["address", "site_address", "location", "address_text", "site"]))
    submitted = s(first(d, ["start_date", "received", "received_date", "valid_date", "submitted_date", "date_received"]))
    status = s(first(d, ["status", "app_state", "decision", "decision_status"]))
    applicant = s(first(d, ["applicant", "applicant_name", "applicantname", "organisation-entity"]))
    agent = s(first(d, ["agent", "agent_name", "agentname"]))
    use = s(first(d, ["use_class", "useClass", "class"]))
    url = s(first(d, ["link", "url", "application_url", "source_url", "web_url"]))
    if url.startswith("/"):
        url = "https://www.planit.org.uk" + url
    full_text = " ".join([desc, address, use, s(d)])
    area = extract_area_sqft(full_text)
    source_id = ref or s(first(d, ["uid", "id", "url"])) or str(abs(hash(json.dumps(raw, sort_keys=True, default=str))))
    matched = [k for k in KEYWORDS if k.lower() in full_text.lower()]
    score = calculate_tgw_score(full_text, area)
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
        "decision_date": s(first(d, ["decided_date", "decision_date"])),
        "application_type": s(first(d, ["application_type", "app_type", "type"])),
        "floor_area_sqft": area,
        "use_class": use,
        "source_url": url,
        "tgw_score": score,
        "matched_keywords": ", ".join(matched),
    }

def fetch_planit(council, days, max_pages=40):
    days = min(max(int(days), 1), MAX_LOOKBACK_DAYS)
    end_dt = datetime.now(timezone.utc).date()
    start_dt = end_dt - timedelta(days=days)
    all_items = []
    seen_uids = set()
    page = 1
    page_size = 100
    while page <= max_pages:
        params = {"auth": council, "start_date": start_dt.isoformat(), "end_date": end_dt.isoformat(), "pg_sz": page_size, "page": page}
        r = requests.get(PLANIT_URL, params=params, headers=request_headers(), timeout=45)
        r.raise_for_status()
        payload = r.json()
        if isinstance(payload, dict) and payload.get("error"):
            raise RuntimeError(f"PlanIt API error for '{council}': {payload['error']}")
        batch = get_list_payload(payload)
        if not batch:
            break
        new_in_batch = 0
        for item in batch:
            uid = s(first(item, ["uid", "reference", "application_reference", "name", "id"])) if isinstance(item, dict) else str(item)
            if uid and uid in seen_uids:
                continue
            if uid:
                seen_uids.add(uid)
            all_items.append(item)
            new_in_batch += 1
        if len(batch) < page_size or new_in_batch == 0:
            break
        page += 1
        time.sleep(0.15)
    return all_items

def sync_sources(sources, councils, days=30, verbose=False):
    days = min(max(int(days), 1), MAX_LOOKBACK_DAYS)
    records = []
    errors = []
    if not councils or (len(councils) == 1 and councils[0].strip().upper() == "ALL"):
        councils = get_all_uk_authorities()
    is_nationwide = len(councils) >= 250
    max_pages = 20 if (is_nationwide and days > 90) else 40
    pause_sec = 0.15 if len(councils) > 80 else 0.3
    for idx, council in enumerate(councils, start=1):
        if "PlanIt" in sources:
            try:
                items = fetch_planit(council, days, max_pages=max_pages)
                for item in items:
                    records.append(normalise(item, "PlanIt", council))
                if verbose:
                    print(f"[PlanIt] {council}: {len(items)} records")
            except Exception as e:
                msg = f"PlanIt / {council}: {e}"
                errors.append(msg)
                print(f"[ERROR] {msg}")
            time.sleep(pause_sec)
        if verbose and idx % 25 == 0:
            print(f"Progress: {idx}/{len(councils)} authorities queried ({len(records):,} records so far)...")
    if "Planning Data UK" in sources:
        try:
            since = datetime.now(timezone.utc) - timedelta(days=days)
            params = [("dataset", "planning-application"), ("start_date_year", str(since.year)), ("start_date_month", str(since.month)), ("start_date_day", str(since.day)), ("start_date_match", "since"), ("limit", "100")]
            offset = 0
            allowed = {c.lower() for c in councils}
            max_offset = 50000 if days > 365 else 15000
            while offset < max_offset:
                r = requests.get(PLANNING_DATA_URL, params=params + [("offset", str(offset))], headers=request_headers(), timeout=60)
                r.raise_for_status()
                entities = r.json().get("entities", [])
                if not entities:
                    break
                for e in entities:
                    auth = s(first(e, ["organisation", "local-planning-authority", "authority"]))
                    if is_nationwide or (auth and any(c in auth.lower() or auth.lower() in c for c in allowed)):
                        records.append(normalise(e, "Planning Data UK", auth))
                if len(entities) < 100:
                    break
                offset += 100
                time.sleep(0.2)
        except Exception as e:
            msg = f"Planning Data UK: {e}"
            errors.append(msg)
            print(f"[ERROR] {msg}")
    saved = upsert_applications(records)
    return {"fetched": len(records), "saved": saved, "errors": errors, "authorities_queried": len(councils)}

if __name__ == "__main__":
    raw_days = int(os.getenv("LOOKBACK_DAYS", "30"))
    lookback = min(max(raw_days, 1), MAX_LOOKBACK_DAYS)
    all_auths = get_all_uk_authorities()
    print(f"Starting nationwide UK planning scrape (lookback={lookback} days, authorities={len(all_auths)})...")
    result = sync_sources(["PlanIt", "Planning Data UK"], all_auths, days=lookback, verbose=True)
    print(f"Done. Authorities: {result['authorities_queried']} | Fetched: {result['fetched']} | Saved/Updated: {result['saved']} | Errors: {len(result['errors'])}")
    if result["errors"]:
        print("All errors:")
        for err in result["errors"]:
            print(" -", err)
