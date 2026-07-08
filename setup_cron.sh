#!/usr/bin/env bash
# Deal-Frame hourly price scan cronjob setup for Fedora
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CRONJOB="0 * * * * cd ${SCRIPT_DIR} && source venv/bin/activate 2>/dev/null; python3 scan_prices.py >> logs/cron.log 2>&1"

echo "=== Deal-Frame Cron Setup ==="
echo ""

# Ensure log directory exists
mkdir -p "${SCRIPT_DIR}/logs"

# Read existing crontab (if any) into a temp file
TMPFILE=$(mktemp)
crontab -l > "$TMPFILE" 2>/dev/null || true

# Remove any previous deal-frame entries
grep -v "deal.frame.scan_prices.py" "$TMPFILE" > "${TMPFILE}.clean" || true
mv "${TMPFILE}.clean" "$TMPFILE"

# Append new entry
echo "$CRONJOB" >> "$TMPFILE"

# Install the updated crontab
crontab "$TMPFILE"
rm -f "$TMPFILE"

echo "Installed hourly cron job:"
echo "  $CRONJOB"
echo ""
echo "Verify with: crontab -l"
echo "Logs at: ${SCRIPT_DIR}/logs/cron.log"
