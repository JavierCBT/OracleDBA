#!/usr/bin/env python3
"""
Standalone HTML Compiler for Microsoft AZ-900 (Azure Fundamentals) Exam Simulator.
Reads normalized questions from az-900/az900_questions.json, validates schema
integrity, and bundles az-900/index.html + shared assets/ + data/ into a single
self-contained az-900/az-900.html that works directly over file:// with 0 errors.
"""

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
DATA_PATH = BASE_DIR / "az900_questions.json"
HUB_DATA_PATH = ROOT_DIR / "data" / "az-900.json"
CATALOG_PATH = ROOT_DIR / "data" / "catalog.json"
CLUSTERS_PATH = ROOT_DIR / "data" / "clusters.json"
TEMPLATE_HTML_PATH = BASE_DIR / "index.html"
OUTPUT_HTML = BASE_DIR / "az-900.html"

CSS_PATH = ROOT_DIR / "assets" / "css" / "simulator.css"
JS_PATHS = [
    ROOT_DIR / "assets" / "js" / "storage-adapter.js",
    ROOT_DIR / "assets" / "js" / "srs-engine.js",
    ROOT_DIR / "assets" / "js" / "mnemonic-ui.js",
    ROOT_DIR / "assets" / "js" / "simulator-core.js",
]

VALID_DOMAINS = {
    "cloud-concepts",
    "architecture-services",
    "management-governance",
}


def validate_questions(questions: List[Dict[str, Any]]) -> None:
    if not isinstance(questions, list) or len(questions) == 0:
        raise ValueError("Question dataset is empty or not a list.")

    seen_ids = set()
    for idx, q in enumerate(questions, 1):
        qid = q.get("id")
        if not isinstance(qid, int) or qid in seen_ids:
            raise ValueError(f"Invalid or duplicate question ID at index {idx}: {qid}")
        seen_ids.add(qid)

        dom = q.get("domain")
        if dom not in VALID_DOMAINS:
            raise ValueError(f"Q#{qid}: Invalid domain {dom!r} (expected one of {sorted(VALID_DOMAINS)})")

        if not (q.get("text") or "").strip():
            raise ValueError(f"Q#{qid}: Empty question text.")

        opts = q.get("options") or []
        if len(opts) < 2:
            raise ValueError(f"Q#{qid}: Fewer than 2 options.")

        opt_keys = []
        for o in opts:
            k = o.get("letter") or o.get("key")
            t = (o.get("text") or "").strip()
            if not k or not t:
                raise ValueError(f"Q#{qid}: Empty option key or text.")
            opt_keys.append(k)

        corr = q.get("correct") or []
        if not corr:
            raise ValueError(f"Q#{qid}: Empty 'correct' list.")
        for c in corr:
            if c not in opt_keys:
                raise ValueError(f"Q#{qid}: Correct key {c!r} not in options {opt_keys}.")

        sc = q.get("select_count", 1)
        if sc != len(corr):
            raise ValueError(f"Q#{qid}: select_count={sc} does not match correct={corr}.")

        if not (q.get("explanation") or "").strip():
            raise ValueError(f"Q#{qid}: Missing explanation.")


def safe_inline_json(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("</", "<\\/")


def safe_inline_js(code: str) -> str:
    return code.replace("</script>", "<\\/script>").replace("</SCRIPT>", "<\\/SCRIPT>")


def compile_html() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Missing dataset file: {DATA_PATH}.")

    questions = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    validate_questions(questions)

    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    clusters_full = json.loads(CLUSTERS_PATH.read_text(encoding="utf-8")) if CLUSTERS_PATH.exists() else {"exams": {}}
    az_clusters = {"version": clusters_full.get("version", "1.0"), "exams": {"az-900": (clusters_full.get("exams") or {}).get("az-900", [])}}

    html = TEMPLATE_HTML_PATH.read_text(encoding="utf-8")
    css = CSS_PATH.read_text(encoding="utf-8")
    bundled_js = "\n\n".join(safe_inline_js(p.read_text(encoding="utf-8")) for p in JS_PATHS)

    # Inline CSS and drop external manifest/icon/stylesheet links for standalone file://
    html = re.sub(r'\s*<link rel="manifest"[^>]*>\r?\n?', "\n", html)
    html = re.sub(r'\s*<link rel="icon"[^>]*>\r?\n?', "\n", html)
    html = re.sub(
        r'<link rel="stylesheet" href="\.\./assets/css/simulator\.css">',
        lambda _: f"<style>\n{css}\n  </style>",
        html,
    )

    # Remove Gist sync button and adapt brand link for standalone file://
    html = re.sub(r'\s*<button type="button" class="gist-sync-status"[^>]*>.*?</button>\r?\n?', "\n", html)
    html = html.replace('<a href="../index.html" class="brand" title="Back to Exam Hub">', '<div class="brand">')
    html = html.replace('</a>\n  </div>\n\n  <div class="stats-bar">', '</div>\n  </div>\n\n  <div class="stats-bar">')
    html = html.replace('&larr; Back to Portal &bull; Enterprise Simulator', 'Standalone Offline Edition')

    embedded_script = (
        "<script>\n"
        f"  window.__EMBEDDED_CATALOG__ = {safe_inline_json(catalog)};\n"
        f"  window.__EMBEDDED_CLUSTERS__ = {safe_inline_json(az_clusters)};\n"
        f"  window.__EMBEDDED_EXAM_DATA__ = {safe_inline_json(questions)};\n"
        "</script>\n"
        f"<script>\n{bundled_js}\n</script>\n"
        "<script>\n"
        "  window.addEventListener('DOMContentLoaded', () => {\n"
        "    OracleApp.initFromCatalog('az-900', '../data/catalog.json');\n"
        "  });\n"
        "</script>\n"
        "</body>"
    )

    html = re.sub(
        r'<script src="\.\./assets/js/storage-adapter\.js"></script>[\s\S]*</body>',
        lambda _: embedded_script,
        html,
    )

    OUTPUT_HTML.write_text(html, encoding="utf-8")
    if HUB_DATA_PATH.parent.exists():
        HUB_DATA_PATH.write_text(json.dumps(questions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Synced hub dataset -> {HUB_DATA_PATH}")

    counts = {
        "cloud-concepts": sum(1 for q in questions if q["domain"] == "cloud-concepts"),
        "architecture-services": sum(1 for q in questions if q["domain"] == "architecture-services"),
        "management-governance": sum(1 for q in questions if q["domain"] == "management-governance"),
    }
    print(f"Compiled {OUTPUT_HTML} ({OUTPUT_HTML.stat().st_size:,} bytes, {len(questions)} questions).")
    print(f"Domain counts: {counts}")


if __name__ == "__main__":
    try:
        compile_html()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
