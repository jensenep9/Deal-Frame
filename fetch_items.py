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


def filter_prime_components(items: list[dict]) -> list[dict]:
    """Filter for prime components only (exclude sets, mods, etc.)."""
    result = []

    for item in items:
        tags = set(item.get("tags", []))

        # Must be tagged as prime AND component
        if "prime" not in tags or "component" not in tags:
            continue

        # Skip sets (bundles)
        if "set" in tags:
            continue

        result.append({
            "id": item["id"],
            "slug": item["slug"],
            "name": item.get("i18n", {}).get("en", {}).get("name", ""),
            "tags": [t for t in sorted(tags) if t not in {"prime"}],  # Prime implied
        })

    print(f"Filtered to {len(result)} prime components")
    return result


def save_prime_items(components: list[dict]) -> Path:
    """Save filtered component list to disk."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    with open(PRIME_ITEMS_FILE, "w") as f:
        json.dump({"items": components, "count": len(components)}, f, indent=2)

    print(f"Saved {len(components)} items to {PRIME_ITEMS_FILE}")
    return PRIME_ITEMS_FILE


def main():
    items = fetch_all_items()
    components = filter_prime_components(items)
    save_prime_items(components)

    # Print summary by set name (items in same set share naming pattern)
    print("\n--- Summary ---")
    for item in sorted(components, key=lambda x: (x["name"], x["slug"]))[:10]:
        print(f"  {item['name']:<45} slug={item['slug']}")


if __name__ == "__main__":
    main()
