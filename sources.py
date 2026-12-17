"""
Pluggable opportunity sources.

Each source returns a list of dicts in a common schema, so app.py can
score and render grants / accelerators / loans the same way it renders
eTenders matches.
"""

import json
import os
import requests
from datetime import datetime


# ---------------------------------------------------------------------------
# Deadline normalisation
# ---------------------------------------------------------------------------
ROLLING_KEYWORDS = {"rolling", "ongoing", "open", "year-round", "annual", "various"}


def _normalise_closing(closing_raw: str, today):
    """
    Return (closing_str, days_left).
    - YYYY-MM-DD in the future → formatted date + days_left
    - YYYY-MM-DD in the past    → (None, None)  → caller skips
    - "Rolling"/"Ongoing" etc.  → ("Rolling", None)
    - empty / unparseable       → ("Rolling", None)
    """
    if not closing_raw:
        return "Rolling", None
    low = str(closing_raw).strip().lower()
    if low in ROLLING_KEYWORDS:
        return "Rolling", None
    try:
        dt = datetime.strptime(closing_raw[:10], "%Y-%m-%d").date()
        if dt < today:
            return None, None
        return dt.strftime("%d %b %Y"), (dt - today).days
    except Exception:
        return "Rolling", None


# ---------------------------------------------------------------------------
# Base class — MUST come before any subclass
# ---------------------------------------------------------------------------
class Source:
    """Base class. Subclasses override fetch()."""

    name = "base"
    type = "unknown"

    def fetch(self, start_date=None, end_date=None):
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Curated JSON source
# ---------------------------------------------------------------------------
class JsonFileSource(Source):
    """
    Reads a curated JSON list of opportunities.

    Expected file shape:
    [
      {"title": "...", "provider": "...", "closing": "YYYY-MM-DD",
       "description": "...", "link": "https://..."},
      ...
    ]
    """

    def __init__(self, name, opp_type, path):
        self.name = name
        self.type = opp_type
        self.path = path

    def fetch(self, start_date=None, end_date=None):
        if not os.path.exists(self.path):
            return []

        with open(self.path, "r", encoding="utf-8") as f:
            items = json.load(f)

        today = datetime.now().date()
        out = []

        for it in items:
            closing_str, days_left = _normalise_closing(it.get("closing", ""), today)

            # Skip only entries with a parsed date in the past.
            if closing_str is None:
                continue

            out.append({
                "source":    self.name,
                "type":      self.type,
                "title":     it.get("title", ""),
                "buyer":     it.get("provider", "Unknown"),
                "closing":   closing_str or "Rolling",
                "days_left": days_left,
                "desc":      (it.get("description", "") or "")[:250],
                "link":      it.get("link", ""),
                "raw":       it,
            })

        return out


# ---------------------------------------------------------------------------
# ScoutRail live source (grants / accelerators / RFPs, market: za)
# ---------------------------------------------------------------------------
SCOUTRAIL_URL = "https://scoutrail.io/api/agent/v1/scout"
SCOUTRAIL_CACHE_FILE = "scoutrail_cache.json"
SCOUTRAIL_CACHE_TTL = 6 * 3600  # 6 hours


class ScoutRailSource(Source):
    name = "scoutrail"
    type = "mixed"
    URL = SCOUTRAIL_URL

    _TYPE_MAP = {
        "grant": "grant",
        "accelerator": "accelerator",
        "loan": "loan",
        "finance": "loan",
        "tender": None,  # tenders come from eTenders — skip
    }

    def _parse(self, data):
        today = datetime.now().date()
        out = []
        for group in data.get("groups") or []:
            for item in group.get("items") or []:
                raw_cls = (item.get("classification") or "").strip().lower()
                if raw_cls == "tender":
                    continue
                opp_type = self._TYPE_MAP.get(raw_cls, "grant")

                deadline = item.get("deadline")
                closing_raw = ""
                if isinstance(deadline, dict):
                    closing_raw = (
                        deadline.get("date") or deadline.get("iso") or deadline.get("value") or ""
                    )
                elif isinstance(deadline, str):
                    closing_raw = deadline

                closing_str, days_left = _normalise_closing(closing_raw, today)

                out.append({
                    "source":    "scoutrail",
                    "type":      opp_type,
                    "title":     item.get("title") or "",
                    "buyer":     item.get("buyer") or "Unknown",
                    "closing":   closing_str or "Rolling",
                    "days_left": days_left,
                    "desc":      (item.get("description") or "")[:250],
                    "link":      ((item.get("links") or {}).get("original")) or "",
                    "raw":       item,
                })
        return out

    def fetch(self, start_date=None, end_date=None):
        # 1) Cache hit — return immediately, no network
        if os.path.exists(SCOUTRAIL_CACHE_FILE):
            age = datetime.now().timestamp() - os.path.getmtime(SCOUTRAIL_CACHE_FILE)
            if age < SCOUTRAIL_CACHE_TTL:
                print("⚡ ScoutRail: using cached response")
                try:
                    with open(SCOUTRAIL_CACHE_FILE, "r", encoding="utf-8") as f:
                        return self._parse(json.load(f))
                except Exception:
                    pass  # corrupt cache → fall through to live fetch

        # 2) Live fetch
        payload = {"business": BUSINESS_DESCRIPTION, "markets": ["za"]}
        headers = {"Content-Type": "application/json"}

        key = (os.environ.get("SCOUTRAIL_API_KEY") or "").strip()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        else:
            print("⚠️ ScoutRail: no SCOUTRAIL_API_KEY — anonymous 2-result sample")

        try:
            r = requests.post(self.URL, json=payload, headers=headers, timeout=15)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            print(f"⚠️ ScoutRail fetch failed: {e}")
            # fall back to stale cache if present
            if os.path.exists(SCOUTRAIL_CACHE_FILE):
                print("⚠️ ScoutRail: using stale cache after failed fetch")
                try:
                    with open(SCOUTRAIL_CACHE_FILE, "r", encoding="utf-8") as f:
                        return self._parse(json.load(f))
                except Exception:
                    pass
            return []

        counts = data.get("counts") or {}
        print(
            f"🛰️ ScoutRail: shown={counts.get('shown')} "
            f"total={counts.get('total')} lockedBriefs={counts.get('lockedBriefs')}"
        )

        try:
            with open(SCOUTRAIL_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass

        return self._parse(data)