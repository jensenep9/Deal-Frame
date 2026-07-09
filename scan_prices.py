#!/usr/bin/env python3
"""Scan prime component prices and find underpriced items.

Strategy:
  1. Use local price history moving average as reference (90d → 30d → 14d)
  2. Compare against current best sell order (v2 API)
  3. Record the result into local history for future scans

Usage:
    python scan_prices.py                    # full scan
    python scan_prices.py --batch 10         # test with first 10 items
    python scan_prices.py --min-discount 0.05
"""
import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from time import sleep
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError

from history import PriceHistory

API_V2 = "https://api.warframe.market/v2"
DATA_DIR = Path(__file__).parent / "data"
PRIME_LIST_FILE = DATA_DIR / "prime_components.json"

HEADERS = {"User-Agent": "Deal-Frame/1.0 (warframe-market scanner)"}


# ---- data loading ----

def load_prime_list():
    """Load the filtered prime item manifest. Warns if list is stale."""
    if not PRIME_LIST_FILE.exists():
        print(f"[!] Prime list not found at {PRIME_LIST_FILE}")
        print("    Run 'python fetch_items.py' first to build it.")
        sys.exit(1)
    with open(PRIME_LIST_FILE, "r") as f:
        data = json.load(f)
    
    # Show breakdown if available (new format)
    breakdown = data.get("breakdown", {})
    updated = data.get("updated_at", "unknown")
    count = len(data["items"])
    type_str = ""
    if breakdown:
        type_str = f" ({breakdown['components']} components, {breakdown['weapons']} weapons, {breakdown['warframes']} warframes)"
    
    print(f"Loaded {count} prime items{type_str}, last updated {updated}")
    return [item["slug"] for item in data["items"]]


# ---- v2 orders (live only) ----

def fetch_best_sell(slug):
    """Fetch the lowest current sell order price from v2 API."""
    url = f"{API_V2}/orders/item/{slug}/top"
    try:
        req = Request(url, headers={"User-Agent": HEADERS["User-Agent"]})
        with urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
        payload = data.get("data", {})
        sell_orders = payload.get("sell", [])
        if sell_orders and sell_orders[0].get("platinum"):
            return sell_orders[0]["platinum"]
    except (HTTPError, URLError):
        pass
    return None


# ---- price reference: local history only ----

def get_price_reference(slug, history: PriceHistory):
    """Return (price, source) tuple from local moving average.

    Tries 90d → 30d → 14d windows. Returns (None, None) if nothing available.
    """
    for d in [90, 30, 14]:
        avg = history.moving_average(slug, days=d)
        if avg is not None:
            return (avg, f"local_{d}d")
    return (None, None)


# ---- main scan loop ----

def scan_prices(slugs, history: PriceHistory, min_discount=0.02, delay=0.34):
    """Scan slugs for underpriced items, recording results to history."""
    results = []
    total = len(slugs)
    no_data = 0
    print(f"Scanning {total} prime components...")
    print("-" * 65)

    for i, slug in enumerate(slugs):
        if i > 0:
            sleep(delay)

        ref_price, source = get_price_reference(slug, history)
        sell_price = fetch_best_sell(slug)

        # Record into local history regardless (builds up over time)
        history.record(slug, wa_price=ref_price, low_sell=sell_price)

        if ref_price is None or sell_price is None:
            no_data += 1
            continue

        discount = (ref_price - sell_price) / ref_price
        results.append({
            "slug": slug,
            "ref_price": ref_price,
            "sell_price": sell_price,
            "discount": discount,
            "source": source,
        })

    # Flush history to disk every 10 items and at the end
    if total > 10:
        print(f"    [saving progress to local history...]")
        history.save()

    print("-" * 65)
    print(f"Scanned {total} | {len(results)} with data | "
          f"{no_data} skipped (no stats/orders)")

    # Filter and sort
    underpriced = sorted(
        [r for r in results if r["discount"] >= min_discount],
        key=lambda x: x["discount"], reverse=True,
    )
    premium = sorted(
        [r for r in results if r["discount"] < 0],
        key=lambda x: x["discount"],
    )

    return underpriced, premium


# ---- output formatting ----

def print_results(underpriced, premium):
    sep = "=" * 65

    # --- Underpriced ---
    print(f"\n{sep}")
    print("UNDERPRICED (below reference price)")
    print(sep)
    if underpriced:
        print(f"  {'Item':<42} {'Ref':>8}   {'LowSell':>7}   {'Discount':>9}  {'Source'}")
        for item in underpriced:
            src = f"{item['source']:<10}" if len(item.get('slug','')) > 35 else item['source']
            print(
                f"  {item['slug']:<42} "
                f"{item['ref_price']:>8.2f}   "
                f"{item['sell_price']:>7.2f}   "
                f"{item['discount']*100:>8.1f}%  "
                f"{src}"
            )
    else:
        print("  (none found)")

    # --- Premium (top 10) ---
    if premium:
        print(f"\n{sep}")
        print("PREMIUM (above reference — top 10)")
        print(sep)
        print(f"  {'Item':<42} {'Ref':>8}   {'LowSell':>7}   {'Premium':>9}")
        for item in premium[:10]:
            print(
                f"  {item['slug']:<42} "
                f"{item['ref_price']:>8.2f}   "
                f"{item['sell_price']:>7.2f}   "
                f"{abs(item['discount'])*100:>8.1f}%"
            )


def main():
    parser = argparse.ArgumentParser(description="Find underpriced prime components")
    parser.add_argument("--min-discount", type=float, default=0.02,
                        help="Minimum discount threshold (default 0.02)")
    parser.add_argument("--batch", type=int, default=None,
                        help="Only scan first N items (for testing)")
    args = parser.parse_args()

    slugs = load_prime_list()
    if args.batch:
        print(f"[test mode] scanning only first {args.batch} items")
        slugs = slugs[:args.batch]

    history = PriceHistory()
    underpriced, premium = scan_prices(slugs, history, min_discount=args.min_discount)

    # Save final batch to disk
    history.save()

    print_results(underpriced, premium)


if __name__ == "__main__":
    main()
