"""Legacy question extractor from archived monolithic HTML files.

Note: data/1z0-078.json and data/1z0-083.json are now the canonical datasets
with audited explanations, review notes, and mnemonics. Pass --force only if
you intentionally want to re-extract raw questions from archive/*-legacy.html.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

LEGACY_SOURCES = [
    ("archive/1z0-078-legacy.html", "data/1z0-078.json"),
    ("archive/1z0-083-legacy.html", "data/1z0-083.json"),
]


def extract_all(force: bool = False) -> int:
    data_dir = ROOT_DIR / "data"
    data_dir.mkdir(exist_ok=True)

    for src_rel, dst_rel in LEGACY_SOURCES:
        src = ROOT_DIR / src_rel
        dst = ROOT_DIR / dst_rel
        if not src.exists():
            print(f"Error: legacy source not found: {src}", file=sys.stderr)
            return 1
        if dst.exists() and not force:
            print(f"Skipped {dst_rel} (already exists; pass --force to overwrite).")
            continue

        content = src.read_text(encoding="utf-8")
        match = re.search(r"const ALL_QUESTIONS = (\[.*?\]);", content, re.DOTALL)
        if not match:
            print(f"Error extracting questions from {src_rel}", file=sys.stderr)
            return 1

        questions = json.loads(match.group(1))
        dst.write_text(json.dumps(questions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Extracted {len(questions)} questions -> {dst_rel}")

    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extract questions from archived legacy HTML files.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing canonical JSON files in data/.")
    args = parser.parse_args()
    sys.exit(extract_all(force=args.force))
