#!/usr/bin/env python3
"""
Authenticated Playwright Scraper for Microsoft AZ-900 on ExamPrepper.
Connects to an existing real Google Chrome instance via CDP (port 9222) so the
user can complete Google Sign-In natively and bypass Vercel checkpoints, then
scrapes pages 1..95 incrementally with checkpoints in az-900/az900_raw.json and
raw HTML snapshots in az-900/raw_pages/.
"""

import argparse
import json
import os
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError, sync_playwright


BASE_DIR = Path(__file__).resolve().parent
RAW_JSON_PATH = BASE_DIR / "az900_raw.json"
RAW_PAGES_DIR = BASE_DIR / "raw_pages"
API_DUMP_DIR = BASE_DIR / "raw_api"

BASE_EXAM_URL = "https://www.examprepper.co/exam/63"
DEFAULT_START_PAGE = 1
DEFAULT_END_PAGE = 95
DEFAULT_CDP_URL = "http://127.0.0.1:9222"


def log(msg: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def load_checkpoint() -> Dict[str, Any]:
    if RAW_JSON_PATH.exists():
        try:
            with open(RAW_JSON_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and "questions" in data:
                return data
        except Exception as exc:
            log(f"Warning: could not read existing checkpoint ({exc}); starting fresh.")
    return {
        "source": BASE_EXAM_URL,
        "exam": "AZ-900",
        "completed_pages": [],
        "failed_pages": [],
        "last_updated": None,
        "questions": [],
    }


def save_checkpoint(data: Dict[str, Any]) -> None:
    data["last_updated"] = datetime.now(timezone.utc).isoformat()
    tmp_path = RAW_JSON_PATH.with_suffix(".json.tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, RAW_JSON_PATH)


def attach_api_capture(page: Page, captured_responses: List[Dict[str, Any]]) -> None:
    def on_response(response) -> None:
        try:
            url = response.url
            if "examprepper.co" not in url:
                return
            ctype = (response.headers.get("content-type") or "").lower()
            if "application/json" not in ctype:
                return
            if response.status != 200:
                return
            body = response.json()
            captured_responses.append({"url": url, "data": body})
        except Exception:
            pass

    page.on("response", on_response)


def wait_for_exam_content(page: Page, timeout_ms: int = 20000) -> bool:
    """Wait until question content or login indicator appears on the page."""
    deadline = time.time() + timeout_ms / 1000.0
    while time.time() < deadline:
        try:
            state = page.evaluate(
                """() => {
                    const text = (document.body && document.body.innerText) ? document.body.innerText : '';
                    const lower = text.toLowerCase();
                    const hasQuestion = /question\\s*#?\\s*\\d+/i.test(text)
                        || document.querySelectorAll('button').length > 3 && /show answer|hide answer|correct answer/i.test(text);
                    const needsLogin = /sign in with google|continue with google|log in to view|please sign in/i.test(lower)
                        && !hasQuestion;
                    return {
                        len: text.trim().length,
                        hasQuestion,
                        needsLogin,
                        url: window.location.href
                    };
                }"""
            )
            if state.get("hasQuestion"):
                return True
            if state.get("needsLogin"):
                return False
        except Exception:
            pass
        time.sleep(0.5)
    return False


def expand_answers_and_discussions(page: Page) -> List[Dict[str, Any]]:
    """
    Click all 'Show Answer' / 'Reveal' buttons and open/expand all discussion sections.
    Marks clicked elements with data attributes to stay immune to DOM shifts.
    Handles both inline accordions and modal dialogs cleanly.
    Returns any modal-captured discussions keyed by sequential index.
    """
    modal_discussions: List[Dict[str, Any]] = []

    # 1. Click all "Show Answer" / "Reveal Answer" controls (avoiding "Hide Answer")
    for _ in range(30):
        clicked = page.evaluate(
            """() => {
                const candidates = Array.from(document.querySelectorAll('button, [role="button"], a, div, span'));
                for (const el of candidates) {
                    if (el.dataset.agAnswerClicked === '1') continue;
                    const rect = el.getBoundingClientRect();
                    if (rect.width === 0 || rect.height === 0) continue;
                    const txt = (el.innerText || '').replace(/\\s+/g, ' ').trim();
                    if (!txt || txt.length > 40) continue;
                    const lower = txt.toLowerCase();
                    const isShow = lower === 'show answer'
                        || lower === 'reveal answer'
                        || lower === 'view answer'
                        || lower === 'show solution'
                        || ((lower.includes('show') || lower.includes('reveal')) && lower.includes('answer') && !lower.includes('hide'));
                    if (!isShow) continue;
                    const childMatch = Array.from(el.children).some(c => {
                        const ct = (c.innerText || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                        return ct === lower;
                    });
                    if (childMatch) continue;
                    el.dataset.agAnswerClicked = '1';
                    el.scrollIntoView({ block: 'center' });
                    el.click();
                    return txt;
                }
                return null;
            }"""
        )
        if not clicked:
            break
        time.sleep(random.uniform(0.3, 0.55))

    time.sleep(0.5)

    # 2. Expand discussions (inline or modal)
    disc_idx = 0
    for _ in range(30):
        before_dialogs = page.locator("[role='dialog'], [aria-modal='true']").count()
        clicked_disc = page.evaluate(
            """() => {
                const candidates = Array.from(document.querySelectorAll('button, [role="button"], a, div, span'));
                for (const el of candidates) {
                    if (el.dataset.agDiscClicked === '1') continue;
                    const rect = el.getBoundingClientRect();
                    if (rect.width === 0 || rect.height === 0) continue;
                    const txt = (el.innerText || '').replace(/\\s+/g, ' ').trim();
                    if (!txt || txt.length > 45) continue;
                    const lower = txt.toLowerCase();
                    if (lower.includes('hide') || lower.includes('close') || lower.includes('submit')
                        || lower.includes('post') || lower.includes('add ')) continue;
                    const isDisc = lower === 'discussion'
                        || lower === 'discuss'
                        || lower === 'comments'
                        || /^view\\s+discussion/i.test(lower)
                        || /^show\\s+discussion/i.test(lower)
                        || /^show\\s+comments/i.test(lower)
                        || /^discussion\\s*\\(\\d+\\)$/i.test(lower)
                        || /^comments?\\s*\\(\\d+\\)$/i.test(lower)
                        || /^\\d+\\s+comments?$/i.test(lower);
                    if (!isDisc) continue;
                    const childMatch = Array.from(el.children).some(c => {
                        const ct = (c.innerText || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                        return ct === lower;
                    });
                    if (childMatch) continue;
                    el.dataset.agDiscClicked = '1';
                    el.scrollIntoView({ block: 'center' });
                    el.click();
                    return txt;
                }
                return null;
            }"""
        )
        if not clicked_disc:
            break

        time.sleep(random.uniform(0.5, 0.9))

        after_dialogs = page.locator("[role='dialog'], [aria-modal='true']").count()
        if after_dialogs > before_dialogs:
            dialog = page.locator("[role='dialog'], [aria-modal='true']").last
            try:
                more_btns = dialog.locator("button:has-text('more'), button:has-text('More')")
                for m in range(min(more_btns.count(), 5)):
                    if more_btns.nth(m).is_visible():
                        more_btns.nth(m).click(timeout=2000)
                        time.sleep(0.4)
            except Exception:
                pass

            modal_text = ""
            try:
                modal_text = dialog.inner_text(timeout=3000)
            except Exception:
                pass

            modal_discussions.append({"index": disc_idx, "text": modal_text})

            try:
                close_btn = dialog.locator(
                    "button[aria-label*='close' i], button:has-text('Close'), button:has-text('×'), button:has-text('X')"
                ).first
                if close_btn.count() > 0 and close_btn.is_visible():
                    close_btn.click(timeout=2000)
                else:
                    page.keyboard.press("Escape")
            except Exception:
                page.keyboard.press("Escape")
            time.sleep(0.35)

        disc_idx += 1

    # 3. Also click any inline "Load more comments" / "Show more comments" buttons if visible
    try:
        more_inline = page.locator("button:has-text('Load more'), button:has-text('Show more comments')")
        for m in range(min(more_inline.count(), 10)):
            b = more_inline.nth(m)
            if b.is_visible():
                b.click(timeout=2000)
                time.sleep(0.4)
    except Exception:
        pass

    time.sleep(0.4)
    return modal_discussions


EXTRACTOR_JS = r"""
() => {
  const cleanText = (el) => {
    if (!el) return '';
    return (el.innerText || el.textContent || '').replace(/\u00a0/g, ' ').trim();
  };

  // Strategy 1: Find all elements that look like question headers ("Question #123" or "Question 123")
  const allEls = Array.from(document.querySelectorAll('div, section, article, li'));
  const cardCandidates = [];

  for (const el of allEls) {
    const txt = cleanText(el);
    if (!txt || txt.length < 40 || txt.length > 15000) continue;

    // Must contain Question header or options A. / B.
    const qMatches = txt.match(/\bQuestion\s*#?\s*\d+\b/gi) || [];
    const hasShowHide = /\b(Hide Answer|Show Answer|Correct Answer|Suggested Answer)\b/i.test(txt);
    const hasOptMarkers = /(?:^|\n)\s*A\.\s+/m.test(txt) && /(?:^|\n)\s*B\.\s+/m.test(txt);

    if (qMatches.length === 1 && (hasShowHide || hasOptMarkers)) {
      cardCandidates.push(el);
    }
  }

  // Keep the outermost element that still contains only 1 Question header
  const topSingleCards = cardCandidates.filter(el => {
    let parent = el.parentElement;
    while (parent) {
      if (cardCandidates.includes(parent)) return false;
      parent = parent.parentElement;
    }
    return true;
  });

  // Fallback if Question #N text isn't literally present: split by Show/Hide Answer button containers
  let cards = topSingleCards;
  if (cards.length === 0) {
    const btns = Array.from(document.querySelectorAll('button')).filter(b =>
      /hide answer|show answer|reveal answer/i.test(cleanText(b))
    );
    const seen = new Set();
    for (const b of btns) {
      let cur = b.parentElement;
      let best = null;
      while (cur && cur !== document.body) {
        const innerBtns = Array.from(cur.querySelectorAll('button')).filter(x =>
          /hide answer|show answer|reveal answer/i.test(cleanText(x))
        );
        if (innerBtns.length === 1) {
          best = cur;
        } else if (innerBtns.length > 1) {
          break;
        }
        cur = cur.parentElement;
      }
      if (best && !seen.has(best)) {
        seen.add(best);
        cards.push(best);
      }
    }
  }

  const results = cards.map((card, idx) => {
    const rawText = cleanText(card);
    const rawHtml = card.innerHTML;

    // Extract question number / topic
    const qNumMatch = rawText.match(/\bQuestion\s*#?\s*(\d+)\b/i);
    const topicMatch = rawText.match(/\bTopic\s*#?\s*(\d+)\b/i);

    // Extract images inside the card
    const images = Array.from(card.querySelectorAll('img'))
      .map(img => ({
        src: img.getAttribute('src') || '',
        alt: img.getAttribute('alt') || ''
      }))
      .filter(i => i.src && !i.src.startsWith('data:image/svg'));

    // Extract code/pre blocks explicitly if DOM has them
    const codeBlocks = Array.from(card.querySelectorAll('pre, code'))
      .map(c => cleanText(c))
      .filter(t => t.length > 10);

    // Structured DOM option extraction: rows starting with A. / B. / C. ...
    const optionEls = [];
    const seenLetters = new Set();
    const potentialRows = Array.from(card.querySelectorAll('li, div, p, label, button'));
    for (const row of potentialRows) {
      const rowText = cleanText(row);
      const m = rowText.match(/^([A-F])\.\s+([\s\S]+)$/);
      if (!m) continue;
      if (/\n\s*[B-F]\.\s+/.test(m[2])) continue;
      const letter = m[1];
      if (seenLetters.has(letter)) continue;

      // Detect visual highlight for correct answer
      const cls = (row.className || '').toString().toLowerCase();
      const style = window.getComputedStyle(row);
      const bg = style.backgroundColor || '';
      const border = style.borderColor || '';
      const hasCheck = !!row.querySelector('svg[data-icon*="check"], .text-green-500, .text-emerald-500')
        || /green|emerald|correct|success/i.test(cls)
        || /rgb\(\s*(?:16|22|34|20|5|4|6|15|21|220|187|134|74|52)\b/.test(bg) && !/rgba?\(0,\s*0,\s*0,\s*0\)/.test(bg);

      seenLetters.add(letter);
      optionEls.push({
        letter,
        text: m[2].trim(),
        highlighted: hasCheck,
        classes: cls,
        bg,
        border
      });
    }

    // Look for explicit Answer block text ("Correct Answer: B" or "Answer: AB")
    const answerMatches = [];
    const ansRegexes = [
      /(?:Correct|Suggested|Official|Verified)\s*Answer\s*:\s*([A-F](?:[\s,and]*[A-F])*)/gi,
      /\bAnswer\s*:\s*([A-F](?:[\s,and]*[A-F])*)/gi,
      /\bMost\s*Voted\s*:\s*([A-F](?:[\s,and]*[A-F])*)/gi
    ];
    for (const rx of ansRegexes) {
      let m;
      while ((m = rx.exec(rawText)) !== null) {
        answerMatches.push(m[0].trim());
      }
    }

    // Collect comment/discussion elements if rendered inline
    const comments = [];
    const commentNodes = Array.from(card.querySelectorAll('[class*="comment" i], [class*="discussion" i], [data-testid*="comment" i]'));
    for (const cn of commentNodes) {
      const ct = cleanText(cn);
      if (ct && ct.length > 5 && !comments.includes(ct)) {
        comments.push(ct);
      }
    }

    return {
      card_index: idx + 1,
      question_number: qNumMatch ? parseInt(qNumMatch[1], 10) : null,
      topic_number: topicMatch ? parseInt(topicMatch[1], 10) : null,
      dom_options: optionEls,
      answer_matches: answerMatches,
      images,
      code_blocks: codeBlocks,
      dom_comments: comments,
      raw_text: rawText,
      raw_html: rawHtml
    };
  });

  const pageBtns = Array.from(document.querySelectorAll('a, button')).map(el => cleanText(el)).filter(Boolean);
  const paginationHint = pageBtns.filter(t => /^(First|Previous|Next|Last|\d+)$/i.test(t));

  return {
    url: window.location.href,
    title: document.title,
    card_count: results.length,
    pagination_hint: paginationHint.slice(0, 20),
    cards: results,
    body_text: results.length === 0 ? cleanText(document.body) : ''
  };
}
"""


def parse_card_fields(card: Dict[str, Any], page_num: int, modal_text: str = "") -> Dict[str, Any]:
    """Parse structured question fields from a scraped card dictionary."""
    raw_text = card.get("raw_text", "")
    lines = [ln.rstrip() for ln in raw_text.splitlines()]

    # Find where options start and where answer/discussion section starts
    opt_start_idx = None
    answer_start_idx = None
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if opt_start_idx is None and re.match(r"^[A-F]\.\s+", stripped):
            opt_start_idx = idx
        if re.match(r"^(Hide Answer|Show Answer|Correct Answer|Suggested Answer|Discussion|Comments?)\b", stripped, re.I):
            if answer_start_idx is None:
                answer_start_idx = idx

    # Extract stem text
    header_idx = 0
    for idx, line in enumerate(lines[:6]):
        if re.match(r"^(Question\s*#?\s*\d+|Topic\s*#?\s*\d+)$", line.strip(), re.I):
            header_idx = idx + 1

    stem_end = opt_start_idx if opt_start_idx is not None else (answer_start_idx if answer_start_idx is not None else len(lines))
    stem_lines = lines[header_idx:stem_end]
    stem_text = "\n".join(stem_lines).strip()

    # Extract options A-F from text if DOM options incomplete
    options: List[Dict[str, str]] = []
    dom_opts = card.get("dom_options") or []
    if len(dom_opts) >= 2:
        for o in dom_opts:
            options.append({"letter": o["letter"], "text": o["text"]})
    else:
        opt_end = answer_start_idx if answer_start_idx is not None else len(lines)
        current_letter = None
        current_buf: List[str] = []
        for line in lines[opt_start_idx or 0 : opt_end]:
            m = re.match(r"^([A-F])\.\s+(.*)$", line.strip())
            if m:
                if current_letter is not None:
                    options.append({"letter": current_letter, "text": " ".join(current_buf).strip()})
                current_letter = m.group(1)
                current_buf = [m.group(2).strip()]
            elif current_letter is not None:
                s = line.strip()
                if s and not re.match(r"^(Most Voted|Correct Answer|Hide Answer|Show Answer)$", s, re.I):
                    current_buf.append(s)
        if current_letter is not None:
            options.append({"letter": current_letter, "text": " ".join(current_buf).strip()})

    # Extract correct answer letters
    correct: List[str] = []
    # 1. Explicit answer match in text
    for match_str in card.get("answer_matches") or []:
        m = re.search(r":\s*([A-F](?:[\s,and]*[A-F])*)", match_str, re.I)
        if m:
            letters = re.findall(r"[A-F]", m.group(1).upper())
            if letters:
                correct = list(dict.fromkeys(letters))
                break

    # 2. Fallback: highlighted DOM options
    if not correct and dom_opts:
        highlighted = [o["letter"] for o in dom_opts if o.get("highlighted")]
        if highlighted:
            correct = list(dict.fromkeys(highlighted))

    # 3. Fallback: regex directly on raw_text after Hide Answer
    if not correct:
        m = re.search(
            r"(?:Correct|Suggested|Verified)\s*Answer\s*:?\s*([A-F](?:[\s,]*[A-F])*)",
            raw_text,
            re.I,
        )
        if m:
            correct = list(dict.fromkeys(re.findall(r"[A-F]", m.group(1).upper())))

    # Extract community votes / explanation / comments
    tail_text = "\n".join(lines[answer_start_idx:]) if answer_start_idx is not None else ""
    discussions: List[str] = []
    for c in card.get("dom_comments") or []:
        if c and c not in discussions:
            discussions.append(c)
    if modal_text and modal_text.strip() not in discussions:
        discussions.append(modal_text.strip())
    if not discussions and tail_text:
        discussions.append(tail_text)

    return {
        "page": page_num,
        "card_index": card.get("card_index"),
        "source_question_id": card.get("question_number"),
        "topic_number": card.get("topic_number"),
        "text": stem_text,
        "options": options,
        "correct": correct,
        "answer_raw": card.get("answer_matches") or [],
        "images": card.get("images") or [],
        "code_blocks": card.get("code_blocks") or [],
        "discussions": discussions,
        "raw_text": raw_text,
    }


def scrape_page(page: Page, page_num: int, captured_api: List[Dict[str, Any]]) -> Dict[str, Any]:
    url = f"{BASE_EXAM_URL}/{page_num}"
    last_err: Optional[Exception] = None

    for attempt in range(1, 4):
        try:
            log(f"Navigating to {url} (attempt {attempt}/3)...")
            captured_api.clear()
            page.goto(url, wait_until="domcontentloaded", timeout=35000)

            ok = wait_for_exam_content(page, timeout_ms=20000)
            if not ok:
                cur_url = page.url
                body_snippet = page.evaluate("() => (document.body?.innerText || '').slice(0, 400)")
                if "login" in cur_url.lower() or "signin" in cur_url.lower() or "sign in with google" in body_snippet.lower():
                    raise RuntimeError(f"Authentication required on {cur_url}. Session may have expired.")
                if "429" in body_snippet or "too many requests" in body_snippet.lower() or "rate limit" in body_snippet.lower():
                    wait_s = 15 * attempt + random.uniform(2, 6)
                    log(f"Rate limit detected on page {page_num}; backing off {wait_s:.1f}s...")
                    time.sleep(wait_s)
                    continue

            # Small settle wait for React hydration
            time.sleep(random.uniform(0.8, 1.5))

            modal_discussions = expand_answers_and_discussions(page)

            # Save full expanded HTML snapshot for offline verification/re-parsing
            RAW_PAGES_DIR.mkdir(parents=True, exist_ok=True)
            html_snapshot = page.content()
            with open(RAW_PAGES_DIR / f"page_{page_num:03d}.html", "w", encoding="utf-8") as f:
                f.write(html_snapshot)

            if captured_api:
                API_DUMP_DIR.mkdir(parents=True, exist_ok=True)
                with open(API_DUMP_DIR / f"page_{page_num:03d}.json", "w", encoding="utf-8") as f:
                    json.dump(captured_api, f, indent=2, ensure_ascii=False)

            extracted = page.evaluate(EXTRACTOR_JS)
            cards = extracted.get("cards") or []
            parsed_questions: List[Dict[str, Any]] = []
            for idx, card in enumerate(cards):
                modal_txt = ""
                if idx < len(modal_discussions):
                    modal_txt = modal_discussions[idx].get("text", "")
                parsed_questions.append(parse_card_fields(card, page_num, modal_txt))

            if len(parsed_questions) == 0:
                raise RuntimeError(
                    f"Extracted 0 question cards on page {page_num} ({extracted.get('url')}). "
                    f"Saved HTML to {RAW_PAGES_DIR / f'page_{page_num:03d}.html'}"
                )

            return {
                "page": page_num,
                "url": extracted.get("url"),
                "questions": parsed_questions,
            }

        except PlaywrightTimeoutError as exc:
            last_err = exc
            backoff = 5 * attempt + random.uniform(1.0, 4.0)
            log(f"Timeout on page {page_num}: {exc}. Retrying in {backoff:.1f}s...")
            time.sleep(backoff)
        except Exception as exc:
            last_err = exc
            if "Authentication required" in str(exc):
                raise
            backoff = 4 * attempt + random.uniform(1.0, 3.0)
            log(f"Error on page {page_num}: {exc}. Retrying in {backoff:.1f}s...")
            time.sleep(backoff)

    raise RuntimeError(f"Failed to scrape page {page_num} after 3 attempts: {last_err}")


def launch_browser(p, cdp_url: str = DEFAULT_CDP_URL):
    """Connect to an existing real Chrome instance via CDP (default port 9222)."""
    try:
        browser = p.chromium.connect_over_cdp(cdp_url)
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        context._is_cdp = True
        log(f"Connected successfully to real Chrome instance via CDP ({cdp_url}).")
        return context
    except Exception as exc:
        raise RuntimeError(
            f"Could not connect to Chrome at {cdp_url} ({exc}). "
            "Make sure Google Chrome is running with --remote-debugging-port=9222 first."
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Scrape AZ-900 questions from ExamPrepper over CDP.")
    parser.add_argument("--start-page", type=int, default=DEFAULT_START_PAGE)
    parser.add_argument("--end-page", type=int, default=DEFAULT_END_PAGE)
    parser.add_argument("--cdp-url", type=str, default=DEFAULT_CDP_URL, help="Chrome CDP endpoint URL.")
    parser.add_argument("--force", action="store_true", help="Re-scrape pages already present in checkpoint.")
    parser.add_argument("--no-wait", action="store_true", help="Skip initial input() pause (if already logged in).")
    args = parser.parse_args()

    checkpoint = load_checkpoint()
    completed_set = set(checkpoint.get("completed_pages", []))
    questions_by_key: Dict[str, Dict[str, Any]] = {}

    for q in checkpoint.get("questions", []):
        key = f"p{q.get('page')}_c{q.get('card_index')}"
        questions_by_key[key] = q

    captured_api: List[Dict[str, Any]] = []

    with sync_playwright() as p:
        context = launch_browser(p, args.cdp_url)
        page = next((pg for pg in context.pages if "examprepper.co" in pg.url), None)
        if page is None:
            page = context.pages[0] if context.pages else context.new_page()
        attach_api_capture(page, captured_api)

        first_url = f"{BASE_EXAM_URL}/{args.start_page}"
        if not page.url.rstrip("/").startswith(first_url):
            log(f"Opening {first_url} for authentication...")
            page.goto(first_url, wait_until="domcontentloaded", timeout=45000)
        else:
            log(f"Reusing active Chrome tab already at {page.url}")

        if not args.no_wait:
            print("\n" + "=" * 70, flush=True)
            print("MODO AUTENTICACION MANUAL REQUERIDA (CDP)", flush=True)
            print("1. Completa el login con tu cuenta de Google en la ventana de Chrome.", flush=True)
            print("2. Verifica que ves las preguntas de AZ-900 en /exam/63/1.", flush=True)
            print("3. Pulsa ENTER aqui en la consola para comenzar el scraping (pags. "
                  f"{args.start_page}-{args.end_page}).", flush=True)
            print("=" * 70, flush=True)
            input("Pulsa ENTER cuando hayas completado el login...")

        for page_num in range(args.start_page, args.end_page + 1):
            if not args.force and page_num in completed_set:
                log(f"Skipping page {page_num}/{args.end_page} (already in checkpoint).")
                continue

            try:
                page_result = scrape_page(page, page_num, captured_api)
                page_qs = page_result["questions"]

                for q in page_qs:
                    key = f"p{q.get('page')}_c{q.get('card_index')}"
                    questions_by_key[key] = q

                completed_set.add(page_num)
                if page_num in checkpoint.get("failed_pages", []):
                    checkpoint["failed_pages"].remove(page_num)

                # Sort deterministically by (page, card_index)
                ordered_qs = sorted(
                    questions_by_key.values(),
                    key=lambda item: (item.get("page", 0), item.get("card_index", 0)),
                )
                checkpoint["questions"] = ordered_qs
                checkpoint["completed_pages"] = sorted(completed_set)
                save_checkpoint(checkpoint)

                parsed_with_ans = sum(1 for q in page_qs if q.get("correct"))
                log(
                    f"Page {page_num}/{args.end_page} saved: {len(page_qs)} questions "
                    f"({parsed_with_ans} with parsed answer). Total stored: {len(ordered_qs)}"
                )

            except Exception as exc:
                log(f"ERROR on page {page_num}: {exc}")
                failed = set(checkpoint.get("failed_pages", []))
                failed.add(page_num)
                checkpoint["failed_pages"] = sorted(failed)
                save_checkpoint(checkpoint)

                if "Authentication required" in str(exc):
                    log("Session lost or not authenticated. Re-login in Chrome and press ENTER to retry...")
                    input("Pulsa ENTER tras volver a iniciar sesion...")
                    page_result = scrape_page(page, page_num, captured_api)
                    for q in page_result["questions"]:
                        key = f"p{q.get('page')}_c{q.get('card_index')}"
                        questions_by_key[key] = q
                    completed_set.add(page_num)
                    checkpoint["questions"] = sorted(
                        questions_by_key.values(),
                        key=lambda item: (item.get("page", 0), item.get("card_index", 0)),
                    )
                    checkpoint["completed_pages"] = sorted(completed_set)
                    if page_num in checkpoint.get("failed_pages", []):
                        checkpoint["failed_pages"].remove(page_num)
                    save_checkpoint(checkpoint)

            # Polite randomized delay between pages to avoid rate limiting
            if page_num < args.end_page:
                delay = random.uniform(2.0, 4.5)
                time.sleep(delay)

        if not getattr(context, "_is_cdp", False):
            context.close()

    log(f"Scraping finished. Total questions in {RAW_JSON_PATH}: {len(checkpoint.get('questions', []))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())