#!/usr/bin/env python3
"""Local price history tracker for prime components.

Stores per-item snapshots of (timestamp, wa_price, low_sell) so we can
eventually compute moving averages from local data instead of calling v1.

Usage:
    from history import PriceHistory
    h = PriceHistory()          # uses data/history.json by default
    snapshot = h.get_latest("akhjagara_prime_receiver")
    all_data = h.get_series("akhjagara_prime_receiver")
    avg = h.moving_average("akhjagara_prime_receiver", days=90)

"""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import Lock

DATA_DIR = Path(__file__).parent / "data"
HISTORY_FILE = DATA_DIR / "history.json"


class PriceHistory:
    """Thread-safe JSON-backed price history store.

    Data format on disk:
        {
          "akhjagara_prime_receiver": [
            {"ts": "2026-07-06T23:58:00Z", "wa_price": 12.84, "low_sell": 10.00},
            ...
          ],
          ...
        }
    """

    def __init__(self, path=None):
        self._path = Path(path) if path else HISTORY_FILE
        self._lock = Lock()
        self._data = self._load()

    # ---- persistence ----

    def _load(self) -> dict:
        if not self._path.exists():
            return {}
        with open(self._path, "r") as f:
            return json.load(f)

    def save(self):
        """Flush current in-memory data to disk."""
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with self._lock:
            with open(self._path, "w") as f:
                json.dump(self._data, f, indent=2)

    # ---- recording ----

    def record(self, slug: str, wa_price: float | None, low_sell: float | None):
        """Append one data point. Ignores entries where both values are None."""
        if wa_price is None and low_sell is None:
            return
        with self._lock:
            entry = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "wa_price": wa_price,
                "low_sell": low_sell,
            }
            self._data.setdefault(slug, []).append(entry)

    # ---- queries ----

    def get_latest(self, slug: str):
        """Return the most recent snapshot for *slug*, or None."""
        series = self._data.get(slug, [])
        return series[-1] if series else None

    def get_series(self, slug: str) -> list[dict]:
        """Return all recorded snapshots for *slug* (chronological)."""
        return list(self._data.get(slug, []))

    def moving_average(self, slug: str, days: int = 90):
        """Weighted-average price over the last *days* from local history.

        Uses wa_price if available; falls back to low_sell otherwise.
        Returns None if no data within the window.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        entries = self.get_series(slug)
        values = []
        for e in entries:
            ts = datetime.fromisoformat(e["ts"])
            if ts < cutoff:
                continue
            val = e.get("wa_price") or e.get("low_sell")
            if val is not None and val > 0:
                values.append(val)
        return sum(values) / len(values) if values else None

    def get_items_with_data(self, min_points: int = 2):
        """Return list of slugs that have at least *min_points* recordings."""
        return [s for s, pts in self._data.items() if len(pts) >= min_points]
