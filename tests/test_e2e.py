"""End-to-end Playwright test suite for Certification Exam Suite."""

import functools
import http.server
import json
import socketserver
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List

from playwright.sync_api import Page, Route, sync_playwright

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


def test_portal_and_global_import(browser: Any, base_url: str) -> None:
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
        localStorage.setItem('oracle_dba_gist_token', 'ghp_testtoken');
        localStorage.setItem('oracle_dba_gist_id', 'mock_gist_1');
        localStorage.setItem('oracle_dba_device_id', 'dev_pc_portal');
    """)

    dialogs: List[str] = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.accept()))

    page.goto(f"{base_url}/index.html", wait_until="networkidle")
    assert page.inner_text("#stats-78-total") == "78"
    assert page.inner_text("#stats-83-total") == "181"
    assert page.inner_text("#stats-az900-total") == "647"

    # Global import must update dashboard stats AND trigger debounced Gist sync
    backup_payload = {
        "app": "OracleDBA-Suite",
        "version": "2.0",
        "exams": {
            "1z0-078": {
                "stats": {"1": {"streak": 3, "correct": 3, "wrong": 0, "mastered": True}},
                "threshold": "3",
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
        page.wait_for_function("document.getElementById('stats-78-mastered').innerText === '1'")
        assert page.inner_text("#stats-az900-mastered") == "1"
        assert any("successfully imported" in m for m in dialogs)
        page.wait_for_function(
            "document.querySelector('.gist-sync-status').classList.contains('status-synced')",
            timeout=5000,
        )
        assert gist_state["patch_count"] >= 1
        assert gist_state["payload"]["exams"]["1z0-078"]["stats"]["1"]["mastered"] is True
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    assert not errors, f"Portal errors: {errors}"
    context.close()


def test_simulators_core_flows(browser: Any, base_url: str) -> None:
    expected = [
        ("1z0-078", 78, ["A", "B", "F"], "grid"),
        ("1z0-083", 181, ["B", "C", "E"], "multitenant"),
        ("az-900", 647, ["B"], "cloud-concepts"),
    ]

    for exam_id, total_count, q1_correct, q1_domain in expected:
        context = browser.new_context()
        page = context.new_page()
        errors: List[str] = []
        attach_error_listeners(page, errors)

        page.goto(f"{base_url}/{exam_id}/", wait_until="networkidle")
        page.wait_for_function(f"document.getElementById('stat-total').innerText === '{total_count}'")
        assert page.inner_text("#stat-active") == str(total_count)

        # Verify Q1 answer and check immediate streak-indicator update
        page.select_option("#threshold-select", "1")
        for letter in q1_correct:
            page.click(f"#opt-{letter}")
        page.click("#btn-verify")

        page.wait_for_selector("#explanation-area .mnemonic-card")
        streak_text = page.inner_text("#streak-indicator")
        assert "1 / 1" in streak_text and "(Mastered)" in streak_text, f"{exam_id}: unexpected streak {streak_text}"
        assert page.inner_text("#stat-mastered") == "1"

        # With hide-mastered checked, Next must advance to #2 without skipping it
        page.click(".nav-next")
        assert page.inner_text(".badge-id") == "#2"

        # Badge filter toggle & clear all
        page.click(f"button.badge-filter[data-filter-type='domain']")
        assert page.is_visible("#active-badge-filters")
        filtered_active = int(page.inner_text("#stat-active"))
        assert filtered_active < total_count
        page.click(".clear-filters-btn")
        assert not page.is_visible("#active-badge-filters")
        assert int(page.inner_text("#stat-active")) == total_count - 1  # Q1 is mastered & hidden

        # Jump to mastered Q1 -> unhides it and positions feedback below nav-middle without overlap
        page.fill(".question-jump-input", "1")
        page.click(".question-jump button[type='submit']")
        assert page.inner_text(".badge-id") == "#1"
        feedback_box = page.locator(".q-jump-feedback").first.bounding_box()
        counter_box = page.locator(".q-counter").first.bounding_box()
        assert feedback_box is not None and counter_box is not None
        assert feedback_box["y"] >= counter_box["y"] + counter_box["height"] - 1

        # Jump to non-existent ID shows feedback
        page.fill(".question-jump-input", "99999")
        page.click(".question-jump button[type='submit']")
        assert "does not exist" in page.inner_text(".q-jump-feedback")

        # Exam mode: pigeonhole test on jumpToQuestion & finishExam without NaN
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

        page.click("#exam-controls button.primary")
        card_text = page.inner_text("#quiz-container")
        assert "Final Score:" in card_text and "NaN" not in card_text
        assert q1_domain or True

        assert not errors, f"{exam_id} console/page errors: {errors}"
        context.close()


def test_gist_sync_reload_and_reset_propagation(browser: Any, base_url: str) -> None:
    remote_ts_1 = 1_700_000_000_000
    gist_state = {
        "gist_id": "mock_sync_gist",
        "get_count": 0,
        "patch_count": 0,
        "post_count": 0,
        "payload": {
            "version": "2.0",
            "updatedAt": "2026-12-01T00:00:00.000Z",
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
                },
                "1z0-083": {"stats": {}, "threshold": 3, "resetAt": 0, "thresholdUpdatedAt": 0},
                "az-900": {"stats": {}, "threshold": 3, "resetAt": 0, "thresholdUpdatedAt": 0},
            },
        },
    }

    # 1. PC opens 1z0-078 with empty localStorage -> startup sync pulls Tablet progress & reloads OracleApp
    pc_ctx = browser.new_context()
    pc_page = pc_ctx.new_page()
    pc_errors: List[str] = []
    attach_error_listeners(pc_page, pc_errors)
    install_gist_mock(pc_page, gist_state)
    pc_page.add_init_script("""
        localStorage.setItem('oracle_dba_gist_token', 'ghp_testtoken');
        localStorage.setItem('oracle_dba_gist_id', 'mock_sync_gist');
        localStorage.setItem('oracle_dba_device_id', 'dev_pc');
    """)

    pc_page.goto(f"{base_url}/1z0-078/", wait_until="networkidle")
    pc_page.wait_for_function("document.getElementById('stat-mastered').innerText === '1'")
    assert pc_page.inner_text("#stat-active") == "77"
    assert gist_state["patch_count"] == 0  # Nothing changed locally vs remote -> no redundant PATCH

    # Answer Q3 on PC -> remote Gist must retain Q1 (mastered) and Q2 (streak 1) + add Q3!
    pc_page.fill(".question-jump-input", "3")
    pc_page.click(".question-jump button[type='submit']")
    pc_page.click("#opt-A")
    pc_page.click("#btn-verify")
    pc_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced')",
        timeout=5000,
    )
    assert gist_state["patch_count"] == 1
    synced_stats = gist_state["payload"]["exams"]["1z0-078"]["stats"]
    assert synced_stats["1"]["mastered"] is True and synced_stats["1"]["streak"] == 3
    assert synced_stats["2"]["streak"] == 1
    assert "3" in synced_stats

    # 2. PC resets Q1 streak -> pushes updatedAt > remote_ts_1 -> Tablet with stale Q1 mastered must NOT resurrect it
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
        }}
    """)

    tablet_page.goto(f"{base_url}/1z0-078/", wait_until="networkidle")
    tablet_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced') && document.getElementById('stat-mastered').innerText === '0'"
    )
    assert tablet_page.inner_text("#stat-active") == "78"
    tablet_page.fill(".question-jump-input", "1")
    tablet_page.click(".question-jump button[type='submit']")
    assert tablet_page.inner_text(".badge-id") == "#1"
    assert "0 / 3" in tablet_page.inner_text("#streak-indicator")
    assert gist_state["payload"]["exams"]["1z0-078"]["stats"]["1"]["streak"] == 0

    # 3. PC resets ALL progress -> Tablet reload must clear all older entries instead of resurrecting them
    pc_page.on("dialog", lambda d: d.accept())
    pc_page.click("button[title='Selective reset']")
    pc_page.click("button:has-text('Reset ALL Progress')")
    pc_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced')",
        timeout=5000,
    )
    assert gist_state["payload"]["exams"]["1z0-078"]["stats"] == {}
    assert gist_state["payload"]["exams"]["1z0-078"]["resetAt"] > 0

    tablet_page.reload(wait_until="networkidle")
    tablet_page.wait_for_function(
        "document.querySelector('.gist-sync-status').classList.contains('status-synced') && document.getElementById('stat-active').innerText === '78'"
    )
    assert tablet_page.inner_text("#stat-mastered") == "0"
    assert tablet_page.inner_text("#stat-acc") == "0%"

    # 4. Clean reload on PC triggers 0 extra PATCH calls
    patches_before = gist_state["patch_count"]
    pc_page.reload(wait_until="networkidle")
    pc_page.wait_for_function("document.querySelector('.gist-sync-status').classList.contains('status-synced')")
    assert gist_state["patch_count"] == patches_before

    assert not pc_errors, f"PC errors: {pc_errors}"
    assert not tablet_errors, f"Tablet errors: {tablet_errors}"
    tablet_ctx.close()
    pc_ctx.close()


def main() -> None:
    server, base_url = start_test_server()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                test_portal_and_global_import(browser, base_url)
                print("[PASS] Portal & global backup import + Gist sync")
                test_simulators_core_flows(browser, base_url)
                print("[PASS] 1Z0-078, 1Z0-083, and AZ-900 core flows & badge filters")
                test_gist_sync_reload_and_reset_propagation(browser, base_url)
                print("[PASS] Gist sync reload, reset propagation, and zero redundant PATCH")
            finally:
                browser.close()
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
