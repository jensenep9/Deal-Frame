#!/usr/bin/env python3
"""Scan prime component prices and find underpriced items.

Queries historical weighted average (v1) + current best sell order (v2)
for each prime component in the local manifest, then outputs items priced
below their historical average.

Usage:
    python scan_prices.py [--min-discount 0.05]
"""

import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from time import sleep
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError

API_V1 = "https://api.warframe.market/v1"
API_V2 = "https://api.warframe.market/v2"

DATA_DIR = Path(__file__).parent / "data"
STATS_CACHE_DIR = DATA_DIR / "stats_cache"
PRIME_LIST_FILE = DATA_DIR / "prime_components.json"


def load_prime_list():
    """Load the filtered prime component manifest."""
    if not PRIME_LIST_FILE.exists():
        print(f"[!] Prime list not found at {PRIME_LIST_FILE}")
        print("    Run 'python fetch_items.py' first to build it.")
        sys.exit(1)

    with open(PRIME_LIST_FILE, "r") as f:
        data = json.load(f)
    return [item["slug"] for item in data["items"]]


def get_cached_stats(slug, max_age_hours=6):
    """Return cached stats dict if fresh enough, else None."""
    cache_file = STATS_CACHE_DIR / f"{slug}.json"
    if not cache_file.exists():
        return None

    age = datetime.now(timezone.utc) - datetime.fromtimestamp(
        cache_file.stat().st_mtime, tz=timezone.utc
    )
    if age > timedelta(hours=max_age_hours):
        return None

    with open(cache_file, "r") as f:
        return json.load(f)


def save_stats_cache(slug, data):
    """Save stats result to disk cache."""
    STATS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(STATS_CACHE_DIR / f"{slug}.json", "w") as f:
        json.dump(data, f)


def fetch_stats(slug, timeframe="3months"):
    """Fetch weighted average price from v1 stats API. Tries multiple timeframes."""
    cached = get_cached_stats(slug)
    if cached and "wa_price" in cached:
        return cached["wa_price"]

    for tf in [timeframe, "1month", "2weeks"]:
        url = f"{API_V1}/items/{slug}/statistics?timeframe={tf}"
        req = Request(url)
        try:
            with urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read())

            payload = data.get("payload", {})
            stats_key = f"statistics_{tf}" if f"statistics_" in str(payload) else None
            stats_list = payload.get(stats_key, []) if stats_key else []

            # Stats come back as a list; last entry is most recent aggregate
            if stats_list:
                wa_price = stats_list[-1].get("wa_price")
                if wa_price and wa_price > 0:
                    result = {"wa_price": wa_price, "timeframe": tf}
                    save_stats_cache(slug, result)
                    return wa_price
        except (HTTPError, URLError, KeyError):
            continue

    print(f"    [warn] No stats found for {slug}")
    return None


def fetch_best_sell(slug):
    """Fetch the lowest current sell order price from v2 API."""
    url = f"{API_V2}/orders/item/{slug}/top"
    req = Request(url)
    try:
        with urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())

        payload = data.get("payload", {})
        sell_orders = payload.get("sell", [])
        if sell_orders:
            return sell_orders[0].get("platinum")  # cheapest first
    except (HTTPError, URLError):
        pass

    return None


def scan_prices(slugs, min_discount=0.02, delay=0.34):
    """Scan all slugs for underpriced items."""
    results = []
    total = len(slugs)
    errors = 0
    no_data = 0

    print(f"Scanning {total} prime components...")
    print("-" * 60)

    for i, slug in enumerate(slugs):
        if i > 0:
            sleep(delay)

        wa_price = fetch_stats(slug)
        sell_price = fetch_best_sell(slug)

        if wa_price is None or sell_price is None:
            no_data += 1
            continue

        discount = (wa_price - sell_price) / wa_price

        results.append({
            "slug": slug,
            "wa_price": wa_price,
            "sell_price": sell_price,
            "discount": discount,
        })

    print("-" * 60)
    print(f"\nScanned {total} items | {len(results)} with data")
    if no_data > 0:
        print(f"No stats/orders available: {no_data}")

    # Filter and sort by discount (highest first)
    underpriced = [r for r in results if r["discount"] >= min_discount]
    underpriced.sort(key=lambda x: x["discount"], reverse=True)

    premium = [r for r in results if r["discount"] < 0]
    premium.sort(key=lambda x: x["discount"])

    return underpriced, premium


def main():
    parser = argparse.ArgumentParser(description="Find underpriced prime components")
    parser.add_argument(
        "--min-discount", type=float, default=0.02,
        help="Minimum discount threshold (default 0.02 = 2%%)"
    )
    args = parser.parse_args()

    slugs = load_prime_list()
    underpriced, premium = scan_prices(slugs, min_discount=args.min_discount)

    print(f"\n{'=' * 60}")
    print("UNDERPRICED (below weighted average)")
    print("=" * 60)
    if underpriced:
        for item in underpriced:
            print(
                f"  {item['slug']:<38} "
                f"{item['wa_price']:>10.2f}   "
                f"{item['sell_price']:>12.2f}   "
                f"{item['discount']*100:>8.1f}%"
            )
    else:
        print("  No underpriced items found.")

    if premium:
        print(f"\n{'=' * 60}")
        print("PREMIUM (above weighted average)")
        print("=" * 60)
        for item in premium[:10]:
            print(
                f"  {item['slug']:<38} "
                f"{item['wa_price']:>10.2f}   "
                f"{item['sell_price']:>12.2f}   "
                f"{abs(item['discount'])*100:>7.1f}% premium"
            )


if __name__ == "__main__":
    main()
