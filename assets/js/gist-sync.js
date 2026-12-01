/**
 * OracleDBA - GitHub Gist Automatic Sync Service
 * Seamless two-way cloud synchronization for PC, Tablet, and Mobile.
 * Uses GitHub REST API v3 to read and write a secret Gist containing study stats.
 */

(function (global) {
  'use strict';

  const GIST_FILENAME = 'oracledba_sync.json';
  const STORAGE_KEYS = {
    token: 'oracle_dba_gist_token',
    gistId: 'oracle_dba_gist_id',
    lastSync: 'oracle_dba_gist_last_sync',
    deviceId: 'oracle_dba_device_id'
  };

  const EXAM_SPECS = [
    {
      id: '1z0-078',
      statsKeys: ['oracle_dba_stats_1z0-078', '1z0_078_stats_v2'],
      thresholdKeys: ['oracle_dba_threshold_1z0-078', '1z0_078_threshold_v2'],
      metaKey: 'oracle_dba_meta_1z0-078'
    },
    {
      id: '1z0-083',
      statsKeys: ['oracle_dba_stats_1z0-083', '1z0_stats_en'],
      thresholdKeys: ['oracle_dba_threshold_1z0-083', '1z0_threshold_en'],
      metaKey: 'oracle_dba_meta_1z0-083'
    },
    {
      id: 'az-900',
      statsKeys: ['az900_stats_v1'],
      thresholdKeys: ['az900_threshold_v1'],
      metaKey: 'oracle_dba_meta_az-900'
    }
  ];

  let debounceTimer = null;
  let isSyncing = false;

  function safeJsonParse(raw, fallback) {
    if (!raw) return fallback;
    try {
      const parsed = JSON.parse(raw);
      return parsed && typeof parsed === 'object' ? parsed : fallback;
    } catch (e) {
      return fallback;
    }
  }

  function readFirstStorage(keys) {
    for (let i = 0; i < keys.length; i++) {
      const val = localStorage.getItem(keys[i]);
      if (val !== null) return val;
    }
    return null;
  }

  function readExamMeta(spec) {
    const parsed = safeJsonParse(localStorage.getItem(spec.metaKey), {});
    return {
      resetAt: Number(parsed.resetAt) || 0,
      thresholdUpdatedAt: Number(parsed.thresholdUpdatedAt) || 0
    };
  }

  function readExamState(spec) {
    const stats = safeJsonParse(readFirstStorage(spec.statsKeys), {});
    const rawThreshold = readFirstStorage(spec.thresholdKeys);
    const parsedThreshold = parseInt(rawThreshold || '3', 10);
    return {
      stats: stats,
      threshold: isNaN(parsedThreshold) ? 3 : parsedThreshold,
      hasThreshold: rawThreshold !== null,
      meta: readExamMeta(spec)
    };
  }

  function writeExamState(spec, stats, threshold, meta) {
    localStorage.setItem(spec.statsKeys[0], JSON.stringify(stats || {}));
    if (threshold !== undefined && threshold !== null) {
      localStorage.setItem(spec.thresholdKeys[0], String(threshold));
    }
    if (meta) {
      localStorage.setItem(spec.metaKey, JSON.stringify({
        resetAt: Number(meta.resetAt) || 0,
        thresholdUpdatedAt: Number(meta.thresholdUpdatedAt) || 0
      }));
    }
  }

  function normalizeStatEntry(entry) {
    if (!entry || typeof entry !== 'object') return null;
    const normalized = {
      streak: Number(entry.streak) || 0,
      correct: Number(entry.correct) || 0,
      wrong: Number(entry.wrong) || 0,
      mastered: Boolean(entry.mastered)
    };
    const ts = Number(entry.updatedAt) || 0;
    if (ts > 0) normalized.updatedAt = ts;
    return normalized;
  }

  function filterStatsAfterReset(stats, cutoffTs) {
    const out = {};
    Object.keys(stats || {}).forEach(qid => {
      const entry = normalizeStatEntry(stats[qid]);
      if (!entry) return;
      if (cutoffTs > 0 && (entry.updatedAt || 0) < cutoffTs) return;
      out[qid] = entry;
    });
    return out;
  }

  // Generate or get unique device ID
  function getDeviceId() {
    let id = localStorage.getItem(STORAGE_KEYS.deviceId);
    if (!id) {
      id = 'dev_' + Math.random().toString(36).substring(2, 9) + '_' + Date.now().toString(36);
      localStorage.setItem(STORAGE_KEYS.deviceId, id);
    }
    return id;
  }

  function getConfig() {
    return {
      token: (localStorage.getItem(STORAGE_KEYS.token) || '').trim(),
      gistId: (localStorage.getItem(STORAGE_KEYS.gistId) || '').trim(),
      lastSync: localStorage.getItem(STORAGE_KEYS.lastSync) || null,
      deviceId: getDeviceId()
    };
  }

  function isConfigured() {
    const cfg = getConfig();
    return Boolean(cfg.token && cfg.gistId);
  }

  // Update visual status pill across all pages
  function updateStatusUI(status, message) {
    const pills = document.querySelectorAll('.gist-sync-status');
    pills.forEach(pill => {
      pill.className = `gist-sync-status status-${status}`;
      if (status === 'synced') {
        pill.innerHTML = `☁️ <span class="sync-text">Gist: Synced</span>`;
        pill.title = message || 'Progress synchronized with GitHub Gist';
      } else if (status === 'syncing') {
        pill.innerHTML = `⏳ <span class="sync-text">Syncing...</span>`;
        pill.title = 'Saving changes to GitHub Gist...';
      } else if (status === 'error') {
        pill.innerHTML = `⚠️ <span class="sync-text">Gist Error</span>`;
        pill.title = message || 'Error connecting to GitHub Gist. Click to configure.';
      } else {
        pill.innerHTML = `☁️ <span class="sync-text">Connect Gist</span>`;
        pill.title = 'Configure your GitHub Token for automatic sync';
      }
    });
  }

  function canonicalExamDigest(exam) {
    const e = exam || {};
    const stats = e.stats || {};
    const orderedStats = {};
    Object.keys(stats).sort().forEach(qid => {
      const s = normalizeStatEntry(stats[qid]);
      if (s) orderedStats[qid] = s;
    });
    return JSON.stringify({
      stats: orderedStats,
      threshold: Number(e.threshold) || 3,
      resetAt: Number(e.resetAt) || 0,
      thresholdUpdatedAt: Number(e.thresholdUpdatedAt) || 0
    });
  }

  function areExamsEqual(examsA, examsB) {
    const a = examsA || {};
    const b = examsB || {};
    for (let i = 0; i < EXAM_SPECS.length; i++) {
      const id = EXAM_SPECS[i].id;
      if (canonicalExamDigest(a[id]) !== canonicalExamDigest(b[id])) {
        return false;
      }
    }
    return true;
  }

  // Gather all local exam stats into a single payload
  function getLocalPayload() {
    const nowIso = new Date().toISOString();
    const exams = {};

    EXAM_SPECS.forEach(spec => {
      const state = readExamState(spec);
      exams[spec.id] = {
        stats: state.stats,
        threshold: state.threshold,
        resetAt: state.meta.resetAt,
        thresholdUpdatedAt: state.meta.thresholdUpdatedAt,
        updatedAt: nowIso
      };
    });

    return {
      version: '2.0',
      updatedAt: nowIso,
      updatedBy: getDeviceId(),
      exams: exams
    };
  }

  // Intelligent merge: combine local and remote data preserving resets and newer outcomes
  function mergeExamStats(localStats, remoteStats, cutoffTs = 0) {
    const cleanLocal = filterStatsAfterReset(localStats, cutoffTs);
    const cleanRemote = filterStatsAfterReset(remoteStats, cutoffTs);
    const merged = Object.assign({}, cleanLocal);

    Object.keys(cleanRemote).forEach(qid => {
      const r = cleanRemote[qid];
      const l = merged[qid];

      if (!l) {
        merged[qid] = r;
        return;
      }

      const lTs = Number(l.updatedAt) || 0;
      const rTs = Number(r.updatedAt) || 0;
      const lTotal = (l.correct || 0) + (l.wrong || 0);
      const rTotal = (r.correct || 0) + (r.wrong || 0);

      let streak;
      let mastered;
      if (lTs > 0 && rTs > 0) {
        const winner = lTs >= rTs ? l : r;
        streak = winner.streak;
        mastered = winner.mastered;
      } else if (lTs === 0 && rTs === 0) {
        streak = Math.max(l.streak || 0, r.streak || 0);
        mastered = Boolean(l.mastered || r.mastered);
      } else {
        const legacyWon = (lTs === 0 ? lTotal > rTotal : rTotal > lTotal);
        const winner = legacyWon ? (lTs === 0 ? l : r) : (lTs > 0 ? l : r);
        streak = winner.streak;
        mastered = winner.mastered;
      }

      const entry = {
        streak: streak,
        correct: Math.max(l.correct || 0, r.correct || 0),
        wrong: Math.max(l.wrong || 0, r.wrong || 0),
        mastered: Boolean(mastered)
      };
      const maxTs = Math.max(lTs, rTs);
      if (maxTs > 0) entry.updatedAt = maxTs;
      merged[qid] = entry;
    });

    return merged;
  }

  function mergeExamRecord(localState, remoteExam) {
    const localResetAt = Number(localState.meta.resetAt) || 0;
    const remoteResetAt = Number(remoteExam.resetAt) || 0;
    const mergedResetAt = Math.max(localResetAt, remoteResetAt);

    const localThTs = Number(localState.meta.thresholdUpdatedAt) || 0;
    const remoteThTs = Number(remoteExam.thresholdUpdatedAt) || 0;
    let mergedThreshold = localState.threshold;
    let mergedThTs = localThTs;

    if (remoteExam.threshold) {
      const remoteTh = parseInt(remoteExam.threshold, 10);
      if (!isNaN(remoteTh) && remoteTh > 0) {
        if (remoteThTs > localThTs || (remoteThTs === 0 && localThTs === 0)) {
          mergedThreshold = remoteTh;
          mergedThTs = Math.max(localThTs, remoteThTs);
        }
      }
    }

    const mergedStats = mergeExamStats(localState.stats, remoteExam.stats || {}, mergedResetAt);
    if (mergedThreshold !== localState.threshold) {
      Object.keys(mergedStats).forEach(qid => {
        if (mergedStats[qid]) {
          mergedStats[qid].mastered = mergedStats[qid].streak >= mergedThreshold;
        }
      });
    }

    return {
      stats: mergedStats,
      threshold: mergedThreshold,
      meta: {
        resetAt: mergedResetAt,
        thresholdUpdatedAt: mergedThTs
      }
    };
  }

  function applyRemoteData(remotePayload) {
    if (!remotePayload || !remotePayload.exams) return false;

    let modified = false;

    EXAM_SPECS.forEach(spec => {
      const remoteExam = remotePayload.exams[spec.id];
      if (!remoteExam) return;

      const localState = readExamState(spec);
      const beforeDigest = canonicalExamDigest({
        stats: localState.stats,
        threshold: localState.threshold,
        resetAt: localState.meta.resetAt,
        thresholdUpdatedAt: localState.meta.thresholdUpdatedAt
      });

      const merged = mergeExamRecord(localState, remoteExam);
      const afterDigest = canonicalExamDigest({
        stats: merged.stats,
        threshold: merged.threshold,
        resetAt: merged.meta.resetAt,
        thresholdUpdatedAt: merged.meta.thresholdUpdatedAt
      });

      writeExamState(spec, merged.stats, merged.threshold, merged.meta);
      if (beforeDigest !== afterDigest) {
        modified = true;
      }
    });

    return modified;
  }

  // GitHub REST API: Fetch remote Gist
  async function fetchGist(token, gistId) {
    const res = await fetch(`https://api.github.com/gists/${gistId}`, {
      headers: {
        'Accept': 'application/vnd.github+json',
        'Authorization': `Bearer ${token}`,
        'X-GitHub-Api-Version': '2022-11-28'
      }
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.message || `HTTP Error ${res.status}`);
    }

    const gist = await res.json();
    const file = gist.files && gist.files[GIST_FILENAME];
    if (!file) return null;

    try {
      return JSON.parse(file.content);
    } catch (e) {
      console.warn('Gist content parse error:', e);
      return null;
    }
  }

  // GitHub REST API: Update remote Gist
  async function updateGist(token, gistId, payload) {
    const body = {
      description: 'Certification Exam Suite Progress Sync (OracleDBA & AZ-900)',
      files: {
        [GIST_FILENAME]: {
          content: JSON.stringify(payload, null, 2)
        }
      }
    };

    const res = await fetch(`https://api.github.com/gists/${gistId}`, {
      method: 'PATCH',
      headers: {
        'Accept': 'application/vnd.github+json',
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
        'X-GitHub-Api-Version': '2022-11-28'
      },
      body: JSON.stringify(body)
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.message || `HTTP Error ${res.status}`);
    }

    return await res.json();
  }

  // GitHub REST API: Create secret Gist if not exists
  async function createGist(token, initialPayload) {
    const body = {
      description: 'Certification Exam Suite Progress Sync (OracleDBA & AZ-900)',
      public: false,
      files: {
        [GIST_FILENAME]: {
          content: JSON.stringify(initialPayload, null, 2)
        }
      }
    };

    const res = await fetch('https://api.github.com/gists', {
      method: 'POST',
      headers: {
        'Accept': 'application/vnd.github+json',
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
        'X-GitHub-Api-Version': '2022-11-28'
      },
      body: JSON.stringify(body)
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.message || `HTTP Error ${res.status}`);
    }

    const data = await res.json();
    return data.id;
  }

  // Background auto-save push (only sends local updates; never pulls or resets the active question)
  async function autoSavePush() {
    if (!isConfigured()) return;
    if (isSyncing) {
      triggerDebouncedSync();
      return;
    }
    isSyncing = true;
    updateStatusUI('syncing');

    const cfg = getConfig();
    try {
      const payload = getLocalPayload();
      await updateGist(cfg.token, cfg.gistId, payload);

      const now = new Date().toISOString();
      localStorage.setItem(STORAGE_KEYS.lastSync, now);
      updateStatusUI('synced', `Last sync: ${new Date().toLocaleTimeString()}`);
    } catch (err) {
      console.error('Gist auto-save failed:', err);
      updateStatusUI('error', err.message);
    } finally {
      isSyncing = false;
    }
  }

  // Full two-way synchronization: Pull, Merge, and Push back if needed
  async function syncNow(notify = false) {
    if (!isConfigured()) {
      updateStatusUI('unconfigured');
      return;
    }

    if (isSyncing) return;
    clearTimeout(debounceTimer);
    debounceTimer = null;
    isSyncing = true;
    updateStatusUI('syncing');

    const cfg = getConfig();

    try {
      // 1. Pull remote data
      const remoteData = await fetchGist(cfg.token, cfg.gistId);

      // 2. Apply & merge only if remote was updated by a different device
      if (remoteData && remoteData.updatedBy !== cfg.deviceId) {
        const changed = applyRemoteData(remoteData);
        if (changed) {
          if (global.OracleApp && typeof global.OracleApp.reloadFromStorage === 'function') {
            global.OracleApp.reloadFromStorage();
          } else if (global.OracleApp && typeof global.OracleApp.updateHeaderStats === 'function') {
            global.OracleApp.updateHeaderStats();
          }
          if (typeof global.loadDashboardStats === 'function') {
            global.loadDashboardStats();
          }
        }
      }

      // 3. Prepare merged payload and push back only if remote differs
      const mergedPayload = getLocalPayload();
      if (!remoteData || !areExamsEqual(mergedPayload.exams, remoteData.exams)) {
        await updateGist(cfg.token, cfg.gistId, mergedPayload);
      }

      const now = new Date().toISOString();
      localStorage.setItem(STORAGE_KEYS.lastSync, now);
      updateStatusUI('synced', `Last sync: ${new Date().toLocaleTimeString()}`);

      if (notify) {
        alert('✅ Synchronization completed successfully!');
      }
    } catch (err) {
      console.error('Gist sync failed:', err);
      updateStatusUI('error', err.message);
      if (notify) {
        alert('❌ Error during synchronization: ' + err.message);
      }
    } finally {
      isSyncing = false;
    }
  }

  // Debounced auto-save (called after user answers questions)
  function triggerDebouncedSync() {
    if (!isConfigured()) return;
    updateStatusUI('syncing');
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      debounceTimer = null;
      autoSavePush();
    }, 2000); // 2s debounce to batch consecutive answers without disturbing active UI
  }

  // Configuration modal helpers
  function openConfigModal() {
    let modal = document.getElementById('gist-modal');
    if (!modal) {
      createConfigModalDOM();
      modal = document.getElementById('gist-modal');
    }

    const cfg = getConfig();
    document.getElementById('gist-token-input').value = cfg.token;
    document.getElementById('gist-id-input').value = cfg.gistId;

    const lastSyncEl = document.getElementById('gist-last-sync-text');
    if (lastSyncEl) {
      lastSyncEl.innerText = cfg.lastSync ? new Date(cfg.lastSync).toLocaleString() : 'Never';
    }

    modal.classList.add('active');
  }

  function closeConfigModal() {
    const modal = document.getElementById('gist-modal');
    if (modal) modal.classList.remove('active');
  }

  async function saveConfiguration() {
    const token = (document.getElementById('gist-token-input').value || '').trim();
    let gistId = (document.getElementById('gist-id-input').value || '').trim();

    if (!token) {
      alert('Please enter your GitHub Personal Access Token.');
      return;
    }

    const saveBtn = document.getElementById('btn-save-gist');
    if (saveBtn) {
      saveBtn.disabled = true;
      saveBtn.innerText = 'Connecting to GitHub...';
    }

    try {
      if (!gistId) {
        // Auto-create secret Gist
        const initialPayload = getLocalPayload();
        gistId = await createGist(token, initialPayload);
        document.getElementById('gist-id-input').value = gistId;
      } else {
        // Validate access
        await fetchGist(token, gistId);
      }

      localStorage.setItem(STORAGE_KEYS.token, token);
      localStorage.setItem(STORAGE_KEYS.gistId, gistId);

      alert(`✅ Connection to GitHub Gist successful!\n\nGist ID: ${gistId}\n\nUse this same ID and Token on your Tablet to sync.`);
      closeConfigModal();
      syncNow(true);
    } catch (err) {
      alert('❌ Error connecting to GitHub Gist: ' + err.message);
    } finally {
      if (saveBtn) {
        saveBtn.disabled = false;
        saveBtn.innerText = 'Save & Sync';
      }
    }
  }

  function disconnect() {
    if (confirm('Do you want to disconnect GitHub Gist sync on this device? (Your local progress will not be deleted)')) {
      localStorage.removeItem(STORAGE_KEYS.token);
      localStorage.removeItem(STORAGE_KEYS.gistId);
      localStorage.removeItem(STORAGE_KEYS.lastSync);
      updateStatusUI('unconfigured');
      closeConfigModal();
      alert('GitHub Gist disconnected.');
    }
  }

  function createConfigModalDOM() {
    const div = document.createElement('div');
    div.id = 'gist-modal';
    div.className = 'modal';
    div.innerHTML = `
      <div class="modal-content" style="max-width:540px;">
        <h3>☁️ Automatic GitHub Gist Sync</h3>
        <p style="font-size:0.85rem; color:var(--text-muted); margin-bottom:16px;">
          Automatically synchronize your statistics, failed questions, and streaks between your PC and Tablet using a personal <strong>secret Gist</strong> on your GitHub account.
        </p>

        <div style="background:#0b1120; border:1px solid var(--border); border-radius:8px; padding:14px; margin-bottom:16px; font-size:0.82rem; line-height:1.6; color:#94a3b8;">
          <strong style="color:var(--accent);">How to get your GitHub Token?</strong><br>
          1. Go to GitHub &rarr; <strong>Settings</strong> &rarr; <strong>Developer settings</strong> &rarr; <strong>Personal access tokens (classic)</strong>.<br>
          2. Generate a new token with only the <code>gist</code> scope checked.<br>
          3. Paste the generated token below. On first setup, the Gist is created automatically.
        </div>

        <div style="display:flex; flex-direction:column; gap:12px;">
          <div>
            <label style="font-size:0.85rem; font-weight:600; display:block; margin-bottom:4px;">GitHub Personal Access Token (PAT):</label>
            <input type="password" id="gist-token-input" placeholder="ghp_xxxxxxxxxxxxxxxxxxxx" style="width:100%; background:#0b1120; border:1px solid var(--border); color:#fff; padding:10px 12px; border-radius:6px; font-family:var(--font-mono); font-size:0.85rem;">
          </div>

          <div>
            <label style="font-size:0.85rem; font-weight:600; display:block; margin-bottom:4px;">Gist ID (Optional on first setup):</label>
            <input type="text" id="gist-id-input" placeholder="Leave empty to auto-create a new Gist" style="width:100%; background:#0b1120; border:1px solid var(--border); color:#fff; padding:10px 12px; border-radius:6px; font-family:var(--font-mono); font-size:0.85rem;">
            <small style="font-size:0.75rem; color:var(--text-muted);">To link your Tablet, copy and paste the Gist ID created on your PC here.</small>
          </div>

          <div style="font-size:0.8rem; color:var(--text-muted); margin-top:4px;">
            Last sync: <strong id="gist-last-sync-text" style="color:var(--text-main);">-</strong>
          </div>
        </div>

        <div class="modal-actions" style="margin-top:24px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
          <button type="button" style="border-color:var(--error); color:var(--error); background:none;" onclick="GistSync.disconnect()">Disconnect</button>
          <div style="display:flex; gap:8px;">
            <button type="button" onclick="GistSync.closeModal()">Close</button>
            <button type="button" class="primary" id="btn-save-gist" onclick="GistSync.saveConfiguration()">Save &amp; Sync</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(div);
  }

  function findSpec(examId) {
    return EXAM_SPECS.find(spec => spec.id === examId) || null;
  }

  function readExamSnapshot(examId) {
    const spec = findSpec(examId);
    if (!spec) return { stats: {}, threshold: 3 };
    const state = readExamState(spec);
    return { stats: state.stats, threshold: state.threshold };
  }

  function saveImportedExam(examId, stats, threshold) {
    const spec = findSpec(examId);
    if (!spec) return false;
    const now = Date.now();
    const stamped = {};
    Object.keys(stats || {}).forEach(qid => {
      const entry = normalizeStatEntry(stats[qid]);
      if (!entry) return;
      entry.updatedAt = Math.max(entry.updatedAt || 0, now);
      stamped[qid] = entry;
    });
    const prev = readExamState(spec);
    const nextThreshold = threshold ? parseInt(threshold, 10) : prev.threshold;
    writeExamState(
      spec,
      stamped,
      isNaN(nextThreshold) ? prev.threshold : nextThreshold,
      {
        resetAt: now,
        thresholdUpdatedAt: threshold ? now : prev.meta.thresholdUpdatedAt
      }
    );
    return true;
  }

  // Auto-init on page load
  window.addEventListener('DOMContentLoaded', () => {
    createConfigModalDOM();
    if (isConfigured()) {
      updateStatusUI('synced');
      // Background pull on startup
      syncNow(false);
    } else {
      updateStatusUI('unconfigured');
    }
  });

  // Public API
  global.GistSync = {
    syncNow: () => syncNow(true),
    triggerDebouncedSync: triggerDebouncedSync,
    openModal: openConfigModal,
    closeModal: closeConfigModal,
    saveConfiguration: saveConfiguration,
    disconnect: disconnect,
    isConfigured: isConfigured,
    readExamSnapshot: readExamSnapshot,
    saveImportedExam: saveImportedExam
  };

})(window);
