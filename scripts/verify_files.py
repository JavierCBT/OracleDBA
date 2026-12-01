"""Verify Service Worker assets, PWA manifest icons, and dataset consistency."""

import json
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def main() -> int:
    ok = True

    # 1. Check all static assets listed in sw.js exist
    sw_content = (ROOT_DIR / "sw.js").read_text(encoding="utf-8")
    m = re.search(r"const STATIC_ASSETS = \[(.*?)\];", sw_content, re.DOTALL)
    if not m:
        print("[FAIL] Could not find STATIC_ASSETS in sw.js")
        return 1

    assets = [
        line.strip().strip("',\"")
        for line in m.group(1).splitlines()
        if line.strip() and not line.strip().startswith("//")
    ]

    print("Verifying Service Worker Static Assets:")
    for asset in assets:
        rel = asset[2:] if asset.startswith("./") else asset
        if asset.endswith("/"):
            target = ROOT_DIR / rel / "index.html"
        else:
            target = ROOT_DIR / rel
        exists = target.exists()
        size = target.stat().st_size if exists else 0
        print(f"  [{'OK' if exists else 'MISSING'}] {asset} -> {target.relative_to(ROOT_DIR)} ({size} bytes)")
        if not exists:
            ok = False

    # 2. Check manifest.webmanifest and icon paths
    manifest = json.loads((ROOT_DIR / "manifest.webmanifest").read_text(encoding="utf-8"))
    icons = manifest.get("icons", [])
    print(f"\nManifest valid JSON with {len(icons)} icons.")
    for icon in icons:
        icon_path = ROOT_DIR / icon["src"]
        if not icon_path.exists():
            print(f"  [MISSING] Manifest icon: {icon['src']}")
            ok = False

    # 3. Check data JSONs and portal totals
    index_html = (ROOT_DIR / "index.html").read_text(encoding="utf-8")
    expected_counts = {
        "1z0-078.json": "stats-78-total",
        "1z0-083.json": "stats-83-total",
        "az-900.json": "stats-az900-total",
    }
    for exam, dom_id in expected_counts.items():
        path = ROOT_DIR / "data" / exam
        data = json.loads(path.read_text(encoding="utf-8"))
        print(f"Data {exam}: {len(data)} questions, valid JSON.")
        match = re.search(rf'id="{dom_id}"[^>]*>(\d+)<', index_html)
        if not match or int(match.group(1)) != len(data):
            print(f"  [MISMATCH] index.html #{dom_id} does not match {exam} count ({len(data)})")
            ok = False

    # 4. Ensure az-900/az900_questions.json and data/az-900.json stay identical
    az_src = ROOT_DIR / "az-900" / "az900_questions.json"
    az_hub = ROOT_DIR / "data" / "az-900.json"
    if az_src.exists() and az_src.read_bytes() != az_hub.read_bytes():
        print("  [MISMATCH] az-900/az900_questions.json differs from data/az-900.json")
        ok = False

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
