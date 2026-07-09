#!/usr/bin/env python3
"""Deal Frame — Shared reporting module for underpriced items.

Used by both scan_prices.py (after scanning) and show_latest.py (standalone).
All formatting lives here so output is consistent across entry points.
"""

import json, argparse, sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

HISTORY_FILE = Path(__file__).parent / "data" / "history.json"


def load_history():
    if not HISTORY_FILE.exists():
        print(f"No history file at {HISTORY_FILE}"); sys.exit(1)
    return json.loads(HISTORY_FILE.read_text())


def calc_current_from_history(min_discount=0.02):
    """Calculate current underpriced/premium items from local history.

    Uses the most recent record per item within 90 days. Returns (under, premium).
    """
    history = load_history()
    under, premium = [], []
    now = datetime.now(timezone.utc)
    window = timedelta(days=90)

    for slug, records in history.items():
        if not isinstance(records, list):
            continue

        latest = None
        for r in reversed(records):
            try:
                rec_ts = datetime.fromisoformat(r.get("ts", ""))
            except (ValueError, TypeError):
                continue
            age = now - rec_ts
            ref_price = r.get("wa_price") or r.get("ref_price")
            if ref_price is not None and age < window:
                latest = {**r, "ref_price": ref_price}
                break

        if not latest:
            continue

        sell = latest.get("low_sell")
        ref = latest["ref_price"]
        if not sell or not ref:
            continue

        disc = (ref - sell) / ref
        entry = {
            "slug": slug,
            "ref_price": ref,
            "sell_price": sell,
            "discount": disc,
            "source": latest.get("source", f"local_{window.days}d"),
        }

        if disc >= min_discount:
            under.append(entry)
        elif disc <= -min_discount:
            premium.append(entry)

    under.sort(key=lambda x: x["discount"], reverse=True)
    premium.sort(key=lambda x: x["discount"])
    return under, premium


def print_table(items):
    """Print a formatted table of items."""
    if not items:
        print("  (none found)")
        return

    hdr = f"{'Item':<48} {'Ref Price':>10} {'Low Sell':>10} {'Discount':>10}"
    sep = "-" * len(hdr)
    print(sep)
    print(hdr)
    print(sep)
    for i in items:
        src = f" [{i['source']}]" if "source" in i else ""
        disc_str = f"{i.get('discount', 0):>9.1%}"
        print(f"{i['slug']:<48} {i.get('ref_price', 0):>10.2f} {i.get('sell_price') if 'sell_price' in i else i.get('low_sell', 0):>10.2f} {disc_str}{src}")
    print(sep)


def show_report(min_discount=0.02, limit_premium=10):
    """Full report: underpriced + premium items from local history."""
    under, premium = calc_current_from_history(min_discount=min_discount)

    sep = "=" * 65

    print(f"\n{sep}")
    print("UNDERPRICED (below reference price)")
    print(sep)
    print_table(under)

    if premium:
        print(f"\n{sep}")
        print(f"PREMIUM (above reference — top {limit_premium})")
        print(sep)
        print_table(premium[:limit_premium])


def main():
    p = argparse.ArgumentParser(description="View Deal Frame report from local history")
    p.add_argument("--min-discount", type=float, default=0.02, help="Min discount threshold (default: 0.02)")
    args = p.parse_args()
    show_report(min_discount=args.min_discount)


if __name__ == "__main__":
    main()
