#!/usr/bin/env python3
"""Deal Frame — View Latest Scan Results."""

import json, sys, re, argparse
from pathlib import Path
from datetime import datetime, timezone

HISTORY_FILE = Path("data/history.json")
LOG_FILE = Path("logs/cron.log")

def read_history():
    if not HISTORY_FILE.exists():
        print(f"No history file at {HISTORY_FILE}"); sys.exit(1)
    return json.loads(HISTORY_FILE.read_text())

def format_table(items):
    if not items:
        print("  (none found)")
        return
    hdr = f"{'Item':<50} {'Ref Price':>10} {'Low Sell':>10} {'Discount':>10}"
    sep = "-" * len(hdr)
    print(sep); print(hdr); print(sep)
    for i in items:
        src = f" [{i['source']}]" if "source" in i else ""
        print(f"{i['slug']:<50} {i.get('ref_price',0):>10.2f} {i.get('low_sell',0):>10.2f} {i.get('discount',0):>9.1%}{src}")
    print(sep)

def show_from_log():
    if not LOG_FILE.exists():
        print(f"No log file at {LOG_FILE}"); sys.exit(1)
    content = LOG_FILE.read_text()
    timestamps = list(re.finditer(r"^---\s+(.+?)\s+---$", content, re.MULTILINE))
    if not timestamps:
        # Fallback: look for any line starting with --- and containing a date keyword
        timestamps = list(re.finditer(r"---.*?(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec).*?---", content))
    if not timestamps:
        print(f"No scan entries in log file\nFile exists ({len(content)} bytes), but no timestamp markers found.")
        sys.exit(1)
    ts = timestamps[-1].group(1).strip()
    start = timestamps[-1].end()
    latest = content[start:]
    if not latest.strip():
        print(f"Latest scan at {ts} has no output"); sys.exit(0)
    print(f"\nLatest scan results ({ts})\n")
    print(latest)

def show_from_history(min_discount=0.05):
    history = read_history()
    under, premium = [], []
    now = datetime.now(timezone.utc)
    window_seconds = 86400 * 90

    for slug, records in history.items():
        if not isinstance(records, list): continue
        
        latest = None
        for r in reversed(records):
            rec_ts = datetime.fromisoformat(r.get("ts",""))
            age = (now - rec_ts).total_seconds()
            ref_price = r.get("wa_price") or r.get("ref_price")
            if ref_price is not None and age < window_seconds:
                latest = {"timestamp": r["ts"], "ref_price": ref_price, **r}
                break
        
        if not latest: continue
        sell = latest.get("low_sell")
        ref = latest["ref_price"]
        if not sell or not ref: continue

        disc = (ref - sell) / ref
        entry = {
            "slug": slug,
            "ref_price": ref,
            "low_sell": sell,
            "discount": disc,
            "source": latest.get("source", "history")
        }
        
        if disc >= min_discount: under.append(entry)
        elif disc <= -min_discount: premium.append(entry)

    under.sort(key=lambda x: x["discount"], reverse=True)
    premium.sort(key=lambda x: x["discount"])

    print(f"\nUnderpriced Items (>{min_discount:.0%} below average)")
    format_table(under)
    print(f"\nPremium Items (>{min_discount:.0%} above average)")
    format_table(premium)

def main():
    p = argparse.ArgumentParser(description="View Deal Frame scan results")
    p.add_argument("--rebuild", action="store_true", help="Rebuild from history.json")
    p.add_argument("--log", action="store_true", default=True, help="Show last log entry (default)")
    p.add_argument("--min-discount", type=float, default=0.05, help="Min discount threshold (default: 0.05)")
    args = p.parse_args()
    
    if args.rebuild:
        show_from_history(args.min_discount)
    elif args.log:
        show_from_log()

if __name__ == "__main__":
    main()
