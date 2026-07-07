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

# Timeframe aliases: v1 uses "90days", "48hours" etc - map our names to actual keys
TIMEFRAME_MAP = {"3months": ["90days"], "1month": ["30days"], "2weeks": ["14days"]}
def fetch_stats(slug, timeframe="3months"):
    """Fetch weighted average price from v1 stats API. Tries multiple timeframes."""
    cached = get_cached_stats(slug)
    if cached and "wa_price" in cached:
        return cached["wa_price"]
    # Build list of (api_timeframe,) pairs to try
    tf_candidates = []
    for key in [timeframe] + list(TIMEFRAME_MAP.keys())[1:]:  # original + fallbacks
        if key in TIMEFRAME_MAP:
            tf_candidates.extend(TIMEFRAME_MAP[key])
    for api_tf in set(tf_candidates):
        url = f"{API_V1}/items/{slug}/statistics?timeframe={api_tf}"
        req = Request(url)
        try:
            with urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read())
            payload = data.get("payload", {})
            # Stats are nested under statistics_live or statistics_closed sections
            for section in ["statistics_live", "statistics_closed"]:
                if api_tf in payload.get(section, {}):
                    stats_list = payload[section][api_tf]
                    if stats_list:
                        wa_price = stats_list[-1].get("wa_price")  # last entry is most recent aggregate
                        if wa_price and wa_price > 0:
                            result = {"wa_price": wa_price, "timeframe": f"{section}/{api_tf}"}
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
        # V2 wraps in "data", not "payload" like v1
        payload = data.get("data", {})
        sell_orders = payload.get("sell", [])
        if sell_orders and sell_orders[0].get("platinum"):
            return sell_orders[0]["platinum"]  # cheapest first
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
    print(f"Scanned {total} items | {len(results)} with data")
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
    sep = "=" * 63
    
    print(f"{sep}")
    print("UNDERPRICED (below weighted average)")
    print(sep)
    if underpriced:
        header = f"  {{'Item':<42}} {{'Avg Price':>10}}   {{'Low Sell':>9}}   {{'Discount':>8}}"
        print(header)
        for item in underpriced:
            print(
                f"  {item['slug']:<42} "
                f"{item['wa_price']:>10.2f}   "
                f"{item['sell_price']:>9.2f}   "  
                f"{item['discount']*100:>7.1f}%  "
            )
    else:
        print("  No underpriced items found.")
    if premium:
        print(f"{sep}")
        print("PREMIUM (above weighted average)")
        print(sep)
        header = f"  {{'Item':<42}} {{'Avg Price':>10}}   {{'Low Sell':>9}}   {{'Premium':>8}}"  
        print(header)
        for item in premium[:10]:
            print(
                f"  {item['slug']:<42} "
                f"{item['wa_price']:>10.2f}   "
                f"{item['sell_price']:>9.2f}   "  
                f"{abs(item['discount'])*100:>7.1f}%  "
            )

if __name__ == "__main__":
    main()
