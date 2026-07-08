"""Fetch prime component items from warframe.market v2 API and save filtered list."""

import json
import time
from pathlib import Path

import requests

API_BASE = "https://api.warframe.market"
DATA_DIR = Path(__file__).parent / "data"
PRIME_ITEMS_FILE = DATA_DIR / "prime_components.json"

HEADERS = {"User-Agent": "Deal-Frame/1.0 (warframe-market scanner)"}


def fetch_all_items() -> list[dict]:
    """Fetch all items from v2 API (returns everything in one call)."""
    print("Fetching all items...")
    resp = requests.get(f"{API_BASE}/v2/items", headers=HEADERS, timeout=30)
    resp.raise_for_status()

    data = resp.json()["data"]  # v2 uses "data" key, returns full list
    print(f"Fetched {len(data)} total items")
    return data


def filter_prime_items(items: list[dict]) -> tuple[list[dict], dict]:
    """Filter for prime tradeable items: components, full weapons, and warframes.
    
    Excludes sets (bundles), mods, cosmetics, and other non-tradeables.
    
    Returns:
        Tuple of (filtered_items, breakdown_stats)
    """
    result = []
    stats = {"components": 0, "weapons": 0, "warframes": 0}

    for item in items:
        tags = set(item.get("tags", []))

        # Must be prime
        if "prime" not in tags:
            continue

        # Skip sets (bundles) — price stable relative to component sums
        if "set" in tags:
            continue

        # Accept: components, full weapons, full warframes
        item_type = None
        if "component" in tags:
            item_type = "component"
            stats["components"] += 1
        elif "weapon" in tags:
            # Full weapon (not a component — checked above)
            stats["weapons"] += 1
            item_type = "weapon"
        elif "warframe" in tags:
            # Full warframe (not a component — checked above)
            stats["warframes"] += 1
            item_type = "warframe"

        if item_type is None:
            continue

        result.append({
            "id": item["id"],
            "slug": item["slug"],
            "name": item.get("i18n", {}).get("en", {}).get("name", ""),
            "type": item_type,  # explicit classification for downstream use
            "tags": [t for t in sorted(tags) if t not in {"prime"}],  # Prime implied
        })

    total = len(result)
    print(f"Filtered to {total} prime items ({stats['components']} components, "
          f"{stats['weapons']} weapons, {stats['warframes']} warframes)")
    return result, stats


def save_prime_items(items: list[dict], stats: dict) -> Path:
    """Save filtered prime item list to disk with breakdown metadata."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    payload = {
        "items": items,
        "count": len(items),
        "breakdown": stats,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
    }

    with open(PRIME_ITEMS_FILE, "w") as f:
        json.dump(payload, f, indent=2)

    print(f"Saved {len(items)} items to {PRIME_ITEMS_FILE}")
    return PRIME_ITEMS_FILE


def main():
    all_items = fetch_all_items()
    prime_items, stats = filter_prime_items(all_items)
    save_prime_items(prime_items, stats)

    # Print summary by type
    print("\n--- Sample items ---")
    for itype in ["component", "weapon", "warframe"]:
        samples = [i for i in sorted(prime_items, key=lambda x: x["name"]) if i.get("type") == itype]
        print(f"\n  {itype.upper()}s ({len(samples)} total):")
        for item in samples[:5]:
            print(f"    {item['name']:<40} slug={item['slug']}")


if __name__ == "__main__":
    main()
