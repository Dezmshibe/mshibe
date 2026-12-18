from flask import Flask, render_template, request
import requests
import re
import time
from datetime import datetime, timedelta

app = Flask(__name__)

# --- SCORING RULES ---
PRIORITY_A = ["website", "cms", "wordpress", "web development", "web design", "web", "hosting", "domain", "content update"]
PRIORITY_B = ["portal", "web application", "booking system", "digital form", "database", "platform", "custom software"]

# Aggressive blacklist to stop hardware, science, and medical false positives
BLACKLIST = [
    "hardware", "appliance", "storage", "sap", "surveillance", "gis", "firewall", 
    "network infrastructure", "erp", "chromatography", "laboratory", "medical", 
    "equipment", "reagent", "chemical", "clinical", "diagnostic", "pharmaceutical",
    "instrument", "analytical", "vaccine", "scientific", "hplc", "hpic"
]

def get_live_tenders():
    """Fetch live data in 30-day chunks to prevent server timeouts."""
    today = datetime.now()
    all_tenders = []
    
    # We will fetch data for the last 7 months (approx 210 days), one month at a time
    for month_offset in range(7):
        # Calculate the start and end dates for this specific month
        chunk_end = today - timedelta(days=month_offset * 30)
        chunk_start = chunk_end - timedelta(days=30)
        
        start_str = chunk_start.strftime("%Y-%m-%d")
        end_str = chunk_end.strftime("%Y-%m-%d")
        
        page = 1
        while True:
            url = f"https://ocds-api.etenders.gov.za/api/OCDSReleases?PageNumber={page}&PageSize=100&dateFrom={start_str}&dateTo={end_str}"
            
            try:
                response = requests.get(url, timeout=30)
                response.raise_for_status()
                data = response.json()
            except Exception as e:
                print(f"⚠️ Failed to fetch {start_str} to {end_str}: {e}")
                break
                
            tenders = data.get("releases", [])
            if not tenders:
                break
                
            all_tenders.extend(tenders)
            print(f"✅ {start_str} to {end_str}: Found {len(tenders)} tenders (Total: {len(all_tenders)})")
            
            if len(tenders) < 100:
                break
            page += 1
            
    print(f"🔍 Scanning {len(all_tenders)} total tenders...")
    matches = []

    for item in all_tenders:
        tender = item.get("tender", {})
        title = tender.get("title", "")
        desc = tender.get("description", "") or ""
        search_text = (title + " " + desc).lower()

        if any(re.search(r"\b" + re.escape(bad) + r"\b", search_text) for bad in BLACKLIST):
            continue

        score = 0
        matched_terms = []
        
        for term in PRIORITY_A:
            if re.search(r"\b" + re.escape(term) + r"\b", search_text):
                score += 8
                matched_terms.append(term.upper())

        for term in PRIORITY_B:
            if re.search(r"\b" + re.escape(term) + r"\b", search_text):
                if term in ["platform", "portal"]:
                    context_words = ["software", "web", "digital", "data", "cloud", "online", "app", "application"]
                    if any(re.search(r"\b" + re.escape(ctx) + r"\b", search_text) for ctx in context_words):
                        score += 5
                        matched_terms.append(term.title() + " (Software)")
                else:
                    score += 5
                    matched_terms.append(term.title())

        if score >= 5:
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
                "score": min(score, 10),
                "title": title,
                "buyer": item.get("buyer", {}).get("name", "Unknown"),
                "closing": closing_str,
                "days_left": days_left,
                "matched_terms": ", ".join(sorted(set(matched_terms))),
                "desc": desc[:250] + ("..." if len(desc) > 250 else ""),
                "link": doc_link,
            })

    matches.sort(key=lambda x: x["score"], reverse=True)
    return matches

@app.route("/")
def index():
    all_matches = get_live_tenders()
    query = request.args.get("q", "").lower().strip()
    
    if query:
        all_matches = [m for m in all_matches if query in m["title"].lower() or query in m["buyer"].lower() or query in m["desc"].lower()]

    stats = {
        "total": len(all_matches),
        "priority_a": sum(1 for m in all_matches if m["score"] >= 8),
        "priority_b": sum(1 for m in all_matches if 5 <= m["score"] < 8),
        "urgent": sum(1 for m in all_matches if m["days_left"] is not None and m["days_left"] <= 7),
    }

    debug_info = f"Fetched {len(all_matches)} live matches from the last 200 days."

    return render_template('index.html', tenders=all_matches, stats=stats, query=query, debug_info=debug_info)

if __name__ == "__main__":
    app.run(debug=True, port=5000)