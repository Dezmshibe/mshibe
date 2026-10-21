from flask import Flask, render_template, request
import requests
import re
import time
import os
import json
from datetime import datetime, timedelta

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

def get_api_tenders(start_date, end_date):
    """Fetch ALL pages for a specific date range."""
    all_tenders = []
    page = 1
    max_pages = 10
    
    while page <= max_pages:
        url = f"https://ocds-api.etenders.gov.za/api/OCDSReleases?PageNumber={page}&PageSize=100&dateFrom={start_date}&dateTo={end_date}"
        try:
            response = requests.get(url, timeout=20)
            response.raise_for_status()
            data = response.json()
            tenders = data.get("releases", [])
            
            if not tenders:
                break
                
            all_tenders.extend(tenders)
            print(f"  -> Fetched page {page} ({len(tenders)} tenders)")
            
            if len(tenders) < 100:
                break
            page += 1
            time.sleep(1)
        except Exception as e:
            print(f"  ❌ Error on page {page}: {e}")
            break
            
    return all_tenders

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
                "score": best_match["score"],
                "category": best_match["category"],
                "decision": best_match["decision"],
                "reason": best_match["reason"],
                "title": title,
                "buyer": item.get("buyer", {}).get("name", "Unknown"),
                "closing": closing_str,
                "days_left": days_left,
                "desc": desc[:250] + ("..." if len(desc) > 250 else ""),
                "link": doc_link,
            })

    matches.sort(key=lambda x: x["score"], reverse=True)
    return matches

def get_live_tenders():
    """Fetch data with cache and pagination."""
    cache_file = "tender_cache.json"
    today = datetime.now()
    
    if os.path.exists(cache_file):
        if (today.timestamp() - os.path.getmtime(cache_file)) < 3600:
            print("⚡ Using cached data...")
            with open(cache_file, 'r', encoding='utf-8') as f:
                return process_tenders(json.load(f))

    print("📡 Fetching fresh data from National Treasury...")
    all_tenders = []
    
    for month_offset in range(6):
        chunk_end = today - timedelta(days=month_offset * 30)
        chunk_start = chunk_end - timedelta(days=30)
        
        start_str = chunk_start.strftime("%Y-%m-%d")
        end_str = chunk_end.strftime("%Y-%m-%d")
        
        print(f"📅 Scanning {start_str} to {end_str}...")
        tenders = get_api_tenders(start_str, end_str)
        all_tenders.extend(tenders)

    unique_tenders = {t.get('id'): t for t in all_tenders if t.get('id')}
    all_tenders = list(unique_tenders.values())
    print(f"🗂️ Total unique tenders collected: {len(all_tenders)}")

    if all_tenders:
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(all_tenders, f)
            
    return process_tenders(all_tenders)

@app.route("/")
def index():
    all_matches = get_live_tenders()
    query = request.args.get("q", "").lower().strip()
    
    if query:
        all_matches = [m for m in all_matches if query in m["title"].lower() or query in m["buyer"].lower() or query in m["desc"].lower()]

    stats = {
        "total": len(all_matches),
        "priority_a": sum(1 for m in all_matches if m["score"] >= 9),
        "priority_b": sum(1 for m in all_matches if 5 <= m["score"] < 9),
    }

    debug_info = f"Scanned last 6 months. Found {len(all_matches)} relevant matches."

    return render_template('index.html', tenders=all_matches, stats=stats, query=query, debug_info=debug_info)

if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)