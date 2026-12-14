"""End-to-end Playwright test suite for Certification Exam Suite."""

import functools
import http.server
import json
import socketserver
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List

from playwright.sync_api import Dialog, Page, Route, sync_playwright

ROOT_DIR = Path(__file__).resolve().parent.parent


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_test_server() -> tuple[ThreadedTCPServer, str]:
    handler = functools.partial(QuietHandler, directory=str(ROOT_DIR))
    server = ThreadedTCPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"


def attach_error_listeners(page: Page, errors: List[str]) -> None:
    page.on("pageerror", lambda err: errors.append(f"pageerror: {err}"))
    page.on("console", lambda msg: errors.append(f"console.{msg.type}: {msg.text}") if msg.type == "error" else None)


def install_gist_mock(page: Page, state: Dict[str, Any]) -> None:
    def handle_route(route: Route) -> None:
        req = route.request
        url = req.url
        if not url.startswith("https://api.github.com/gists"):
            route.continue_()
            return

        if req.method == "GET":
            state["get_count"] += 1
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({
                    "id": state["gist_id"],
                    "files": {
                        "oracledba_sync.json": {
                            "content": json.dumps(state["payload"])
                        }
                    },
                }),
            )
            return

        if req.method == "PATCH":
            state["patch_count"] += 1
            body = json.loads(req.post_data or "{}")
            file_entry = (body.get("files") or {}).get("oracledba_sync.json")
            if file_entry and "content" in file_entry:
                state["payload"] = json.loads(file_entry["content"])
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"id": state["gist_id"]}),
            )
            return

        if req.method == "POST":
            state["post_count"] += 1
            body = json.loads(req.post_data or "{}")
            file_entry = (body.get("files") or {}).get("oracledba_sync.json")
            if file_entry and "content" in file_entry:
                state["payload"] = json.loads(file_entry["content"])
            route.fulfill(
                status=201,
                content_type="application/json",
                body=json.dumps({"id": state["gist_id"]}),
            )
            return

        route.abort()

    page.route("https://api.github.com/gists**", handle_route)


def load_questions_by_id(exam_id: str) -> Dict[int, Dict[str, Any]]:
    data = json.loads((ROOT_DIR / "data" / f"{exam_id}.json").read_text(encoding="utf-8"))
    return {int(q["id"]): q for q in data}


def pick_wrong_option(q: Dict[str, Any]) -> str:
    correct = set(q["correct"])
    for opt in q["options"]:
        key = opt.get("letter") or opt.get("key")
        if key not in correct:
            return key
    raise AssertionError(f"No wrong option found for Q#{q['id']}")


def test_portal_catalog_and_global_import(browser: Any, base_url: str) -> None:
    context = browser.new_context()
    page = context.new_page()
    errors: List[str] = []
    attach_error_listeners(page, errors)

    gist_state = {
        "gist_id": "mock_gist_1",
        "get_count": 0,
        "patch_count": 0,
        "post_count": 0,
        "payload": {
            "version": "2.0",
            "updatedAt": "2026-12-01T00:00:00.000Z",
            "updatedBy": "dev_pc_portal",
            "exams": {
                "1z0-078": {"stats": {}, "threshold": 3, "resetAt": 0, "thresholdUpdatedAt": 0},
                "1z0-083": {"stats": {}, "threshold": 3, "resetAt": 0, "thresholdUpdatedAt": 0},
                "az-900": {"stats": {}, "threshold": 3, "resetAt": 0, "thresholdUpdatedAt": 0},
            },
        },
    }
    install_gist_mock(page, gist_state)

    page.add_init_script("""
        if (!localStorage.getItem('oracle_dba_device_id')) {
            localStorage.setItem('oracle_dba_gist_token', 'ghp_testtoken');
            localStorage.setItem('oracle_dba_gist_id', 'mock_gist_1');
            localStorage.setItem('oracle_dba_device_id', 'dev_pc_portal');
        }
    """)

    dialogs: List[str] = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.accept()))

    page.goto(f"{base_url}/index.html", wait_until="networkidle")
    page.wait_for_selector("#stats-1z0-078-total")
    assert page.inner_text("#stats-1z0-078-total") == "78"
    assert page.inner_text("#stats-1z0-083-total") == "181"
    assert page.inner_text("#stats-az-900-total") == "647"
    assert page.inner_text("#stats-1z0-078-attempts") == "0"
    assert page.inner_text("#stats-1z0-078-last") == "—"

    old_completed_at = "2026-11-15T10:00:00.000Z"
    backup_payload = {
        "app": "OracleDBA-Suite",
        "version": "2.0",
        "exams": {
            "1z0-078": {
                "stats": {"1": {"streak": 3, "correct": 3, "wrong": 0, "mastered": True}},
                "threshold": "3",
                "examHistory": [
                    {
                        "id": "exam_imported_1",
                        "completedAt": old_completed_at,
                        "scorePct": 85,
                        "correct": 51,
                        "total": 60,
                        "answered": 60,
                        "passed": True,
                        "passingPercent": 65,
                        "durationSeconds": 1200,
                        "timedOut": False,
                        "domainStats": {"rac": {"total": 40, "correct": 35}},
                        "wrongIds": [12],
                    }
                ],
            },
            "az-900": {
                "stats": {"10": {"streak": 3, "correct": 3, "wrong": 0, "mastered": True}},
                "threshold": "3",
            },
        },
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(backup_payload, tmp)
        tmp_path = tmp.name

    try:
        page.set_input_files("#global-import-input", tmp_path)
        page.wait_for_function("document.getElementById('stats-1z0-078-mastered').innerText === '1'")
        assert page.inner_text("#stats-az-900-mastered") == "1"
        assert page.inner_text("#stats-1z0-078-last") == "85%"
        assert page.inner_text("#stats-1z0-078-best") == "85%"
        assert page.inner_text("#stats-1z0-078-attempts") == "1"
        assert any("successfully imported" in m for m in dialogs)

        # historyResetAt must equal minCompletedAt - 1 ms so historical attempts survive merge
        meta = page.evaluate("JSON.parse(localStorage.getItem('oracle_dba_meta_1z0-078'))")
        expected_reset_at = page.evaluate(f"Date.parse('{old_completed_at}') - 1")
        assert meta["historyResetAt"] == expected_reset_at

        page.wait_for_function(
            "document.querySelector('.gist-sync-status').classList.contains('status-synced')",
            timeout=5000,
        )
        assert gist_state["patch_count"] >= 1
        assert gist_state["payload"]["exams"]["1z0-078"]["stats"]["1"]["mastered"] is True
        assert len(gist_state["payload"]["exams"]["1z0-078"]["examHistory"]) == 1
        assert gist_state["payload"]["exams"]["1z0-078"]["examHistory"][0]["id"] == "exam_imported_1"
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    # Importing a legacy backup without examHistory must preserve existing examHistory
    legacy_backup = {
        "app": "OracleDBA-Suite",
        "version": "2.0",
        "exams": {
            "1z0-078": {
                "stats": {"2": {"streak": 3, "correct": 3, "wrong": 0, "mastered": True}},
                "threshold": "3",
            }
        },
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp2:
        json.dump(legacy_backup, tmp2)
        tmp2_path = tmp2.name

    try:
        page.set_input_files("#global-import-input", tmp2_path)
        page.wait_for_function("document.getElementById('stats-1z0-078-attempts').innerText === '1'")
        page.wait_for_timeout(150)
        assert page.inner_text("#stats-1z0-078-last") == "85%"
    finally:
        Path(tmp2_path).unlink(missing_ok=True)

    assert not errors, f"Portal errors: {errors}"
    context.close()


def test_simulators_core_and_history_flows(browser: Any, base_url: str) -> None:
    expected = [
        ("1z0-078", 78, ["A", "B", "F"]),
        ("1z0-083", 181, ["B", "C", "E"]),
        ("az-900", 647, ["B"]),
    ]

    for exam_id, total_count, q1_correct in expected:
        questions_by_id = load_questions_by_id(exam_id)
        context = browser.new_context()
        page = context.new_page()
        errors: List[str] = []
        attach_error_listeners(page, errors)

        confirm_mode = {"action": "accept", "calls": 0}

        def on_dialog(d: Dialog, cm: Dict[str, Any] = confirm_mode) -> None:
            if d.type == "confirm":
                cm["calls"] += 1
                if cm["action"] == "dismiss":
                    d.dismiss()
                    return
            d.accept()

        page.on("dialog", on_dialog)

        page.goto(f"{base_url}/{exam_id}/", wait_until="networkidle")
        page.wait_for_function(f"document.getElementById('stat-total').innerText === '{total_count}'")
        assert page.inner_text("#stat-active") == str(total_count)
        assert page.inner_text("#history-count") == "0"

        # Verify Q1 answer and check immediate streak-indicator update
        page.select_option("#threshold-select", "1")
        for letter in q1_correct:
            page.click(f"#opt-{letter}")
        page.click("#btn-verify")

        page.wait_for_selector("#explanation-area .mnemonic-card")
        streak_text = page.inner_text("#streak-indicator")
        assert "1 / 1" in streak_text and "(Mastered)" in streak_text
        assert page.inner_text("#stat-mastered") == "1"

        # With hide-mastered checked, Next must advance to #2 without skipping it
        page.click(".nav-next")
        assert page.inner_text(".badge-id") == "#2"

        # Badge filter toggle & clear all
        page.click("button.badge-filter[data-filter-type='domain']")
        assert page.is_visible("#active-badge-filters")
        assert int(page.inner_text("#stat-active")) < total_count
        page.click(".clear-filters-btn")
        assert not page.is_visible("#active-badge-filters")
        assert int(page.inner_text("#stat-active")) == total_count - 1

        # Jump to mastered Q1 -> unhides it and positions feedback below nav-middle without overlap
        page.fill(".question-jump-input", "1")
        page.click(".question-jump button[type='submit']")
        assert page.inner_text(".badge-id") == "#1"
        feedback_box = page.locator(".q-jump-feedback").first.bounding_box()
        counter_box = page.locator(".q-counter").first.bounding_box()
        assert feedback_box is not None and counter_box is not None
        assert feedback_box["y"] >= counter_box["y"] + counter_box["height"] - 1

        # Jump to non-existent ID shows custom feedback
        page.fill(".question-jump-input", "99999")
        page.click(".question-jump button[type='submit']")
        assert "does not exist" in page.inner_text(".q-jump-feedback")

        # Exam mode: pigeonhole test on jumpToQuestion
        page.click("#tab-exam")
        page.wait_for_selector("#exam-controls", state="visible")
        exam_count = 60 if exam_id == "1z0-078" else (68 if exam_id == "1z0-083" else 50)
        found_missing = False
        for probe_id in range(1, exam_count + 5):
            page.fill(".question-jump-input", str(probe_id))
            page.click(".question-jump button[type='submit']")
            fb = page.inner_text(".q-jump-feedback")
            if "not in this exam" in fb:
                found_missing = True
                break
        assert found_missing, f"{exam_id}: expected 'not in this exam' feedback for excluded ID"

        # Manual submit with 0 answered: cancel keeps exam active, accept saves nothing to history
        confirm_mode["action"] = "dismiss"
        confirm_mode["calls"] = 0
        page.click("#exam-controls button.primary")
        assert confirm_mode["calls"] == 1
        assert page.is_visible("#exam-controls button.primary")

        confirm_mode["action"] = "accept"
        page.click("#exam-controls button.primary")
        card_text = page.inner_text("#quiz-container")
        assert "Final Score: 0%" in card_text and "NaN" not in card_text
        assert "Not saved to history (0 questions answered)." in card_text
        assert page.inner_text("#history-count") == "0"

        # Start fresh exam, answer Q1 correctly & Q2 incorrectly, leave remaining unanswered
        page.click("#tab-exam")
        page.wait_for_timeout(1100)  # Ensure durationSeconds >= 1
        ex_q1_id = int(page.inner_text(".badge-id").lstrip("#"))
        for letter in questions_by_id[ex_q1_id]["correct"]:
            page.click(f"#opt-{letter}")
        page.click(".nav-next")

        ex_q2_id = int(page.inner_text(".badge-id").lstrip("#"))
        wrong_opt = pick_wrong_option(questions_by_id[ex_q2_id])
        page.click(f"#opt-{wrong_opt}")

        confirm_mode["calls"] = 0
        page.click("#exam-controls button.primary")
        assert confirm_mode["calls"] == 1
        result_text = page.inner_text("#quiz-container")
        assert "Answered: 2" in result_text
        assert page.inner_text("#history-count") == "1"

        # Open History modal: verify duration, wrongIds excludes unanswered & Q1, click chip jumps to Q2
        page.click("button[title='Exam Simulator History']")
        page.wait_for_selector("#history-modal.active")
        history_body = page.inner_text("#history-modal-body")
        assert f"1/{exam_count} correct, 2 answered" in history_body
        chips = page.locator("#history-modal .history-wrong-chip").all_inner_texts()
        assert chips == [f"#{ex_q2_id}"], f"{exam_id}: unexpected wrongIds chips {chips}"

        page.click("#history-modal .history-wrong-chip")
        page.wait_for_selector("#history-modal", state="hidden")
        assert page.locator("#tab-study.active").count() == 1
        assert page.inner_text(".badge-id") == f"#{ex_q2_id}"

        # Timeout auto-submit must NOT trigger confirm() and must record Timed Out attempt
        page.click("#tab-exam")
        ex_t_id = int(page.inner_text(".badge-id").lstrip("#"))
        for letter in questions_by_id[ex_t_id]["correct"]:
            page.click(f"#opt-{letter}")

        confirm_mode["calls"] = 0
        page.evaluate("OracleApp.finishExam({ timedOut: true })")
        assert confirm_mode["calls"] == 0
        assert page.inner_text("#history-count") == "2"
        stored_len = page.evaluate(f"JSON.parse(localStorage.getItem(CertStorage.findStorageSpec('{exam_id}').historyKey)).length")
        assert stored_len == 2, f"{exam_id}: expected 2 attempts under exam historyKey, got {stored_len}"
        page.click("button[title='Exam Simulator History']")
        page.wait_for_selector("#history-modal.active")
        assert "Timed Out" in page.inner_text("#history-modal-body")
        page.click("#history-modal button:has-text('Close')")

        assert not errors, f"{exam_id} console/page errors: {errors}"
        context.close()


def test_gist_sync_reload_history_and_reset_propagation(browser: Any, base_url: str) -> None:
    remote_ts_1 = 1_700_000_000_000
    tablet_attempt = {
        "id": "exam_tab_1",
        "completedAt": "2026-12-01T09:00:00.000Z",
        "scorePct": 75,
        "correct": 45,
        "total": 60,
        "answered": 60,
        "passed": True,
        "passingPercent": 65,
        "durationSeconds": 1500,
        "timedOut": False,
        "domainStats": {"rac": {"total": 60, "correct": 45}},
        "wrongIds": [9],
    }
    pc_attempt = {
        "id": "exam_pc_1",
        "completedAt": "2026-12-01T08:00:00.000Z",
        "scorePct": 68,
        "correct": 41,
        "total": 60,
        "answered": 60,
        "passed": True,
        "passingPercent": 65,
        "durationSeconds": 1800,
        "timedOut": False,
        "domainStats": {"rac": {"total": 60, "correct": 41}},
        "wrongIds": [14],
    }

    gist_state = {
        "gist_id": "mock_sync_gist",
        "get_count": 0,
        "patch_count": 0,
        "post_count": 0,
        "payload": {
            "version": "2.0",
            "updatedAt": "2026-12-01T09:00:00.000Z",
            "updatedBy": "dev_tablet",
            "exams": {
                "1z0-078": {
                    "stats": {
                        "1": {"streak": 3, "correct": 3, "wrong": 0, "mastered": True, "updatedAt": remote_ts_1},
                        "2": {"streak": 1, "correct": 1, "wrong": 0, "mastered": False, "updatedAt": remote_ts_1},
                    },
                    "threshold": 3,
                    "resetAt": 0,
                    "thresholdUpdatedAt": 0,
                    "examHistory": [tablet_attempt],
                    "historyResetAt": 0,
                },
                "1z0-083": {"stats": {}, "threshold": 3, "resetAt": 0, "thresholdUpdatedAt": 0},
                "az-900": {"stats": {}, "threshold": 3, "resetAt": 0, "thresholdUpdatedAt": 0},
            },
        },
    }

    # 1. PC opens 1z0-078 with existing local examHistory pc_attempt -> merges union [tablet_attempt, pc_attempt]
    pc_ctx = browser.new_context()
    pc_page = pc_ctx.new_page()
    pc_errors: List[str] = []
    attach_error_listeners(pc_page, pc_errors)
    install_gist_mock(pc_page, gist_state)
    pc_page.add_init_script(f"""
        if (!localStorage.getItem('oracle_dba_device_id')) {{
            localStorage.setItem('oracle_dba_gist_token', 'ghp_testtoken');
            localStorage.setItem('oracle_dba_gist_id', 'mock_sync_gist');
            localStorage.setItem('oracle_dba_device_id', 'dev_pc');
            localStorage.setItem('oracle_dba_history_1z0-078', JSON.stringify([{json.dumps(pc_attempt)}]));
        }}
    """)

    pc_page.goto(f"{base_url}/1z0-078/", wait_until="networkidle")
    pc_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced') && document.getElementById('stat-mastered').innerText === '1'"
    )
    assert pc_page.inner_text("#stat-active") == "77"
    assert pc_page.inner_text("#history-count") == "2"
    merged_ids = [h["id"] for h in gist_state["payload"]["exams"]["1z0-078"]["examHistory"]]
    assert merged_ids == ["exam_tab_1", "exam_pc_1"]

    # Clean reload triggers 0 extra PATCHes
    patches_before = gist_state["patch_count"]
    pc_page.reload(wait_until="networkidle")
    pc_page.wait_for_function("document.querySelector('.gist-sync-status').classList.contains('status-synced')")
    assert gist_state["patch_count"] == patches_before

    # Answer Q3 on PC -> remote Gist retains Q1 (mastered) and Q2 (streak 1) + adds Q3
    pc_page.fill(".question-jump-input", "3")
    pc_page.click(".question-jump button[type='submit']")
    pc_page.click("#opt-A")
    pc_page.click("#btn-verify")
    pc_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced')",
        timeout=5000,
    )
    synced_stats = gist_state["payload"]["exams"]["1z0-078"]["stats"]
    assert synced_stats["1"]["mastered"] is True and synced_stats["1"]["streak"] == 3
    assert synced_stats["2"]["streak"] == 1
    assert "3" in synced_stats

    # 2. PC resets Q1 streak -> Tablet does NOT resurrect Q1
    pc_page.fill(".question-jump-input", "1")
    pc_page.click(".question-jump button[type='submit']")
    pc_page.click("#streak-indicator button")
    pc_page.wait_for_function("document.getElementById('stat-mastered').innerText === '0'")
    pc_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced')",
        timeout=5000,
    )

    tablet_ctx = browser.new_context()
    tablet_page = tablet_ctx.new_page()
    tablet_errors: List[str] = []
    attach_error_listeners(tablet_page, tablet_errors)
    install_gist_mock(tablet_page, gist_state)
    tablet_page.add_init_script(f"""
        if (!localStorage.getItem('oracle_dba_device_id')) {{
            localStorage.setItem('oracle_dba_gist_token', 'ghp_testtoken');
            localStorage.setItem('oracle_dba_gist_id', 'mock_sync_gist');
            localStorage.setItem('oracle_dba_device_id', 'dev_tablet');
            localStorage.setItem('oracle_dba_stats_1z0-078', JSON.stringify({{
                "1": {{"streak": 3, "correct": 3, "wrong": 0, "mastered": true, "updatedAt": {remote_ts_1}}},
                "2": {{"streak": 1, "correct": 1, "wrong": 0, "mastered": false, "updatedAt": {remote_ts_1}}}
            }}));
            localStorage.setItem('oracle_dba_history_1z0-078', JSON.stringify([{json.dumps(tablet_attempt)}]));
        }}
    """)

    tablet_page.goto(f"{base_url}/1z0-078/", wait_until="networkidle")
    tablet_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced') && document.getElementById('stat-mastered').innerText === '0'"
    )
    assert tablet_page.inner_text("#stat-active") == "78"
    assert tablet_page.inner_text("#history-count") == "2"

    # 3. PC executes Reset ALL Progress -> study stats clear, but examHistory is PRESERVED!
    pc_page.on("dialog", lambda d: d.accept())
    pc_page.click("button[title='Selective reset']")
    pc_page.click("button:has-text('Reset ALL Progress')")
    pc_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced')",
        timeout=5000,
    )
    assert gist_state["payload"]["exams"]["1z0-078"]["stats"] == {}
    assert len(gist_state["payload"]["exams"]["1z0-078"]["examHistory"]) == 2
    assert pc_page.inner_text("#history-count") == "2"

    tablet_page.reload(wait_until="networkidle")
    tablet_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced') && document.getElementById('stat-active').innerText === '78'"
    )
    assert tablet_page.inner_text("#stat-acc") == "0%"
    assert tablet_page.inner_text("#history-count") == "2"

    # 4. PC executes Clear Exam History -> clears examHistory and propagates historyResetAt to Tablet
    pc_page.click("button[title='Selective reset']")
    pc_page.click("button:has-text('Clear Exam History')")
    pc_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced') && document.getElementById('history-count').innerText === '0'",
        timeout=5000,
    )
    local_hist_pc = pc_page.evaluate("localStorage.getItem('oracle_dba_history_1z0-078')")
    assert gist_state["payload"]["exams"]["1z0-078"]["examHistory"] == [], (
        f"Expected empty examHistory in gist, got: {gist_state['payload']['exams']['1z0-078']} "
        f"| local history={local_hist_pc}"
    )
    assert gist_state["payload"]["exams"]["1z0-078"]["historyResetAt"] > 0

    tablet_page.reload(wait_until="networkidle")
    tablet_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced') && document.getElementById('history-count').innerText === '0'"
    )
    local_hist_tab = tablet_page.evaluate("localStorage.getItem('oracle_dba_history_1z0-078')")
    assert gist_state["payload"]["exams"]["1z0-078"]["examHistory"] == [], (
        f"Expected empty examHistory in gist, got: {gist_state['payload']['exams']['1z0-078']} "
        f"| tablet history={local_hist_tab}"
    )

    assert not pc_errors, f"PC errors: {pc_errors}"
    assert not tablet_errors, f"Tablet errors: {tablet_errors}"
    tablet_ctx.close()
    pc_ctx.close()


def test_mnemonic_v2_drill_hint_and_cheatsheet(browser: Any, base_url: str) -> None:
    context = browser.new_context()
    page = context.new_page()
    errors: List[str] = []
    attach_error_listeners(page, errors)

    questions = load_questions_by_id("1z0-078")
    page.goto(f"{base_url}/1z0-078/", wait_until="networkidle")
    page.wait_for_function("document.getElementById('stat-total').innerText === '78'")

    # 1. Memory Mode defaults to Recall Drill: neutral options + stem triggers in stem
    page.click("#tab-memory")
    page.wait_for_selector(".memory-toolbar")
    assert page.locator("#btn-mem-drill.active").count() == 1
    assert page.locator(".option-label.memory-neutral").count() >= 4
    assert page.locator(".option-label.memory-correct").count() == 0
    assert page.locator("#q-text mark.mnemonic-trigger").count() >= 1

    # Stage 1: Show Clues -> Cue => Target & keywords shown, options still neutral
    page.click("#btn-drill-clue")
    page.wait_for_selector(".mnemonic-formula")
    assert page.locator(".mnemonic-tag").count() >= 1
    assert page.locator(".option-label.memory-correct").count() == 0

    # Stage 2: Reveal Answer -> highlights + SRS rating bar
    page.click("#btn-drill-reveal")
    page.wait_for_selector(".option-label.memory-correct mark.mnemonic-kw")
    page.wait_for_selector(".srs-rating-bar")

    # Rate Good -> persists SRS fields & advances to Q#2
    page.click("button.srs-good")
    page.wait_for_function("document.querySelector('.badge-id').innerText === '#2'")
    q1_stat = page.evaluate("JSON.parse(localStorage.getItem('oracle_dba_stats_1z0-078'))['1']")
    assert q1_stat["streak"] == 1 and q1_stat["intervalDays"] == 1 and q1_stat["nextReviewAt"] > 0
    assert q1_stat["lastRating"] == "good"

    # 2. Switch to Rapid Scan & toggle Exclude shortcuts on Q#4
    page.click("#btn-mem-scan")
    assert page.locator(".option-label.memory-correct").count() >= 1
    page.fill(".question-jump-input", "4")
    page.click(".question-jump button[type='submit']")
    assert page.inner_text(".badge-id") == "#4"
    page.check("#toggle-exclude-hints")
    page.wait_for_selector(".mnemonic-exclude-row")
    assert page.locator("mark.mnemonic-exclude").count() >= 1

    # 3. Cheat Sheet modal: clusters, search & jump to #2
    page.click("button[title='Concept Cheat Sheet & Master Rules']")
    page.wait_for_selector("#cheatsheet-modal.active")
    assert page.locator("#cheatsheet-modal .cs-cluster-section").count() >= 5
    page.fill("#cs-search-input", "oclumon")
    page.wait_for_function("document.querySelectorAll('#cheatsheet-modal .cs-id-btn').length === 1")
    page.click("#cheatsheet-modal .cs-id-btn")
    page.wait_for_selector("#cheatsheet-modal", state="hidden")
    assert page.inner_text(".badge-id") == "#2"

    # 4. Progressive Hint in Study Mode: answering correctly after Hint preserves streak (0)
    page.click("#tab-study")
    page.fill(".question-jump-input", "5")
    page.click(".question-jump button[type='submit']")
    page.click("#btn-hint")
    page.wait_for_selector("#hint-area .hint-banner")
    for letter in questions[5]["correct"]:
        page.click(f"#opt-{letter}")
    page.click("#btn-verify")
    page.wait_for_selector(".hint-used-note")
    assert "0 / 3" in page.inner_text("#streak-indicator")
    q5_stat = page.evaluate("JSON.parse(localStorage.getItem('oracle_dba_stats_1z0-078'))['5']")
    assert q5_stat["streak"] == 0 and q5_stat["mastered"] is False and q5_stat["lastRating"] == "hint"

    assert not errors, f"Mnemonic/Drill/Hint errors: {errors}"
    context.close()


def test_srs_due_today_and_gist_sync(browser: Any, base_url: str) -> None:
    now_ms = 1_700_000_500_000
    past_due = 1_700_000_000_000
    gist_state = {
        "gist_id": "mock_srs_gist",
        "get_count": 0,
        "patch_count": 0,
        "post_count": 0,
        "payload": {
            "version": "2.0",
            "updatedAt": "2026-12-01T00:00:00.000Z",
            "updatedBy": "dev_tablet_srs",
            "exams": {
                "1z0-078": {
                    "stats": {
                        "6": {
                            "streak": 1,
                            "correct": 1,
                            "wrong": 0,
                            "mastered": False,
                            "updatedAt": past_due,
                            "ease": 2.5,
                            "intervalDays": 1,
                            "nextReviewAt": past_due,
                            "lastRating": "good",
                        }
                    },
                    "threshold": 3,
                    "resetAt": 0,
                    "thresholdUpdatedAt": 0,
                },
                "1z0-083": {"stats": {}, "threshold": 3, "resetAt": 0, "thresholdUpdatedAt": 0},
                "az-900": {"stats": {}, "threshold": 3, "resetAt": 0, "thresholdUpdatedAt": 0},
            },
        },
    }

    ctx = browser.new_context()
    page = ctx.new_page()
    errors: List[str] = []
    attach_error_listeners(page, errors)
    install_gist_mock(page, gist_state)
    page.add_init_script("""
        if (!localStorage.getItem('oracle_dba_device_id')) {
            localStorage.setItem('oracle_dba_gist_token', 'ghp_testtoken');
            localStorage.setItem('oracle_dba_gist_id', 'mock_srs_gist');
            localStorage.setItem('oracle_dba_device_id', 'dev_pc_srs');
        }
    """)

    page.goto(f"{base_url}/1z0-078/", wait_until="networkidle")
    page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced') && document.getElementById('due-count').innerText === '1'"
    )

    # Clean reload triggers 0 extra PATCHes even with SRS fields present
    patches_before = gist_state["patch_count"]
    page.reload(wait_until="networkidle")
    page.wait_for_function("document.querySelector('.gist-sync-status').classList.contains('status-synced')")
    assert gist_state["patch_count"] == patches_before

    # Due Today tab surfaces Q#6
    page.click("#tab-due")
    assert page.inner_text(".badge-id") == "#6"
    assert page.inner_text("#stat-active") == "1"

    # Answer Q#6 right -> nextReviewAt moves to future (> now_ms), due-count drops to 0, syncs SRS to Gist
    questions = load_questions_by_id("1z0-078")
    for letter in questions[6]["correct"]:
        page.click(f"#opt-{letter}")
    page.click("#btn-verify")
    page.wait_for_function("document.getElementById('due-count').innerText === '0'")
    page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced')",
        timeout=5000,
    )
    synced_q6 = gist_state["payload"]["exams"]["1z0-078"]["stats"]["6"]
    assert synced_q6["streak"] == 2 and synced_q6["intervalDays"] == 3 and synced_q6["nextReviewAt"] > now_ms

    assert not errors, f"SRS Gist sync errors: {errors}"
    ctx.close()


def test_exam_realism_shuffle_remap_and_readiness(browser: Any, base_url: str) -> None:
    context = browser.new_context()
    page = context.new_page()
    errors: List[str] = []
    attach_error_listeners(page, errors)
    page.on("dialog", lambda d: d.accept())

    questions = load_questions_by_id("1z0-083")
    page.goto(f"{base_url}/1z0-083/", wait_until="networkidle")
    page.wait_for_function("document.getElementById('stat-total').innerText === '181'")

    page.click("#tab-exam")
    page.wait_for_selector("#exam-controls", state="visible")
    assert page.inner_text("#exam-total-count") == "68"

    # Verify options are shuffled in Exam Mode while preserving id="opt-{origKey}" & sequential visual A..H
    saw_reordered = False
    for i in range(6):
        pairs = page.evaluate("""() => Array.from(document.querySelectorAll('.options-container .option-label')).map(el => ({
            orig: el.getAttribute('data-orig-key'),
            disp: el.getAttribute('data-display-letter'),
            prefix: el.querySelector('.option-prefix').innerText.replace('.', '').trim()
        }))""")
        expected_letters = [chr(65 + idx) for idx in range(len(pairs))]
        assert [p["disp"] for p in pairs] == expected_letters
        assert [p["prefix"] for p in pairs] == expected_letters
        if any(p["orig"] != p["disp"] for p in pairs):
            saw_reordered = True
            break
        page.click(".nav-next")
    assert saw_reordered, "Expected option shuffle to reorder at least one question's options in Exam Mode"

    # Toggle Flag with keyboard 'f'
    page.keyboard.press("f")
    assert "Flagged" in page.inner_text("#btn-exam-flag")

    # Open Navigator Grid, verify flagged cell, jump to index 0
    page.click("#btn-exam-grid")
    page.wait_for_selector("#exam-grid-modal.active")
    assert page.locator("#exam-grid-cells .exam-grid-cell").count() == 68
    assert page.locator("#exam-grid-cells .exam-grid-cell.is-flagged").count() == 1
    page.click("#exam-grid-cells .exam-grid-cell:first-child")
    page.wait_for_selector("#exam-grid-modal", state="hidden")

    # Answer Q1 correctly and Q2 incorrectly, submit exam
    q1_id = int(page.inner_text(".badge-id").lstrip("#"))
    for letter in questions[q1_id]["correct"]:
        page.click(f"#opt-{letter}")
    page.click(".nav-next")
    q2_id = int(page.inner_text(".badge-id").lstrip("#"))
    wrong_key = pick_wrong_option(questions[q2_id])
    page.click(f"#opt-{wrong_key}")

    page.click("#exam-controls button.primary")
    page.wait_for_selector(".exam-review-actions")
    assert int(page.inner_text("#weak-count")) >= 1

    # Enter Post-Exam Review (Wrong Only)
    page.click(".btn-review-wrong")
    page.wait_for_selector(".exam-review-banner")
    assert page.inner_text(".badge-id") == f"#{q2_id}"
    assert page.locator(".option-label.wrong-highlight").count() == 1
    assert page.locator(".option-label.correct-highlight mark.mnemonic-kw").count() >= 1

    # Return to summary & verify Readiness modal + Train Weakest Domain
    page.click(".exam-review-banner button.primary")
    page.click("button[title='Exam Readiness Analytics']")
    page.wait_for_selector("#readiness-modal.active")
    assert "%" in page.inner_text("#readiness-modal .readiness-score")
    assert page.locator("#readiness-modal .readiness-domain-row").count() == 5
    page.click("#readiness-modal button.primary")
    page.wait_for_selector("#readiness-modal", state="hidden")
    assert page.locator("#tab-study.active").count() == 1
    assert page.is_visible("#active-badge-filters")

    # Portal Readiness bars render across all 3 exam cards
    page.goto(f"{base_url}/index.html", wait_until="networkidle")
    page.wait_for_selector("#stats-1z0-083-readiness")
    assert "%" in page.inner_text("#stats-1z0-083-readiness")
    assert "%" in page.inner_text("#stats-1z0-078-readiness")
    assert "%" in page.inner_text("#stats-az-900-readiness")

    assert not errors, f"Exam realism / Readiness errors: {errors}"
    context.close()


def test_az900_standalone_file_protocol(browser: Any) -> None:
    standalone_uri = (ROOT_DIR / "az-900" / "az-900.html").resolve().as_uri()
    context = browser.new_context()
    page = context.new_page()
    errors: List[str] = []
    attach_error_listeners(page, errors)

    page.goto(standalone_uri, wait_until="load")
    page.wait_for_function("document.getElementById('stat-total').innerText === '647'")
    assert page.inner_text(".badge-id") == "#1"

    page.click("#tab-memory")
    page.wait_for_selector("#btn-drill-clue")
    page.click("#btn-drill-clue")
    page.click("#btn-drill-reveal")
    page.wait_for_selector(".option-label.memory-correct mark.mnemonic-kw")

    page.click("button[title='Concept Cheat Sheet & Master Rules']")
    page.wait_for_selector("#cheatsheet-modal.active")
    assert page.locator("#cheatsheet-modal .cs-cluster-section").count() >= 5
    page.click("#cheatsheet-modal button:has-text('Close')")

    assert not errors, f"Standalone az-900.html file:// errors: {errors}"
    context.close()


def main() -> None:
    server, base_url = start_test_server()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                test_portal_catalog_and_global_import(browser, base_url)
                print("[PASS] Portal catalog rendering & global/legacy import with historyResetAt")
                test_simulators_core_and_history_flows(browser, base_url)
                print("[PASS] 1Z0-078, 1Z0-083, and AZ-900 core flows, finishExam & History modal")
                test_gist_sync_reload_history_and_reset_propagation(browser, base_url)
                print("[PASS] Gist sync reload, examHistory merge, independent resets & zero redundant PATCH")
                test_mnemonic_v2_drill_hint_and_cheatsheet(browser, base_url)
                print("[PASS] Mnemonic Engine v2, Recall Drill, Rapid Scan, Exclude, Hint & Cheat Sheet")
                test_srs_due_today_and_gist_sync(browser, base_url)
                print("[PASS] SRS Due Today queue, SM-2 intervals & Gist sync stability")
                test_exam_realism_shuffle_remap_and_readiness(browser, base_url)
                print("[PASS] Exam Flag, Grid, Option Shuffle, Post-Exam Review & Readiness Analytics")
                test_az900_standalone_file_protocol(browser)
                print("[PASS] Standalone az-900.html over file:// with zero errors")
            finally:
                browser.close()
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
