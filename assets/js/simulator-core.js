/**
 * Exam Simulator Core Engine
 * Unified engine for Oracle 1Z0-078, 1Z0-083, and Microsoft AZ-900 simulators.
 * Supports Active Recall Drill, SRS Due Queue, Concept Clusters, Option Shuffle,
 * Realistic Exam Simulation (Flag, Navigator Grid, Post-Exam Review), and Readiness Analytics.
 */

(function (global) {
  'use strict';

  const DISPLAY_LETTERS = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'];

  let config = {
    examId: '',
    examTitle: '',
    examBadge: '',
    dataPath: '',
    examCount: 60,
    timeLimitSeconds: 7200,
    passingPercent: 65,
    domainWeights: null,
    storageKey: '',
    thresholdKey: '',
    historyKey: '',
    metaKey: '',
    legacyStorageKey: '',
    legacyThresholdKey: '',
    backupPrefix: 'oracle',
    docSectionTitle: 'Oracle 19c Documentation',
    docUrlRegex: /^https:\/\/docs\.oracle\.com\//
  };

  let ALL_QUESTIONS = [];
  let currentIndex = 0;
  let currentQuestionId = null;
  let userStats = {};
  let examHistory = [];
  let masteryThreshold = 3;
  let currentMode = 'study'; // 'study', 'due', 'exam', 'weak', 'memory', 'exam-review'

  let activeFilters = {
    domain: null,
    choice: null,
    status: null,
    cluster: null,
    clusterTitle: null
  };

  let selectedAnswers = new Set();
  let checkedCurrent = false;
  let hintStage = 0;
  let usedHintCurrent = false;
  let memoryRevealStage = 0; // 0 = Prompt, 1 = Clues Revealed, 2 = Answer Revealed

  let uiPrefs = {
    shuffleStudy: false,
    showExcludeHints: false,
    memorySubMode: 'drill',
    syncExamToStats: true,
    examSelectionMode: 'weighted'
  };

  let studyOptionOrders = {};
  let examQuestions = [];
  let examAnswers = {};
  let examFlagged = new Set();
  let examOptionOrders = {};
  let examTimerInterval = null;
  let examInitialSeconds = 7200;
  let examSecondsRemaining = 7200;
  let examGridFilter = 'all';

  let lastExamSession = null;
  let examReviewState = {
    filter: 'all',
    questions: [],
    index: 0
  };

  // Touch swipe support for tablets/phones
  let touchStartX = 0;
  let touchStartY = 0;

  function storageGet(key) {
    return global.CertStorage ? global.CertStorage.StorageAdapter.get(key) : localStorage.getItem(key);
  }

  function storageSet(key, value) {
    if (global.CertStorage) {
      global.CertStorage.StorageAdapter.set(key, value);
    } else {
      localStorage.setItem(key, String(value));
    }
  }

  function loadUiPrefs() {
    if (global.CertStorage && typeof global.CertStorage.readUiPrefs === 'function') {
      uiPrefs = global.CertStorage.readUiPrefs();
    }
    const shuffleCb = document.getElementById('shuffle-options');
    if (shuffleCb) shuffleCb.checked = Boolean(uiPrefs.shuffleStudy);
    const examModeSel = document.getElementById('exam-mode-select');
    if (examModeSel) examModeSel.value = uiPrefs.examSelectionMode || 'weighted';
    const syncCb = document.getElementById('exam-sync-stats');
    if (syncCb) syncCb.checked = uiPrefs.syncExamToStats !== false;
  }

  function saveUiPrefs(patch) {
    uiPrefs = Object.assign({}, uiPrefs, patch || {});
    if (global.CertStorage && typeof global.CertStorage.writeUiPrefs === 'function') {
      uiPrefs = global.CertStorage.writeUiPrefs(uiPrefs);
    }
  }

  function loadStatsAndThresholdFromStorage() {
    if (global.CertStorage && config.examId) {
      const state = global.CertStorage.readExamState(config.examId);
      masteryThreshold = state.threshold;
      const sel = document.getElementById('threshold-select');
      if (sel) sel.value = String(masteryThreshold);
      userStats = state.stats || {};
      examHistory = state.history || [];
      updateHistoryButtonBadge();
      return;
    }

    const savedThreshold = storageGet(config.thresholdKey);
    if (savedThreshold) {
      const parsedThreshold = parseInt(savedThreshold, 10);
      if (!isNaN(parsedThreshold) && parsedThreshold > 0) {
        masteryThreshold = parsedThreshold;
        const sel = document.getElementById('threshold-select');
        if (sel) sel.value = String(masteryThreshold);
      }
    }

    const savedStats = storageGet(config.storageKey);
    if (savedStats) {
      try {
        const parsedStats = JSON.parse(savedStats);
        userStats = parsedStats && typeof parsedStats === 'object' ? parsedStats : {};
      } catch (e) {
        userStats = {};
      }
    } else {
      userStats = {};
    }

    const savedHistory = storageGet(config.historyKey);
    if (savedHistory) {
      try {
        const parsedHistory = JSON.parse(savedHistory);
        examHistory = Array.isArray(parsedHistory) ? parsedHistory : [];
      } catch (e) {
        examHistory = [];
      }
    } else {
      examHistory = [];
    }
    updateHistoryButtonBadge();
  }

  function readMeta() {
    if (global.CertStorage && config.examId) {
      return global.CertStorage.readExamState(config.examId).meta;
    }
    if (!config.metaKey) return { resetAt: 0, thresholdUpdatedAt: 0, historyResetAt: 0 };
    try {
      const parsed = JSON.parse(storageGet(config.metaKey) || '{}');
      return {
        resetAt: Number(parsed.resetAt) || 0,
        thresholdUpdatedAt: Number(parsed.thresholdUpdatedAt) || 0,
        historyResetAt: Number(parsed.historyResetAt) || 0
      };
    } catch (e) {
      return { resetAt: 0, thresholdUpdatedAt: 0, historyResetAt: 0 };
    }
  }

  function writeMeta(patch) {
    if (!config.metaKey) return;
    const next = Object.assign(readMeta(), patch);
    storageSet(config.metaKey, JSON.stringify(next));
  }

  function updateHistoryButtonBadge() {
    const countEl = document.getElementById('history-count');
    if (countEl) {
      countEl.textContent = String(examHistory.length);
    }
  }

  function reloadFromStorage() {
    if (!config.storageKey) return;
    loadStatsAndThresholdFromStorage();
    if (ALL_QUESTIONS.length > 0) {
      updateHeaderStats();
      updateCardStreakIndicator(getCurrentQuestion());
      const historyModal = document.getElementById('history-modal');
      if (historyModal && historyModal.classList.contains('active')) {
        renderHistoryModalBody();
      }
      const readinessModal = document.getElementById('readiness-modal');
      if (readinessModal && readinessModal.classList.contains('active')) {
        renderReadinessModalBody();
      }
    }
  }

  function applyCatalogDomMetadata(entry) {
    if (!entry) return;
    if (entry.pageTitle) document.title = entry.pageTitle;

    const brandBadge = document.querySelector('header .brand-badge');
    if (brandBadge && (entry.examBadge || entry.badge)) {
      brandBadge.textContent = entry.examBadge || entry.badge;
    }
    const brandTitle = document.querySelector('header .brand h1');
    if (brandTitle && entry.examTitle) {
      brandTitle.textContent = entry.examTitle;
    }
    const searchInput = document.getElementById('search-input');
    if (searchInput && entry.searchPlaceholder) {
      searchInput.placeholder = entry.searchPlaceholder;
    }
    const examSummary = document.querySelector('#exam-controls .exam-summary-label') || document.querySelector('#exam-controls > div:first-child');
    if (examSummary && entry.examCount && entry.timeLimitSeconds) {
      const mins = Math.round(entry.timeLimitSeconds / 60);
      examSummary.innerHTML = `Exam Mode: <strong>${entry.examCount} Random Questions</strong> (Time Limit: ${mins} mins)`;
    }
    const timerEl = document.getElementById('exam-timer');
    if (timerEl && entry.timeLimitSeconds) {
      const mins = Math.floor(entry.timeLimitSeconds / 60);
      const secs = entry.timeLimitSeconds % 60;
      timerEl.textContent = `${mins}:${secs < 10 ? '0' : ''}${secs}`;
    }
    const resetHint = document.querySelector('#reset-modal p');
    if (resetHint && entry.resetHint) {
      resetHint.textContent = entry.resetHint;
    }
  }

  async function initFromCatalog(examId, catalogPath = '../data/catalog.json') {
    if (global.CertStorage) {
      await global.CertStorage.loadCatalog(catalogPath);
      const entry = global.CertStorage.getExamConfig(examId);
      if (entry) {
        applyCatalogDomMetadata(entry);
        const prepared = Object.assign({}, entry);
        if (!prepared.examId) prepared.examId = entry.id || examId;
        if (!prepared.examBadge) prepared.examBadge = entry.badge;
        if (!prepared.docUrlRegex && prepared.docUrlPattern) {
          prepared.docUrlRegex = new RegExp(prepared.docUrlPattern);
        }
        initExamSimulator(prepared);
        return;
      }
    }
    initExamSimulator({ examId: examId });
  }

  function initExamSimulator(userConfig) {
    const normalized = Object.assign({}, userConfig);
    if (!normalized.examId && normalized.id) {
      normalized.examId = normalized.id;
    }
    if (!normalized.docUrlRegex && normalized.docUrlPattern) {
      normalized.docUrlRegex = new RegExp(normalized.docUrlPattern);
    }
    config = Object.assign(config, normalized);

    if (!config.storageKey) config.storageKey = `oracle_dba_stats_${config.examId}`;
    if (!config.thresholdKey) config.thresholdKey = `oracle_dba_threshold_${config.examId}`;
    if (!config.historyKey) config.historyKey = `oracle_dba_history_${config.examId}`;
    if (!config.metaKey) config.metaKey = `oracle_dba_meta_${config.examId}`;

    migrateLegacyStorage();
    loadUiPrefs();
    loadStatsAndThresholdFromStorage();
    initEventListeners();

    if (Array.isArray(global.__EMBEDDED_EXAM_DATA__) && global.__EMBEDDED_EXAM_DATA__.length > 0) {
      ALL_QUESTIONS = global.__EMBEDDED_EXAM_DATA__;
      buildResetModal();
      updateHeaderStats();
      renderCurrentQuestion();
      return;
    }

    fetch(config.dataPath)
      .then(response => {
        if (!response.ok) throw new Error(`HTTP error ${response.status}`);
        return response.json();
      })
      .then(questions => {
        ALL_QUESTIONS = questions;
        buildResetModal();
        updateHeaderStats();
        renderCurrentQuestion();
      })
      .catch(err => {
        console.error('Failed to load exam data:', err);
        const container = document.getElementById('quiz-container');
        if (container) {
          container.innerHTML = `
            <div class="question-card" style="text-align:center; padding:30px; border-color:var(--error);">
              <h3 style="color:var(--error);">Failed to load questions dataset</h3>
              <p style="color:var(--text-muted); margin-top:8px;">${escapeHtml(err.message)}</p>
              <button class="primary" style="margin-top:16px;" onclick="location.reload()">Retry</button>
            </div>
          `;
        }
      });
  }

  function migrateLegacyStorage() {
    if (config.legacyStorageKey && !localStorage.getItem(config.storageKey)) {
      const legacyData = localStorage.getItem(config.legacyStorageKey);
      if (legacyData) {
        localStorage.setItem(config.storageKey, legacyData);
      }
    }
    if (config.legacyThresholdKey && !localStorage.getItem(config.thresholdKey)) {
      const legacyThreshold = localStorage.getItem(config.legacyThresholdKey);
      if (legacyThreshold) {
        localStorage.setItem(config.thresholdKey, legacyThreshold);
      }
    }
  }

  function initEventListeners() {
    window.addEventListener('keydown', event => {
      if (event.altKey || event.ctrlKey || event.metaKey) return;
      if (document.querySelector('.modal.active')) {
        if (event.key === 'Escape') {
          document.querySelectorAll('.modal.active').forEach(m => m.classList.remove('active'));
        }
        return;
      }
      if (event.target.closest('input, textarea, select, [contenteditable="true"]')) return;

      if (event.key === 'ArrowLeft') {
        event.preventDefault();
        prevQuestion();
        return;
      }
      if (event.key === 'ArrowRight') {
        event.preventDefault();
        nextQuestion();
        return;
      }

      if (currentMode === 'memory' && uiPrefs.memorySubMode === 'drill') {
        if (event.key === ' ') {
          event.preventDefault();
          advanceMemoryReveal();
          return;
        }
        if (memoryRevealStage === 2) {
          const ratingByKey = { '1': 'again', '2': 'hard', '3': 'good', '4': 'easy' };
          if (ratingByKey[event.key]) {
            event.preventDefault();
            rateMemoryCard(ratingByKey[event.key]);
            return;
          }
        }
      }

      if (currentMode === 'study' || currentMode === 'weak' || currentMode === 'due') {
        if (event.key === 'h' || event.key === 'H') {
          event.preventDefault();
          showHint();
          return;
        }
        if (event.key === 'Enter') {
          event.preventDefault();
          if (checkedCurrent) {
            nextQuestion();
          } else {
            verifyAnswer();
          }
          return;
        }
      }

      if (currentMode === 'exam' && (event.key === 'f' || event.key === 'F')) {
        event.preventDefault();
        toggleExamFlag();
        return;
      }

      // Numeric 1..8 or letter A..H selects option by visual order
      if ((currentMode === 'study' || currentMode === 'weak' || currentMode === 'due' || currentMode === 'exam') && !checkedCurrent) {
        let visualIdx = -1;
        if (/^[1-8]$/.test(event.key)) {
          visualIdx = parseInt(event.key, 10) - 1;
        } else if (/^[a-h]$/i.test(event.key)) {
          visualIdx = event.key.toUpperCase().charCodeAt(0) - 65;
        }
        if (visualIdx >= 0) {
          const optEls = document.querySelectorAll('#quiz-container .options-container .option-label');
          if (optEls[visualIdx]) {
            event.preventDefault();
            const origKey = optEls[visualIdx].getAttribute('data-orig-key');
            if (origKey) toggleOption(origKey);
          }
        }
      }
    });

    // Touch swipe gestures for tablets and mobiles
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

    window.addEventListener('storage', e => {
      if (!e.key || e.key === config.storageKey || e.key === config.thresholdKey || e.key === config.historyKey || e.key === config.metaKey) {
        reloadFromStorage();
      }
    });
  }

  function updateHeaderStats() {
    const totalEl = document.getElementById('stat-total');
    if (totalEl) totalEl.innerText = ALL_QUESTIONS.length;

    let masteredCount = 0;
    let totalAttempts = 0;
    let totalCorrect = 0;
    let weakCount = 0;
    let dueCount = 0;
    const now = Date.now();

    ALL_QUESTIONS.forEach(q => {
      const s = userStats[q.id];
      if (s) {
        if (s.mastered) masteredCount++;
        if (s.streak === 0 && s.wrong > 0) weakCount++;
        if (global.CertSRS && global.CertSRS.isQuestionDue(s, now)) dueCount++;
        totalAttempts += (s.correct + s.wrong);
        totalCorrect += s.correct;
      }
    });

    const masteredEl = document.getElementById('stat-mastered');
    if (masteredEl) masteredEl.innerText = masteredCount;

    const weakEl = document.getElementById('weak-count');
    if (weakEl) weakEl.innerText = weakCount;

    const dueEl = document.getElementById('due-count');
    if (dueEl) dueEl.innerText = dueCount;

    const accEl = document.getElementById('stat-acc');
    if (accEl) {
      const acc = totalAttempts > 0 ? Math.round((totalCorrect / totalAttempts) * 100) : 0;
      accEl.innerText = `${acc}%`;
    }

    const filtered = getFilteredQuestions();
    const activeEl = document.getElementById('stat-active');
    if (activeEl) activeEl.innerText = filtered.length;
  }

  function getQuestionDomain(q) {
    return String((q && q.domain) || '').trim().toLowerCase();
  }

  function getQuestionSelectCount(q) {
    if (q && (q.type === 'multiple' || (q.select_count && q.select_count > 1))) {
      return q.select_count || 2;
    }
    return 1;
  }

  function getQuestionStatus(q) {
    return q && q.review_status === 'ambiguous' ? 'ambiguous' : 'verified';
  }

  function hasActiveBadgeFilters() {
    return Boolean(activeFilters.domain || activeFilters.choice !== null || activeFilters.status || activeFilters.cluster);
  }

  function resetBadgeFilters() {
    activeFilters.domain = null;
    activeFilters.choice = null;
    activeFilters.status = null;
    activeFilters.cluster = null;
    activeFilters.clusterTitle = null;
  }

  function matchesBadgeFilters(q) {
    if (activeFilters.domain && getQuestionDomain(q) !== activeFilters.domain) {
      return false;
    }
    if (activeFilters.choice !== null && getQuestionSelectCount(q) !== activeFilters.choice) {
      return false;
    }
    if (activeFilters.status && getQuestionStatus(q) !== activeFilters.status) {
      return false;
    }
    if (activeFilters.cluster && (!q.mnemonic || q.mnemonic.cluster_id !== activeFilters.cluster)) {
      return false;
    }
    return true;
  }

  function matchesSearchQuery(q, query) {
    if (!query) return true;
    const numMatch = query.match(/^#?(\d+)$/);
    if (numMatch) {
      return q.id === parseInt(numMatch[1], 10);
    }
    const textMatch = (q.text || '').toLowerCase().includes(query);
    const domainMatch = (q.domain || '').toLowerCase().includes(query);
    const optMatch = (q.options || []).some(o => (o.text || '').toLowerCase().includes(query));
    const expMatch = (q.explanation || '').toLowerCase().includes(query);
    const mn = q.mnemonic || {};
    const mnMatch = (mn.rule || '').toLowerCase().includes(query) ||
      (mn.cluster_title || '').toLowerCase().includes(query) ||
      (mn.keywords || []).some(k => k.toLowerCase().includes(query));
    return textMatch || domainMatch || optMatch || expMatch || mnMatch;
  }

  function getFilteredQuestions() {
    if (currentMode === 'exam') return examQuestions;
    if (currentMode === 'exam-review') return examReviewState.questions || [];

    const searchInput = document.getElementById('search-input');
    const query = searchInput ? searchInput.value.trim().toLowerCase() : '';
    const hideMastered = document.getElementById('hide-mastered') ? document.getElementById('hide-mastered').checked : false;

    let baseList = ALL_QUESTIONS;
    if (currentMode === 'due') {
      baseList = global.CertSRS
        ? global.CertSRS.getDueQueue(ALL_QUESTIONS, userStats, Date.now())
        : ALL_QUESTIONS.filter(q => {
            const s = userStats[q.id];
            return s && s.streak === 0 && s.wrong > 0;
          });
    }

    return baseList.filter(q => {
      const s = userStats[q.id];
      if (currentMode === 'weak') {
        const isWeak = s && s.streak === 0 && s.wrong > 0;
        if (!isWeak) return false;
      } else if (currentMode !== 'due' && hideMastered && s && s.mastered) {
        return false;
      }

      if (!matchesBadgeFilters(q)) {
        return false;
      }

      return matchesSearchQuery(q, query);
    });
  }

  function setMode(mode) {
    currentMode = mode;
    currentIndex = 0;
    currentQuestionId = null;
    selectedAnswers.clear();
    checkedCurrent = false;
    hintStage = 0;
    usedHintCurrent = false;
    memoryRevealStage = 0;

    ['study', 'due', 'exam', 'weak', 'memory'].forEach(m => {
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
    } else if (mode === 'exam-review') {
      if (filtersEl) filtersEl.style.display = 'none';
      if (examControls) examControls.style.display = 'none';
      if (examTimerInterval) clearInterval(examTimerInterval);
      renderCurrentQuestion();
    } else {
      if (filtersEl) filtersEl.style.display = 'flex';
      if (examControls) examControls.style.display = 'none';
      if (examTimerInterval) clearInterval(examTimerInterval);
      renderCurrentQuestion();
    }
  }

  // Fisher-Yates (Knuth) unbiased shuffle algorithm
  function shuffleArray(array) {
    const arr = [...array];
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
    return arr;
  }

  function selectExamQuestions(selectionMode = 'weighted') {
    const totalCount = Math.min(config.examCount || 60, ALL_QUESTIONS.length);
    if (totalCount === 0) return [];

    const weights = config.domainWeights;
    if (!weights || typeof weights !== 'object' || Object.keys(weights).length === 0) {
      const pool = selectionMode === 'adaptive' ? prioritizeAdaptive(ALL_QUESTIONS) : shuffleArray(ALL_QUESTIONS);
      return pool.slice(0, totalCount);
    }

    const byDomain = {};
    ALL_QUESTIONS.forEach(q => {
      const d = getQuestionDomain(q) || 'general';
      if (!byDomain[d]) byDomain[d] = [];
      byDomain[d].push(q);
    });

    const domains = Object.keys(byDomain);
    const orderedByDomain = {};
    domains.forEach(d => {
      orderedByDomain[d] = selectionMode === 'adaptive'
        ? prioritizeAdaptive(byDomain[d])
        : shuffleArray(byDomain[d]);
    });

    let weightSum = 0;
    domains.forEach(d => {
      weightSum += (Number(weights[d]) > 0 ? Number(weights[d]) : 0);
    });
    if (weightSum <= 0) {
      return shuffleArray(ALL_QUESTIONS).slice(0, totalCount);
    }

    const quotas = {};
    const remainders = [];
    let assigned = 0;

    domains.forEach(d => {
      const w = (Number(weights[d]) || 0) / weightSum;
      const exact = totalCount * w;
      const cap = orderedByDomain[d].length;
      const qCount = Math.min(cap, Math.floor(exact));
      quotas[d] = qCount;
      assigned += qCount;
      remainders.push({ domain: d, rem: exact - Math.floor(exact), spare: cap - qCount });
    });

    // Distribute remainder across domains with spare capacity
    let safety = totalCount * 2;
    while (assigned < totalCount && safety > 0) {
      safety--;
      remainders.sort((a, b) => (b.spare > 0 ? 1 : 0) - (a.spare > 0 ? 1 : 0) || b.rem - a.rem);
      const target = remainders.find(r => r.spare > 0);
      if (!target) break;
      quotas[target.domain] += 1;
      target.spare -= 1;
      target.rem = 0;
      assigned += 1;
    }

    const picked = [];
    domains.forEach(d => {
      picked.push(...orderedByDomain[d].slice(0, quotas[d]));
    });
    return shuffleArray(picked);
  }

  function prioritizeAdaptive(questions) {
    const now = Date.now();
    const tierWeakDue = [];
    const tierUnseen = [];
    const tierProgress = [];
    const tierMastered = [];

    questions.forEach(q => {
      const s = userStats[q.id];
      if (!s) {
        tierUnseen.push(q);
      } else if ((s.streak === 0 && s.wrong > 0) || (global.CertSRS && global.CertSRS.isQuestionDue(s, now))) {
        tierWeakDue.push(q);
      } else if (s.mastered) {
        tierMastered.push(q);
      } else {
        tierProgress.push(q);
      }
    });

    return [
      ...shuffleArray(tierWeakDue),
      ...shuffleArray(tierUnseen),
      ...shuffleArray(tierProgress),
      ...shuffleArray(tierMastered)
    ];
  }

  function buildOptionOrderForQuestion(q, shouldShuffle) {
    const opts = q.options || [];
    const keys = opts.map(o => o.letter || o.key);
    return shouldShuffle ? shuffleArray(keys) : keys;
  }

  function getOrderedOptions(q) {
    const opts = q.options || [];
    const byKey = new Map();
    opts.forEach(o => byKey.set(o.letter || o.key, o));

    let orderKeys = null;
    if (currentMode === 'exam') {
      if (!examOptionOrders[q.id]) {
        examOptionOrders[q.id] = buildOptionOrderForQuestion(q, true);
      }
      orderKeys = examOptionOrders[q.id];
    } else if (currentMode === 'exam-review') {
      orderKeys = (lastExamSession && lastExamSession.optionOrders && lastExamSession.optionOrders[q.id])
        || opts.map(o => o.letter || o.key);
    } else if (uiPrefs.shuffleStudy) {
      if (!studyOptionOrders[q.id]) {
        studyOptionOrders[q.id] = buildOptionOrderForQuestion(q, true);
      }
      orderKeys = studyOptionOrders[q.id];
    } else {
      orderKeys = opts.map(o => o.letter || o.key);
    }

    const ordered = [];
    const origToDisplay = {};
    orderKeys.forEach((origKey, idx) => {
      const opt = byKey.get(origKey);
      if (!opt) return;
      const displayLetter = DISPLAY_LETTERS[idx] || origKey;
      origToDisplay[origKey] = displayLetter;
      ordered.push({
        opt: opt,
        origKey: origKey,
        displayLetter: displayLetter
      });
    });

    return { ordered: ordered, origToDisplay: origToDisplay };
  }

  function startExam() {
    if (examTimerInterval) clearInterval(examTimerInterval);

    if (ALL_QUESTIONS.length === 0) {
      examQuestions = [];
      examAnswers = {};
      examFlagged = new Set();
      examOptionOrders = {};
      updateExamProgressBadge();
      renderCurrentQuestion();
      return;
    }

    examQuestions = selectExamQuestions(uiPrefs.examSelectionMode || 'weighted');
    examAnswers = {};
    examFlagged = new Set();
    examOptionOrders = {};
    examQuestions.forEach(q => {
      examOptionOrders[q.id] = buildOptionOrderForQuestion(q, true);
    });

    examInitialSeconds = config.timeLimitSeconds || 7200;
    examSecondsRemaining = examInitialSeconds;
    currentIndex = 0;
    currentQuestionId = null;

    updateTimerDisplay();
    updateExamProgressBadge();

    examTimerInterval = setInterval(() => {
      examSecondsRemaining--;
      updateTimerDisplay();
      if (examSecondsRemaining <= 0) {
        clearInterval(examTimerInterval);
        examSecondsRemaining = 0;
        updateTimerDisplay();
        alert('Time limit reached! Submitting exam automatically.');
        finishExam({ timedOut: true });
      }
    }, 1000);

    renderCurrentQuestion();
  }

  function updateExamProgressBadge() {
    const ansEl = document.getElementById('exam-answered-count');
    const totEl = document.getElementById('exam-total-count');
    const flagEl = document.getElementById('exam-flagged-count');
    let answered = 0;
    examQuestions.forEach(q => {
      if (examAnswers[q.id] && examAnswers[q.id].length > 0) answered++;
    });
    if (ansEl) ansEl.textContent = String(answered);
    if (totEl) totEl.textContent = String(examQuestions.length);
    if (flagEl) flagEl.textContent = String(examFlagged.size);
  }

  function updateTimerDisplay() {
    const timerEl = document.getElementById('exam-timer');
    if (!timerEl) return;
    const mins = Math.floor(examSecondsRemaining / 60);
    const secs = examSecondsRemaining % 60;
    timerEl.innerText = `${mins}:${secs < 10 ? '0' : ''}${secs}`;
  }

  function getBadgeDescriptor(type, value) {
    if (type === 'domain') {
      const val = String(value || '').trim().toLowerCase();
      return { type: 'domain', value: val, label: val.toUpperCase(), cls: 'badge-domain' };
    }
    if (type === 'choice') {
      const count = parseInt(value, 10) || 1;
      const isSingle = count === 1;
      return {
        type: 'choice',
        value: String(count),
        label: isSingle ? 'Single Choice' : `Choose ${count}`,
        cls: isSingle ? 'badge-req single' : 'badge-req'
      };
    }
    if (type === 'cluster') {
      return {
        type: 'cluster',
        value: String(value || ''),
        label: `🧩 ${activeFilters.clusterTitle || value}`,
        cls: 'badge-cluster'
      };
    }
    const isAmbiguous = value === 'ambiguous';
    return {
      type: 'status',
      value: isAmbiguous ? 'ambiguous' : 'verified',
      label: isAmbiguous ? '⚠️ Ambiguous' : '✓ Verified',
      cls: isAmbiguous ? 'badge-ambiguous' : 'badge-verified'
    };
  }

  function renderBadgeButton(descriptor, isActive, title) {
    const titleAttr = title ? ` title="${escapeHtml(title)}"` : '';
    if (currentMode === 'exam' || currentMode === 'exam-review') {
      return `<span class="badge ${descriptor.cls}"${titleAttr}>${escapeHtml(descriptor.label)}</span>`;
    }
    return `<button type="button" class="badge ${descriptor.cls} badge-filter${isActive ? ' active' : ''}" data-filter-type="${descriptor.type}" data-filter-value="${escapeHtml(descriptor.value)}" aria-pressed="${isActive}"${titleAttr} onclick="OracleApp.toggleBadgeFilter(this.dataset.filterType, this.dataset.filterValue)">${escapeHtml(descriptor.label)}${isActive ? '<span class="badge-filter-x" aria-hidden="true">×</span>' : ''}</button>`;
  }

  function renderQuestionBadges(q) {
    const domain = getQuestionDomain(q);
    const selectCount = getQuestionSelectCount(q);
    const status = getQuestionStatus(q);

    const items = [];
    if (domain) {
      items.push({ descriptor: getBadgeDescriptor('domain', domain), isActive: activeFilters.domain === domain, notePrefix: '' });
    }
    items.push({ descriptor: getBadgeDescriptor('choice', selectCount), isActive: activeFilters.choice === selectCount, notePrefix: '' });
    items.push({
      descriptor: getBadgeDescriptor('status', status),
      isActive: activeFilters.status === status,
      notePrefix: q.review_note ? `${q.review_note} — ` : ''
    });

    const badgesHtml = items.map(({ descriptor, isActive, notePrefix }) => {
      const title = (currentMode === 'exam' || currentMode === 'exam-review')
        ? (notePrefix ? q.review_note : '')
        : `${notePrefix}${isActive ? `Active filter: ${descriptor.label} (click to clear)` : `Filter by ${descriptor.label}`}`;
      return renderBadgeButton(descriptor, isActive, title);
    }).join('');

    return `<span class="badge badge-id">#${q.id}</span>${badgesHtml}`;
  }

  function renderActiveFiltersBar() {
    const filtersEl = document.getElementById('study-filters');
    if (!filtersEl) return;

    let bar = document.getElementById('active-badge-filters');
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'active-badge-filters';
      bar.className = 'active-filters-bar';
      filtersEl.appendChild(bar);
    }

    if (currentMode === 'exam' || currentMode === 'exam-review' || !hasActiveBadgeFilters()) {
      bar.style.display = 'none';
      bar.innerHTML = '';
      return;
    }

    const chips = [
      activeFilters.domain ? getBadgeDescriptor('domain', activeFilters.domain) : null,
      activeFilters.choice !== null ? getBadgeDescriptor('choice', activeFilters.choice) : null,
      activeFilters.status ? getBadgeDescriptor('status', activeFilters.status) : null,
      activeFilters.cluster ? getBadgeDescriptor('cluster', activeFilters.cluster) : null
    ].filter(Boolean);

    const chipsHtml = chips.map(c => `
      <button type="button" class="badge ${c.cls} active-filter-chip" data-filter-type="${c.type}" data-filter-value="${escapeHtml(c.value)}" title="Remove ${escapeHtml(c.label)} filter" onclick="OracleApp.toggleBadgeFilter(this.dataset.filterType, this.dataset.filterValue)">
        ${escapeHtml(c.label)}<span class="badge-filter-x" aria-hidden="true">×</span>
      </button>
    `).join('');

    bar.innerHTML = `
      <span class="active-filters-label">Active filters:</span>
      <div class="active-filters-chips">${chipsHtml}</div>
      <button type="button" class="clear-filters-btn" onclick="OracleApp.clearBadgeFilters()">Clear all</button>
    `;
    bar.style.display = 'flex';
  }

  function applyBadgeFilterUpdate() {
    const filtered = getFilteredQuestions();
    if (currentQuestionId !== null) {
      const matchPos = filtered.findIndex(q => q.id === currentQuestionId);
      if (matchPos !== -1) {
        currentIndex = matchPos;
        const badgesEl = document.querySelector('#quiz-container .q-meta .badges');
        if (badgesEl) {
          badgesEl.innerHTML = renderQuestionBadges(filtered[matchPos]);
        }
        const counterText = `${currentIndex + 1} of ${filtered.length}`;
        document.querySelectorAll('.q-counter').forEach(el => {
          el.textContent = counterText;
        });
        renderActiveFiltersBar();
        updateHeaderStats();
        return;
      }
    }

    currentIndex = 0;
    currentQuestionId = null;
    renderCurrentQuestion();
  }

  function toggleBadgeFilter(filterType, rawValue) {
    if (currentMode === 'exam' || currentMode === 'exam-review') return;

    let normalized;
    if (filterType === 'domain') {
      normalized = String(rawValue || '').trim().toLowerCase();
      if (!normalized) return;
    } else if (filterType === 'choice') {
      normalized = parseInt(rawValue, 10);
      if (isNaN(normalized)) return;
    } else if (filterType === 'status') {
      normalized = String(rawValue || '').trim().toLowerCase();
      if (normalized !== 'ambiguous' && normalized !== 'verified') return;
    } else if (filterType === 'cluster') {
      normalized = String(rawValue || '').trim();
      if (!normalized) return;
      if (activeFilters.cluster === normalized) {
        activeFilters.cluster = null;
        activeFilters.clusterTitle = null;
      } else {
        activeFilters.cluster = normalized;
      }
      applyBadgeFilterUpdate();
      return;
    } else {
      return;
    }

    if (activeFilters[filterType] === normalized) {
      activeFilters[filterType] = null;
    } else {
      activeFilters[filterType] = normalized;
      const searchInput = document.getElementById('search-input');
      if (searchInput && /^#?\d+$/.test(searchInput.value.trim())) {
        searchInput.value = '';
      }
    }

    applyBadgeFilterUpdate();
  }

  function filterByCluster(clusterId, clusterTitle) {
    if (currentMode === 'exam' || currentMode === 'exam-review') return;
    if (!clusterId) return;
    activeFilters.cluster = clusterId;
    activeFilters.clusterTitle = clusterTitle || clusterId;
    const searchInput = document.getElementById('search-input');
    if (searchInput && /^#?\d+$/.test(searchInput.value.trim())) {
      searchInput.value = '';
    }
    currentIndex = 0;
    currentQuestionId = null;
    renderCurrentQuestion();
  }

  function clearBadgeFilters() {
    resetBadgeFilters();
    applyBadgeFilterUpdate();
  }

  function clearAllFilters() {
    resetBadgeFilters();
    const searchInput = document.getElementById('search-input');
    if (searchInput) searchInput.value = '';
    applyBadgeFilterUpdate();
  }

  function highlightOptionText(text, keywords, matchMode, cssClass) {
    if (global.MnemonicUI && typeof global.MnemonicUI.highlightKeywords === 'function') {
      return global.MnemonicUI.highlightKeywords(text, keywords, matchMode, cssClass);
    }
    return highlightMnemonicKeywords(text, keywords);
  }

  function renderMemoryToolbarMarkup() {
    const isDrill = uiPrefs.memorySubMode !== 'scan';
    return `
      <div class="memory-toolbar">
        <div class="segmented-toggle" role="group" aria-label="Memory sub-mode">
          <button type="button" id="btn-mem-drill" class="${isDrill ? 'active' : ''}" onclick="OracleApp.toggleMemorySubMode('drill')">⚡ Recall Drill</button>
          <button type="button" id="btn-mem-scan" class="${!isDrill ? 'active' : ''}" onclick="OracleApp.toggleMemorySubMode('scan')">👁️ Rapid Scan</button>
        </div>
        <div class="memory-toolbar-right">
          <label class="filter-label" style="font-size:0.82rem;">
            <input type="checkbox" id="toggle-exclude-hints" ${uiPrefs.showExcludeHints ? 'checked' : ''} onchange="OracleApp.toggleExcludeHints(this.checked)">
            ⛔ Exclude shortcuts
          </label>
          <button type="button" onclick="OracleApp.openCheatSheetModal()">📋 Cheat Sheet</button>
        </div>
      </div>
    `;
  }

  function renderSrsRatingBar(q) {
    if (!global.CertSRS) return '';
    const previews = global.CertSRS.previewIntervals(userStats[q.id], Date.now());
    return `
      <div class="srs-rating-bar">
        <span class="srs-rating-prompt">Rate recall to schedule next review:</span>
        <div class="srs-rating-buttons">
          <button type="button" class="srs-btn srs-again" onclick="OracleApp.rateMemoryCard('again')">
            <span>Again <small>(1)</small></span>
            <span class="srs-interval">${previews.again}</span>
          </button>
          <button type="button" class="srs-btn srs-hard" onclick="OracleApp.rateMemoryCard('hard')">
            <span>Hard <small>(2)</small></span>
            <span class="srs-interval">${previews.hard}</span>
          </button>
          <button type="button" class="srs-btn srs-good" onclick="OracleApp.rateMemoryCard('good')">
            <span>Good <small>(3)</small></span>
            <span class="srs-interval">${previews.good}</span>
          </button>
          <button type="button" class="srs-btn srs-easy" onclick="OracleApp.rateMemoryCard('easy')">
            <span>Easy <small>(4)</small></span>
            <span class="srs-interval">${previews.easy}</span>
          </button>
        </div>
      </div>
    `;
  }

  function renderCurrentQuestion() {
    if (currentMode === 'exam-review') {
      renderExamReviewQuestion();
      return;
    }

    const filtered = getFilteredQuestions();
    const container = document.getElementById('quiz-container');
    if (!container) return;

    if (filtered.length === 0) {
      currentQuestionId = null;
      const hideMasteredEl = document.getElementById('hide-mastered');
      const hideMasteredChecked = Boolean(hideMasteredEl && hideMasteredEl.checked);
      const searchInput = document.getElementById('search-input');
      const hasSearch = Boolean(searchInput && searchInput.value.trim());
      const hasFilters = hasActiveBadgeFilters() || hasSearch;

      const actions = [];
      if (hasFilters) {
        actions.push(`<button type="button" class="primary" onclick="OracleApp.clearAllFilters()">Clear Filters</button>`);
      }
      if (hideMasteredChecked && currentMode !== 'due' && currentMode !== 'weak') {
        actions.push(`<button type="button" onclick="document.getElementById('hide-mastered').checked=false; OracleApp.renderCurrentQuestion();">Show Mastered Questions</button>`);
      }

      const emptyMsg = currentMode === 'due'
        ? 'No SRS reviews due right now! Great consistency.'
        : 'You have mastered all questions or no questions matched your search criteria.';

      container.innerHTML = (currentMode === 'memory' ? renderMemoryToolbarMarkup() : '') +
        questionNavigationMarkup('0 of 0') + `
        <div class="question-card" style="text-align:center; padding:40px;">
          <h3>🎉 No pending questions in this filter!</h3>
          <p style="color:var(--text-muted); margin-top:10px;">${emptyMsg}</p>
          <div style="margin-top:16px; display:flex; justify-content:center; gap:10px; flex-wrap:wrap;">
            ${actions.join('')}
          </div>
        </div>
      `;
      renderActiveFiltersBar();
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
    const isSameRenderedQuestion = (currentQuestionId === q.id);
    currentQuestionId = q.id;
    selectedAnswers.clear();
    checkedCurrent = false;
    if (!isSameRenderedQuestion || currentMode !== 'memory') {
      hintStage = 0;
      usedHintCurrent = false;
    }
    if (!isSameRenderedQuestion && currentMode === 'memory') {
      memoryRevealStage = 0;
    }

    if (currentMode === 'exam' && examAnswers[q.id]) {
      selectedAnswers = new Set(examAnswers[q.id]);
    }

    const counterText = `${currentIndex + 1} of ${filtered.length}`;
    const isSingle = getQuestionSelectCount(q) === 1;
    const isMemory = (currentMode === 'memory');
    const isDrill = isMemory && (uiPrefs.memorySubMode !== 'scan');
    const isAnswerRevealed = isMemory && (!isDrill || memoryRevealStage >= 2);
    const isClueRevealed = isMemory && (!isDrill || memoryRevealStage >= 1);

    const { ordered, origToDisplay } = getOrderedOptions(q);
    const matchMode = (q.mnemonic && q.mnemonic.match_mode) || 'token';

    let optionsMarkup = '';
    ordered.forEach(({ opt, origKey, displayLetter }) => {
      const isCorrect = q.correct.includes(origKey);
      const isSelected = selectedAnswers.has(origKey);

      let classes = 'option-label';
      let optTextHtml = escapeHtml(opt.text);

      if (isAnswerRevealed) {
        classes += isCorrect ? ' memory-correct' : ' memory-dimmed';
        if (isCorrect && q.mnemonic && q.mnemonic.keywords) {
          optTextHtml = highlightOptionText(opt.text, q.mnemonic.keywords, matchMode, 'mnemonic-kw');
        } else if (!isCorrect && uiPrefs.showExcludeHints && q.mnemonic && q.mnemonic.exclude_keywords) {
          optTextHtml = highlightOptionText(opt.text, q.mnemonic.exclude_keywords, matchMode, 'mnemonic-exclude');
        }
      } else if (isMemory) {
        classes += ' memory-neutral';
      } else if (isSelected) {
        classes += ' selected';
      }

      const clickAttr = isMemory ? '' : `onclick="OracleApp.toggleOption('${origKey}')"`;
      optionsMarkup += `
        <div class="${classes}" id="opt-${origKey}" data-orig-key="${origKey}" data-display-letter="${displayLetter}" ${clickAttr}>
          <div class="option-box ${isSingle ? 'radio-box' : ''}"></div>
          <span class="option-prefix">${displayLetter}.</span>
          <span class="option-text">${optTextHtml}</span>
        </div>
      `;
    });

    // Stem triggers highlighting: active immediately in Memory Mode; hidden until Hint/Verify in Study/Weak/Due/Exam
    const showStemTriggers = isMemory || checkedCurrent || hintStage >= 1;
    const stemHtml = renderQuestionBody(q.text, showStemTriggers ? (q.mnemonic && q.mnemonic.stem_triggers) : null);

    let actionBtn = '';
    let explanationHtml = '';
    let explanationDisplay = 'none';
    let flagBtnHtml = '';

    if (currentMode === 'exam') {
      const isFlagged = examFlagged.has(q.id);
      flagBtnHtml = `<button type="button" id="btn-exam-flag" class="btn-flag ${isFlagged ? 'active' : ''}" onclick="OracleApp.toggleExamFlag()" title="Flag question for review (F)">${isFlagged ? '🚩 Flagged' : '🏳️ Flag'}</button>`;
      actionBtn = `<button type="button" class="primary" onclick="OracleApp.nextQuestion()">Next Question &gt;</button>`;
    } else if (isMemory) {
      if (isDrill && memoryRevealStage === 0) {
        actionBtn = `
          <div style="display:flex; gap:10px; flex-wrap:wrap;">
            <button type="button" class="primary" id="btn-drill-clue" onclick="OracleApp.advanceMemoryReveal()">💡 Show Clues (Space)</button>
            <button type="button" id="btn-drill-reveal" onclick="OracleApp.advanceMemoryReveal(2)">👁️ Reveal Answer</button>
          </div>
        `;
      } else if (isDrill && memoryRevealStage === 1) {
        actionBtn = `<button type="button" class="primary" id="btn-drill-reveal" onclick="OracleApp.advanceMemoryReveal(2)">👁️ Reveal Answer (Space)</button>`;
        explanationDisplay = 'block';
        explanationHtml = global.MnemonicUI
          ? global.MnemonicUI.renderMnemonicCard(q, { showExclude: uiPrefs.showExcludeHints, hintOnly: true })
          : renderMnemonicMarkup(q);
      } else {
        explanationDisplay = 'block';
        explanationHtml = reviewExplanationMarkup(q, origToDisplay) + (isDrill ? renderSrsRatingBar(q) : '');
      }
    } else {
      actionBtn = `
        <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
          <button type="button" class="primary" id="btn-verify" onclick="OracleApp.verifyAnswer()">Check Answer</button>
          <button type="button" id="btn-hint" class="btn-hint" onclick="OracleApp.showHint()" title="Show progressive clue without revealing the option letter (H)">💡 Hint (H)</button>
        </div>
      `;
    }

    container.innerHTML = `
      ${isMemory ? renderMemoryToolbarMarkup() : ''}
      ${questionNavigationMarkup(counterText, q.id)}
      <div class="question-card" id="card-${q.id}">
        <div class="q-meta">
          <div class="badges">
            ${renderQuestionBadges(q)}
          </div>
          <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
            ${flagBtnHtml}
            <div class="streak-indicator" id="streak-indicator">
              ${renderStreakIndicatorHtml(q)}
            </div>
          </div>
        </div>

        <div class="q-text" id="q-text">${stemHtml}</div>
        <div id="hint-area" style="display:none;"></div>
        <div class="options-container ${isSingle ? 'single-choice' : 'multi-choice'}">${optionsMarkup}</div>

        <div class="card-actions-row">
          ${actionBtn}
        </div>

        <div id="explanation-area" style="display:${explanationDisplay};">
          ${explanationHtml}
        </div>
      </div>
      ${questionNavigationMarkup(counterText, q.id)}
    `;

    renderActiveFiltersBar();
    updateHeaderStats();
  }

  function toggleMemorySubMode(subMode) {
    const next = subMode === 'scan' ? 'scan' : 'drill';
    saveUiPrefs({ memorySubMode: next });
    memoryRevealStage = 0;
    renderCurrentQuestion();
  }

  function advanceMemoryReveal(targetStage) {
    if (currentMode !== 'memory' || uiPrefs.memorySubMode !== 'drill') return;
    if (typeof targetStage === 'number') {
      memoryRevealStage = targetStage;
    } else {
      memoryRevealStage = Math.min(2, memoryRevealStage + 1);
    }
    renderCurrentQuestion();
  }

  function rateMemoryCard(rating) {
    const q = getCurrentQuestion();
    if (!q || !global.CertSRS) return;
    userStats[q.id] = global.CertSRS.applyReview(userStats[q.id], rating, masteryThreshold, Date.now());
    saveStats();
    updateHeaderStats();
    memoryRevealStage = 0;
    nextQuestion();
  }

  function showHint() {
    if (checkedCurrent || currentMode === 'exam' || currentMode === 'memory' || currentMode === 'exam-review') return;
    const q = getCurrentQuestion();
    if (!q || !q.mnemonic) return;

    usedHintCurrent = true;
    hintStage = Math.min(2, hintStage + 1);

    const qTextEl = document.getElementById('q-text');
    if (qTextEl) {
      qTextEl.innerHTML = renderQuestionBody(q.text, q.mnemonic.stem_triggers);
    }

    const hintEl = document.getElementById('hint-area');
    const hintBtn = document.getElementById('btn-hint');
    if (hintEl) {
      const m = q.mnemonic;
      const trigs = (m.stem_triggers || []).map(t => `<span class="cs-trig">${escapeHtml(t)}</span>`).join(' ');
      const kwsHtml = hintStage >= 2
        ? `<div style="margin-top:8px;"><strong>🔑 Exclusive Keywords:</strong> ${(m.keywords || []).map(k => `<span class="mnemonic-tag">${escapeHtml(k)}</span>`).join(' ')}</div>`
        : `<div style="margin-top:6px; font-size:0.8rem; color:var(--text-muted);">Press <strong>Hint</strong> again to reveal the exclusive discriminator keywords (streak will be preserved, not incremented).</div>`;

      hintEl.innerHTML = `
        <div class="hint-banner">
          <div><strong>🧩 Concept:</strong> ${escapeHtml(m.cluster_title || q.domain)} &nbsp;|&nbsp; <strong>⚡ Trigger:</strong> ${trigs}</div>
          ${kwsHtml}
        </div>
      `;
      hintEl.style.display = 'block';
    }
    if (hintBtn) {
      hintBtn.textContent = hintStage >= 2 ? '💡 All Clues Shown' : '💡 Reveal Keywords (H)';
      if (hintStage >= 2) hintBtn.disabled = true;
    }
  }

  function toggleExcludeHints(checked) {
    saveUiPrefs({ showExcludeHints: Boolean(checked) });
    renderCurrentQuestion();
  }

  function toggleShuffleStudy(checked) {
    saveUiPrefs({ shuffleStudy: Boolean(checked) });
    studyOptionOrders = {};
    renderCurrentQuestion();
  }

  function setExamSelectionMode(mode) {
    const val = mode === 'adaptive' ? 'adaptive' : 'weighted';
    saveUiPrefs({ examSelectionMode: val });
    if (currentMode === 'exam') {
      startExam();
    }
  }

  function toggleExamSyncStats(checked) {
    saveUiPrefs({ syncExamToStats: Boolean(checked) });
  }

  function toggleExamFlag() {
    if (currentMode !== 'exam') return;
    const q = getCurrentQuestion();
    if (!q) return;
    if (examFlagged.has(q.id)) {
      examFlagged.delete(q.id);
    } else {
      examFlagged.add(q.id);
    }
    const btn = document.getElementById('btn-exam-flag');
    if (btn) {
      const active = examFlagged.has(q.id);
      btn.classList.toggle('active', active);
      btn.textContent = active ? '🚩 Flagged' : '🏳️ Flag';
    }
    updateExamProgressBadge();
  }

  function renderStreakIndicatorHtml(q) {
    if (!q) return '';
    const s = userStats[q.id] || { streak: 0, correct: 0, wrong: 0, mastered: false };
    let dueBadge = '';
    if (s.nextReviewAt && global.CertSRS) {
      const now = Date.now();
      if (s.nextReviewAt <= now) {
        dueBadge = `<span class="due-pill due-now" title="Scheduled for review now">Due</span>`;
      } else {
        const diffHrs = Math.round((s.nextReviewAt - now) / 3600000);
        const label = diffHrs < 24 ? `${Math.max(1, diffHrs)}h` : `${Math.round(diffHrs / 24)}d`;
        dueBadge = `<span class="due-pill" title="Next SRS review">Next: ${label}</span>`;
      }
    }
    return `
      Streak: <strong>${s.streak} / ${masteryThreshold}</strong>
      ${s.mastered ? '<span style="color:var(--success); margin-left:6px;">(Mastered)</span>' : ''}
      ${dueBadge}
      ${s.streak > 0 ? `<button type="button" style="padding:2px 8px; font-size:0.75rem; margin-left:8px;" onclick="OracleApp.resetQuestionStreak(${q.id})">Reset</button>` : ''}
    `;
  }

  function updateCardStreakIndicator(q) {
    const el = document.getElementById('streak-indicator');
    if (el && q) {
      el.innerHTML = renderStreakIndicatorHtml(q);
    }
  }

  function questionNavigationMarkup(counterText, curId = '') {
    return `
      <div class="bottom-nav">
        <button type="button" class="nav-prev" onclick="OracleApp.prevQuestion()" aria-label="Previous question">&lt; Previous</button>
        <div class="nav-middle">
          <form class="question-jump" novalidate onsubmit="OracleApp.jumpToQuestion(event)">
            <label>Go to #</label>
            <input type="number" class="question-jump-input" min="1" max="${ALL_QUESTIONS.length}" step="1" value="${curId}" inputmode="numeric" aria-label="Question number to display" onfocus="this.select()" oninput="OracleApp.syncJumpInputs(this.value)">
            <button type="submit">Go</button>
          </form>
          <span class="q-counter" style="font-size:0.85rem; color:var(--text-muted);">${counterText}</span>
          <div class="q-jump-feedback" aria-live="polite"></div>
        </div>
        <button type="button" class="nav-next" onclick="OracleApp.nextQuestion()" aria-label="Next question">Next &gt;</button>
      </div>
    `;
  }

  function getCurrentQuestion() {
    if (currentMode === 'exam-review') {
      return examReviewState.questions[examReviewState.index] || null;
    }
    if (currentQuestionId !== null) {
      const match = ALL_QUESTIONS.find(q => q.id === currentQuestionId);
      if (match) return match;
    }
    const filtered = getFilteredQuestions();
    return filtered[currentIndex] || null;
  }

  function toggleOption(key) {
    if (checkedCurrent || currentMode === 'memory' || currentMode === 'exam-review') return;

    const q = getCurrentQuestion();
    if (!q) return;
    const maxSelect = getQuestionSelectCount(q);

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
      updateExamProgressBadge();
    }
  }

  function verifyAnswer() {
    if (checkedCurrent || currentMode === 'memory' || currentMode === 'exam-review') return;
    const q = getCurrentQuestion();
    if (!q) return;

    if (selectedAnswers.size === 0) {
      alert('Please select at least one option.');
      return;
    }

    checkedCurrent = true;
    const btnVerify = document.getElementById('btn-verify');
    if (btnVerify) btnVerify.disabled = true;
    const btnHint = document.getElementById('btn-hint');
    if (btnHint) btnHint.disabled = true;

    const correctSet = new Set(q.correct);
    const userArr = Array.from(selectedAnswers);
    const isCorrect = userArr.length === q.correct.length && userArr.every(ans => correctSet.has(ans));
    const now = Date.now();

    if (global.CertSRS) {
      const rating = !isCorrect ? 'again' : (usedHintCurrent ? 'hint' : 'good');
      userStats[q.id] = global.CertSRS.applyReview(userStats[q.id], rating, masteryThreshold, now);
    } else {
      if (!userStats[q.id]) userStats[q.id] = { streak: 0, correct: 0, wrong: 0, mastered: false };
      if (isCorrect && !usedHintCurrent) {
        userStats[q.id].streak++;
        userStats[q.id].correct++;
        if (userStats[q.id].streak >= masteryThreshold) {
          userStats[q.id].mastered = true;
        }
      } else if (isCorrect && usedHintCurrent) {
        userStats[q.id].correct++;
      } else {
        userStats[q.id].streak = 0;
        userStats[q.id].wrong++;
        userStats[q.id].mastered = false;
      }
      userStats[q.id].updatedAt = now;
    }

    saveStats();
    updateHeaderStats();
    updateCardStreakIndicator(q);

    // Highlight stem triggers after checking
    const qTextEl = document.getElementById('q-text');
    if (qTextEl && q.mnemonic && q.mnemonic.stem_triggers) {
      qTextEl.innerHTML = renderQuestionBody(q.text, q.mnemonic.stem_triggers);
    }

    const matchMode = (q.mnemonic && q.mnemonic.match_mode) || 'token';
    const { ordered, origToDisplay } = getOrderedOptions(q);

    ordered.forEach(({ opt, origKey }) => {
      const el = document.getElementById(`opt-${origKey}`);
      if (!el) return;
      const optTextEl = el.querySelector('.option-text');

      if (correctSet.has(origKey)) {
        el.classList.add('correct-highlight');
        if (optTextEl && q.mnemonic && q.mnemonic.keywords) {
          optTextEl.innerHTML = highlightOptionText(opt.text, q.mnemonic.keywords, matchMode, 'mnemonic-kw');
        }
      } else {
        if (selectedAnswers.has(origKey)) {
          el.classList.add('wrong-highlight');
        }
        if (optTextEl && uiPrefs.showExcludeHints && q.mnemonic && q.mnemonic.exclude_keywords) {
          optTextEl.innerHTML = highlightOptionText(opt.text, q.mnemonic.exclude_keywords, matchMode, 'mnemonic-exclude');
        }
      }
    });

    const expArea = document.getElementById('explanation-area');
    if (expArea) {
      const hintNote = (isCorrect && usedHintCurrent)
        ? `<div class="hint-used-note">💡 Answered with Hint — streak preserved at ${userStats[q.id].streak}/${masteryThreshold} and scheduled for follow-up review in 12h.</div>`
        : '';
      expArea.innerHTML = hintNote + reviewExplanationMarkup(q, origToDisplay);
      expArea.style.display = 'block';
    }
  }

  function findTargetIndexAfterRemoval(filtered, curId, direction) {
    const bankIndexById = new Map();
    ALL_QUESTIONS.forEach((q, idx) => bankIndexById.set(q.id, idx));

    const curBankIndex = bankIndexById.get(curId);
    if (curBankIndex === undefined) {
      return direction > 0
        ? Math.min(currentIndex, filtered.length - 1)
        : Math.max(currentIndex - 1, 0);
    }

    if (direction > 0) {
      const nextIdx = filtered.findIndex(q => bankIndexById.get(q.id) > curBankIndex);
      return nextIdx !== -1 ? nextIdx : 0;
    }

    for (let i = filtered.length - 1; i >= 0; i--) {
      if (bankIndexById.get(filtered[i].id) < curBankIndex) {
        return i;
      }
    }
    return filtered.length - 1;
  }

  function prevQuestion() { moveQuestion(-1); }
  function nextQuestion() { moveQuestion(1); }

  function moveQuestion(direction) {
    if (currentMode === 'exam-review') {
      const len = examReviewState.questions.length;
      if (len <= 1) return;
      examReviewState.index = ((examReviewState.index + direction) % len + len) % len;
      renderExamReviewQuestion();
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }

    const filtered = getFilteredQuestions();
    if (filtered.length === 0) {
      if (currentQuestionId !== null) {
        currentIndex = 0;
        currentQuestionId = null;
        renderCurrentQuestion();
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
      return;
    }

    const curPos = filtered.findIndex(q => q.id === currentQuestionId);
    if (curPos !== -1) {
      if (filtered.length <= 1) return;
      currentIndex = ((curPos + direction) % filtered.length + filtered.length) % filtered.length;
    } else {
      currentIndex = findTargetIndexAfterRemoval(filtered, currentQuestionId, direction);
    }
    currentQuestionId = filtered[currentIndex] ? filtered[currentIndex].id : null;
    memoryRevealStage = 0;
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
    jumpToQuestionById(targetId);
  }

  function jumpToQuestionById(targetId) {
    const filtered = getFilteredQuestions();
    const idx = filtered.findIndex(q => q.id === targetId);

    if (idx !== -1) {
      currentIndex = idx;
      currentQuestionId = filtered[idx].id;
      memoryRevealStage = 0;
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
    const targetStats = userStats[qTarget.id];

    if (currentMode === 'weak' && !(targetStats && targetStats.streak === 0 && targetStats.wrong > 0)) {
      setMode('study');
      filterAdjusted = true;
    }
    if (currentMode === 'due' && !(global.CertSRS && global.CertSRS.isQuestionDue(targetStats, Date.now()))) {
      setMode('study');
      filterAdjusted = true;
    }

    const hideMasteredEl = document.getElementById('hide-mastered');
    if (hideMasteredEl && hideMasteredEl.checked && targetStats && targetStats.mastered) {
      hideMasteredEl.checked = false;
      filterAdjusted = true;
    }

    const searchInput = document.getElementById('search-input');
    if (searchInput && searchInput.value && !matchesSearchQuery(qTarget, searchInput.value.trim().toLowerCase())) {
      searchInput.value = '';
      filterAdjusted = true;
    }

    if (hasActiveBadgeFilters() && !matchesBadgeFilters(qTarget)) {
      resetBadgeFilters();
      filterAdjusted = true;
    }

    const updatedFiltered = getFilteredQuestions();
    const newIdx = updatedFiltered.findIndex(q => q.id === targetId);
    if (newIdx !== -1) {
      currentIndex = newIdx;
      currentQuestionId = updatedFiltered[newIdx].id;
      memoryRevealStage = 0;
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

  function formatDuration(totalSeconds) {
    const secs = Math.max(0, Math.round(Number(totalSeconds) || 0));
    const hours = Math.floor(secs / 3600);
    const mins = Math.floor((secs % 3600) / 60);
    const remSecs = secs % 60;
    if (hours > 0) {
      return `${hours}h ${mins < 10 ? '0' : ''}${mins}m ${remSecs < 10 ? '0' : ''}${remSecs}s`;
    }
    return `${mins}m ${remSecs < 10 ? '0' : ''}${remSecs}s`;
  }

  function finishExam(options = {}) {
    const timedOut = Boolean(options && options.timedOut);

    let answeredCount = 0;
    examQuestions.forEach(q => {
      if (examAnswers[q.id] && examAnswers[q.id].length > 0) {
        answeredCount++;
      }
    });
    const unansweredCount = examQuestions.length - answeredCount;
    const flaggedCount = examFlagged.size;

    if (!timedOut && examQuestions.length > 0 && (unansweredCount > 0 || flaggedCount > 0)) {
      const parts = [];
      if (unansweredCount > 0) {
        parts.push(unansweredCount === examQuestions.length
          ? `You have not answered any questions (${unansweredCount} unanswered)`
          : `${unansweredCount} unanswered question${unansweredCount === 1 ? '' : 's'}`);
      }
      if (flaggedCount > 0) {
        parts.push(`${flaggedCount} flagged question${flaggedCount === 1 ? '' : 's'}`);
      }
      const msg = unansweredCount === examQuestions.length && flaggedCount === 0
        ? `You have not answered any questions (${unansweredCount} unanswered). Submit exam anyway?`
        : `You still have ${parts.join(' and ')}. Submit exam anyway?`;
      if (!confirm(msg)) {
        return;
      }
    }

    if (examTimerInterval) clearInterval(examTimerInterval);

    let correctCount = 0;
    const domainStats = {};
    const wrongIds = [];
    const now = Date.now();
    const shouldSyncStats = uiPrefs.syncExamToStats !== false;
    let statsMutated = false;

    examQuestions.forEach(q => {
      if (!domainStats[q.domain]) domainStats[q.domain] = { total: 0, correct: 0 };
      domainStats[q.domain].total++;

      const userAns = examAnswers[q.id] || [];
      const hasAnswered = userAns.length > 0;
      const correctSet = new Set(q.correct);
      const isCorrect = hasAnswered && userAns.length === q.correct.length && userAns.every(a => correctSet.has(a));

      if (isCorrect) {
        correctCount++;
        domainStats[q.domain].correct++;
      } else if (hasAnswered) {
        wrongIds.push(q.id);
      }

      if (hasAnswered && shouldSyncStats) {
        if (global.CertSRS) {
          userStats[q.id] = global.CertSRS.applyReview(userStats[q.id], isCorrect ? 'good' : 'again', masteryThreshold, now);
        } else {
          if (!userStats[q.id]) userStats[q.id] = { streak: 0, correct: 0, wrong: 0, mastered: false };
          if (isCorrect) {
            userStats[q.id].streak++;
            userStats[q.id].correct++;
            userStats[q.id].mastered = userStats[q.id].streak >= masteryThreshold;
          } else {
            userStats[q.id].streak = 0;
            userStats[q.id].wrong++;
            userStats[q.id].mastered = false;
          }
          userStats[q.id].updatedAt = now;
        }
        statsMutated = true;
      }
    });

    if (statsMutated) {
      storageSet(config.storageKey, JSON.stringify(userStats));
      updateHeaderStats();
    }

    const pct = examQuestions.length > 0 ? Math.round((correctCount / examQuestions.length) * 100) : 0;
    const passPct = config.passingPercent || 65;
    const passed = pct >= passPct;
    const durationSeconds = Math.max(0, examInitialSeconds - Math.max(0, examSecondsRemaining));

    if (answeredCount > 0 && examQuestions.length > 0) {
      const attempt = {
        id: 'exam_' + Date.now() + '_' + Math.random().toString(36).substring(2, 8),
        completedAt: new Date().toISOString(),
        scorePct: pct,
        correct: correctCount,
        total: examQuestions.length,
        answered: answeredCount,
        passed: passed,
        passingPercent: passPct,
        durationSeconds: durationSeconds,
        timedOut: timedOut,
        domainStats: domainStats,
        wrongIds: wrongIds
      };
      if (global.CertStorage) {
        examHistory = global.CertStorage.appendExamAttempt(config.examId, attempt, 50);
      } else {
        examHistory = [attempt].concat(examHistory).slice(0, 50);
        storageSet(config.historyKey, JSON.stringify(examHistory));
      }
      updateHistoryButtonBadge();
      if (global.GistSync && typeof global.GistSync.triggerDebouncedSync === 'function') {
        global.GistSync.triggerDebouncedSync();
      }
    } else if (statsMutated && global.GistSync && typeof global.GistSync.triggerDebouncedSync === 'function') {
      global.GistSync.triggerDebouncedSync();
    }

    let domSummary = Object.keys(domainStats).map(d => {
      const s = domainStats[d];
      const domPct = s.total > 0 ? Math.round((s.correct / s.total) * 100) : 0;
      return `<li><strong>${escapeHtml(d.toUpperCase())}</strong>: ${s.correct} / ${s.total} (${domPct}%)</li>`;
    }).join('');

    const skippedHistoryNote = answeredCount === 0
      ? `<p style="color:var(--text-muted); font-size:0.85rem; margin-bottom:16px;">Not saved to history (0 questions answered).</p>`
      : '';

    const reviewButtonsHtml = examQuestions.length > 0
      ? `<div class="exam-review-actions">
           <button type="button" onclick="OracleApp.startExamReview('all')">🔍 Review All (${examQuestions.length})</button>
           ${wrongIds.length > 0 ? `<button type="button" class="btn-review-wrong" onclick="OracleApp.startExamReview('wrong')">❌ Review Wrong (${wrongIds.length})</button>` : ''}
           ${examFlagged.size > 0 ? `<button type="button" class="btn-review-flagged" onclick="OracleApp.startExamReview('flagged')">🚩 Review Flagged (${examFlagged.size})</button>` : ''}
         </div>`
      : '';

    const summaryHtml = `
      <div class="question-card" style="text-align:center; padding:30px;">
        <h2 style="color:${passed ? 'var(--success)' : 'var(--error)'}">${passed ? '🎉 PASSED!' : '❌ NOT PASSED'}</h2>
        <p style="font-size:1.2rem; margin:14px 0;">Final Score: <strong>${pct}%</strong> (Passing Threshold: ${passPct}%)</p>
        <p style="color:var(--text-muted); margin-bottom:12px;">Correct: ${correctCount} of ${examQuestions.length} questions &bull; Answered: ${answeredCount} &bull; Duration: ${formatDuration(durationSeconds)}</p>
        ${skippedHistoryNote}
        <div style="text-align:left; background:#0b1120; padding:16px; border-radius:8px; border:1px solid var(--border); max-width:420px; margin:0 auto 20px auto;">
          <h4 style="margin-bottom:8px; color:var(--accent);">Domain Breakdown:</h4>
          <ul style="padding-left:20px; font-size:0.9rem; line-height:1.6;">${domSummary}</ul>
        </div>
        ${reviewButtonsHtml}
        <div style="display:flex; justify-content:center; gap:10px; flex-wrap:wrap; margin-top:14px;">
          <button type="button" class="primary" onclick="OracleApp.setMode('study')">Return to Study Mode</button>
          <button type="button" onclick="OracleApp.openHistoryModal()">📊 View History (${examHistory.length})</button>
        </div>
      </div>
    `;

    lastExamSession = {
      questions: [...examQuestions],
      answers: Object.assign({}, examAnswers),
      flagged: new Set(examFlagged),
      optionOrders: Object.assign({}, examOptionOrders),
      wrongIds: new Set(wrongIds),
      summaryHtml: summaryHtml
    };

    const container = document.getElementById('quiz-container');
    if (container) {
      container.innerHTML = summaryHtml;
    }
  }

  function startExamReview(filter = 'all') {
    if (!lastExamSession || !lastExamSession.questions.length) return;
    let subset = lastExamSession.questions;
    if (filter === 'wrong') {
      subset = lastExamSession.questions.filter(q => lastExamSession.wrongIds.has(q.id));
    } else if (filter === 'flagged') {
      subset = lastExamSession.questions.filter(q => lastExamSession.flagged.has(q.id));
    }
    if (!subset.length) {
      alert('No questions match this review filter.');
      return;
    }
    currentMode = 'exam-review';
    examReviewState = {
      filter: filter,
      questions: subset,
      index: 0
    };
    const filtersEl = document.getElementById('study-filters');
    const examControls = document.getElementById('exam-controls');
    if (filtersEl) filtersEl.style.display = 'none';
    if (examControls) examControls.style.display = 'none';
    renderExamReviewQuestion();
  }

  function renderExamReviewQuestion() {
    const container = document.getElementById('quiz-container');
    if (!container || !lastExamSession || !examReviewState.questions.length) return;

    const q = examReviewState.questions[examReviewState.index];
    currentQuestionId = q.id;
    const counterText = `${examReviewState.index + 1} of ${examReviewState.questions.length}`;
    const isSingle = getQuestionSelectCount(q) === 1;
    const userAns = new Set(lastExamSession.answers[q.id] || []);
    const correctSet = new Set(q.correct);
    const { ordered, origToDisplay } = getOrderedOptions(q);
    const matchMode = (q.mnemonic && q.mnemonic.match_mode) || 'token';

    const optionsMarkup = ordered.map(({ opt, origKey, displayLetter }) => {
      const isCorrect = correctSet.has(origKey);
      const isSelected = userAns.has(origKey);
      let cls = 'option-label';
      let optTextHtml = escapeHtml(opt.text);
      if (isCorrect) {
        cls += ' correct-highlight';
        if (q.mnemonic && q.mnemonic.keywords) {
          optTextHtml = highlightOptionText(opt.text, q.mnemonic.keywords, matchMode, 'mnemonic-kw');
        }
      } else if (isSelected) {
        cls += ' wrong-highlight';
      }
      return `
        <div class="${cls}" id="opt-${origKey}" data-orig-key="${origKey}" data-display-letter="${displayLetter}">
          <div class="option-box ${isSingle ? 'radio-box' : ''}"></div>
          <span class="option-prefix">${displayLetter}.</span>
          <span class="option-text">${optTextHtml}</span>
        </div>
      `;
    }).join('');

    const labelMap = { all: 'All Questions', wrong: 'Wrong Answers', flagged: 'Flagged Questions' };
    const statusPill = userAns.size === 0
      ? '<span class="badge badge-ambiguous">Unanswered</span>'
      : (Array.from(userAns).length === q.correct.length && Array.from(userAns).every(a => correctSet.has(a))
        ? '<span class="badge badge-verified">✓ Correct</span>'
        : '<span class="badge" style="background:var(--error-bg); color:#fda4af; border:1px solid var(--error);">✕ Incorrect</span>');

    container.innerHTML = `
      <div class="exam-review-banner">
        <div>
          <strong>Post-Exam Review:</strong> ${labelMap[examReviewState.filter] || 'All'} (${counterText})
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <button type="button" onclick="OracleApp.startExamReview('all')">All</button>
          ${lastExamSession.wrongIds.size > 0 ? `<button type="button" onclick="OracleApp.startExamReview('wrong')">Wrong (${lastExamSession.wrongIds.size})</button>` : ''}
          ${lastExamSession.flagged.size > 0 ? `<button type="button" onclick="OracleApp.startExamReview('flagged')">Flagged (${lastExamSession.flagged.size})</button>` : ''}
          <button type="button" class="primary" onclick="OracleApp.returnToExamSummary()">← Back to Summary</button>
        </div>
      </div>
      <div class="bottom-nav">
        <button type="button" class="nav-prev" onclick="OracleApp.prevQuestion()">&lt; Previous</button>
        <div class="nav-middle"><span class="q-counter" style="font-size:0.85rem; color:var(--text-muted);">${counterText}</span></div>
        <button type="button" class="nav-next" onclick="OracleApp.nextQuestion()">Next &gt;</button>
      </div>
      <div class="question-card" id="card-${q.id}">
        <div class="q-meta">
          <div class="badges">${renderQuestionBadges(q)}</div>
          <div style="display:flex; gap:8px; align-items:center;">${statusPill}</div>
        </div>
        <div class="q-text">${renderQuestionBody(q.text, q.mnemonic && q.mnemonic.stem_triggers)}</div>
        <div class="options-container ${isSingle ? 'single-choice' : 'multi-choice'}">${optionsMarkup}</div>
        <div id="explanation-area" style="display:block;">
          ${reviewExplanationMarkup(q, origToDisplay)}
        </div>
      </div>
      <div class="bottom-nav">
        <button type="button" class="nav-prev" onclick="OracleApp.prevQuestion()">&lt; Previous</button>
        <div class="nav-middle"><span class="q-counter" style="font-size:0.85rem; color:var(--text-muted);">${counterText}</span></div>
        <button type="button" class="nav-next" onclick="OracleApp.nextQuestion()">Next &gt;</button>
      </div>
    `;
  }

  function returnToExamSummary() {
    if (!lastExamSession) return;
    currentMode = 'exam';
    const examControls = document.getElementById('exam-controls');
    if (examControls) examControls.style.display = 'flex';
    const container = document.getElementById('quiz-container');
    if (container) container.innerHTML = lastExamSession.summaryHtml;
  }

  // Exam Navigator Grid Modal
  function ensureExamGridModalDOM() {
    let modal = document.getElementById('exam-grid-modal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'exam-grid-modal';
    modal.className = 'modal';
    modal.innerHTML = `
      <div class="modal-content" style="max-width:640px;">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:12px;">
          <h3 style="margin:0;">🗺️ Exam Navigator Grid</h3>
          <button type="button" onclick="OracleApp.closeExamGridModal()">Close</button>
        </div>
        <div class="exam-grid-filters">
          <div class="segmented-toggle">
            <button type="button" id="eg-filter-all" class="active">All</button>
            <button type="button" id="eg-filter-unanswered">Unanswered</button>
            <button type="button" id="eg-filter-flagged">Flagged</button>
          </div>
          <div class="exam-grid-legend">
            <span><i class="legend-dot answered"></i> Answered</span>
            <span><i class="legend-dot flagged"></i> Flagged</span>
            <span><i class="legend-dot current"></i> Current</span>
          </div>
        </div>
        <div id="exam-grid-cells" class="exam-grid-cells"></div>
      </div>
    `;
    document.body.appendChild(modal);
    return modal;
  }

  function renderExamGridBody() {
    const cellsEl = document.getElementById('exam-grid-cells');
    if (!cellsEl) return;
    const btnAll = document.getElementById('eg-filter-all');
    const btnUnans = document.getElementById('eg-filter-unanswered');
    const btnFlag = document.getElementById('eg-filter-flagged');
    if (btnAll) btnAll.classList.toggle('active', examGridFilter === 'all');
    if (btnUnans) btnUnans.classList.toggle('active', examGridFilter === 'unanswered');
    if (btnFlag) btnFlag.classList.toggle('active', examGridFilter === 'flagged');

    const html = examQuestions.map((q, idx) => {
      const isAnswered = Boolean(examAnswers[q.id] && examAnswers[q.id].length > 0);
      const isFlagged = examFlagged.has(q.id);
      const isCurrent = idx === currentIndex;
      if (examGridFilter === 'unanswered' && isAnswered) return '';
      if (examGridFilter === 'flagged' && !isFlagged) return '';
      const cls = [
        'exam-grid-cell',
        isAnswered ? 'is-answered' : '',
        isFlagged ? 'is-flagged' : '',
        isCurrent ? 'is-current' : ''
      ].filter(Boolean).join(' ');
      return `<button type="button" class="${cls}" onclick="OracleApp.jumpToExamIndex(${idx})" title="Question #${q.id}">${idx + 1}${isFlagged ? '🚩' : ''}</button>`;
    }).join('');

    cellsEl.innerHTML = html || `<div class="history-empty" style="grid-column:1/-1;">No questions match this filter.</div>`;
  }

  function openExamGridModal() {
    if (currentMode !== 'exam') return;
    const modal = ensureExamGridModalDOM();
    document.getElementById('eg-filter-all').onclick = () => { examGridFilter = 'all'; renderExamGridBody(); };
    document.getElementById('eg-filter-unanswered').onclick = () => { examGridFilter = 'unanswered'; renderExamGridBody(); };
    document.getElementById('eg-filter-flagged').onclick = () => { examGridFilter = 'flagged'; renderExamGridBody(); };
    renderExamGridBody();
    modal.classList.add('active');
  }

  function closeExamGridModal() {
    const modal = document.getElementById('exam-grid-modal');
    if (modal) modal.classList.remove('active');
  }

  function jumpToExamIndex(idx) {
    if (currentMode !== 'exam' || idx < 0 || idx >= examQuestions.length) return;
    currentIndex = idx;
    currentQuestionId = examQuestions[idx].id;
    closeExamGridModal();
    renderCurrentQuestion();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  // Readiness Modal
  function ensureReadinessModalDOM() {
    let modal = document.getElementById('readiness-modal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'readiness-modal';
    modal.className = 'modal';
    modal.innerHTML = `
      <div class="modal-content" style="max-width:640px;">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:12px;">
          <h3 style="margin:0;">🎯 Exam Readiness Analytics</h3>
          <button type="button" onclick="OracleApp.closeReadinessModal()">Close</button>
        </div>
        <div id="readiness-modal-body"></div>
      </div>
    `;
    document.body.appendChild(modal);
    return modal;
  }

  function renderReadinessModalBody() {
    const body = document.getElementById('readiness-modal-body');
    if (!body || !global.CertSRS) return;
    const report = global.CertSRS.computeExamReadiness(ALL_QUESTIONS, userStats, examHistory, config, Date.now());

    const rowsHtml = report.domains.map(d => {
      const weightPct = Math.round(d.weight * 100);
      return `
        <div class="readiness-domain-row">
          <div class="readiness-domain-top">
            <strong>${escapeHtml(d.domain.toUpperCase())} <span style="color:var(--text-muted); font-weight:400;">(${weightPct}% weight)</span></strong>
            <span><strong>${d.readinessPct}%</strong> &bull; Mastered ${d.mastered}/${d.total} &bull; Acc ${d.accuracyPct}% &bull; Weak ${d.weakCount} &bull; Due ${d.dueCount}</span>
          </div>
          <div class="readiness-bar">
            <div class="readiness-fill" style="width:${d.readinessPct}%;"></div>
          </div>
        </div>
      `;
    }).join('');

    const weakBtn = report.weakestDomain
      ? `<button type="button" class="primary" onclick="OracleApp.trainWeakestDomain('${escapeHtml(report.weakestDomain.domain)}')">🎯 Train Weakest Domain (${escapeHtml(report.weakestDomain.domain.toUpperCase())})</button>`
      : '';

    body.innerHTML = `
      <div class="readiness-hero ${report.tierClass}">
        <div>
          <div style="font-size:0.8rem; text-transform:uppercase; letter-spacing:0.06em; color:var(--text-muted);">Overall Readiness</div>
          <div class="readiness-score">${report.overallPct}% <span class="readiness-tier-badge">${escapeHtml(report.label)}</span></div>
        </div>
        <div style="text-align:right; font-size:0.82rem; color:var(--text-muted);">
          Passing target: <strong>${report.passingPercent}%</strong><br>
          Recent mock avg: <strong>${report.recentMockAvg !== null ? report.recentMockAvg + '%' : 'No mocks yet'}</strong>
        </div>
      </div>
      <div class="readiness-domains-list">${rowsHtml}</div>
      <div class="modal-actions" style="justify-content:space-between; flex-wrap:wrap;">
        ${weakBtn}
        <button type="button" onclick="OracleApp.closeReadinessModal()">Close</button>
      </div>
    `;
  }

  function openReadinessModal() {
    const modal = ensureReadinessModalDOM();
    renderReadinessModalBody();
    modal.classList.add('active');
  }

  function closeReadinessModal() {
    const modal = document.getElementById('readiness-modal');
    if (modal) modal.classList.remove('active');
  }

  function trainWeakestDomain(domain) {
    closeReadinessModal();
    resetBadgeFilters();
    activeFilters.domain = String(domain || '').trim().toLowerCase() || null;
    setMode('study');
  }

  function openCheatSheetModal(scope = 'all') {
    if (!global.MnemonicUI || typeof global.MnemonicUI.openCheatSheetModal !== 'function') return;
    global.MnemonicUI.openCheatSheetModal(ALL_QUESTIONS, userStats, config, {
      scope: scope,
      showExclude: uiPrefs.showExcludeHints,
      onJumpToId: qid => {
        if (currentMode === 'exam' || currentMode === 'exam-review') {
          setMode('study');
        }
        jumpToQuestionById(qid);
      }
    });
  }

  function closeCheatSheetModal() {
    if (global.MnemonicUI && typeof global.MnemonicUI.closeCheatSheetModal === 'function') {
      global.MnemonicUI.closeCheatSheetModal();
    }
  }

  // History Modal
  function ensureHistoryModalDOM() {
    let modal = document.getElementById('history-modal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'history-modal';
    modal.className = 'modal';
    modal.innerHTML = `
      <div class="modal-content" style="max-width:640px;">
        <h3>📊 Exam Simulator History</h3>
        <p style="font-size:0.85rem; color:var(--text-muted); margin-bottom:14px;">Recent completed exam sessions (up to 50 attempts stored and synced).</p>
        <div id="history-modal-body" class="history-list"></div>
        <div class="modal-actions" style="justify-content:space-between; flex-wrap:wrap; gap:8px;">
          <button type="button" style="border-color:var(--warning); color:var(--warning); background:none;" onclick="OracleApp.clearExamHistory()">🗑️ Clear History</button>
          <button type="button" onclick="OracleApp.closeHistoryModal()">Close</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    return modal;
  }

  function renderHistoryModalBody() {
    const body = document.getElementById('history-modal-body');
    if (!body) return;

    if (!examHistory || examHistory.length === 0) {
      body.innerHTML = `<div class="history-empty">No completed exam attempts yet. Finish an Exam Simulator session with at least 1 answered question to track your scores here.</div>`;
      return;
    }

    body.innerHTML = examHistory.map(attempt => {
      const dateText = new Date(attempt.completedAt).toLocaleString();
      const statusBadge = attempt.passed
        ? '<span class="history-badge history-pass">PASSED</span>'
        : '<span class="history-badge history-fail">NOT PASSED</span>';
      const timeoutTag = attempt.timedOut ? '<span class="history-timeout-tag">Timed Out</span>' : '';
      const domChips = Object.keys(attempt.domainStats || {}).sort().map(dom => {
        const d = attempt.domainStats[dom];
        const domPct = d.total > 0 ? Math.round((d.correct / d.total) * 100) : 0;
        return `<span class="history-domain-pill">${escapeHtml(dom.toUpperCase())}: ${d.correct}/${d.total} (${domPct}%)</span>`;
      }).join('');

      const wrongChips = (attempt.wrongIds || []).length > 0
        ? `<div class="history-wrong-row">
             <span class="history-wrong-label">Incorrect answers:</span>
             <div class="history-wrong-chips">
               ${attempt.wrongIds.map(qid => `<button type="button" class="history-wrong-chip" onclick="OracleApp.reviewHistoryQuestion(${qid})">#${qid}</button>`).join('')}
             </div>
           </div>`
        : '<div class="history-wrong-row"><span class="history-wrong-label" style="color:var(--success);">No incorrect answers in submitted responses.</span></div>';

      return `
        <div class="history-item">
          <div class="history-item-header">
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
              ${statusBadge}
              <strong style="font-size:1.05rem;">${attempt.scorePct}%</strong>
              <span style="font-size:0.85rem; color:var(--text-muted);">(${attempt.correct}/${attempt.total} correct, ${attempt.answered} answered)</span>
              ${timeoutTag}
            </div>
            <div style="font-size:0.78rem; color:var(--text-muted);">${escapeHtml(dateText)} &bull; ${formatDuration(attempt.durationSeconds)}</div>
          </div>
          <div class="history-domain-pills">${domChips}</div>
          ${wrongChips}
        </div>
      `;
    }).join('');
  }

  function openHistoryModal() {
    const modal = ensureHistoryModalDOM();
    renderHistoryModalBody();
    modal.classList.add('active');
  }

  function closeHistoryModal() {
    const modal = document.getElementById('history-modal');
    if (modal) modal.classList.remove('active');
  }

  function reviewHistoryQuestion(qid) {
    closeHistoryModal();
    if (currentMode === 'exam' || currentMode === 'memory' || currentMode === 'exam-review') {
      setMode('study');
    }
    jumpToQuestionById(qid);
  }

  function updateThreshold(val) {
    const parsed = parseInt(val, 10);
    if (isNaN(parsed) || parsed <= 0) return;
    const now = Date.now();
    masteryThreshold = parsed;
    storageSet(config.thresholdKey, String(masteryThreshold));
    writeMeta({ thresholdUpdatedAt: now });
    Object.keys(userStats).forEach(id => {
      if (userStats[id]) {
        const nextMastered = userStats[id].streak >= masteryThreshold;
        if (Boolean(userStats[id].mastered) !== nextMastered) {
          userStats[id].mastered = nextMastered;
          userStats[id].updatedAt = now;
        }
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
      userStats[qid].updatedAt = Date.now();
      saveStats();
      updateHeaderStats();
      renderCurrentQuestion();
    }
  }

  function openResetModal() {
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
      const d = q.domain || 'general';
      domainCounts[d] = (domainCounts[d] || 0) + 1;
    });

    let html = '';
    Object.keys(domainCounts).sort().forEach(d => {
      html += `<button type="button" onclick="OracleApp.resetDomain('${escapeHtml(d)}')">Reset ${escapeHtml(d.toUpperCase())} Domain (${domainCounts[d]} questions)</button>`;
    });
    html += `<button type="button" class="primary" onclick="OracleApp.resetAll()">⚠️ Reset ALL Progress</button>`;
    html += `<button type="button" style="border-color:var(--warning); color:var(--warning);" onclick="OracleApp.clearExamHistory()">🗑️ Clear Exam History</button>`;
    modalDomainsContainer.innerHTML = html;
  }

  function resetDomain(domain) {
    const now = Date.now();
    ALL_QUESTIONS.filter(q => q.domain === domain).forEach(q => {
      if (userStats[q.id]) {
        userStats[q.id].streak = 0;
        userStats[q.id].mastered = false;
        userStats[q.id].updatedAt = now;
      }
    });
    saveStats();
    updateHeaderStats();
    closeResetModal();
    renderCurrentQuestion();
    alert(`Streaks for domain '${domain.toUpperCase()}' reset to 0.`);
  }

  function resetAll() {
    if (confirm('Are you sure you want to reset all question streaks back to 0?')) {
      userStats = {};
      writeMeta({ resetAt: Date.now() });
      saveStats();
      updateHeaderStats();
      closeResetModal();
      renderCurrentQuestion();
    }
  }

  function clearExamHistory() {
    if (confirm('Are you sure you want to clear your completed exam history for this module?')) {
      if (global.CertStorage) {
        global.CertStorage.clearExamHistory(config.examId);
      } else {
        storageSet(config.historyKey, JSON.stringify([]));
        writeMeta({ historyResetAt: Date.now() });
      }
      examHistory = [];
      updateHistoryButtonBadge();
      const historyModal = document.getElementById('history-modal');
      if (historyModal && historyModal.classList.contains('active')) {
        renderHistoryModalBody();
      }
      closeResetModal();
      if (global.GistSync && typeof global.GistSync.triggerDebouncedSync === 'function') {
        global.GistSync.triggerDebouncedSync();
      }
    }
  }

  function saveStats() {
    storageSet(config.storageKey, JSON.stringify(userStats));
    if (global.GistSync && typeof global.GistSync.triggerDebouncedSync === 'function') {
      global.GistSync.triggerDebouncedSync();
    }
  }

  function exportProgress() {
    const data = {
      examId: config.examId,
      exportedAt: new Date().toISOString(),
      stats: userStats,
      threshold: masteryThreshold,
      examHistory: examHistory
    };
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    const prefix = config.backupPrefix || 'oracle';
    a.download = `${prefix}_${config.examId}_backup_${new Date().toISOString().slice(0, 10)}.json`;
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
        const importedExam = (data.exams && data.exams[config.examId]) ? data.exams[config.examId] : data;
        if (importedExam && importedExam.stats && typeof importedExam.stats === 'object') {
          const now = Date.now();
          if (importedExam.threshold) {
            const parsedTh = parseInt(importedExam.threshold, 10);
            if (!isNaN(parsedTh) && parsedTh > 0) {
              masteryThreshold = parsedTh;
              storageSet(config.thresholdKey, String(masteryThreshold));
              const sel = document.getElementById('threshold-select');
              if (sel) sel.value = String(masteryThreshold);
            }
          }
          const stampedStats = {};
          Object.keys(importedExam.stats).forEach(qid => {
            const entry = importedExam.stats[qid];
            if (!entry || typeof entry !== 'object') return;
            const streak = Number(entry.streak) || 0;
            const stamped = {
              streak: streak,
              correct: Number(entry.correct) || 0,
              wrong: Number(entry.wrong) || 0,
              mastered: importedExam.threshold ? (streak >= masteryThreshold) : Boolean(entry.mastered),
              updatedAt: Math.max(Number(entry.updatedAt) || 0, now)
            };
            if (entry.ease !== undefined) stamped.ease = Number(entry.ease);
            if (entry.intervalDays !== undefined) stamped.intervalDays = Number(entry.intervalDays);
            if (entry.nextReviewAt !== undefined) stamped.nextReviewAt = Number(entry.nextReviewAt);
            if (entry.lapses !== undefined) stamped.lapses = Number(entry.lapses);
            if (entry.lastRating) stamped.lastRating = entry.lastRating;
            stampedStats[qid] = stamped;
          });
          userStats = stampedStats;

          const metaPatch = {
            resetAt: now,
            thresholdUpdatedAt: importedExam.threshold ? now : readMeta().thresholdUpdatedAt
          };

          if (Array.isArray(importedExam.examHistory)) {
            const normalizedHistory = global.CertStorage
              ? global.CertStorage.normalizeHistoryList(importedExam.examHistory, 0, 50)
              : importedExam.examHistory.slice(0, 50);
            examHistory = normalizedHistory;
            storageSet(config.historyKey, JSON.stringify(examHistory));
            metaPatch.historyResetAt = global.CertStorage
              ? global.CertStorage.computeImportHistoryResetAt(examHistory)
              : 0;
          }

          writeMeta(metaPatch);
          updateHistoryButtonBadge();
          saveStats();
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

  // Text rendering & option reference helpers (with safe letter remapping when shuffled)
  function escapeHtml(str) {
    return (str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function optionReference(letter) {
    return `<span class="option-ref" aria-label="Option ${letter}">${letter}</span>`;
  }

  function highlightOptionReferences(text, origToDisplayMap = null) {
    const optionAVerbs = /^(?:is|are|was|were|does|doesn't|did|describes?|states?|says?|claims?|means?|refers?|confuses?|overstates?|misstates?|predicts?|assumes?|identifies?|matches?|contradicts?|requires?|allows?|cannot|can|fails?|succeeds?|applies|covers?|represents?|gives?|points?|omits?|provides?|lists?|includes?|uses?|creates?|returns?|shows?|depends?|indicates?|supports?|confirms?|suggests?|reverses?|reflects?|adds?|assigns?|places?|proposes?|makes?|limits?|synchronizes?|restricts?|drops?|invents?|mentions?|names?|converts?|recommends?|substitutes?|treats?|combines?|specifies|prescribes?|violates?|replaces?|eliminates?|qualifies|disregards?|presupposes?|overlooks?|ignores?|excludes?|follows?|must|should|isn't|aren't)\b/;

    return text.split(/(<[^>]+>)/g).map(part => {
      if (part.startsWith('<')) return part;
      return part.replace(/(?<![\w$*–-])[A-H](?![\w$*–-])/g, (letter, offset) => {
        const mapped = (origToDisplayMap && origToDisplayMap[letter]) || letter;
        if (letter !== 'A') return optionReference(mapped);

        const before = part.slice(0, offset);
        const after = part.slice(offset + 1);
        const explicitReference = /\b(?:options?|choices?|answers?)\s+$/i.test(before);
        const referenceList = /[A-H]\s*(?:,\s*(?:and|or)?|and|or|\/|through)\s*$/.test(before);
        const referenceSuffix = /^\s*(?:[,.:)/]|['’]s\b|and\b|or\b|through\b)/.test(after);
        const quotedReference = /[“"‘']\s*$/.test(before) && /^["”’']/.test(after);
        const description = after.trimStart().replace(/^(?:incorrectly|wrongly|falsely|correctly|also|never|only|partially|similarly|already|properly)\s+/, '');

        if (explicitReference || referenceList || referenceSuffix || quotedReference ||
            optionAVerbs.test(description) || part.trim() === 'A') {
          return optionReference(mapped);
        }
        return letter;
      });
    }).join('');
  }

  function renderExplanationText(text, origToDisplayMap = null) {
    const rendered = escapeHtml(text)
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/`([^`]+)`/g, '<code class="inline-code">$1</code>');

    return rendered.split(/(<code class="inline-code">[\s\S]*?<\/code>)/g)
      .map(part => part.startsWith('<code class="inline-code">') ? part : highlightOptionReferences(part, origToDisplayMap))
      .join('')
      .replace(/\r?\n/g, '<br>');
  }

  function renderExplanation(text, origToDisplayMap = null) {
    const source = String(text || '');
    const blockPattern = /```(?:[a-z0-9_-]+)?\s*\n?([\s\S]*?)```/gi;
    let html = '';
    let lastIndex = 0;
    let match;
    while ((match = blockPattern.exec(source)) !== null) {
      html += renderExplanationText(source.slice(lastIndex, match.index), origToDisplayMap);
      html += `<pre class="code-block explanation-code"><code>${escapeHtml(match[1].trim())}</code></pre>`;
      lastIndex = blockPattern.lastIndex;
    }
    html += renderExplanationText(source.slice(lastIndex), origToDisplayMap);
    return html;
  }

  function highlightMnemonicKeywords(text, keywords) {
    let escaped = escapeHtml(text || '');
    if (!keywords || !keywords.length) return escaped;
    const sorted = [...keywords]
      .filter(k => k && String(k).trim().length > 1)
      .sort((a, b) => b.length - a.length);

    sorted.forEach(kw => {
      const trimmed = escapeHtml(String(kw).trim());
      const escapedKw = trimmed.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      const boundaryPrefix = /^\w/.test(trimmed) ? '\\b' : '';
      const boundarySuffix = /\w$/.test(trimmed) ? '\\b' : '';
      const regex = new RegExp(`(${boundaryPrefix}${escapedKw}${boundarySuffix})`, 'gi');
      escaped = escaped.split(/(<[^>]+>)/g).map(part => {
        if (part.startsWith('<')) return part;
        return part.replace(regex, '<mark class="mnemonic-kw">$1</mark>');
      }).join('');
    });
    return escaped;
  }

  function renderMnemonicMarkup(q) {
    if (global.MnemonicUI && typeof global.MnemonicUI.renderMnemonicCard === 'function') {
      return global.MnemonicUI.renderMnemonicCard(q, { showExclude: uiPrefs.showExcludeHints });
    }
    if (!q || !q.mnemonic) return '';
    const m = q.mnemonic;
    const keywords = (m.keywords || []).filter(Boolean);
    const anchor = m.anchor || '';
    if (!keywords.length && !anchor) return '';
    const tagsHtml = keywords.map(kw => `<span class="mnemonic-tag">${escapeHtml(kw)}</span>`).join('');
    return `
      <div class="mnemonic-card">
        <div class="mnemonic-header">
          <div class="mnemonic-title">🧠 Memory Anchor &amp; Clues</div>
          <span class="mnemonic-badge">Active Recall</span>
        </div>
        ${tagsHtml ? `<div class="mnemonic-keywords-row"><span class="mnemonic-label">🔑 Key Discriminators:</span><div class="mnemonic-tags">${tagsHtml}</div></div>` : ''}
        ${anchor ? `<div class="mnemonic-hook"><span class="mnemonic-hook-icon">⚡</span><div><strong>Memory Hook:</strong> ${escapeHtml(anchor)}</div></div>` : ''}
      </div>
    `;
  }

  function reviewExplanationMarkup(q, origToDisplayMap = null) {
    const mnemonicBox = renderMnemonicMarkup(q);
    const note = q.review_note
      ? `<div class="review-note"><strong>Review Note</strong><br>${renderExplanationText(q.review_note, origToDisplayMap)}</div>`
      : '';

    const docRegex = config.docUrlRegex || /^https:\/\/docs\.oracle\.com\//;
    const docTitle = config.docSectionTitle || 'Oracle 19c Documentation';
    const refs = (q.sources || []).filter(ref => docRegex.test(ref.url));
    const links = refs.map(ref => `
      <a href="${escapeHtml(ref.url)}" target="_blank" rel="noopener noreferrer">
        🔗 ${escapeHtml(ref.title || docTitle)}
      </a>
    `).join('');

    const docSection = links ? `<div class="oracle-reference"><strong>${escapeHtml(docTitle)}</strong>${links}</div>` : '';

    return `
      ${mnemonicBox}
      <div class="explanation-box">
        <div class="explanation-title">💡 Detailed Explanation &amp; Analysis</div>
        ${note}
        <div class="explanation-body">${renderExplanation(q.explanation, origToDisplayMap)}</div>
        ${docSection}
      </div>
    `;
  }

  function renderQuestionBody(text, stemTriggers = null) {
    if (!text) return '';
    let formatted = text
      .replace(/([^\n])\n(\s*1\.\s+)/g, '$1\n\n$2')
      .replace(/\n(\d+\.\s+[^\n]+)\n(?!\s*(?:\d+\.|`))([^\n])/g, '\n$1\n\n$2')
      .replace(/([.!?:])\s+(?=(?:Which|What|How|When|Where|Why|To what|In which|For which|From which|At what|Under what|Choose)\b[^?]*\?(?:\s*\(Choose[^)]*\))?\s*$)/i, '$1\n\n');
    const blockPattern = /```(?:[a-z0-9_-]+)?\s*\n?([\s\S]*?)```/gi;
    let result = '';
    let lastIndex = 0;
    let match;
    while ((match = blockPattern.exec(formatted)) !== null) {
      result += escapeHtml(formatted.slice(lastIndex, match.index)).replace(/`([^`\n]+)`/g, '<code class="inline-code">$1</code>');
      result += '<pre class="code-block">' + escapeHtml(match[1].trim()) + '</pre>';
      lastIndex = blockPattern.lastIndex;
    }
    result += escapeHtml(formatted.slice(lastIndex)).replace(/`([^`\n]+)`/g, '<code class="inline-code">$1</code>');

    if (stemTriggers && stemTriggers.length && global.MnemonicUI && typeof global.MnemonicUI.highlightStemTriggers === 'function') {
      result = global.MnemonicUI.highlightStemTriggers(result, stemTriggers);
    }
    return result;
  }

  // Public API
  global.OracleApp = {
    init: initExamSimulator,
    initFromCatalog: initFromCatalog,
    reloadFromStorage: reloadFromStorage,
    renderCurrentQuestion: renderCurrentQuestion,
    updateHeaderStats: updateHeaderStats,
    setMode: setMode,
    toggleOption: toggleOption,
    verifyAnswer: verifyAnswer,
    prevQuestion: prevQuestion,
    nextQuestion: nextQuestion,
    jumpToQuestion: jumpToQuestion,
    syncJumpInputs: syncJumpInputs,
    onSearch: onSearch,
    toggleBadgeFilter: toggleBadgeFilter,
    filterByCluster: filterByCluster,
    clearBadgeFilters: clearBadgeFilters,
    clearAllFilters: clearAllFilters,
    toggleMemorySubMode: toggleMemorySubMode,
    advanceMemoryReveal: advanceMemoryReveal,
    rateMemoryCard: rateMemoryCard,
    showHint: showHint,
    toggleExcludeHints: toggleExcludeHints,
    toggleShuffleStudy: toggleShuffleStudy,
    openCheatSheetModal: openCheatSheetModal,
    closeCheatSheetModal: closeCheatSheetModal,
    openReadinessModal: openReadinessModal,
    closeReadinessModal: closeReadinessModal,
    trainWeakestDomain: trainWeakestDomain,
    toggleExamFlag: toggleExamFlag,
    openExamGridModal: openExamGridModal,
    closeExamGridModal: closeExamGridModal,
    jumpToExamIndex: jumpToExamIndex,
    startExamReview: startExamReview,
    returnToExamSummary: returnToExamSummary,
    setExamSelectionMode: setExamSelectionMode,
    toggleExamSyncStats: toggleExamSyncStats,
    finishExam: finishExam,
    openHistoryModal: openHistoryModal,
    closeHistoryModal: closeHistoryModal,
    reviewHistoryQuestion: reviewHistoryQuestion,
    clearExamHistory: clearExamHistory,
    updateThreshold: updateThreshold,
    resetQuestionStreak: resetQuestionStreak,
    openResetModal: openResetModal,
    closeResetModal: closeResetModal,
    resetDomain: resetDomain,
    resetAll: resetAll,
    exportProgress: exportProgress,
    importProgress: importProgress
  };

})(window);
