"""Unit and dataset regression tests for Mnemonic Engine v2."""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from generate_mnemonics import (  # noqa: E402
    detect_match_mode,
    is_technical_single_word,
    is_valid_phrase,
    keyword_matches_text,
    solve_exclusive_cover,
)

DATA_DIR = ROOT_DIR / "data"


def test_set_cover_compression() -> None:
    correct_opts = [
        {"letter": "A", "text": "Use srvctl add service to register the workload."},
        {"letter": "B", "text": "Run srvctl start service to bring the workload online."},
    ]
    wrong_opts = [
        {"letter": "C", "text": "Edit tnsnames.ora manually without cluster registration."},
        {"letter": "D", "text": "Use lsnrctl reload on every node individually."},
    ]
    kws = solve_exclusive_cover(correct_opts, wrong_opts, "token")
    assert kws == ["srvctl"], f"Expected single shared keyword ['srvctl'], got {kws}"


def test_exact_match_mode_for_numeric_and_short_literals() -> None:
    opts_num = [
        {"letter": "A", "text": "1, 2, 4, 5"},
        {"letter": "B", "text": "2, 4, 5, 6"},
        {"letter": "C", "text": "2, 4, 5"},
    ]
    assert detect_match_mode(opts_num, {"C"}) == "exact"
    assert keyword_matches_text("2, 4, 5", "2, 4, 5", "exact") is True
    assert keyword_matches_text("2, 4, 5", "1, 2, 4, 5", "exact") is False
    assert keyword_matches_text("2, 4, 5", "2, 4, 5, 6", "exact") is False

    opts_one = [
        {"letter": "A", "text": "One per availability zone"},
        {"letter": "B", "text": "One"},
    ]
    assert detect_match_mode(opts_one, {"B"}) == "exact"
    assert keyword_matches_text("One", "One", "exact") is True
    assert keyword_matches_text("One", "One per availability zone", "exact") is False


def test_lexical_hygiene_rejects_stopwords_and_dangling_fragments() -> None:
    assert is_technical_single_word("oclumon") is True
    assert is_technical_single_word("DB_CACHE_SIZE") is True
    assert is_technical_single_word("database") is False
    assert is_technical_single_word("only") is False
    assert is_valid_phrase(["the", "OCR"], "token") is False
    assert is_valid_phrase(["PDBs", "can"], "token") is False
    assert is_valid_phrase(["Provision", "resources", "and"], "token") is False
    assert is_valid_phrase(["Row", "Movement"], "token") is True
    assert is_valid_phrase(["log", "file", "only"], "token") is True


def test_exclude_shortcut_beats_long_positive_set() -> None:
    # 4 correct options vs 1 wrong option -> inverse cover needs just 1 word
    correct_opts = [
        {"letter": "A", "text": "Enables online rebalance across disks"},
        {"letter": "B", "text": "Enables remote client failover"},
        {"letter": "C", "text": "Enables ADVM dynamic volume snapshots"},
        {"letter": "D", "text": "Enables ACFS encrypted file systems"},
    ]
    wrong_opts = [
        {"letter": "E", "text": "Requires disabling Clusterware before rebalance"},
    ]
    pos = solve_exclusive_cover(correct_opts, wrong_opts, "token")
    excl = solve_exclusive_cover(wrong_opts, correct_opts, "token")
    assert len(pos) == 4
    assert len(excl) == 1 and excl[0] == "Clusterware"
    assert sum(len(e.split()) for e in excl) < sum(len(k.split()) for k in pos)


def test_real_datasets_meet_compression_and_zero_leak_targets() -> None:
    targets = {
        "1z0-078": 4.8,
        "1z0-083": 4.5,
        "az-900": 2.5,
    }
    clusters = json.loads((DATA_DIR / "clusters.json").read_text(encoding="utf-8"))["exams"]

    for exam_id, max_avg_words in targets.items():
        qs = json.loads((DATA_DIR / f"{exam_id}.json").read_text(encoding="utf-8"))
        valid_cids = {c["id"] for c in clusters[exam_id]}
        total_words = 0

        for q in qs:
            m = q["mnemonic"]
            kws = m["keywords"]
            mm = m["match_mode"]
            assert kws, f"{exam_id} Q#{q['id']} empty keywords"
            assert m["cluster_id"] in valid_cids, f"{exam_id} Q#{q['id']} invalid cluster"
            assert m["stem_triggers"], f"{exam_id} Q#{q['id']} missing stem_triggers"
            for trig in m["stem_triggers"]:
                assert trig.lower() in q["text"].lower(), f"{exam_id} Q#{q['id']} missing trigger {trig!r}"

            ckeys = set(q["correct"])
            copts = [o for o in q["options"] if (o.get("letter") or o.get("key")) in ckeys]
            wopts = [o for o in q["options"] if (o.get("letter") or o.get("key")) not in ckeys]

            for kw in kws:
                for wo in wopts:
                    assert not keyword_matches_text(kw, wo["text"], mm), (
                        f"{exam_id} Q#{q['id']} leak {kw!r} in wrong {wo}"
                    )
            for co in copts:
                assert any(keyword_matches_text(kw, co["text"], mm) for kw in kws), (
                    f"{exam_id} Q#{q['id']} uncovered {co}"
                )

            if "exclude_keywords" in m:
                excl = m["exclude_keywords"]
                assert excl
                for ekw in excl:
                    for co in copts:
                        assert not keyword_matches_text(ekw, co["text"], mm)
                for wo in wopts:
                    assert any(keyword_matches_text(ekw, wo["text"], mm) for ekw in excl)
                assert sum(len(e.split()) for e in excl) < sum(len(k.split()) for k in kws)

            total_words += sum(len(k.split()) for k in kws)

        avg = total_words / len(qs)
        assert avg <= max_avg_words, f"{exam_id} avg_words/q={avg:.2f} exceeded {max_avg_words}"


def main() -> None:
    test_set_cover_compression()
    test_exact_match_mode_for_numeric_and_short_literals()
    test_lexical_hygiene_rejects_stopwords_and_dangling_fragments()
    test_exclude_shortcut_beats_long_positive_set()
    test_real_datasets_meet_compression_and_zero_leak_targets()
    print("[PASS] All Mnemonic Engine v2 unit and dataset tests passed!")


if __name__ == "__main__":
    main()
