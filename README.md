# Deal-Frame — Warframe Market Underpriced Item Scanner

Scans [Warframe.Market](https://www.warframe.market/) for underpriced Prime components to find profitable trading opportunities.

## Setup (One-Time)

```bash
cd /app/data/projects/deal-frame
python3 -m venv venv
source venv/bin/activate
pip install requests
deactivate
# Run once to build the prime component list:
python3 fetch_items.py
```

## Usage

### Full scan (all ~420 active Prime components):
```bash
python3 scan_prices.py
```

### Test with first N items:
```bash
python3 scan_prices.py --batch 10
```

### Adjust discount threshold (default 2%):
```bash
python3 scan_prices.py --min-discount 0.10  # show only 10%+ discounts
```

## How It Works

**Pricing Strategy:**
1. **Local History** — Uses a moving average from previous scans (`data/history.json`). Tries 90-day, then 30-day, then 14-day windows. As the bot runs daily, this becomes more accurate over time since it's based on actual market data, not API stats.
2. **V1 Stats Fallback** — If there isn't enough local history yet, falls back to Warframe.Market v1 statistics API (cached for 6 hours to reduce rate limits).

**What Gets Scanned:** Only currently active Prime components (blueprints, weapons, carapaces) that are available in the Market. Sets and TennoGen items are filtered out.

**Output:** Items sorted by discount percentage. Anything selling below reference price is listed as UNDERPRICED (buy opportunity). Premium-priced items are also shown for reference.

## Running Daily / Scheduling

The scanner should run once per day to build up local price history and catch new deals.

### Option A: Cron on host machine
Add to crontab (`crontab -e`):
```cron
# Run daily at midnight UTC
0 0 * * * cd /app/data/projects/deal-frame && ./run_daily.sh
```

### Option B: Docker Compose schedule (if using Watchtower/Dockron)
Use a cron-sidecar container or dockprom/dockron to trigger `./run_daily.sh`.

### Option C: Supervisord daemon
If you want continuous monitoring, add this to supervisord config:
```ini
[program:deal-frame-scan]
command=/app/data/projects/deal-frame/venv/bin/python3 /app/data/projects/deal-frame/scan_prices.py --min-discount 0.05
autostart=false
startsecs=0
stopwaitsecs=60
stdout_logfile=/app/data/projects/deal-frame/data/supervisor.log
stderr_logfile=/app/data/projects/deal-frame/data/supervisor_err.log
```

Then trigger manually: `supervisorctl start deal-frame-scan`

### Option D: Manual
Just run `python3 scan_prices.py` whenever you want fresh data.

## Data Files

| File | Purpose |
|------|---------|
| `data/prime_components.json` | Filtered list of active Prime components (updated by `fetch_items.py`) |
| `data/history.json` | Local price history — grows daily, becomes the primary pricing reference over time |
| `data/stats_cache/*.json` | Cached v1 API stats (6-hour TTL) |

## Rate Limiting

- 0.34s delay between v2 API calls (~5 requests/sec limit)
- V1 stats cached for 6 hours per item
- First run may take ~3 minutes to scan all items; subsequent runs with local history are faster

## Authorizing with Warframe.Market API

The script sends a custom User-Agent header (`Deal-Frame/1.0`) as recommended by the v2 API documentation. No API key is required for read-only access at these volumes.
