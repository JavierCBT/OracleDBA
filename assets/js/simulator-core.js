/**
 * Exam Simulator Core Engine
 * Unified engine for Oracle 1Z0-078, 1Z0-083, and Microsoft AZ-900 simulators.
 * Supports Desktop, Tablet (Touch/Swipe), and Offline PWA.
 */

(function (global) {
  'use strict';

  let config = {
    examId: '',
    examTitle: '',
    examBadge: '',
    dataPath: '',
    examCount: 60,
    timeLimitSeconds: 7200,
    passingPercent: 65,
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
  let currentMode = 'study'; // 'study', 'exam', 'weak', 'memory'
  let activeFilters = {
    domain: null,
    choice: null,
    status: null
  };
  let selectedAnswers = new Set();
  let checkedCurrent = false;

  let examQuestions = [];
  let examAnswers = {};
  let examTimerInterval = null;
  let examInitialSeconds = 7200;
  let examSecondsRemaining = 7200;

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
    const examSummary = document.querySelector('#exam-controls > div:first-child');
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

    // Setup Storage Keys
    if (!config.storageKey) config.storageKey = `oracle_dba_stats_${config.examId}`;
    if (!config.thresholdKey) config.thresholdKey = `oracle_dba_threshold_${config.examId}`;
    if (!config.historyKey) config.historyKey = `oracle_dba_history_${config.examId}`;
    if (!config.metaKey) config.metaKey = `oracle_dba_meta_${config.examId}`;

    // Migrate legacy progress if present
    migrateLegacyStorage();

    // Load saved settings
    loadStatsAndThresholdFromStorage();

    // Attach event listeners
    initEventListeners();

    // Fetch question data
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
    // Keyboard navigation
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

      // Ensure horizontal swipe: abs(X) > 60px and abs(Y) < 50px
      if (Math.abs(diffX) > 60 && Math.abs(diffY) < 50) {
        if (diffX < 0) {
          nextQuestion(); // swipe left -> next
        } else {
          prevQuestion(); // swipe right -> previous
        }
      }
    }, { passive: true });

    // Keep open tabs synchronized with localStorage updates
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
    return Boolean(activeFilters.domain || activeFilters.choice !== null || activeFilters.status);
  }

  function resetBadgeFilters() {
    activeFilters.domain = null;
    activeFilters.choice = null;
    activeFilters.status = null;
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
    return textMatch || domainMatch || optMatch || expMatch;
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

  // Fisher-Yates (Knuth) unbiased shuffle algorithm
  function shuffleArray(array) {
    const arr = [...array];
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
    return arr;
  }

  function startExam() {
    if (examTimerInterval) clearInterval(examTimerInterval);

    if (ALL_QUESTIONS.length === 0) {
      examQuestions = [];
      examAnswers = {};
      renderCurrentQuestion();
      return;
    }

    const shuffled = shuffleArray(ALL_QUESTIONS);
    const count = Math.min(config.examCount, ALL_QUESTIONS.length);
    examQuestions = shuffled.slice(0, count);
    examAnswers = {};
    examInitialSeconds = config.timeLimitSeconds || 7200;
    examSecondsRemaining = examInitialSeconds;
    currentIndex = 0;
    currentQuestionId = null;

    updateTimerDisplay();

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
    if (currentMode === 'exam') {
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
      const title = currentMode === 'exam'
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

    if (currentMode === 'exam' || !hasActiveBadgeFilters()) {
      bar.style.display = 'none';
      bar.innerHTML = '';
      return;
    }

    const chips = [
      activeFilters.domain ? getBadgeDescriptor('domain', activeFilters.domain) : null,
      activeFilters.choice !== null ? getBadgeDescriptor('choice', activeFilters.choice) : null,
      activeFilters.status ? getBadgeDescriptor('status', activeFilters.status) : null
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
    if (currentMode === 'exam') return;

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

  function renderCurrentQuestion() {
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
      if (hideMasteredChecked) {
        actions.push(`<button type="button" onclick="document.getElementById('hide-mastered').checked=false; OracleApp.renderCurrentQuestion();">Show Mastered Questions</button>`);
      }

      container.innerHTML = questionNavigationMarkup('0 of 0') + `
        <div class="question-card" style="text-align:center; padding:40px;">
          <h3>🎉 No pending questions in this filter!</h3>
          <p style="color:var(--text-muted); margin-top:10px;">You have mastered all questions or no questions matched your search criteria.</p>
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
    currentQuestionId = q.id;
    selectedAnswers.clear();
    checkedCurrent = false;

    if (currentMode === 'exam' && examAnswers[q.id]) {
      selectedAnswers = new Set(examAnswers[q.id]);
    }

    const counterText = `${currentIndex + 1} of ${filtered.length}`;
    const isSingle = getQuestionSelectCount(q) === 1;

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
        <div class="${classes}" id="opt-${key}" onclick="OracleApp.toggleOption('${key}')">
          <div class="option-box ${isSingle ? 'radio-box' : ''}"></div>
          <span class="option-prefix">${key}.</span>
          <span class="option-text">${optTextHtml}</span>
        </div>
      `;
    });

    let actionBtn = '';
    if (currentMode === 'exam') {
      actionBtn = `<button class="primary" onclick="OracleApp.nextQuestion()">Next Question &gt;</button>`;
    } else if (currentMode !== 'memory') {
      actionBtn = `<button class="primary" id="btn-verify" onclick="OracleApp.verifyAnswer()">Check Answer</button>`;
    }

    container.innerHTML = `
      ${questionNavigationMarkup(counterText, q.id)}
      <div class="question-card" id="card-${q.id}">
        <div class="q-meta">
          <div class="badges">
            ${renderQuestionBadges(q)}
          </div>
          <div class="streak-indicator" id="streak-indicator">
            ${renderStreakIndicatorHtml(q)}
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

    renderActiveFiltersBar();
    updateHeaderStats();
  }

  function renderStreakIndicatorHtml(q) {
    if (!q) return '';
    const s = userStats[q.id] || { streak: 0, correct: 0, wrong: 0, mastered: false };
    return `
      Streak: <strong>${s.streak} / ${masteryThreshold}</strong>
      ${s.mastered ? '<span style="color:var(--success); margin-left:6px;">(Mastered)</span>' : ''}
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
    if (currentQuestionId !== null) {
      const match = ALL_QUESTIONS.find(q => q.id === currentQuestionId);
      if (match) return match;
    }
    const filtered = getFilteredQuestions();
    return filtered[currentIndex] || null;
  }

  function toggleOption(key) {
    if (checkedCurrent || currentMode === 'memory') return;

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
    }
  }

  function verifyAnswer() {
    if (checkedCurrent || currentMode === 'memory') return;
    const q = getCurrentQuestion();
    if (!q) return;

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
    userStats[q.id].updatedAt = Date.now();

    saveStats();
    updateHeaderStats();
    updateCardStreakIndicator(q);

    // Visual feedback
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

    // Show explanation
    const expArea = document.getElementById('explanation-area');
    if (expArea) {
      expArea.innerHTML = reviewExplanationMarkup(q);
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
      // Current question was filtered out (e.g. mastered or cleared from weak list)
      currentIndex = findTargetIndexAfterRemoval(filtered, currentQuestionId, direction);
    }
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
    // Prioritize the specific input inside the form that was submitted
    if (e && e.target) {
      const form = e.target.closest('form') || e.target;
      const input = form.querySelector('input');
      if (input && input.value) val = input.value;
    }

    // Fallback: active input
    if (!val) {
      const activeInput = document.querySelector('.question-jump-input:focus');
      if (activeInput && activeInput.value) val = activeInput.value;
    }

    // Fallback: any input that has a value different from the current question ID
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
      renderCurrentQuestion();
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }

    // If not found in current filtered set, check if it exists in the full question bank
    const qTarget = ALL_QUESTIONS.find(q => q.id === targetId);
    if (!qTarget) {
      showJumpFeedback(`Question #${targetId} does not exist (1-${ALL_QUESTIONS.length}).`);
      return;
    }

    if (currentMode === 'exam') {
      showJumpFeedback(`Question #${targetId} is not in this exam.`);
      return;
    }

    // Question exists in bank but is hidden by filter (e.g. hide-mastered, search, or badge filters):
    // Unhide it automatically so the user lands on the requested question!
    let filterAdjusted = false;
    const targetStats = userStats[qTarget.id];

    if (currentMode === 'weak' && !(targetStats && targetStats.streak === 0 && targetStats.wrong > 0)) {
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

    if (!timedOut && examQuestions.length > 0 && unansweredCount > 0) {
      const msg = unansweredCount === examQuestions.length
        ? `You have not answered any questions (${unansweredCount} unanswered). Submit exam anyway?`
        : `You still have ${unansweredCount} unanswered question${unansweredCount === 1 ? '' : 's'}. Submit exam anyway?`;
      if (!confirm(msg)) {
        return;
      }
    }

    if (examTimerInterval) clearInterval(examTimerInterval);

    let correctCount = 0;
    const domainStats = {};
    const wrongIds = [];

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
    });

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
    }

    let domSummary = Object.keys(domainStats).map(d => {
      const s = domainStats[d];
      const domPct = s.total > 0 ? Math.round((s.correct / s.total) * 100) : 0;
      return `<li><strong>${escapeHtml(d.toUpperCase())}</strong>: ${s.correct} / ${s.total} (${domPct}%)</li>`;
    }).join('');

    const skippedHistoryNote = answeredCount === 0
      ? `<p style="color:var(--text-muted); font-size:0.85rem; margin-bottom:16px;">Not saved to history (0 questions answered).</p>`
      : '';

    const container = document.getElementById('quiz-container');
    if (container) {
      container.innerHTML = `
        <div class="question-card" style="text-align:center; padding:30px;">
          <h2 style="color:${passed ? 'var(--success)' : 'var(--error)'}">${passed ? '🎉 PASSED!' : '❌ NOT PASSED'}</h2>
          <p style="font-size:1.2rem; margin:14px 0;">Final Score: <strong>${pct}%</strong> (Passing Threshold: ${passPct}%)</p>
          <p style="color:var(--text-muted); margin-bottom:12px;">Correct: ${correctCount} of ${examQuestions.length} questions &bull; Answered: ${answeredCount} &bull; Duration: ${formatDuration(durationSeconds)}</p>
          ${skippedHistoryNote}
          <div style="text-align:left; background:#0b1120; padding:16px; border-radius:8px; border:1px solid var(--border); max-width:420px; margin:0 auto 20px auto;">
            <h4 style="margin-bottom:8px; color:var(--accent);">Domain Breakdown:</h4>
            <ul style="padding-left:20px; font-size:0.9rem; line-height:1.6;">${domSummary}</ul>
          </div>
          <div style="display:flex; justify-content:center; gap:10px; flex-wrap:wrap;">
            <button type="button" class="primary" onclick="OracleApp.setMode('study')">Return to Study Mode</button>
            <button type="button" onclick="OracleApp.openHistoryModal()">📊 View History (${examHistory.length})</button>
          </div>
        </div>
      `;
    }
  }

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
    if (currentMode === 'exam' || currentMode === 'memory') {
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

    // Count true questions per domain dynamically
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

  // Backup & Sync: Export / Import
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
            stampedStats[qid] = {
              streak: streak,
              correct: Number(entry.correct) || 0,
              wrong: Number(entry.wrong) || 0,
              mastered: importedExam.threshold ? (streak >= masteryThreshold) : Boolean(entry.mastered),
              updatedAt: Math.max(Number(entry.updatedAt) || 0, now)
            };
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

  // Text rendering & option reference helpers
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

  function highlightOptionReferences(text) {
    const optionAVerbs = /^(?:is|are|was|were|does|doesn't|did|describes?|states?|says?|claims?|means?|refers?|confuses?|overstates?|misstates?|predicts?|assumes?|identifies?|matches?|contradicts?|requires?|allows?|cannot|can|fails?|succeeds?|applies|covers?|represents?|gives?|points?|omits?|provides?|lists?|includes?|uses?|creates?|returns?|shows?|depends?|indicates?|supports?|confirms?|suggests?|reverses?|reflects?|adds?|assigns?|places?|proposes?|makes?|limits?|synchronizes?|restricts?|drops?|invents?|mentions?|names?|converts?|recommends?|substitutes?|treats?|combines?|specifies|prescribes?|violates?|replaces?|eliminates?|qualifies|disregards?|presupposes?|overlooks?|ignores?|excludes?|follows?|must|should|isn't|aren't)\b/;

    return text.split(/(<[^>]+>)/g).map(part => {
      if (part.startsWith('<')) return part;
      return part.replace(/(?<![\w$*–-])[A-H](?![\w$*–-])/g, (letter, offset) => {
        if (letter !== 'A') return optionReference(letter);

        const before = part.slice(0, offset);
        const after = part.slice(offset + 1);
        const explicitReference = /\b(?:options?|choices?|answers?)\s+$/i.test(before);
        const referenceList = /[A-H]\s*(?:,\s*(?:and|or)?|and|or|\/|through)\s*$/.test(before);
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
        <div class="explanation-title">💡 Detailed Explanation & Analysis</div>
        ${note}
        <div class="explanation-body">${renderExplanation(q.explanation)}</div>
        ${docSection}
      </div>
    `;
  }

  function renderQuestionBody(text) {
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
    clearBadgeFilters: clearBadgeFilters,
    clearAllFilters: clearAllFilters,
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
