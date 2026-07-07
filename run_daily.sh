#!/usr/bin/env bash
# run_daily.sh — Run a full price scan (meant to be called by cron/supervisor)
set -euo pipefail
cd "$(dirname "$0")"

echo "[$(date -u +%Y-%m-%dT%H:%M)] Starting daily scan..." >> data/cron.log 2>&1
venv/bin/python3 scan_prices.py --min-discount 0.05 >> data/cron.log 2>&1
RESULT=$?
echo "[$(date -u +%Y-%m-%dT%H:%M)] Scan finished (exit $RESULT)." >> data/cron.log 2>&1

# If new underpriced items found, save a summary
if grep -q "UNDERPRICED" data/cron.log; then
    tail -50 data/cron.log | head -20 > data/latest_deals.txt 2>/dev/null || true
fi

exit $RESULT
