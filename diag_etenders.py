import requests
from datetime import datetime, timedelta

today = datetime.now().date()
start = (today - timedelta(days=7)).isoformat()
end = today.isoformat()

def probe(label, url):
    try:
        r = requests.get(url, timeout=15)
        print(f"{label:35s} -> {r.status_code}")
    except Exception as e:
        print(f"{label:35s} -> ERROR {e}")

base = "https://ocds-api.etenders.gov.za/api/OCDSReleases"

probe("PS=100 (current)",    f"{base}?PageNumber=1&PageSize=100&dateFrom={start}&dateTo={end}")
probe("PS=10",               f"{base}?PageNumber=1&PageSize=10&dateFrom={start}&dateTo={end}")
probe("PS=1",                f"{base}?PageNumber=1&PageSize=1&dateFrom={start}&dateTo={end}")
probe("no date filter, PS=10", f"{base}?PageNumber=1&PageSize=10")
probe("30-day window, PS=10",  f"{base}?PageNumber=1&PageSize=10&dateFrom={(today-timedelta(days=30)).isoformat()}&dateTo={end}")
