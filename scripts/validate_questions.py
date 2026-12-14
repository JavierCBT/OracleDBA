"""
Question Dataset Validator for OracleDBA Certification Simulators.
Validates JSON schemas, option/answer consistency, Concept Clusters, and strict
Mnemonic Engine v2 invariants (0% leaks, 100% coverage, lexical/technical rigor).
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from generate_mnemonics import (  # noqa: E402
    BOUNDARY_STOPWORDS,
    CLAUSE_MODIFIERS,
    GENERIC_WORDS,
    is_technical_single_word,
    keyword_matches_text,
)

DATA_DIR = ROOT_DIR / "data"
CLUSTERS_PATH = DATA_DIR / "clusters.json"


def load_clusters() -> Dict[str, Set[str]]:
    if not CLUSTERS_PATH.exists():
        raise FileNotFoundError(f"Missing clusters catalog: {CLUSTERS_PATH}")
    payload = json.loads(CLUSTERS_PATH.read_text(encoding="utf-8"))
    exams = payload.get("exams") or {}
    return {eid: {c["id"] for c in clist} for eid, clist in exams.items()}


def validate_mnemonic_block(
    exam_id: str,
    q: Dict[str, Any],
    valid_cluster_ids: Set[str],
    errors: List[str],
    warnings: List[str],
) -> Dict[str, int]:
    qid = q.get("id")
    m = q.get("mnemonic")
    stats = {"words": 0, "kws": 0, "gt3_token": 0, "has_exclude": 0}

    if not isinstance(m, dict):
        errors.append(f"Q#{qid}: Missing or invalid 'mnemonic' object")
        return stats

    kws = m.get("keywords")
    match_mode = m.get("match_mode", "token")
    triggers = m.get("stem_triggers")
    rule = m.get("rule")
    anchor = m.get("anchor")
    cid = m.get("cluster_id")
    ctitle = m.get("cluster_title")

    if match_mode not in ("token", "exact"):
        errors.append(f"Q#{qid}: Invalid mnemonic.match_mode {match_mode!r}")

    if not isinstance(kws, list) or not kws:
        errors.append(f"Q#{qid}: 'mnemonic.keywords' must be a non-empty list")
        return stats

    if not isinstance(triggers, list) or not triggers:
        errors.append(f"Q#{qid}: 'mnemonic.stem_triggers' must be a non-empty list")
    else:
        qtext = q.get("text", "")
        for trig in triggers:
            if not isinstance(trig, str) or not trig.strip():
                errors.append(f"Q#{qid}: Empty stem_trigger in {triggers}")
            elif trig.lower() not in qtext.lower():
                errors.append(f"Q#{qid}: stem_trigger {trig!r} not found in question stem")

    if not isinstance(rule, str) or not rule.strip():
        errors.append(f"Q#{qid}: 'mnemonic.rule' must be a non-empty string")
    if not isinstance(anchor, str) or not anchor.strip():
        errors.append(f"Q#{qid}: 'mnemonic.anchor' must be a non-empty string")
    if not cid or cid not in valid_cluster_ids:
        errors.append(f"Q#{qid}: Invalid or unknown cluster_id {cid!r}")
    if not isinstance(ctitle, str) or not ctitle.strip():
        errors.append(f"Q#{qid}: Missing cluster_title")

    correct_keys = set(q.get("correct", []))
    options = q.get("options", [])
    correct_opts = [o for o in options if (o.get("letter") or o.get("key")) in correct_keys]
    wrong_opts = [o for o in options if (o.get("letter") or o.get("key")) not in correct_keys]

    # 1. Lexical checks on keywords
    end_blocked = BOUNDARY_STOPWORDS | (CLAUSE_MODIFIERS - {"only"})
    for kw in kws:
        if not isinstance(kw, str) or not kw.strip():
            errors.append(f"Q#{qid}: Empty keyword in {kws}")
            continue
        words = kw.strip().split()
        stats["kws"] += 1
        stats["words"] += len(words)
        if match_mode == "token":
            if len(words) > 3:
                stats["gt3_token"] += 1
                if len(words) > 10:
                    warnings.append(f"Q#{qid}: Long token keyword ({len(words)} words): {kw!r}")
            if len(words) == 1:
                if kw.strip().lower() in GENERIC_WORDS and not is_technical_single_word(kw):
                    errors.append(f"Q#{qid}: Generic standalone 1-word keyword {kw!r}")
            else:
                first_l = words[0].strip(".,;:?!\"'()[]{}").lower()
                last_raw = words[-1].strip(".,;:?!\"'()[]{}")
                last_l = last_raw.lower()
                if first_l in BOUNDARY_STOPWORDS:
                    errors.append(f"Q#{qid}: Keyword {kw!r} starts with stopword {first_l!r}")
                if last_l in end_blocked and not (last_raw.isupper() and len(last_raw) >= 2):
                    errors.append(f"Q#{qid}: Keyword {kw!r} ends with dangling word {last_l!r}")

        # 2. Exclusivity check: 0% leaks in wrong options
        for wo in wrong_opts:
            wkey = wo.get("letter") or wo.get("key")
            if keyword_matches_text(kw, wo.get("text", ""), match_mode):
                errors.append(f"Q#{qid}: Keyword leak {kw!r} ({match_mode}) in wrong option {wkey}")

    # 3. Coverage check: 100% of correct options covered
    for co in correct_opts:
        ckey = co.get("letter") or co.get("key")
        if not any(keyword_matches_text(kw, co.get("text", ""), match_mode) for kw in kws):
            errors.append(f"Q#{qid}: Correct option {ckey} not covered by keywords {kws}")

    # 4. Optional exclude_keywords symmetry check
    excl = m.get("exclude_keywords")
    if excl is not None:
        if not isinstance(excl, list) or not excl:
            errors.append(f"Q#{qid}: 'exclude_keywords' must be a non-empty list when present")
        else:
            stats["has_exclude"] = 1
            for ekw in excl:
                for co in correct_opts:
                    ckey = co.get("letter") or co.get("key")
                    if keyword_matches_text(ekw, co.get("text", ""), match_mode):
                        errors.append(f"Q#{qid}: exclude_keyword {ekw!r} leaked into correct option {ckey}")
            for wo in wrong_opts:
                wkey = wo.get("letter") or wo.get("key")
                if not any(keyword_matches_text(ekw, wo.get("text", ""), match_mode) for ekw in excl):
                    errors.append(f"Q#{qid}: Wrong option {wkey} not covered by exclude_keywords {excl}")
            if sum(len(e.split()) for e in excl) >= sum(len(k.split()) for k in kws):
                errors.append(f"Q#{qid}: exclude_keywords {excl} is not shorter than keywords {kws}")

    return stats


def validate_exam(json_path: Path, valid_cluster_ids: Set[str]) -> bool:
    exam_id = json_path.stem
    print(f"\n==========================================")
    print(f" Validating: {json_path.name}")
    print(f"==========================================")

    if not json_path.exists():
        print(f"ERROR: File not found: {json_path}")
        return False

    try:
        questions = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"ERROR: Invalid JSON file: {exc}")
        return False

    errors: List[str] = []
    warnings: List[str] = []

    ids = [q.get("id") for q in questions]
    if len(ids) != len(set(ids)):
        duplicates = {x for x in ids if ids.count(x) > 1}
        errors.append(f"Duplicate question IDs found: {duplicates}")

    domain_counts: Dict[str, int] = {}
    status_counts: Dict[str, int] = {}
    type_counts: Dict[Any, int] = {}
    agg = {"words": 0, "kws": 0, "gt3_token": 0, "has_exclude": 0}

    for idx, q in enumerate(questions, 1):
        qid = q.get("id", f"index_{idx}")

        domain = q.get("domain")
        if not domain:
            errors.append(f"Q#{qid}: Missing 'domain'")
        else:
            domain_counts[domain] = domain_counts.get(domain, 0) + 1

        status = q.get("review_status", "unreviewed")
        status_counts[status] = status_counts.get(status, 0) + 1

        qtype = q.get("type")
        if qtype not in ("single", "multiple"):
            errors.append(f"Q#{qid}: Invalid type {qtype!r}")
        type_counts[qtype] = type_counts.get(qtype, 0) + 1

        options = q.get("options", [])
        if not options or len(options) < 2:
            errors.append(f"Q#{qid}: Question has fewer than 2 options")

        opt_keys: List[str] = []
        for o in options:
            k = o.get("letter") or o.get("key")
            if not k:
                errors.append(f"Q#{qid}: Option missing letter/key")
            elif k in opt_keys:
                errors.append(f"Q#{qid}: Duplicate option key {k!r}")
            else:
                opt_keys.append(k)

        correct = q.get("correct", [])
        if not correct:
            errors.append(f"Q#{qid}: Missing 'correct' answers")
        else:
            for ans in correct:
                if ans not in opt_keys:
                    errors.append(f"Q#{qid}: Correct answer {ans!r} not found in options {opt_keys}")

        select_count = q.get("select_count", 1)
        if len(correct) != select_count:
            errors.append(f"Q#{qid}: 'select_count' ({select_count}) != len(correct) ({len(correct)})")

        if select_count == 1 and qtype != "single":
            warnings.append(f"Q#{qid}: select_count is 1 but type is {qtype!r}")
        elif select_count > 1 and qtype != "multiple":
            warnings.append(f"Q#{qid}: select_count is {select_count} but type is {qtype!r}")

        if not q.get("explanation"):
            warnings.append(f"Q#{qid}: Missing explanation")

        q_stats = validate_mnemonic_block(exam_id, q, valid_cluster_ids, errors, warnings)
        for k, v in q_stats.items():
            agg[k] += v

    avg_wq = agg["words"] / max(1, len(questions))
    avg_wk = agg["words"] / max(1, agg["kws"])
    gt3_pct = 100.0 * agg["gt3_token"] / max(1, agg["kws"])

    print(f"Total questions: {len(questions)}")
    print(f"Domains: {domain_counts}")
    print(f"Review statuses: {status_counts}")
    print(f"Types: {type_counts}")
    print(
        f"Mnemonic v2 metrics: avg_words/q={avg_wq:.2f} | avg_words/kw={avg_wk:.2f} | "
        f"token>3w={agg['gt3_token']}/{agg['kws']} ({gt3_pct:.1f}%) | exclude_shortcuts={agg['has_exclude']}"
    )

    if warnings:
        print(f"\n[!] Warnings ({len(warnings)}):")
        for w in warnings[:10]:
            print(f"  - {w}")

    if errors:
        print(f"\n[X] Errors ({len(errors)}):")
        for e in errors[:20]:
            print(f"  - {e}")
        return False

    print("\n[OK] All integrity & Mnemonic v2 checks passed successfully!")
    return True


def main() -> int:
    clusters_by_exam = load_clusters()
    success = True
    for exam_id in ("1z0-078", "1z0-083", "az-900"):
        filepath = DATA_DIR / f"{exam_id}.json"
        if not validate_exam(filepath, clusters_by_exam.get(exam_id, set())):
            success = False
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
