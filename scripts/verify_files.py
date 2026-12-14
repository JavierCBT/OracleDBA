"""Verify Service Worker assets, PWA manifest icons, catalog consistency, and datasets."""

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
    asset_set = set(assets)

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

    for required_sw_asset in (
        "./data/catalog.json",
        "./data/clusters.json",
        "./assets/js/storage-adapter.js",
        "./assets/js/srs-engine.js",
        "./assets/js/mnemonic-ui.js",
    ):
        if required_sw_asset not in asset_set:
            print(f"  [MISSING IN SW] {required_sw_asset}")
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

    # 3. Check data/catalog.json consistency with data/*.json and sw.js
    catalog_path = ROOT_DIR / "data" / "catalog.json"
    if not catalog_path.exists():
        print("[MISSING] data/catalog.json")
        return 1

    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    exams = catalog.get("exams", [])
    if not isinstance(exams, list) or not exams:
        print("[FAIL] data/catalog.json has empty or invalid 'exams' list")
        return 1

    print(f"\nVerifying Catalog ({len(exams)} exams):")
    seen_ids = set()
    required_keys = (
        "id",
        "title",
        "route",
        "dataPath",
        "questionCount",
        "storageKey",
        "thresholdKey",
        "historyKey",
        "metaKey",
        "docUrlPattern",
    )

    for exam in exams:
        eid = exam.get("id")
        if not eid or eid in seen_ids:
            print(f"  [FAIL] Duplicate or missing exam id: {eid!r}")
            ok = False
            continue
        seen_ids.add(eid)

        for key in required_keys:
            if key not in exam or exam[key] in (None, ""):
                print(f"  [FAIL] {eid}: missing required key '{key}'")
                ok = False

        # Compile docUrlPattern regex
        try:
            re.compile(exam.get("docUrlPattern", ""))
        except re.error as exc:
            print(f"  [FAIL] {eid}: invalid docUrlPattern regex: {exc}")
            ok = False

        # Route & dataPath existence
        route_dir = ROOT_DIR / exam.get("route", "")
        route_index = route_dir / "index.html"
        if not route_index.exists():
            print(f"  [MISSING] {eid}: route index not found at {route_index}")
            ok = False

        resolved_data = (route_dir / exam.get("dataPath", "")).resolve()
        if not resolved_data.exists():
            print(f"  [MISSING] {eid}: dataset not found at {resolved_data}")
            ok = False
            continue

        data = json.loads(resolved_data.read_text(encoding="utf-8"))
        if len(data) != exam.get("questionCount"):
            print(f"  [MISMATCH] {eid}: catalog questionCount={exam.get('questionCount')} != {len(data)}")
            ok = False
        else:
            print(f"  [OK] {eid}: {len(data)} questions, route={exam.get('route')}, metaKey={exam.get('metaKey')}")

        # Ensure sw.js caches route & dataset
        sw_route = f"./{exam.get('route', '').lstrip('./')}"
        sw_data = f"./data/{eid}.json"
        if sw_route not in asset_set or sw_data not in asset_set:
            print(f"  [MISSING IN SW] {eid}: expected {sw_route} and {sw_data} in sw.js STATIC_ASSETS")
            ok = False

    # 4. Validate data/clusters.json and domainWeights in catalog
    clusters_path = ROOT_DIR / "data" / "clusters.json"
    if not clusters_path.exists():
        print("  [MISSING] data/clusters.json")
        ok = False
    else:
        clusters_data = json.loads(clusters_path.read_text(encoding="utf-8"))
        clusters_exams = clusters_data.get("exams") or {}
        for exam in exams:
            eid = exam.get("id")
            if not clusters_exams.get(eid):
                print(f"  [FAIL] data/clusters.json missing clusters for {eid}")
                ok = False
            dw = exam.get("domainWeights")
            if not isinstance(dw, dict) or not dw:
                print(f"  [FAIL] {eid}: missing 'domainWeights' in catalog.json")
                ok = False
            else:
                wsum = sum(float(v) for v in dw.values())
                if abs(wsum - 1.0) > 0.05:
                    print(f"  [FAIL] {eid}: domainWeights sum={wsum:.2f} (expected ~1.0)")
                    ok = False

    # 5. Ensure az-900/az900_questions.json and data/az-900.json stay identical
    az_src = ROOT_DIR / "az-900" / "az900_questions.json"
    az_hub = ROOT_DIR / "data" / "az-900.json"
    if az_src.exists() and az_hub.exists() and az_src.read_bytes() != az_hub.read_bytes():
        print("  [MISMATCH] az-900/az900_questions.json differs from data/az-900.json")
        ok = False

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
