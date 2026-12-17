from flask import Flask, render_template, request
import requests
import re
import threading
import time
import os
import json
from datetime import datetime, timedelta
from sources import JsonFileSource, ScoutRailSource


app = Flask(__name__)

# --- MSHIBE FIT SCORING RULES ---
SERVICE_TYPES = [
    {
        "keywords": ["website development", "website redesign", "cms", "wordpress", "web design"],
        "category": "Website Design & CMS",
        "score": 10,
        "decision": "BID",
        "reason": "Direct capability match for MSHIBE GROUP."
    },
    {
        "keywords": ["web application", "application development", "custom software", "booking system"],
        "category": "Web Application",
        "score": 9,
        "decision": "BID",
        "reason": "Strong fit for custom development."
    },
        {
        "keywords": [
            "contact centre", "contact center",
            "call centre", "call center",
            "cloud contact centre", "cloud contact center",
            "contact centre solution", "contact center solution",
            "contact centre services", "contact center services",
            "telephony", "cloud telephony",
            "ivr", "interactive voice response",
            "voice logging", "call recording", "speech analytics",
            "omnichannel", "multi-channel contact", "multichannel contact",
            "bpo", "business process outsourcing",
            "call handling", "call handling solution",
            "customer experience centre", "customer experience center"
        ],
        "category": "BPO / Contact Centre",
        "score": 8,
        "decision": "REVIEW",
        "reason": "BPO/contact-centre opportunity — verify telephony, CRM, cloud and SLA requirements."
    },
    {
        "keywords": ["hosting", "maintenance", "domain"],
        "category": "Hosting & Maintenance",
        "score": 8,
        "decision": "REVIEW",
        "reason": "Strong fit, but verify SLA and server requirements."
    },
    {
        "keywords": ["portal", "digital platform"],
        "category": "Digital Platform",
        "score": 7,
        "decision": "REVIEW",
        "reason": "Likely fit. Needs context check to ensure it's not a hardware/ERP portal."
    },
    {
        "keywords": ["mobile app", "android", "ios"],
        "category": "Mobile App",
        "score": 7,
        "decision": "REVIEW",
        "reason": "Possible fit. Requires mobile dev capability."
    },
    {
        "keywords": ["change management", "specialist", "consultant", "prosci", "ampg"],
        "category": "IT Consulting / Change Management",
        "score": 2,
        "decision": "REJECT",
        "reason": "Requires specialist HR/Change certification, not web development."
    },
    {
        "keywords": ["sap", "erp"],
        "category": "Enterprise ERP",
        "score": 0,
        "decision": "REJECT",
        "reason": "Outside MSHIBE capability."
    },
    {
        "keywords": ["network", "firewall", "surveillance", "hardware", "medical", "laboratory", "chromatography", "hpic", "hplc"],
        "category": "Hardware / Scientific",
        "score": 0,
        "decision": "REJECT",
                "reason": "Hardware, infrastructure, or medical equipment."
    }
]

# --- EXTERNAL OPPORTUNITY SCORING (grants / accelerators / loans) ---
OPPORTUNITY_SCORING = {
    "grant":       {"score": 6, "decision": "REVIEW", "category": "Grant",
                    "reason": "Grant funding — verify eligibility and alignment."},
    "accelerator": {"score": 7, "decision": "REVIEW", "category": "Accelerator",
                    "reason": "Accelerator programme — verify cohort and eligibility."},
    "loan":        {"score": 5, "decision": "REVIEW", "category": "Loan / Finance",
                    "reason": "Loan financing — verify terms and repayment capacity."},
}

def score_external(items):
    """Attach score/decision/category/reason to non-eTenders opportunities."""
    out = []
    for it in items:
        rule = OPPORTUNITY_SCORING.get(it.get("type"), {
            "score": 5, "decision": "REVIEW",
            "category": it.get("type", "Opportunity").title(),
            "reason": "",
        })
        it.update(rule)
        out.append(it)
    return out

def get_external_opportunities():
    """Run all registered external sources and score the results."""
    sources = [
        ScoutRailSource(),
        JsonFileSource("grants",       "grant",       "grants.json"),
        JsonFileSource("accelerators", "accelerator", "accelerators.json"),
        JsonFileSource("loans",        "loan",        "loans.json"),
    ]
    results = []
    for s in sources:
        try:
            results.extend(s.fetch())
        except Exception as e:
            print(f"⚠️ Source {s.name} failed: {e}")
    return score_external(results)




def _fetch_range(s, e, page_size=100, depth=0):
    """Recursively fetch a date range, falling back to smaller pages / windows."""
    results = []
    page = 1
    while True:
        url = (
            "https://ocds-api.etenders.gov.za/api/OCDSReleases"
            f"?PageNumber={page}&PageSize={page_size}"
            f"&dateFrom={s}&dateTo={e}"
        )
        data = _get_json(url)

        if data is None:
            # Page failed at this size.
            if page_size > 1:
                # Retry the whole range with a 10× smaller page size.
                return _fetch_range(s, e, max(1, page_size // 10), depth)
            else:
                # PS=1: this single record is bad. Skip it and continue.
                print(f"  ⚠️ Skipping bad record: {s}..{e} page {page}")
                page += 1
                continue

        tenders = data.get("releases", [])
        results.extend(tenders)

        if len(tenders) < page_size:
            break
        page += 1
        time.sleep(0.2)

    if not results and depth < 3 and s != e:
        # Everything failed even at PS=1 — split the date window and recurse.
        d1 = datetime.strptime(s, "%Y-%m-%d")
        d2 = datetime.strptime(e, "%Y-%m-%d")
        mid = d1 + (d2 - d1) / 2
        if mid > d1 and mid < d2:
            left = _fetch_range(s, mid.strftime("%Y-%m-%d"), 100, depth + 1)
            right = _fetch_range(mid.strftime("%Y-%m-%d"), e, 100, depth + 1)
            return left + right
    return results

def _get_json(url, timeout=8):
    try:
        r = requests.get(url, timeout=timeout)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None

_ETENDERS_FETCH_LOCK = threading.Lock()
def get_api_tenders(start_date, end_date):
    """
    Bounded fetch: tries PS=100, then PS=10, then PS=1 for a small number
    of pages only. Never walks hundreds of single-record pages.
    """
    print(f"  -> Fetching {start_date} to {end_date}")
    base = "https://ocds-api.etenders.gov.za/api/OCDSReleases"
    results = []

    for page_size, max_pages in ((100, 5), (10, 5), (1, 10)):
        page = 1
        while page <= max_pages:
            url = (
                f"{base}?PageNumber={page}&PageSize={page_size}"
                f"&dateFrom={start_date}&dateTo={end_date}"
            )
            data = _get_json(url)
            if data is None:
                print(f"     ⚠️ PS={page_size} page {page} failed — trying smaller page size")
                break  # move to next page_size tier
            tenders = data.get("releases", [])
            results.extend(tenders)
            if len(tenders) < page_size:
                page = max_pages + 1  # done with this tier
                break
            page += 1
            time.sleep(0.1)

        if results:
            # Got something at this tier — no need to fall back further
            break

    print(f"     got {len(results)} tenders")
    return results

def process_tenders(tenders):
    """Apply the MSHIBE FIT scoring engine."""
    matches = []
    today = datetime.now()
    
    for item in tenders:
        tender = item.get("tender", {})
        title = tender.get("title", "")
        desc = tender.get("description", "") or ""
        search_text = (title + " " + desc).lower()
        
        best_match = None
        
        # Find the highest-scoring service type
        for service in SERVICE_TYPES:
            if any(re.search(r"\b" + re.escape(kw) + r"\b", search_text) for kw in service["keywords"]):
                if best_match is None or service["score"] > best_match["score"]:
                    best_match = service
                    
        if best_match:
            closing = tender.get("tenderPeriod", {}).get("endDate", "")
            try:
                closing_dt = datetime.strptime(closing[:10], "%Y-%m-%d")
                if closing_dt.date() < today.date():
                    continue 
                closing_str = closing_dt.strftime("%d %b %Y")
                days_left = (closing_dt.date() - today.date()).days
            except Exception:
                closing_str = "Unknown"
                days_left = None

            docs = tender.get("documents", [])
            doc_link = docs[0].get("url", "") if docs else ""

            matches.append({
                "source":   "etenders",
                "type":     "tender",
                "score":    best_match["score"],
                "category": best_match["category"],
                "decision": best_match["decision"],
                "reason":   best_match["reason"],
                "title":    title,
                "buyer":    item.get("buyer", {}).get("name", "Unknown"),
                "closing":  closing_str,
                "days_left": days_left,
                "desc":     desc[:250] + ("..." if len(desc) > 250 else ""),
                "link":     doc_link,
            })

    matches.sort(key=lambda x: x["score"], reverse=True)
    return matches


# --- eTENDERS SOURCE STATUS (drives nav pill + ticker) ---
ETENDERS_STATUS = {"mode": "empty", "label": "Not fetched yet", "ticker": "Awaiting first fetch"}

_refresh_lock = threading.Lock()
_refresh_in_progress = False


def _scan_etenders():
    """Blocking scan of MONTHS_BACK months. Returns unique raw tenders."""
    today = datetime.now()
    all_tenders = []
    for month_offset in range(MONTHS_BACK):
        chunk_end = today - timedelta(days=month_offset * 30)
        chunk_start = chunk_end - timedelta(days=30)
        start_str = chunk_start.strftime("%Y-%m-%d")
        end_str = chunk_end.strftime("%Y-%m-%d")
        print(f"📅 Scanning {start_str} to {end_str}...")
        tenders = get_api_tenders(start_str, end_str)
        all_tenders.extend(tenders)
    unique_tenders = {t.get('id'): t for t in all_tenders if t.get('id')}
    return list(unique_tenders.values())


def _refresh_cache_async(cache_file):
    global _refresh_in_progress
    try:
        print("📡 Background refresh from National Treasury...")
        all_tenders = _scan_etenders()
        print(f"🗂️ Total unique tenders collected: {len(all_tenders)}")
        if all_tenders:
            tmp = cache_file + ".tmp"
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(all_tenders, f)
            os.replace(tmp, cache_file)  # atomic swap
            ETENDERS_STATUS.update(
                mode="live",
                label="Live Data Connected",
                ticker="Connected to National Treasury API",
            )
        else:
            ETENDERS_STATUS.update(
                mode="fallback",
                label="Cache (API down)",
                ticker="eTenders API unreachable — serving cached tenders",
            )
    except Exception as e:
        print(f"⚠️ Background refresh failed: {e}")
    finally:
        with _refresh_lock:
            _refresh_in_progress = False


def get_live_tenders():
    """Serve cache instantly; refresh eTenders in background when stale."""
    global _refresh_in_progress
    cache_file = "tender_cache.json"
    today = datetime.now()

    if os.path.exists(cache_file):
        age = today.timestamp() - os.path.getmtime(cache_file)

        if age >= 3600:
            # Stale → kick off background refresh, serve stale NOW
            with _refresh_lock:
                if not _refresh_in_progress:
                    _refresh_in_progress = True
                    threading.Thread(
                        target=_refresh_cache_async,
                        args=(cache_file,),
                        daemon=True,
                    ).start()
            ETENDERS_STATUS.update(
                mode="cache",
                label="Cache (refreshing…)",
                ticker="Refreshing eTenders data in background",
            )
        else:
            ETENDERS_STATUS.update(
                mode="cache",
                label="Cache (fresh)",
                ticker="Serving fresh cache — eTenders API not queried",
            )

        with open(cache_file, 'r', encoding='utf-8') as f:
            return process_tenders(json.load(f))

    # No cache (first ever run) — one blocking scan, unavoidable
    print("📡 No cache yet — initial fetch from National Treasury...")
    all_tenders = _scan_etenders()
    print(f"🗂️ Total unique tenders collected: {len(all_tenders)}")

    if all_tenders:
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(all_tenders, f)
        ETENDERS_STATUS.update(
            mode="live",
            label="Live Data Connected",
            ticker="Connected to National Treasury API",
        )
        return process_tenders(all_tenders)

    ETENDERS_STATUS.update(
        mode="empty",
        label="No data — API unreachable",
        ticker="eTenders API unreachable — no cached data",
    )
    return []
@app.route("/")
def index():
    tender_matches = get_live_tenders()
    external_matches = get_external_opportunities()
    full_matches = tender_matches + external_matches

    query = request.args.get("q", "").lower().strip()
    type_filter = (request.args.get("type", "all") or "all").lower().strip()
    closing_filter = (request.args.get("closing", "all") or "all").lower().strip()
    sort = (request.args.get("sort", "score") or "score").lower().strip()

    # 1. Search (q)
    search_matches = full_matches
    if query:
        search_matches = [
            m for m in full_matches
            if query in m.get("title", "").lower()
            or query in m.get("buyer", "").lower()
            or query in m.get("desc", "").lower()
        ]

    # 2. Closing-window filter (applied before facet counts so pill counts
    #    reflect "what's available under the current search + closing window")
    closing_base = search_matches
    if closing_filter in ("7", "30"):
        limit = int(closing_filter)
        closing_base = [
            m for m in closing_base
            if m.get("days_left") is not None and m["days_left"] <= limit
        ]

    # 3. Facet counts for the type pills (search + closing aware, type-agnostic)
    type_counts = {
        "all":         len(closing_base),
        "tender":      sum(1 for m in closing_base if m.get("type") == "tender"
                           and m.get("category") != "BPO / Contact Centre"),
        "grant":       sum(1 for m in closing_base if m.get("type") == "grant"),
        "accelerator": sum(1 for m in closing_base if m.get("type") == "accelerator"),
        "loan":        sum(1 for m in closing_base if m.get("type") == "loan"),
        "bpo":         sum(1 for m in closing_base if m.get("category") == "BPO / Contact Centre"),
    }

    # 4. Type filter
    all_matches = closing_base
    if type_filter == "bpo":
        all_matches = [m for m in all_matches if m.get("category") == "BPO / Contact Centre"]
    elif type_filter == "tender":
        all_matches = [m for m in all_matches if m.get("type") == "tender"
                       and m.get("category") != "BPO / Contact Centre"]
    elif type_filter != "all":
        all_matches = [m for m in all_matches if m.get("type") == type_filter]

    # 5. Sort
    if sort == "closing":
        all_matches.sort(key=lambda x: (
            x.get("days_left") is None,
            x.get("days_left") if x.get("days_left") is not None else 10**9,
        ))
    elif sort == "title":
        all_matches.sort(key=lambda x: x.get("title", "").lower())
    else:
        all_matches.sort(key=lambda x: x.get("score", 0), reverse=True)

    # 6. Stats (reflect the current filtered view)
    stats = {
        "total":        len(all_matches),
        "priority_a":   sum(1 for m in all_matches if m.get("score", 0) >= 9),
        "priority_b":   sum(1 for m in all_matches if 5 <= m.get("score", 0) < 9),
        "grants":       sum(1 for m in all_matches if m.get("type") == "grant"),
        "accelerators": sum(1 for m in all_matches if m.get("type") == "accelerator"),
        "loans":        sum(1 for m in all_matches if m.get("type") == "loan"),
        "bpo":          sum(1 for m in all_matches if m.get("category") == "BPO / Contact Centre"),
    }

    showing = len(all_matches)
    total_available = len(full_matches)
    count_line = (
        f"{showing} opportunities"
        if showing == total_available
        else f"Showing {showing} of {total_available}"
    )

    debug_info = (
        f"eTenders: {len(tender_matches)} · "
        f"External: {len(external_matches)} · "
        f"{count_line}"
    )

    filters_active = bool(query) or type_filter != "all" or closing_filter != "all"

    return render_template(
        "index.html",
        tenders=all_matches,
        stats=stats,
        query=query,
        type_filter=type_filter,
        closing_filter=closing_filter,
        sort=sort,
        type_counts=type_counts,
        filters_active=filters_active,
        debug_info=debug_info,
        source_status=ETENDERS_STATUS,
    )
MONTHS_BACK = 3  # was 6 — halves cold-scan time; older tenders are expired anyway
@app.route("/favicon.ico")
def favicon():
    return app.send_static_file("favicon.ico")
if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)