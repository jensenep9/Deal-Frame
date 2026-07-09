#!/usr/bin/env python3
"""Deal Frame — View latest scan results from local history.

Thin wrapper around report.py. Reads data/history.json directly.
No log file parsing needed anymore — everything is in the JSON.
"""

import argparse, sys
from report import show_report


def main():
    p = argparse.ArgumentParser(description="View Deal Frame report from local history")
    p.add_argument("--min-discount", type=float, default=0.02, help="Min discount threshold (default: 0.02)")
    args = p.parse_args()
    show_report(min_discount=args.min_discount)


if __name__ == "__main__":
    main()
