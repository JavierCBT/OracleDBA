/**
 * CertStorage - Catalog Registry & StorageAdapter (localStorage backend)
 * Single source of truth for exam metadata, legacy key resolution, and examHistory helpers.
 */

(function (global) {
  'use strict';

  const MAX_HISTORY_ITEMS = 50;

  const DEFAULT_CATALOG = {
    version: '1.0',
    exams: [
      {
        id: '1z0-078',
        codeLabel: '1Z0-078',
        badge: 'RAC 19c',
        title: 'RAC & Grid Infrastructure',
        pageTitle: 'Oracle 1Z0-078 | RAC & Grid Infrastructure Simulator',
        examTitle: 'Oracle 1Z0-078 — RAC & Grid Infrastructure',
        subtitle: 'Oracle Database 19c: RAC and Grid Infrastructure Administration.',
        domainsLabel: 'Real Application Clusters (RAC), Clusterware, ASM, and ACFS.',
        questionCount: 78,
        route: '1z0-078/',
        dataPath: '../data/1z0-078.json',
        examCount: 60,
        timeLimitSeconds: 7200,
        passingPercent: 65,
        domainWeights: { rac: 0.60, asm: 0.25, grid: 0.12, acfs: 0.03 },
        storageKey: 'oracle_dba_stats_1z0-078',
        thresholdKey: 'oracle_dba_threshold_1z0-078',
        historyKey: 'oracle_dba_history_1z0-078',
        metaKey: 'oracle_dba_meta_1z0-078',
        legacyStorageKey: '1z0_078_stats_v2',
        legacyThresholdKey: '1z0_078_threshold_v2',
        backupPrefix: 'oracle',
        docSectionTitle: 'Oracle 19c Documentation',
        docUrlPattern: '^https://docs\\.oracle\\.com/',
        searchPlaceholder: 'Search by keyword, #ID, domain (e.g. #12, flex asm, scan)...',
        resetHint: 'Reset your consecutive correct streak back to 0 for a specific domain.'
      },
      {
        id: '1z0-083',
        codeLabel: '1Z0-083',
        badge: '19c OCP',
        title: 'Database Administration II',
        pageTitle: 'Oracle 1Z0-083 | Database Administration II Simulator',
        examTitle: 'Oracle 1Z0-083 — Administration II',
        subtitle: 'Oracle Database 19c: Administration II (OCP Certification).',
        domainsLabel: 'Multitenant, Backup & RMAN, Upgrade, Performance, and Flashback.',
        questionCount: 181,
        route: '1z0-083/',
        dataPath: '../data/1z0-083.json',
        examCount: 68,
        timeLimitSeconds: 7200,
        passingPercent: 65,
        domainWeights: { multitenant: 0.38, backup: 0.35, upgrade: 0.11, performance: 0.11, flashback: 0.05 },
        storageKey: 'oracle_dba_stats_1z0-083',
        thresholdKey: 'oracle_dba_threshold_1z0-083',
        historyKey: 'oracle_dba_history_1z0-083',
        metaKey: 'oracle_dba_meta_1z0-083',
        legacyStorageKey: '1z0_stats_en',
        legacyThresholdKey: '1z0_threshold_en',
        backupPrefix: 'oracle',
        docSectionTitle: 'Oracle 19c Documentation',
        docUrlPattern: '^https://docs\\.oracle\\.com/',
        searchPlaceholder: 'Search by keyword, #ID, topic (e.g. #123, multitenant, rman)...',
        resetHint: 'Reset your consecutive correct streak back to 0 for a specific domain.'
      },
      {
        id: 'az-900',
        codeLabel: 'AZ-900',
        badge: 'Azure',
        examBadge: 'AZ-900',
        title: 'Azure Fundamentals',
        pageTitle: 'Microsoft AZ-900 | Azure Fundamentals Simulator',
        examTitle: 'Microsoft AZ-900 — Azure Fundamentals',
        subtitle: 'Microsoft Certified: Azure Fundamentals (Cloud, Services & Governance).',
        domainsLabel: 'Cloud Concepts, Azure Architecture & Services, and Management & Governance.',
        questionCount: 647,
        route: 'az-900/',
        dataPath: '../data/az-900.json',
        examCount: 50,
        timeLimitSeconds: 2700,
        passingPercent: 70,
        domainWeights: { 'cloud-concepts': 0.28, 'architecture-services': 0.38, 'management-governance': 0.34 },
        storageKey: 'az900_stats_v1',
        thresholdKey: 'az900_threshold_v1',
        historyKey: 'oracle_dba_history_az-900',
        metaKey: 'oracle_dba_meta_az-900',
        legacyStorageKey: '',
        legacyThresholdKey: '',
        backupPrefix: 'azure',
        docSectionTitle: 'Microsoft Learn Documentation',
        docUrlPattern: '^https://(?:learn|docs|azure|www)\\.microsoft\\.com/',
        searchPlaceholder: 'Search by keyword, #ID, domain (e.g. #12, entra, storage, bicep)...',
        resetHint: 'Reset your consecutive correct streak back to 0 for a specific AZ-900 domain.'
      }
    ]
  };

  let defaultCatalogUrl = 'data/catalog.json';
  if (typeof document !== 'undefined' && document.currentScript && document.currentScript.src) {
    try {
      defaultCatalogUrl = new URL('../../data/catalog.json', document.currentScript.src).href;
    } catch (e) {
      defaultCatalogUrl = 'data/catalog.json';
    }
  }

  let activeCatalog = DEFAULT_CATALOG;
  let catalogPromise = null;

  const StorageAdapter = {
    get(key) {
      if (!key) return null;
      return localStorage.getItem(key);
    },
    set(key, value) {
      if (!key) return;
      localStorage.setItem(key, String(value));
    },
    remove(key) {
      if (!key) return;
      localStorage.removeItem(key);
    },
    getJson(key, fallback) {
      const raw = this.get(key);
      if (!raw) return fallback;
      try {
        const parsed = JSON.parse(raw);
        if (Array.isArray(fallback)) {
          return Array.isArray(parsed) ? parsed : fallback;
        }
        return parsed && typeof parsed === 'object' ? parsed : fallback;
      } catch (e) {
        return fallback;
      }
    },
    setJson(key, value) {
      if (!key) return;
      localStorage.setItem(key, JSON.stringify(value));
    },
    readFirst(keys) {
      for (let i = 0; i < keys.length; i++) {
        if (!keys[i]) continue;
        const val = this.get(keys[i]);
        if (val !== null) return val;
      }
      return null;
    }
  };

  function resolveCatalogUrl(customUrl) {
    if (!customUrl) return defaultCatalogUrl;
    if (typeof window !== 'undefined' && window.location) {
      try {
        return new URL(customUrl, window.location.href).href;
      } catch (e) {
        return customUrl;
      }
    }
    return customUrl;
  }

  const UI_PREFS_KEY = 'oracle_dba_ui_prefs';
  const DEFAULT_UI_PREFS = {
    shuffleStudy: false,
    showExcludeHints: false,
    memorySubMode: 'drill',
    syncExamToStats: true,
    examSelectionMode: 'weighted'
  };

  function readUiPrefs() {
    const raw = StorageAdapter.getJson(UI_PREFS_KEY, {});
    return {
      shuffleStudy: Boolean(raw.shuffleStudy),
      showExcludeHints: Boolean(raw.showExcludeHints),
      memorySubMode: raw.memorySubMode === 'scan' ? 'scan' : 'drill',
      syncExamToStats: raw.syncExamToStats === undefined ? true : Boolean(raw.syncExamToStats),
      examSelectionMode: raw.examSelectionMode === 'adaptive' ? 'adaptive' : 'weighted'
    };
  }

  function writeUiPrefs(patch) {
    const next = Object.assign(readUiPrefs(), patch || {});
    StorageAdapter.setJson(UI_PREFS_KEY, next);
    return next;
  }

  function loadCatalog(customUrl) {
    if (global.__EMBEDDED_CATALOG__ && Array.isArray(global.__EMBEDDED_CATALOG__.exams)) {
      activeCatalog = global.__EMBEDDED_CATALOG__;
      return Promise.resolve(activeCatalog);
    }
    if (!catalogPromise || customUrl) {
      const targetUrl = resolveCatalogUrl(customUrl);
      const pending = fetch(targetUrl)
        .then(res => {
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          return res.json();
        })
        .then(data => {
          if (data && Array.isArray(data.exams) && data.exams.length > 0) {
            activeCatalog = data;
          }
          return activeCatalog;
        })
        .catch(() => activeCatalog);

      if (!customUrl) {
        catalogPromise = pending;
      }
      return pending;
    }
    return catalogPromise;
  }

  function getCatalog() {
    return activeCatalog;
  }

  function getExamConfig(examId) {
    return (activeCatalog.exams || []).find(e => e.id === examId) || null;
  }

  function buildStorageSpec(exam) {
    const id = exam.id;
    const statsKeys = [exam.storageKey || `oracle_dba_stats_${id}`];
    if (exam.legacyStorageKey) statsKeys.push(exam.legacyStorageKey);

    const thresholdKeys = [exam.thresholdKey || `oracle_dba_threshold_${id}`];
    if (exam.legacyThresholdKey) thresholdKeys.push(exam.legacyThresholdKey);

    return {
      id: id,
      statsKeys: statsKeys,
      thresholdKeys: thresholdKeys,
      historyKey: exam.historyKey || `oracle_dba_history_${id}`,
      metaKey: exam.metaKey || `oracle_dba_meta_${id}`
    };
  }

  function getExamStorageSpecs() {
    return (activeCatalog.exams || []).map(buildStorageSpec);
  }

  function findStorageSpec(examId) {
    const exam = getExamConfig(examId);
    if (exam) return buildStorageSpec(exam);
    return {
      id: examId,
      statsKeys: [`oracle_dba_stats_${examId}`],
      thresholdKeys: [`oracle_dba_threshold_${examId}`],
      historyKey: `oracle_dba_history_${examId}`,
      metaKey: `oracle_dba_meta_${examId}`
    };
  }

  function parseJsonSafe(raw, fallback) {
    if (!raw) return fallback;
    try {
      const parsed = JSON.parse(raw);
      return parsed && typeof parsed === 'object' ? parsed : fallback;
    } catch (e) {
      return fallback;
    }
  }

  function normalizeHistoryEntry(entry) {
    if (!entry || typeof entry !== 'object') return null;
    const id = String(entry.id || '').trim();
    const completedAt = String(entry.completedAt || '').trim();
    if (!id || !completedAt) return null;
    const completedMs = Date.parse(completedAt);
    if (!Number.isFinite(completedMs)) return null;

    const domainStats = {};
    if (entry.domainStats && typeof entry.domainStats === 'object') {
      Object.keys(entry.domainStats).sort().forEach(dom => {
        const d = entry.domainStats[dom];
        if (!d || typeof d !== 'object') return;
        domainStats[dom] = {
          total: Number(d.total) || 0,
          correct: Number(d.correct) || 0
        };
      });
    }

    const wrongIds = Array.isArray(entry.wrongIds)
      ? Array.from(new Set(entry.wrongIds.map(n => parseInt(n, 10)).filter(n => !isNaN(n))))
      : [];

    return {
      id: id,
      completedAt: new Date(completedMs).toISOString(),
      scorePct: Number(entry.scorePct) || 0,
      correct: Number(entry.correct) || 0,
      total: Number(entry.total) || 0,
      answered: Number(entry.answered) || 0,
      passed: Boolean(entry.passed),
      passingPercent: Number(entry.passingPercent) || 65,
      durationSeconds: Math.max(0, Number(entry.durationSeconds) || 0),
      timedOut: Boolean(entry.timedOut),
      domainStats: domainStats,
      wrongIds: wrongIds
    };
  }

  function compareHistoryDesc(a, b) {
    const diff = Date.parse(b.completedAt) - Date.parse(a.completedAt);
    if (diff !== 0) return diff;
    return String(b.id).localeCompare(String(a.id));
  }

  function normalizeHistoryList(list, cutoffTs = 0, maxItems = MAX_HISTORY_ITEMS) {
    const byId = new Map();
    (Array.isArray(list) ? list : []).forEach(raw => {
      const item = normalizeHistoryEntry(raw);
      if (!item) return;
      if (cutoffTs > 0 && Date.parse(item.completedAt) < cutoffTs) return;
      if (!byId.has(item.id)) {
        byId.set(item.id, item);
      }
    });
    return Array.from(byId.values()).sort(compareHistoryDesc).slice(0, maxItems);
  }

  function computeImportHistoryResetAt(historyList) {
    const timestamps = (Array.isArray(historyList) ? historyList : [])
      .map(item => Date.parse(item && item.completedAt))
      .filter(ts => Number.isFinite(ts) && ts > 0);
    if (timestamps.length === 0) return 0;
    return Math.max(0, Math.min.apply(null, timestamps) - 1);
  }

  function readMetaByKey(metaKey) {
    const parsed = StorageAdapter.getJson(metaKey, {});
    return {
      resetAt: Number(parsed.resetAt) || 0,
      thresholdUpdatedAt: Number(parsed.thresholdUpdatedAt) || 0,
      historyResetAt: Number(parsed.historyResetAt) || 0
    };
  }

  function readExamState(examId) {
    const spec = findStorageSpec(examId);
    const stats = parseJsonSafe(StorageAdapter.readFirst(spec.statsKeys), {});
    const rawThreshold = StorageAdapter.readFirst(spec.thresholdKeys);
    const parsedThreshold = parseInt(rawThreshold || '3', 10);
    const meta = readMetaByKey(spec.metaKey);
    const rawHistory = StorageAdapter.getJson(spec.historyKey, []);
    const history = normalizeHistoryList(rawHistory, meta.historyResetAt, MAX_HISTORY_ITEMS);

    return {
      stats: stats,
      threshold: isNaN(parsedThreshold) ? 3 : parsedThreshold,
      hasThreshold: rawThreshold !== null,
      history: history,
      meta: meta
    };
  }

  function writeExamState(examId, nextState) {
    const spec = findStorageSpec(examId);
    if (nextState.stats !== undefined) {
      StorageAdapter.setJson(spec.statsKeys[0], nextState.stats || {});
    }
    if (nextState.threshold !== undefined && nextState.threshold !== null) {
      StorageAdapter.set(spec.thresholdKeys[0], String(nextState.threshold));
    }
    if (nextState.history !== undefined) {
      const normalized = normalizeHistoryList(nextState.history, 0, MAX_HISTORY_ITEMS);
      StorageAdapter.setJson(spec.historyKey, normalized);
    }
    if (nextState.meta !== undefined) {
      StorageAdapter.setJson(spec.metaKey, {
        resetAt: Number(nextState.meta.resetAt) || 0,
        thresholdUpdatedAt: Number(nextState.meta.thresholdUpdatedAt) || 0,
        historyResetAt: Number(nextState.meta.historyResetAt) || 0
      });
    }
  }

  function appendExamAttempt(examId, attempt, maxItems = MAX_HISTORY_ITEMS) {
    const current = readExamState(examId);
    const merged = normalizeHistoryList([attempt].concat(current.history), current.meta.historyResetAt, maxItems);
    writeExamState(examId, { history: merged });
    return merged;
  }

  function clearExamHistory(examId) {
    const current = readExamState(examId);
    const nextMeta = Object.assign({}, current.meta, { historyResetAt: Date.now() });
    writeExamState(examId, { history: [], meta: nextMeta });
    return { history: [], meta: nextMeta };
  }

  global.CertStorage = {
    MAX_HISTORY_ITEMS: MAX_HISTORY_ITEMS,
    StorageAdapter: StorageAdapter,
    loadCatalog: loadCatalog,
    getCatalog: getCatalog,
    getExamConfig: getExamConfig,
    getExamStorageSpecs: getExamStorageSpecs,
    findStorageSpec: findStorageSpec,
    normalizeHistoryEntry: normalizeHistoryEntry,
    normalizeHistoryList: normalizeHistoryList,
    computeImportHistoryResetAt: computeImportHistoryResetAt,
    readExamState: readExamState,
    writeExamState: writeExamState,
    appendExamAttempt: appendExamAttempt,
    clearExamHistory: clearExamHistory,
    readUiPrefs: readUiPrefs,
    writeUiPrefs: writeUiPrefs
  };
})(window);
