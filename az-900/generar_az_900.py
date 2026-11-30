#!/usr/bin/env python3
"""
Standalone HTML Compiler for Microsoft AZ-900 (Azure Fundamentals) Exam Simulator.
Reads normalized questions from az-900/az900_questions.json, validates schema
integrity, and compiles a single self-contained file az-900/az-900.html that
works directly over file:// without external assets or web servers.
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "az900_questions.json"
HUB_DATA_PATH = BASE_DIR.parent / "data" / "az-900.json"
OUTPUT_HTML = BASE_DIR / "az-900.html"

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


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
  <meta name="theme-color" content="#0b1120">
  <title>Microsoft AZ-900 | Azure Fundamentals Simulator</title>
  <style>
    :root {
      --bg-dark: #0b1120;
      --bg-card: #1e293b;
      --bg-hover: #334155;
      --border: #334155;
      --text-main: #f8fafc;
      --text-muted: #94a3b8;
      --primary: #0284c7;
      --primary-hover: #0369a1;
      --success: #10b981;
      --success-bg: rgba(16, 185, 129, 0.15);
      --error: #f43f5e;
      --error-bg: rgba(244, 63, 94, 0.15);
      --accent: #38bdf8;
      --accent-bg: rgba(56, 189, 248, 0.12);
      --warning: #f59e0b;
      --warning-bg: rgba(245, 158, 11, 0.15);
      --font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
      --touch-min-height: 48px;
    }

    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      font-family: var(--font-family);
      -webkit-tap-highlight-color: transparent;
    }

    body {
      background: var(--bg-dark);
      color: var(--text-main);
      min-height: 100vh;
      min-height: -webkit-fill-available;
      display: flex;
      flex-direction: column;
      padding-bottom: env(safe-area-inset-bottom, 16px);
    }

    header {
      background: #0f172a;
      border-bottom: 1px solid var(--border);
      padding: 12px 24px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      position: sticky;
      top: 0;
      z-index: 100;
      padding-top: calc(12px + env(safe-area-inset-top, 0px));
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
      text-decoration: none;
      color: inherit;
    }

    .brand-badge {
      background: var(--primary);
      color: #fff;
      font-weight: 800;
      padding: 5px 10px;
      border-radius: 6px;
      font-size: 0.9rem;
      letter-spacing: 0.5px;
    }

    .brand h1 {
      font-size: 1.15rem;
      font-weight: 700;
    }

    .brand-sub {
      color: var(--text-muted);
      font-size: 0.75rem;
    }

    .header-actions {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }

    .stats-bar {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
    }

    .stat-pill {
      background: var(--bg-card);
      border: 1px solid var(--border);
      padding: 6px 12px;
      border-radius: 6px;
      font-size: 0.8rem;
      display: flex;
      align-items: center;
      gap: 4px;
    }

    .stat-pill strong {
      color: var(--accent);
    }

    button {
      cursor: pointer;
      border: 1px solid var(--border);
      background: var(--bg-card);
      color: var(--text-main);
      padding: 8px 16px;
      border-radius: 6px;
      font-size: 0.85rem;
      font-weight: 600;
      transition: all 0.2s ease;
      min-height: 38px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      user-select: none;
    }

    button:hover {
      background: var(--bg-hover);
    }

    button:active {
      transform: scale(0.98);
    }

    button.primary {
      background: var(--primary);
      border-color: var(--primary);
      color: #fff;
    }

    button.primary:hover {
      background: var(--primary-hover);
    }

    button:disabled {
      opacity: 0.5;
      cursor: not-allowed;
      transform: none;
    }

    nav.tabs {
      background: #0f172a;
      border-bottom: 1px solid var(--border);
      display: flex;
      padding: 0 24px;
      gap: 8px;
      overflow-x: auto;
      align-items: center;
      -webkit-overflow-scrolling: touch;
    }

    nav.tabs::-webkit-scrollbar {
      display: none;
    }

    .tab-btn {
      background: none;
      border: none;
      border-bottom: 3px solid transparent;
      border-radius: 0;
      padding: 12px 14px;
      color: var(--text-muted);
      font-size: 0.88rem;
      white-space: nowrap;
    }

    .tab-btn:hover {
      background: rgba(255, 255, 255, 0.03);
      color: #fff;
    }

    .tab-btn.active {
      color: #fff;
      border-bottom-color: var(--primary);
      background: rgba(2, 132, 199, 0.08);
    }

    .tab-btn.tab-memory {
      margin-left: auto;
      border-bottom: 3px solid transparent;
      color: var(--accent);
      font-weight: 700;
    }

    .tab-btn.tab-memory.active {
      color: #fff;
      border-bottom-color: var(--accent);
      background: rgba(56, 189, 248, 0.12);
    }

    main {
      flex: 1;
      padding: 20px 24px;
      max-width: 1080px;
      width: 100%;
      margin: 0 auto;
    }

    .filter-bar {
      background: var(--bg-card);
      border: 1px solid var(--border);
      padding: 12px 16px;
      border-radius: 8px;
      margin-bottom: 18px;
      display: flex;
      gap: 14px;
      align-items: center;
      flex-wrap: wrap;
    }

    .filter-bar input[type="text"] {
      flex: 1;
      min-width: 220px;
      background: #0b1120;
      border: 1px solid var(--border);
      padding: 8px 14px;
      border-radius: 6px;
      color: #fff;
      font-size: 0.88rem;
    }

    .filter-bar input[type="text"]:focus {
      outline: none;
      border-color: var(--primary);
    }

    .filter-label {
      font-size: 0.85rem;
      display: flex;
      align-items: center;
      gap: 6px;
      cursor: pointer;
      user-select: none;
    }

    .mastery-select-wrapper {
      font-size: 0.85rem;
      color: var(--text-muted);
      margin-left: auto;
      display: flex;
      align-items: center;
      gap: 6px;
    }

    .mastery-select-wrapper select {
      background: #0b1120;
      color: #fff;
      border: 1px solid var(--border);
      padding: 6px 10px;
      border-radius: 4px;
      font-size: 0.85rem;
    }

    .exam-header {
      background: #172554;
      border: 1px solid #1e40af;
      padding: 14px 20px;
      border-radius: 8px;
      margin-bottom: 18px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
    }

    .timer-display {
      font-size: 1.3rem;
      font-weight: 800;
      font-family: var(--font-mono);
      color: var(--accent);
      background: #0b1120;
      padding: 4px 12px;
      border-radius: 6px;
      border: 1px solid #1e3a8a;
    }

    .bottom-nav {
      display: flex;
      flex-direction: row;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      margin: 16px 0;
      flex-wrap: nowrap;
      width: 100%;
    }

    .bottom-nav button {
      min-height: var(--touch-min-height);
      padding: 8px 18px;
      font-size: 0.92rem;
      white-space: nowrap;
      flex-shrink: 0;
    }

    .nav-middle {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 12px;
      flex-wrap: nowrap;
      white-space: nowrap;
      flex: 1;
      position: relative;
    }

    .question-jump {
      display: flex;
      align-items: center;
      gap: 6px;
      white-space: nowrap;
      flex-shrink: 0;
    }

    .question-jump label {
      font-size: 0.88rem;
      white-space: nowrap;
      color: var(--text-muted);
    }

    .question-jump input {
      width: 68px;
      background: #0b1120;
      border: 1px solid var(--border);
      color: #fff;
      padding: 6px 8px;
      border-radius: 4px;
      text-align: center;
      font-weight: 700;
      font-size: 0.9rem;
    }

    .question-jump button {
      min-height: var(--touch-min-height);
      padding: 6px 14px;
      white-space: nowrap;
      flex-shrink: 0;
    }

    .q-jump-feedback {
      font-size: 0.8rem;
      color: var(--warning);
      position: absolute;
      bottom: -20px;
    }

    .question-card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 24px;
      margin-bottom: 20px;
      box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.2);
    }

    .q-meta {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 18px;
      flex-wrap: wrap;
      gap: 8px;
    }

    .badges {
      display: flex;
      gap: 8px;
      align-items: center;
      flex-wrap: wrap;
    }

    .badge {
      font-size: 0.75rem;
      font-weight: 700;
      padding: 4px 10px;
      border-radius: 4px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }

    .badge-id { background: var(--primary); color: #fff; }
    .badge-domain { background: #475569; color: #f8fafc; }
    .badge-req { background: #b45309; color: #fff; }
    .badge-req.single { background: #047857; color: #fff; }
    .badge-verified { background: #065f46; color: #34d399; border: 1px solid #059669; }
    .badge-ambiguous { background: #78350f; color: #fde047; border: 1px solid #d97706; }

    .streak-indicator {
      font-size: 0.85rem;
      color: var(--text-muted);
      display: flex;
      align-items: center;
      gap: 6px;
    }

    .streak-indicator strong {
      color: var(--success);
    }

    .q-text {
      font-size: 1.05rem;
      line-height: 1.65;
      font-weight: 600;
      margin-bottom: 20px;
      color: #fff;
      white-space: pre-line;
      overflow-wrap: anywhere;
    }

    pre.code-block {
      background: #050914;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 16px;
      margin: 16px 0;
      font-family: var(--font-mono);
      font-size: 0.88rem;
      line-height: 1.5;
      color: #38bdf8;
      overflow-x: auto;
      white-space: pre;
    }

    pre.code-block code {
      font-family: var(--font-mono);
    }

    .options-container {
      display: flex;
      flex-direction: column;
      gap: 12px;
      margin-bottom: 24px;
    }

    .option-label {
      display: flex;
      align-items: center;
      gap: 14px;
      background: #0b1120;
      border: 1px solid var(--border);
      padding: 14px 18px;
      border-radius: 10px;
      cursor: pointer;
      transition: all 0.2s ease;
      user-select: none;
      min-height: var(--touch-min-height);
    }

    .option-label:hover {
      border-color: var(--accent);
      background: #131f37;
    }

    .option-label.selected,
    .option-label.selected:hover,
    .option-label.selected:focus,
    .option-label.selected:active {
      border-color: var(--accent) !important;
      background: var(--accent-bg) !important;
      box-shadow: 0 0 0 1px var(--accent);
    }

    .option-box {
      width: 22px;
      height: 22px;
      min-width: 22px;
      border: 2px solid #475569;
      border-radius: 4px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 800;
      font-size: 12px;
      transition: all 0.15s ease;
    }

    .options-container.single-choice .option-box,
    .option-box.radio-box {
      border-radius: 50% !important;
    }

    .option-label.selected .option-box {
      border-color: var(--accent);
      background: var(--accent);
      color: #0b1120;
    }

    .option-prefix {
      font-weight: 800;
      color: var(--accent);
      min-width: 20px;
      font-size: 0.95rem;
    }

    .option-text {
      font-size: 0.95rem;
      line-height: 1.5;
      flex: 1;
      min-width: 0;
      overflow-wrap: anywhere;
    }

    .option-label.correct-highlight {
      border-color: var(--success) !important;
      background: var(--success-bg) !important;
    }
    .option-label.correct-highlight .option-prefix {
      color: var(--success);
    }
    .option-label.correct-highlight .option-box {
      border-color: var(--success);
      background: var(--success);
      color: #0b1120;
    }
    .option-label.correct-highlight .option-box::after {
      content: "✓";
    }

    .option-label.wrong-highlight {
      border-color: var(--error) !important;
      background: var(--error-bg) !important;
    }
    .option-label.wrong-highlight .option-prefix {
      color: var(--error);
    }
    .option-label.wrong-highlight .option-box {
      border-color: var(--error);
      background: var(--error);
      color: #fff;
    }
    .option-label.wrong-highlight .option-box::after {
      content: "✕";
    }

    .option-label.memory-correct {
      border-color: var(--success) !important;
      background: var(--success-bg) !important;
      opacity: 1 !important;
      cursor: default;
    }
    .option-label.memory-correct .option-prefix {
      color: var(--success) !important;
    }
    .option-label.memory-correct .option-text {
      color: #ffffff !important;
      font-weight: 600;
    }
    .option-label.memory-correct .option-box {
      border-color: var(--success) !important;
      background: var(--success) !important;
    }
    .option-label.memory-correct .option-box::after {
      content: "✓" !important;
      color: #0b1120 !important;
      font-size: 13px !important;
      font-weight: 900 !important;
    }

    .option-label.memory-dimmed {
      border-color: #1e293b !important;
      background: #0d1526 !important;
      opacity: 0.35 !important;
      cursor: default;
    }
    .option-label.memory-dimmed:hover {
      border-color: #1e293b !important;
      background: #0d1526 !important;
    }
    .option-label.memory-dimmed .option-prefix,
    .option-label.memory-dimmed .option-text {
      color: #64748b !important;
    }
    .option-label.memory-dimmed .option-box {
      border-color: #334155 !important;
      background: transparent !important;
    }

    .mnemonic-card {
      margin-top: 24px;
      background: linear-gradient(135deg, rgba(88, 28, 135, 0.25) 0%, rgba(30, 27, 75, 0.4) 100%);
      border: 1px solid rgba(168, 85, 247, 0.4);
      border-left: 4px solid #a855f7;
      border-radius: 8px;
      padding: 18px 20px;
      box-shadow: 0 4px 16px rgba(0, 0, 0, 0.2);
    }

    .mnemonic-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 12px;
    }

    .mnemonic-title {
      color: #c084fc;
      font-weight: 700;
      font-size: 1.02rem;
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .mnemonic-badge {
      font-size: 0.72rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      padding: 2px 8px;
      border-radius: 9999px;
      background: rgba(168, 85, 247, 0.2);
      color: #e9d5ff;
      border: 1px solid rgba(168, 85, 247, 0.4);
      font-weight: 600;
    }

    .mnemonic-keywords-row {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 10px;
    }

    .mnemonic-label {
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: #a5b4fc;
      font-weight: 700;
    }

    .mnemonic-tags {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }

    .mnemonic-tag {
      background: #1e1b4b;
      color: #e0e7ff;
      border: 1px solid #6366f1;
      padding: 2px 10px;
      border-radius: 6px;
      font-size: 0.82rem;
      font-family: var(--font-mono);
      font-weight: 600;
      box-shadow: 0 1px 3px rgba(0, 0, 0, 0.2);
    }

    .mnemonic-hook {
      background: rgba(15, 23, 42, 0.6);
      border: 1px solid rgba(148, 163, 184, 0.15);
      border-radius: 6px;
      padding: 10px 14px;
      font-size: 0.92rem;
      color: #f1f5f9;
      line-height: 1.55;
      display: flex;
      align-items: flex-start;
      gap: 8px;
    }

    .mnemonic-hook-icon {
      color: #fbbf24;
      font-size: 1.05rem;
      line-height: 1.2;
    }

    .mnemonic-hook strong {
      color: #38bdf8;
      margin-right: 4px;
    }

    mark.mnemonic-kw {
      background: rgba(234, 179, 8, 0.25);
      color: #fef08a;
      border-bottom: 2px solid #eab308;
      padding: 0 3px;
      border-radius: 2px;
      font-weight: 700;
    }

    .memory-correct mark.mnemonic-kw,
    .correct-highlight mark.mnemonic-kw {
      background: rgba(250, 204, 21, 0.3);
      color: #ffffff;
      border-bottom: 2px solid #facc15;
      text-shadow: 0 0 1px rgba(0,0,0,0.5);
    }

    .explanation-box {
      margin-top: 24px;
      background: #0b1120;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 20px;
    }

    .explanation-title {
      color: var(--accent);
      font-weight: 700;
      font-size: 1.05rem;
      margin-bottom: 12px;
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .explanation-body {
      font-size: 0.93rem;
      line-height: 1.7;
      color: #e2e8f0;
      overflow-wrap: anywhere;
    }

    .explanation-code {
      background: #050914;
      border: 1px solid #1e293b;
      border-radius: 6px;
      padding: 12px 16px;
      margin: 12px 0;
      font-family: var(--font-mono);
      font-size: 0.85rem;
      line-height: 1.45;
      color: #7dd3fc;
      overflow-x: auto;
      white-space: pre;
    }

    .inline-code {
      background: #1e293b;
      color: #38bdf8;
      padding: 2px 6px;
      border-radius: 4px;
      font-family: var(--font-mono);
      font-size: 0.85rem;
      overflow-wrap: anywhere;
    }

    .option-ref {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      background: #1e293b;
      color: #38bdf8;
      font-weight: 700;
      padding: 1px 6px;
      border-radius: 4px;
      border: 1px solid #334155;
      font-size: 0.85rem;
      margin: 0 2px;
    }

    .review-note {
      background: #271c08;
      border-left: 4px solid var(--warning);
      padding: 10px 14px;
      margin-bottom: 16px;
      border-radius: 0 6px 6px 0;
      font-size: 0.88rem;
      color: #fef08a;
      line-height: 1.5;
    }

    .learn-reference {
      margin-top: 16px;
      padding-top: 14px;
      border-top: 1px dashed var(--border);
      font-size: 0.82rem;
      color: var(--text-muted);
    }

    .learn-reference strong {
      display: block;
      margin-bottom: 6px;
      color: var(--accent);
    }

    .learn-reference a {
      display: block;
      color: #38bdf8;
      text-decoration: none;
      margin-bottom: 4px;
      word-break: break-all;
    }

    .learn-reference a:hover {
      text-decoration: underline;
    }

    .modal {
      display: none;
      position: fixed;
      top: 0;
      left: 0;
      width: 100%;
      height: 100%;
      background: rgba(0, 0, 0, 0.75);
      backdrop-filter: blur(4px);
      z-index: 1000;
      justify-content: center;
      align-items: center;
      padding: 16px;
    }

    .modal.active {
      display: flex;
    }

    .modal-content {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 12px;
      max-width: 520px;
      width: 100%;
      padding: 24px;
      box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5);
      max-height: 90vh;
      overflow-y: auto;
    }

    .modal-content h3 {
      margin-bottom: 8px;
      font-size: 1.2rem;
    }

    .modal-actions {
      margin-top: 20px;
      display: flex;
      justify-content: flex-end;
      gap: 10px;
    }

    @media (max-width: 768px) {
      header { padding: 10px 16px; }
      .brand h1 { font-size: 1rem; }
      .stats-bar { width: 100%; justify-content: space-between; }
      .stat-pill { flex: 1; justify-content: center; padding: 6px 8px; font-size: 0.75rem; }
      nav.tabs { padding: 0 16px; }
      main { padding: 16px; }
      .question-card { padding: 18px 16px; border-radius: 10px; }
      .q-text { font-size: 1rem; }
      .option-label { padding: 12px 14px; gap: 10px; }
      .option-text { font-size: 0.9rem; }
      .bottom-nav { gap: 8px; }
      .bottom-nav button { padding: 8px 14px; font-size: 0.88rem; }
      .nav-middle { gap: 8px; }
      .question-jump input { width: 56px; padding: 6px 4px; font-size: 0.85rem; }
      .question-jump button { padding: 6px 12px; font-size: 0.85rem; }
    }

    @media (max-width: 480px) {
      .bottom-nav { gap: 4px; }
      .bottom-nav button { padding: 8px 10px; font-size: 0.8rem; }
      .nav-middle { gap: 6px; }
      .nav-middle span { font-size: 0.78rem !important; }
      .question-jump label { display: none; }
      .question-jump input { width: 46px; font-size: 0.8rem; padding: 4px 2px; }
      .question-jump button { padding: 6px 8px; font-size: 0.8rem; }
    }

    @media (hover: none) and (pointer: coarse) {
      button, .tab-btn, .option-label {
        min-height: var(--touch-min-height);
      }
      .option-label:not(.selected):hover {
        background: #0b1120;
        border-color: var(--border);
      }
      .option-label.selected,
      .option-label.selected:hover {
        border-color: var(--accent) !important;
        background: var(--accent-bg) !important;
        box-shadow: 0 0 0 1px var(--accent);
      }
      .option-label:active {
        background: var(--accent-bg);
      }
    }
  </style>
</head>
<body>

<header>
  <div style="display:flex; align-items:center; gap:16px;">
    <div class="brand">
      <span class="brand-badge">AZ-900</span>
      <div>
        <h1>Microsoft AZ-900 &mdash; Azure Fundamentals</h1>
        <small class="brand-sub">Microsoft Azure Certification &bull; Standalone Simulator</small>
      </div>
    </div>
  </div>

  <div class="stats-bar">
    <div class="stat-pill">Bank: <strong id="stat-total">__TOTAL_QUESTIONS__</strong></div>
    <div class="stat-pill">Active Pool: <strong id="stat-active">__TOTAL_QUESTIONS__</strong></div>
    <div class="stat-pill">Mastered: <strong id="stat-mastered" style="color:var(--success)">0</strong></div>
    <div class="stat-pill">Accuracy: <strong id="stat-acc">0%</strong></div>
  </div>

  <div class="header-actions">
    <button onclick="AzApp.exportProgress()" title="Export progress to JSON">💾 Backup</button>
    <label class="button" style="display:inline-flex; align-items:center; justify-content:center; cursor:pointer;">
      <button type="button" onclick="document.getElementById('import-input').click()" title="Import progress from JSON">📥 Restore</button>
      <input type="file" id="import-input" accept=".json" style="display:none;" onchange="AzApp.importProgress(this)">
    </label>
    <button onclick="AzApp.openResetModal()" title="Selective reset">🔄 Reset</button>
  </div>
</header>

<nav class="tabs">
  <button class="tab-btn active" id="tab-study" onclick="AzApp.setMode('study')">📖 Practice / Study Mode</button>
  <button class="tab-btn" id="tab-exam" onclick="AzApp.setMode('exam')">⏱️ Real Exam Simulator</button>
  <button class="tab-btn" id="tab-weak" onclick="AzApp.setMode('weak')">⚠️ Weak / Failed Questions (<span id="weak-count">0</span>)</button>
  <button class="tab-btn tab-memory" id="tab-memory" onclick="AzApp.setMode('memory')">🧠 Memory Mode</button>
</nav>

<main>
  <div class="filter-bar" id="study-filters">
    <input type="text" id="search-input" placeholder="Search by keyword, #ID, domain (e.g. #12, entra, storage, bicep, az vm)..." oninput="AzApp.onSearch()">
    <label class="filter-label">
      <input type="checkbox" id="hide-mastered" checked onchange="AzApp.renderCurrentQuestion()"> Hide mastered
    </label>
    <div class="mastery-select-wrapper">
      Mastery Threshold:
      <select id="threshold-select" onchange="AzApp.updateThreshold(this.value)">
        <option value="1">1 correct</option>
        <option value="2">2 correct</option>
        <option value="3" selected>3 consecutive</option>
        <option value="4">4 consecutive</option>
        <option value="5">5 consecutive</option>
      </select>
    </div>
  </div>

  <div id="exam-controls" style="display:none;" class="exam-header">
    <div>Exam Mode: <strong>50 Random Questions</strong> (Time Limit: 45 mins)</div>
    <div class="timer-display" id="exam-timer">45:00</div>
    <button class="primary" onclick="AzApp.finishExam()">Submit Exam</button>
  </div>

  <div id="quiz-container"></div>
</main>

<!-- Selective Reset Modal -->
<div class="modal" id="reset-modal">
  <div class="modal-content">
    <h3>Selective Progress Reset</h3>
    <p style="font-size:0.85rem; color:var(--text-muted); margin-bottom:14px;">Reset your consecutive correct streak back to 0 for a specific AZ-900 domain.</p>
    <div id="modal-domains-list" style="display:flex; flex-direction:column; gap:8px;">
      <button onclick="AzApp.resetDomain('cloud-concepts')">Reset Cloud Concepts (cloud-concepts) (__COUNT_CLOUD__ questions)</button>
      <button onclick="AzApp.resetDomain('architecture-services')">Reset Azure Architecture &amp; Services (architecture-services) (__COUNT_ARCH__ questions)</button>
      <button onclick="AzApp.resetDomain('management-governance')">Reset Azure Management &amp; Governance (management-governance) (__COUNT_GOV__ questions)</button>
      <button class="primary" onclick="AzApp.resetAll()">⚠️ Reset ALL Progress</button>
    </div>
    <div class="modal-actions">
      <button onclick="AzApp.closeResetModal()">Close</button>
    </div>
  </div>
</div>

<script>
const ALL_QUESTIONS = __QUESTIONS_JSON__;

(function (global) {
  'use strict';

  const CONFIG = {
    examId: 'az-900',
    examTitle: 'Microsoft AZ-900 — Azure Fundamentals',
    examBadge: 'AZ-900',
    examCount: 50,
    timeLimitSeconds: 2700,
    passingPercent: 70,
    storageKey: 'az900_stats_v1',
    thresholdKey: 'az900_threshold_v1'
  };

  const DOMAIN_LABELS = {
    'cloud-concepts': 'Describe Cloud Concepts',
    'architecture-services': 'Describe Azure Architecture and Services',
    'management-governance': 'Describe Azure Management and Governance'
  };

  let currentIndex = 0;
  let currentQuestionId = null;
  let userStats = {};
  let masteryThreshold = 3;
  let currentMode = 'study'; // 'study', 'exam', 'weak', 'memory'
  let selectedAnswers = new Set();
  let checkedCurrent = false;

  let examQuestions = [];
  let examAnswers = {};
  let examTimerInterval = null;
  let examSecondsRemaining = CONFIG.timeLimitSeconds;

  let touchStartX = 0;
  let touchStartY = 0;

  function initExamSimulator() {
    const savedThreshold = localStorage.getItem(CONFIG.thresholdKey);
    if (savedThreshold) {
      masteryThreshold = parseInt(savedThreshold, 10);
      const sel = document.getElementById('threshold-select');
      if (sel) sel.value = masteryThreshold;
    }

    const savedStats = localStorage.getItem(CONFIG.storageKey);
    if (savedStats) {
      try {
        userStats = JSON.parse(savedStats);
      } catch (e) {
        userStats = {};
      }
    }

    initEventListeners();
    buildResetModal();
    updateHeaderStats();
    renderCurrentQuestion();
  }

  function initEventListeners() {
    window.addEventListener('keydown', event => {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      if (document.querySelector('.modal.active')) return;
      if (event.target.closest('input, textarea, select, [contenteditable="true"]')) return;

      if (event.key === 'ArrowLeft') {
        event.preventDefault();
        prevQuestion();
      } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        nextQuestion();
      }
    });

    window.addEventListener('touchstart', e => {
      if (e.touches.length === 1) {
        touchStartX = e.touches[0].clientX;
        touchStartY = e.touches[0].clientY;
      }
    }, { passive: true });

    window.addEventListener('touchend', e => {
      if (document.querySelector('.modal.active')) return;
      if (e.target.closest('input, select, textarea, button, pre')) return;

      const touchEndX = e.changedTouches[0].clientX;
      const touchEndY = e.changedTouches[0].clientY;
      const diffX = touchEndX - touchStartX;
      const diffY = touchEndY - touchStartY;

      if (Math.abs(diffX) > 60 && Math.abs(diffY) < 50) {
        if (diffX < 0) {
          nextQuestion();
        } else {
          prevQuestion();
        }
      }
    }, { passive: true });
  }

  function updateHeaderStats() {
    const totalEl = document.getElementById('stat-total');
    if (totalEl) totalEl.innerText = ALL_QUESTIONS.length;

    let masteredCount = 0;
    let totalAttempts = 0;
    let totalCorrect = 0;
    let weakCount = 0;

    ALL_QUESTIONS.forEach(q => {
      const s = userStats[q.id];
      if (s) {
        if (s.mastered) masteredCount++;
        if (s.streak === 0 && s.wrong > 0) weakCount++;
        totalAttempts += (s.correct + s.wrong);
        totalCorrect += s.correct;
      }
    });

    const masteredEl = document.getElementById('stat-mastered');
    if (masteredEl) masteredEl.innerText = masteredCount;

    const weakEl = document.getElementById('weak-count');
    if (weakEl) weakEl.innerText = weakCount;

    const accEl = document.getElementById('stat-acc');
    if (accEl) {
      const acc = totalAttempts > 0 ? Math.round((totalCorrect / totalAttempts) * 100) : 0;
      accEl.innerText = `${acc}%`;
    }

    const filtered = getFilteredQuestions();
    const activeEl = document.getElementById('stat-active');
    if (activeEl) activeEl.innerText = filtered.length;
  }

  function getFilteredQuestions() {
    if (currentMode === 'exam') return examQuestions;

    const searchInput = document.getElementById('search-input');
    const query = searchInput ? searchInput.value.trim().toLowerCase() : '';
    const hideMastered = document.getElementById('hide-mastered') ? document.getElementById('hide-mastered').checked : false;

    return ALL_QUESTIONS.filter(q => {
      const s = userStats[q.id];
      if (currentMode === 'weak') {
        const isWeak = s && s.streak === 0 && s.wrong > 0;
        if (!isWeak) return false;
      } else if (hideMastered && s && s.mastered) {
        return false;
      }

      if (query) {
        const numMatch = query.match(/^#?(\d+)$/);
        if (numMatch) {
          return q.id === parseInt(numMatch[1], 10);
        }
        const textMatch = (q.text || '').toLowerCase().includes(query);
        const domainMatch = (q.domain || '').toLowerCase().includes(query)
          || (DOMAIN_LABELS[q.domain] || '').toLowerCase().includes(query);
        const optMatch = (q.options || []).some(o => (o.text || '').toLowerCase().includes(query));
        const expMatch = (q.explanation || '').toLowerCase().includes(query);
        return textMatch || domainMatch || optMatch || expMatch;
      }
      return true;
    });
  }

  function setMode(mode) {
    currentMode = mode;
    currentIndex = 0;
    currentQuestionId = null;
    selectedAnswers.clear();
    checkedCurrent = false;

    ['study', 'exam', 'weak', 'memory'].forEach(m => {
      const tab = document.getElementById(`tab-${m}`);
      if (tab) tab.classList.remove('active');
    });
    const activeTab = document.getElementById(`tab-${mode}`);
    if (activeTab) activeTab.classList.add('active');

    const filtersEl = document.getElementById('study-filters');
    const examControls = document.getElementById('exam-controls');

    if (mode === 'exam') {
      if (filtersEl) filtersEl.style.display = 'none';
      if (examControls) examControls.style.display = 'flex';
      startExam();
    } else {
      if (filtersEl) filtersEl.style.display = 'flex';
      if (examControls) examControls.style.display = 'none';
      if (examTimerInterval) clearInterval(examTimerInterval);
      renderCurrentQuestion();
    }
  }

  function shuffleArray(array) {
    const arr = [...array];
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
    return arr;
  }

  function startExam() {
    const shuffled = shuffleArray(ALL_QUESTIONS);
    const count = Math.min(CONFIG.examCount, ALL_QUESTIONS.length);
    examQuestions = shuffled.slice(0, count);
    examAnswers = {};
    examSecondsRemaining = CONFIG.timeLimitSeconds;
    currentIndex = 0;
    currentQuestionId = null;

    if (examTimerInterval) clearInterval(examTimerInterval);
    updateTimerDisplay();

    examTimerInterval = setInterval(() => {
      examSecondsRemaining--;
      updateTimerDisplay();
      if (examSecondsRemaining <= 0) {
        clearInterval(examTimerInterval);
        alert('Time limit reached! Submitting exam automatically.');
        finishExam();
      }
    }, 1000);

    renderCurrentQuestion();
  }

  function updateTimerDisplay() {
    const timerEl = document.getElementById('exam-timer');
    if (!timerEl) return;
    const mins = Math.floor(examSecondsRemaining / 60);
    const secs = examSecondsRemaining % 60;
    timerEl.innerText = `${mins}:${secs < 10 ? '0' : ''}${secs}`;
  }

  function renderCurrentQuestion() {
    const filtered = getFilteredQuestions();
    const container = document.getElementById('quiz-container');
    if (!container) return;

    if (filtered.length === 0) {
      currentQuestionId = null;
      container.innerHTML = questionNavigationMarkup('0 of 0') + `
        <div class="question-card" style="text-align:center; padding:40px;">
          <h3>🎉 No pending questions in this filter!</h3>
          <p style="color:var(--text-muted); margin-top:10px;">You have mastered all matching questions or no questions matched your current search criteria.</p>
          <button style="margin-top:16px;" onclick="document.getElementById('hide-mastered').checked=false; AzApp.renderCurrentQuestion();">Show Mastered Questions</button>
        </div>
      `;
      updateHeaderStats();
      return;
    }

    if (currentQuestionId !== null) {
      const matchIdx = filtered.findIndex(q => q.id === currentQuestionId);
      if (matchIdx !== -1) {
        currentIndex = matchIdx;
      }
    }

    if (currentIndex >= filtered.length) currentIndex = 0;
    if (currentIndex < 0) currentIndex = filtered.length - 1;

    const q = filtered[currentIndex];
    currentQuestionId = q.id;
    selectedAnswers.clear();
    checkedCurrent = false;

    if (currentMode === 'exam' && examAnswers[q.id]) {
      selectedAnswers = new Set(examAnswers[q.id]);
    }

    const s = userStats[q.id] || { streak: 0, correct: 0, wrong: 0, mastered: false };
    const counterText = `${currentIndex + 1} of ${filtered.length}`;

    const isSingle = (q.type === 'single' || (q.select_count || 1) === 1);
    let reqBadge = `<span class="badge badge-req single">Single Choice</span>`;
    if (q.type === 'multiple' || q.select_count > 1) {
      reqBadge = `<span class="badge badge-req">Choose ${q.select_count}</span>`;
    }

    const statusBadge = q.review_status === 'ambiguous'
      ? `<span class="badge badge-ambiguous" title="${escapeHtml(q.review_note || '')}">⚠️ Review Note</span>`
      : `<span class="badge badge-verified">✓ Verified</span>`;

    let optionsMarkup = '';
    const isMemory = (currentMode === 'memory');

    (q.options || []).forEach(opt => {
      const key = opt.letter || opt.key;
      const isCorrect = q.correct.includes(key);
      const isSelected = selectedAnswers.has(key);

      let classes = 'option-label';
      let optTextHtml = escapeHtml(opt.text);
      if (isMemory) {
        classes += isCorrect ? ' memory-correct' : ' memory-dimmed';
        if (isCorrect && q.mnemonic && q.mnemonic.keywords) {
          optTextHtml = highlightMnemonicKeywords(opt.text, q.mnemonic.keywords);
        }
      } else if (isSelected) {
        classes += ' selected';
      }

      optionsMarkup += `
        <div class="${classes}" id="opt-${escapeHtml(key)}" onclick="AzApp.toggleOption('${escapeHtml(key)}')">
          <div class="option-box ${isSingle ? 'radio-box' : ''}"></div>
          <span class="option-prefix">${escapeHtml(key)}.</span>
          <span class="option-text">${optTextHtml}</span>
        </div>
      `;
    });

    let actionBtn = '';
    if (currentMode === 'exam') {
      actionBtn = `<button class="primary" onclick="AzApp.nextQuestion()">Next Question &gt;</button>`;
    } else if (currentMode !== 'memory') {
      actionBtn = `<button class="primary" id="btn-verify" onclick="AzApp.verifyAnswer()">Check Answer</button>`;
    }

    container.innerHTML = `
      ${questionNavigationMarkup(counterText, q.id)}
      <div class="question-card" id="card-${q.id}">
        <div class="q-meta">
          <div class="badges">
            <span class="badge badge-id">#${q.id}</span>
            <span class="badge badge-domain" title="${escapeHtml(DOMAIN_LABELS[q.domain] || '')}">${escapeHtml((q.domain || '').toUpperCase())}</span>
            ${reqBadge}
            ${statusBadge}
          </div>
          <div class="streak-indicator">
            Streak: <strong>${s.streak} / ${masteryThreshold}</strong>
            ${s.mastered ? '<span style="color:var(--success); margin-left:6px;">(Mastered)</span>' : ''}
            ${s.streak > 0 ? `<button style="padding:2px 8px; font-size:0.75rem; margin-left:8px;" onclick="AzApp.resetQuestionStreak(${q.id})">Reset</button>` : ''}
          </div>
        </div>

        <div class="q-text">${renderQuestionBody(q.text)}</div>
        <div class="options-container ${isSingle ? 'single-choice' : 'multi-choice'}">${optionsMarkup}</div>

        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;">
          ${actionBtn}
        </div>

        <div id="explanation-area" style="display:${isMemory ? 'block' : 'none'};">
          ${isMemory ? reviewExplanationMarkup(q) : ''}
        </div>
      </div>
      ${questionNavigationMarkup(counterText, q.id)}
    `;

    updateHeaderStats();
  }

  function questionNavigationMarkup(counterText, curId = '') {
    return `
      <div class="bottom-nav">
        <button type="button" class="nav-prev" onclick="AzApp.prevQuestion()" aria-label="Previous question">&lt; Previous</button>
        <div class="nav-middle">
          <form class="question-jump" onsubmit="AzApp.jumpToQuestion(event)">
            <label>Go to #</label>
            <input type="number" class="question-jump-input" min="1" max="${ALL_QUESTIONS.length}" step="1" value="${curId}" inputmode="numeric" aria-label="Question number to display" onfocus="this.select()" oninput="AzApp.syncJumpInputs(this.value)">
            <button type="submit">Go</button>
          </form>
          <span style="font-size:0.85rem; color:var(--text-muted);">${counterText}</span>
          <div class="q-jump-feedback" aria-live="polite"></div>
        </div>
        <button type="button" class="nav-next" onclick="AzApp.nextQuestion()" aria-label="Next question">Next &gt;</button>
      </div>
    `;
  }

  function toggleOption(key) {
    if (checkedCurrent || currentMode === 'memory') return;

    const filtered = getFilteredQuestions();
    const q = filtered[currentIndex];
    const maxSelect = q.select_count || 1;

    if (maxSelect === 1) {
      selectedAnswers.clear();
      selectedAnswers.add(key);
      document.querySelectorAll('.option-label').forEach(el => el.classList.remove('selected'));
      const el = document.getElementById(`opt-${key}`);
      if (el) el.classList.add('selected');
    } else {
      const el = document.getElementById(`opt-${key}`);
      if (selectedAnswers.has(key)) {
        selectedAnswers.delete(key);
        if (el) el.classList.remove('selected');
      } else {
        if (selectedAnswers.size >= maxSelect) {
          const firstKey = selectedAnswers.values().next().value;
          selectedAnswers.delete(firstKey);
          const firstEl = document.getElementById(`opt-${firstKey}`);
          if (firstEl) firstEl.classList.remove('selected');
        }
        selectedAnswers.add(key);
        if (el) el.classList.add('selected');
      }
    }

    if (currentMode === 'exam') {
      examAnswers[q.id] = Array.from(selectedAnswers);
    }
  }

  function verifyAnswer() {
    if (checkedCurrent || currentMode === 'memory') return;
    const filtered = getFilteredQuestions();
    const q = filtered[currentIndex];

    if (selectedAnswers.size === 0) {
      alert('Please select at least one option.');
      return;
    }

    checkedCurrent = true;
    const btnVerify = document.getElementById('btn-verify');
    if (btnVerify) btnVerify.disabled = true;

    const correctSet = new Set(q.correct);
    const userArr = Array.from(selectedAnswers);
    const isCorrect = userArr.length === q.correct.length && userArr.every(ans => correctSet.has(ans));

    if (!userStats[q.id]) userStats[q.id] = { streak: 0, correct: 0, wrong: 0, mastered: false };

    if (isCorrect) {
      userStats[q.id].streak++;
      userStats[q.id].correct++;
      if (userStats[q.id].streak >= masteryThreshold) {
        userStats[q.id].mastered = true;
      }
    } else {
      userStats[q.id].streak = 0;
      userStats[q.id].wrong++;
      userStats[q.id].mastered = false;
    }

    saveStats();
    updateHeaderStats();

    (q.options || []).forEach(opt => {
      const key = opt.letter || opt.key;
      const el = document.getElementById(`opt-${key}`);
      if (!el) return;

      if (correctSet.has(key)) {
        el.classList.add('correct-highlight');
        if (q.mnemonic && q.mnemonic.keywords) {
          const optTextEl = el.querySelector('.option-text');
          if (optTextEl) {
            optTextEl.innerHTML = highlightMnemonicKeywords(opt.text, q.mnemonic.keywords);
          }
        }
      } else if (selectedAnswers.has(key)) {
        el.classList.add('wrong-highlight');
      }
    });

    const expArea = document.getElementById('explanation-area');
    if (expArea) {
      expArea.innerHTML = reviewExplanationMarkup(q);
      expArea.style.display = 'block';
    }
  }

  function prevQuestion() { moveQuestion(-1); }
  function nextQuestion() { moveQuestion(1); }

  function moveQuestion(direction) {
    const filtered = getFilteredQuestions();
    if (filtered.length === 0) {
      renderCurrentQuestion();
      return;
    }

    const inFilteredIdx = filtered.findIndex(q => q.id === currentQuestionId);
    let targetIdx = 0;

    if (inFilteredIdx !== -1) {
      targetIdx = (inFilteredIdx + direction + filtered.length) % filtered.length;
    } else {
      const allIdx = ALL_QUESTIONS.findIndex(q => q.id === currentQuestionId);
      if (allIdx !== -1) {
        if (direction === 1) {
          let nextIdx = -1;
          for (let i = 0; i < filtered.length; i++) {
            const itemAllIdx = ALL_QUESTIONS.findIndex(item => item.id === filtered[i].id);
            if (itemAllIdx > allIdx) {
              nextIdx = i;
              break;
            }
          }
          targetIdx = (nextIdx !== -1) ? nextIdx : 0;
        } else {
          let prevIdx = -1;
          for (let i = filtered.length - 1; i >= 0; i--) {
            const itemAllIdx = ALL_QUESTIONS.findIndex(item => item.id === filtered[i].id);
            if (itemAllIdx < allIdx) {
              prevIdx = i;
              break;
            }
          }
          targetIdx = (prevIdx !== -1) ? prevIdx : (filtered.length - 1);
        }
      } else {
        targetIdx = (currentIndex + direction + filtered.length) % filtered.length;
      }
    }

    currentIndex = targetIdx;
    currentQuestionId = filtered[currentIndex] ? filtered[currentIndex].id : null;
    renderCurrentQuestion();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function syncJumpInputs(val) {
    document.querySelectorAll('.question-jump-input').forEach(input => {
      if (input !== document.activeElement) {
        input.value = val;
      }
    });
  }

  function showJumpFeedback(msg) {
    const feedbackEls = document.querySelectorAll('.q-jump-feedback');
    feedbackEls.forEach(el => {
      el.textContent = msg;
    });
    setTimeout(() => {
      feedbackEls.forEach(el => {
        if (el.textContent === msg) el.textContent = '';
      });
    }, 3500);
  }

  function jumpToQuestion(e) {
    if (e) e.preventDefault();

    let val = '';
    if (e && e.target) {
      const form = e.target.closest('form') || e.target;
      const input = form.querySelector('input');
      if (input && input.value) val = input.value;
    }

    if (!val) {
      const activeInput = document.querySelector('.question-jump-input:focus');
      if (activeInput && activeInput.value) val = activeInput.value;
    }

    if (!val) {
      const inputs = document.querySelectorAll('.question-jump-input');
      for (const input of inputs) {
        if (input.value && parseInt(input.value, 10) !== currentQuestionId) {
          val = input.value;
          break;
        }
      }
      if (!val && inputs.length > 0) {
        val = inputs[0].value;
      }
    }

    const targetId = parseInt(val, 10);
    if (isNaN(targetId)) return;

    const filtered = getFilteredQuestions();
    const idx = filtered.findIndex(q => q.id === targetId);

    if (idx !== -1) {
      currentIndex = idx;
      currentQuestionId = filtered[idx].id;
      renderCurrentQuestion();
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }

    const qTarget = ALL_QUESTIONS.find(q => q.id === targetId);
    if (!qTarget) {
      showJumpFeedback(`Question #${targetId} does not exist (1-${ALL_QUESTIONS.length}).`);
      return;
    }

    if (currentMode === 'exam') {
      showJumpFeedback(`Question #${targetId} is not in this exam.`);
      return;
    }

    let filterAdjusted = false;
    const hideMasteredEl = document.getElementById('hide-mastered');
    if (hideMasteredEl && hideMasteredEl.checked) {
      hideMasteredEl.checked = false;
      filterAdjusted = true;
    }

    const searchInput = document.getElementById('search-input');
    if (searchInput && searchInput.value) {
      searchInput.value = '';
      filterAdjusted = true;
    }

    if (currentMode === 'weak') {
      setMode('study');
      filterAdjusted = true;
    }

    const updatedFiltered = getFilteredQuestions();
    const newIdx = updatedFiltered.findIndex(q => q.id === targetId);
    if (newIdx !== -1) {
      currentIndex = newIdx;
      currentQuestionId = updatedFiltered[newIdx].id;
      renderCurrentQuestion();
      if (filterAdjusted) {
        showJumpFeedback(`Showing #${targetId} (filter unhidden)`);
      }
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }

  function onSearch() {
    currentIndex = 0;
    currentQuestionId = null;
    renderCurrentQuestion();
  }

  function finishExam() {
    if (examTimerInterval) clearInterval(examTimerInterval);

    let correctCount = 0;
    const domainStats = {};

    examQuestions.forEach(q => {
      if (!domainStats[q.domain]) domainStats[q.domain] = { total: 0, correct: 0 };
      domainStats[q.domain].total++;

      const userAns = examAnswers[q.id] || [];
      const correctSet = new Set(q.correct);
      const isCorrect = userAns.length === q.correct.length && userAns.every(a => correctSet.has(a));

      if (isCorrect) {
        correctCount++;
        domainStats[q.domain].correct++;
      }
    });

    const pct = examQuestions.length > 0 ? Math.round((correctCount / examQuestions.length) * 100) : 0;
    const passed = pct >= CONFIG.passingPercent;

    const domainOrder = ['cloud-concepts', 'architecture-services', 'management-governance'];
    const domKeys = domainOrder.filter(d => domainStats[d]).concat(
      Object.keys(domainStats).filter(d => !domainOrder.includes(d))
    );

    const domSummary = domKeys.map(d => {
      const s = domainStats[d];
      const label = DOMAIN_LABELS[d] || d.toUpperCase();
      return `<li><strong>${escapeHtml(label)}</strong> (<code>${escapeHtml(d)}</code>): ${s.correct} / ${s.total} (${Math.round((s.correct / s.total) * 100)}%)</li>`;
    }).join('');

    const container = document.getElementById('quiz-container');
    if (container) {
      container.innerHTML = `
        <div class="question-card" style="text-align:center; padding:30px;">
          <h2 style="color:${passed ? 'var(--success)' : 'var(--error)'}">${passed ? '🎉 PASSED!' : '❌ NOT PASSED'}</h2>
          <p style="font-size:1.2rem; margin:14px 0;">Final Score: <strong>${pct}%</strong> (Passing Threshold: ${CONFIG.passingPercent}%)</p>
          <p style="color:var(--text-muted); margin-bottom:20px;">Correct: ${correctCount} of ${examQuestions.length} questions</p>
          <div style="text-align:left; background:#0b1120; padding:16px; border-radius:8px; border:1px solid var(--border); max-width:520px; margin:0 auto 20px auto;">
            <h4 style="margin-bottom:8px; color:var(--accent);">AZ-900 Domain Breakdown:</h4>
            <ul style="padding-left:20px; font-size:0.9rem; line-height:1.7;">${domSummary}</ul>
          </div>
          <button class="primary" onclick="AzApp.setMode('study')">Return to Study Mode</button>
        </div>
      `;
    }
  }

  function updateThreshold(val) {
    masteryThreshold = parseInt(val, 10);
    localStorage.setItem(CONFIG.thresholdKey, masteryThreshold);
    Object.keys(userStats).forEach(id => {
      if (userStats[id]) {
        userStats[id].mastered = userStats[id].streak >= masteryThreshold;
      }
    });
    saveStats();
    updateHeaderStats();
    renderCurrentQuestion();
  }

  function resetQuestionStreak(qid) {
    if (userStats[qid]) {
      userStats[qid].streak = 0;
      userStats[qid].mastered = false;
      saveStats();
      updateHeaderStats();
      renderCurrentQuestion();
    }
  }

  function openResetModal() {
    buildResetModal();
    const m = document.getElementById('reset-modal');
    if (m) m.classList.add('active');
  }

  function closeResetModal() {
    const m = document.getElementById('reset-modal');
    if (m) m.classList.remove('active');
  }

  function buildResetModal() {
    const modalDomainsContainer = document.getElementById('modal-domains-list');
    if (!modalDomainsContainer) return;

    const domainCounts = {};
    ALL_QUESTIONS.forEach(q => {
      const d = q.domain || 'cloud-concepts';
      domainCounts[d] = (domainCounts[d] || 0) + 1;
    });

    const orderedDomains = ['cloud-concepts', 'architecture-services', 'management-governance'];
    let html = '';
    orderedDomains.forEach(d => {
      const cnt = domainCounts[d] || 0;
      const label = DOMAIN_LABELS[d] || d;
      html += `<button onclick="AzApp.resetDomain('${escapeHtml(d)}')">Reset ${escapeHtml(label)} (${escapeHtml(d)}) (${cnt} questions)</button>`;
    });
    html += `<button class="primary" onclick="AzApp.resetAll()">⚠️ Reset ALL Progress</button>`;
    modalDomainsContainer.innerHTML = html;
  }

  function resetDomain(domain) {
    ALL_QUESTIONS.filter(q => q.domain === domain).forEach(q => {
      if (userStats[q.id]) {
        userStats[q.id].streak = 0;
        userStats[q.id].mastered = false;
      }
    });
    saveStats();
    updateHeaderStats();
    closeResetModal();
    renderCurrentQuestion();
    alert(`Streaks for domain '${domain}' reset to 0.`);
  }

  function resetAll() {
    if (confirm('Are you sure you want to reset all AZ-900 question streaks back to 0?')) {
      userStats = {};
      saveStats();
      updateHeaderStats();
      closeResetModal();
      renderCurrentQuestion();
    }
  }

  function saveStats() {
    localStorage.setItem(CONFIG.storageKey, JSON.stringify(userStats));
  }

  function exportProgress() {
    const data = {
      examId: CONFIG.examId,
      exportedAt: new Date().toISOString(),
      stats: userStats,
      threshold: masteryThreshold
    };
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `azure_az900_backup_${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function importProgress(fileInput) {
    const file = fileInput.files[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = e => {
      try {
        const data = JSON.parse(e.target.result);
        if (data.stats) {
          userStats = data.stats;
          saveStats();
          if (data.threshold) {
            masteryThreshold = data.threshold;
            localStorage.setItem(CONFIG.thresholdKey, masteryThreshold);
            const sel = document.getElementById('threshold-select');
            if (sel) sel.value = masteryThreshold;
          }
          updateHeaderStats();
          renderCurrentQuestion();
          alert('Progress successfully imported!');
        } else {
          alert('Invalid backup file format.');
        }
      } catch (err) {
        alert('Error reading backup file: ' + err.message);
      }
    };
    reader.readAsText(file);
    fileInput.value = '';
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function optionReference(letter) {
    return `<span class="option-ref" aria-label="Option ${letter}">${letter}</span>`;
  }

  function highlightOptionReferences(text) {
    const optionAVerbs = /^(?:is|are|was|were|does|doesn't|did|describes?|states?|says?|claims?|means?|refers?|confuses?|overstates?|misstates?|predicts?|assumes?|identifies?|matches?|contradicts?|requires?|allows?|cannot|can|fails?|succeeds?|applies|covers?|represents?|gives?|points?|omits?|provides?|lists?|includes?|uses?|creates?|returns?|shows?|depends?|indicates?|supports?|confirms?|suggests?|reverses?|reflects?|adds?|assigns?|places?|proposes?|makes?|limits?|synchronizes?|restricts?|drops?|invents?|mentions?|names?|converts?|recommends?|substitutes?|treats?|combines?|specifies|prescribes?|violates?|replaces?|eliminates?|qualifies|disregards?|presupposes?|overlooks?|ignores?|excludes?|follows?|must|should|isn't|aren't)\b/;

    return text.split(/(<[^>]+>)/g).map(part => {
      if (part.startsWith('<')) return part;
      return part.replace(/(?<![\w$*–-])[A-F](?![\w$*–-])/g, (letter, offset) => {
        if (letter !== 'A') return optionReference(letter);

        const before = part.slice(0, offset);
        const after = part.slice(offset + 1);
        const explicitReference = /\b(?:options?|choices?|answers?)\s+$/i.test(before);
        const referenceList = /[A-F]\s*(?:,\s*(?:and|or)?|and|or|\/|through)\s*$/.test(before);
        const referenceSuffix = /^\s*(?:[,.:)/]|['’]s\b|and\b|or\b|through\b)/.test(after);
        const quotedReference = /[“"‘']\s*$/.test(before) && /^["”’']/.test(after);
        const description = after.trimStart().replace(/^(?:incorrectly|wrongly|falsely|correctly|also|never|only|partially|similarly|already|properly)\s+/, '');

        if (explicitReference || referenceList || referenceSuffix || quotedReference ||
            optionAVerbs.test(description) || part.trim() === 'A') {
          return optionReference(letter);
        }
        return letter;
      });
    }).join('');
  }

  function renderExplanationText(text) {
    const rendered = escapeHtml(text)
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/`([^`]+)`/g, '<code class="inline-code">$1</code>');

    return rendered.split(/(<code class="inline-code">[\s\S]*?<\/code>)/g)
      .map(part => part.startsWith('<code class="inline-code">') ? part : highlightOptionReferences(part))
      .join('')
      .replace(/\r?\n/g, '<br>');
  }

  function renderExplanation(text) {
    const source = String(text || '');
    const blockPattern = /```(?:[a-z0-9_-]+)?\s*\n?([\s\S]*?)```/gi;
    let html = '';
    let lastIndex = 0;
    let match;
    while ((match = blockPattern.exec(source)) !== null) {
      html += renderExplanationText(source.slice(lastIndex, match.index));
      html += `<pre class="code-block explanation-code"><code>${escapeHtml(match[1].trim())}</code></pre>`;
      lastIndex = blockPattern.lastIndex;
    }
    html += renderExplanationText(source.slice(lastIndex));
    return html;
  }

  function highlightMnemonicKeywords(text, keywords) {
    const escaped = escapeHtml(text || '');
    if (!keywords || !keywords.length) return escaped;
    const sorted = [...keywords]
      .filter(k => k && String(k).trim().length > 1)
      .sort((a, b) => b.length - a.length);

    let result = escaped;
    sorted.forEach(kw => {
      const trimmed = escapeHtml(String(kw).trim());
      const escapedKw = trimmed.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      const boundaryPrefix = /^\w/.test(trimmed) ? '\\b' : '';
      const boundarySuffix = /\w$/.test(trimmed) ? '\\b' : '';
      const regex = new RegExp(`(${boundaryPrefix}${escapedKw}${boundarySuffix})`, 'gi');
      result = result.split(/(<[^>]+>)/g).map(part => {
        if (part.startsWith('<')) return part;
        return part.replace(regex, '<mark class="mnemonic-kw">$1</mark>');
      }).join('');
    });
    return result;
  }

  function renderMnemonicMarkup(q) {
    if (!q || !q.mnemonic) return '';
    const m = q.mnemonic;
    const keywords = (m.keywords || []).filter(Boolean);
    const anchor = m.anchor || '';

    if (!keywords.length && !anchor) return '';

    const tagsHtml = keywords.map(kw => `<span class="mnemonic-tag">${escapeHtml(kw)}</span>`).join('');
    const keywordsRow = tagsHtml
      ? `<div class="mnemonic-keywords-row">
           <span class="mnemonic-label">🔑 Key Discriminators:</span>
           <div class="mnemonic-tags">${tagsHtml}</div>
         </div>`
      : '';

    const anchorHtml = anchor
      ? `<div class="mnemonic-hook">
           <span class="mnemonic-hook-icon">⚡</span>
           <div><strong>Memory Hook:</strong> ${escapeHtml(anchor)}</div>
         </div>`
      : '';

    return `
      <div class="mnemonic-card">
        <div class="mnemonic-header">
          <div class="mnemonic-title">🧠 Memory Anchor &amp; Clues</div>
          <span class="mnemonic-badge">Active Recall</span>
        </div>
        ${keywordsRow}
        ${anchorHtml}
      </div>
    `;
  }

  function reviewExplanationMarkup(q) {
    const mnemonicBox = renderMnemonicMarkup(q);
    const note = q.review_note
      ? `<div class="review-note"><strong>Review Note</strong><br>${renderExplanationText(q.review_note)}</div>`
      : '';

    const refs = (q.sources || []).filter(ref =>
      /^https:\/\/(?:learn|docs|azure|www)\.microsoft\.com\//.test(ref.url)
    );
    const links = refs.map(ref => `
      <a href="${escapeHtml(ref.url)}" target="_blank" rel="noopener noreferrer">
        🔗 ${escapeHtml(ref.title || 'Microsoft Learn Documentation')}
      </a>
    `).join('');

    const docSection = links
      ? `<div class="learn-reference"><strong>Microsoft Learn Documentation</strong>${links}</div>`
      : '';

    return `
      ${mnemonicBox}
      <div class="explanation-box">
        <div class="explanation-title">💡 Detailed Explanation &amp; Analysis</div>
        ${note}
        <div class="explanation-body">${renderExplanation(q.explanation)}</div>
        ${docSection}
      </div>
    `;
  }

  function renderQuestionBody(text) {
    if (!text) return '';
    const formatted = String(text)
      .replace(/([^\n])\n(\s*1\.\s+)/g, '$1\n\n$2')
      .replace(/\n(\d+\.\s+[^\n]+)\n(?!\s*(?:\d+\.|`))([^\n])/g, '\n$1\n\n$2')
      .replace(/([.!?:])\s+(?=(?:Which|What|How|When|Where|Why|To what|In which|For which|From which|At what|Under what|Choose)\b[^?]*\?(?:\s*\(Choose[^)]*\))?\s*$)/i, '$1\n\n');

    const blockPattern = /```(?:[a-z0-9_-]+)?\s*\n?([\s\S]*?)```/gi;
    let result = '';
    let lastIndex = 0;
    let match;
    while ((match = blockPattern.exec(formatted)) !== null) {
      result += renderInlineBodyText(formatted.slice(lastIndex, match.index));
      result += `<pre class="code-block"><code>${escapeHtml(match[1].trim())}</code></pre>`;
      lastIndex = blockPattern.lastIndex;
    }
    result += renderInlineBodyText(formatted.slice(lastIndex));
    return result;
  }

  function renderInlineBodyText(segment) {
    return escapeHtml(segment).replace(/`([^`\n]+)`/g, '<code class="inline-code">$1</code>');
  }

  global.AzApp = {
    init: initExamSimulator,
    updateHeaderStats,
    renderCurrentQuestion,
    setMode,
    toggleOption,
    verifyAnswer,
    prevQuestion,
    nextQuestion,
    jumpToQuestion,
    syncJumpInputs,
    onSearch,
    finishExam,
    updateThreshold,
    resetQuestionStreak,
    openResetModal,
    closeResetModal,
    resetDomain,
    resetAll,
    exportProgress,
    importProgress
  };

  window.addEventListener('DOMContentLoaded', initExamSimulator);
})(window);
</script>
</body>
</html>
"""


def compile_html() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Missing dataset file: {DATA_PATH}. Run build_az900_dataset.py first.")

    questions = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    validate_questions(questions)

    counts = {
        "cloud-concepts": sum(1 for q in questions if q["domain"] == "cloud-concepts"),
        "architecture-services": sum(1 for q in questions if q["domain"] == "architecture-services"),
        "management-governance": sum(1 for q in questions if q["domain"] == "management-governance"),
    }

    # Safely serialize JSON for inline <script> embedding while keeping pure RFC 8259 JSON
    raw_json = json.dumps(questions, ensure_ascii=False, separators=(",", ":"))
    safe_json = raw_json.replace("</", "<\\/")

    html = (
        HTML_TEMPLATE
        .replace("__TOTAL_QUESTIONS__", str(len(questions)))
        .replace("__COUNT_CLOUD__", str(counts["cloud-concepts"]))
        .replace("__COUNT_ARCH__", str(counts["architecture-services"]))
        .replace("__COUNT_GOV__", str(counts["management-governance"]))
        .replace("__QUESTIONS_JSON__", safe_json)
    )

    OUTPUT_HTML.write_text(html, encoding="utf-8")
    if HUB_DATA_PATH.parent.exists():
        HUB_DATA_PATH.write_text(json.dumps(questions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Synced hub dataset -> {HUB_DATA_PATH}")
    print(f"Compiled {OUTPUT_HTML} ({OUTPUT_HTML.stat().st_size:,} bytes, {len(questions)} questions).")
    print(f"Domain counts: {counts}")


if __name__ == "__main__":
    try:
        compile_html()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
