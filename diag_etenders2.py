import requests
from datetime import datetime, timedelta

today = datetime.now().date()
base = "https://ocds-api.etenders.gov.za/api/OCDSReleases"

def probe(label, url):
    try:
        r = requests.get(url, timeout=15)
        print(f"{label:28s} -> {r.status_code}")
    except Exception as e:
        print(f"{label:28s} -> ERROR {e}")

for offset in range(6):
    chunk_end = today - timedelta(days=offset * 30)
    chunk_start = chunk_end - timedelta(days=30)
    probe(
        f"month-{offset} PS=100",
        f"{base}?PageNumber=1&PageSize=100&dateFrom={chunk_start.isoformat()}&dateTo={chunk_end.isoformat()}",
    )
