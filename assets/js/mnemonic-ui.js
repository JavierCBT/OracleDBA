/**
 * MnemonicUI - Active Recall Rendering, Stem Trigger Highlighting & Cheat Sheet Modal
 * Supports match_mode ('token' | 'exact'), Cue => Target rules, Concept Clusters,
 * and optional Exclude Shortcuts (⛔ EXCEPTO).
 */

(function (global) {
  'use strict';

  let cachedClustersByExam = null;
  let clustersPromise = null;

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function escapeRegex(str) {
    return String(str).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }

  function normalizeExact(str) {
    return String(str || '').replace(/\s+/g, ' ').trim().replace(/\.$/, '').toLowerCase();
  }

  function highlightKeywords(text, keywords, matchMode = 'token', cssClass = 'mnemonic-kw') {
    const raw = String(text || '');
    const escaped = escapeHtml(raw);
    if (!keywords || !keywords.length) return escaped;

    if (matchMode === 'exact') {
      const normText = normalizeExact(raw);
      const hit = keywords.some(kw => normalizeExact(kw) === normText);
      return hit ? `<mark class="${cssClass}">${escaped}</mark>` : escaped;
    }

    const sorted = [...keywords]
      .map(k => String(k || '').trim())
      .filter(k => k.length >= 2)
      .sort((a, b) => b.length - a.length);

    let out = escaped;
    sorted.forEach(kw => {
      const escapedKw = escapeHtml(kw);
      const patternBody = escapeRegex(escapedKw);
      const prefix = /^[A-Za-z0-9_$-]/.test(kw) ? '(?<![A-Za-z0-9_$-])' : '';
      const suffix = /[A-Za-z0-9_$-]$/.test(kw) ? '(?![A-Za-z0-9_$-])' : '';
      let regex;
      try {
        regex = new RegExp(`(${prefix}${patternBody}${suffix})`, 'gi');
      } catch (e) {
        regex = new RegExp(`(${patternBody})`, 'gi');
      }
      out = out.split(/(<[^>]+>)/g).map(part => {
        if (part.startsWith('<')) return part;
        return part.replace(regex, `<mark class="${cssClass}">$1</mark>`);
      }).join('');
    });
    return out;
  }

  function highlightStemTriggers(renderedHtml, triggers) {
    if (!renderedHtml || !triggers || !triggers.length) return renderedHtml || '';
    const sorted = [...triggers]
      .map(t => String(t || '').trim())
      .filter(t => t.length >= 2)
      .sort((a, b) => b.length - a.length);

    // Split on <pre>...</pre>, <code>...</code>, and HTML tags so code blocks and attributes stay untouched
    const segmentRegex = /(<pre\b[\s\S]*?<\/pre>|<code\b[\s\S]*?<\/code>|<[^>]+>)/gi;
    let out = renderedHtml;

    sorted.forEach(trig => {
      const escapedTrig = escapeHtml(trig);
      const patBody = escapeRegex(escapedTrig);
      const prefix = /^[A-Za-z0-9_$-]/.test(trig) ? '(?<![A-Za-z0-9_$-])' : '';
      const suffix = /[A-Za-z0-9_$-]$/.test(trig) ? '(?![A-Za-z0-9_$-])' : '';
      let regex;
      try {
        regex = new RegExp(`(${prefix}${patBody}${suffix})`, 'gi');
      } catch (e) {
        regex = new RegExp(`(${patBody})`, 'gi');
      }

      out = out.split(segmentRegex).map(part => {
        if (!part || part.startsWith('<')) return part;
        return part.replace(regex, '<mark class="mnemonic-trigger">$1</mark>');
      }).join('');
    });
    return out;
  }

  function renderMnemonicCard(q, opts = {}) {
    if (!q || !q.mnemonic) return '';
    const m = q.mnemonic;
    const keywords = (m.keywords || []).filter(Boolean);
    const excludeKeywords = (m.exclude_keywords || []).filter(Boolean);
    const rule = m.rule || '';
    const anchor = m.anchor || '';
    const showExclude = Boolean(opts.showExclude);
    const hintOnly = Boolean(opts.hintOnly);

    if (!keywords.length && !anchor && !rule) return '';

    const formulaHtml = rule
      ? `<div class="mnemonic-formula">
           <span class="mnemonic-formula-icon" aria-hidden="true">⚡</span>
           <span class="mnemonic-formula-text">${escapeHtml(rule)}</span>
         </div>`
      : '';

    const kwTags = keywords.map(kw => `<span class="mnemonic-tag">${escapeHtml(kw)}</span>`).join('');
    const keywordsRow = kwTags
      ? `<div class="mnemonic-keywords-row">
           <span class="mnemonic-label">🔑 Exclusive Discriminators:</span>
           <div class="mnemonic-tags">${kwTags}</div>
         </div>`
      : '';

    const exclTags = excludeKeywords.map(kw => `<span class="mnemonic-tag mnemonic-tag-exclude">${escapeHtml(kw)}</span>`).join('');
    const excludeRow = (showExclude && exclTags)
      ? `<div class="mnemonic-keywords-row mnemonic-exclude-row">
           <span class="mnemonic-label mnemonic-label-exclude">⛔ Exclude Shortcut:</span>
           <div class="mnemonic-tags">${exclTags}</div>
         </div>`
      : '';

    const clusterBadge = m.cluster_id && m.cluster_title
      ? `<button type="button" class="mnemonic-cluster-chip" onclick="OracleApp.filterByCluster('${escapeHtml(m.cluster_id)}', '${escapeHtml(m.cluster_title)}')" title="Filter questions in this concept cluster">
           🧩 ${escapeHtml(m.cluster_title)}
         </button>`
      : '';

    const anchorHtml = (!hintOnly && anchor && anchor !== rule)
      ? `<div class="mnemonic-hook">
           <span class="mnemonic-hook-icon" aria-hidden="true">💡</span>
           <div><strong>Memory Hook:</strong> ${escapeHtml(anchor)}</div>
         </div>`
      : '';

    return `
      <div class="mnemonic-card">
        <div class="mnemonic-header">
          <div class="mnemonic-title">🧠 ${hintOnly ? 'Memory Clue (Recall Keywords)' : 'Memory Anchor & Clues'}</div>
          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            ${clusterBadge}
            <span class="mnemonic-badge">Active Recall</span>
          </div>
        </div>
        ${formulaHtml}
        ${keywordsRow}
        ${excludeRow}
        ${anchorHtml}
      </div>
    `;
  }

  async function loadClusters(clustersPath = '../data/clusters.json') {
    if (global.__EMBEDDED_CLUSTERS__ && global.__EMBEDDED_CLUSTERS__.exams) {
      cachedClustersByExam = global.__EMBEDDED_CLUSTERS__.exams;
      return cachedClustersByExam;
    }
    if (cachedClustersByExam) return cachedClustersByExam;
    if (!clustersPromise) {
      clustersPromise = fetch(clustersPath)
        .then(res => {
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          return res.json();
        })
        .then(data => {
          cachedClustersByExam = (data && data.exams) || {};
          return cachedClustersByExam;
        })
        .catch(() => ({}));
    }
    return clustersPromise;
  }

  function buildFallbackClusters(examQuestions) {
    const map = new Map();
    (examQuestions || []).forEach(q => {
      const m = q.mnemonic || {};
      const cid = m.cluster_id || q.domain || 'general';
      const title = m.cluster_title || (q.domain || 'General').toUpperCase();
      if (!map.has(cid)) {
        map.set(cid, {
          id: cid,
          domain: q.domain || 'general',
          title: title,
          masterRule: m.anchor || m.rule || 'Focus on the exclusive technical discriminators below.'
        });
      }
    });
    return Array.from(map.values());
  }

  function ensureCheatSheetModalDOM() {
    let modal = document.getElementById('cheatsheet-modal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'cheatsheet-modal';
    modal.className = 'modal';
    modal.innerHTML = `
      <div class="modal-content cheatsheet-modal-content">
        <div class="cheatsheet-header">
          <div>
            <h3>📋 Concept Cheat Sheet &amp; Master Rules</h3>
            <p class="cheatsheet-sub" id="cheatsheet-subtitle">Grouped by Concept Cluster with exclusive technical discriminators.</p>
          </div>
          <div style="display:flex; gap:8px; flex-wrap:wrap;">
            <button type="button" onclick="window.print()" title="Print or Save as PDF">🖨️ Print / PDF</button>
            <button type="button" onclick="OracleApp.closeCheatSheetModal()">Close</button>
          </div>
        </div>
        <div class="cheatsheet-controls">
          <div class="segmented-toggle" role="group" aria-label="Cheat Sheet Scope">
            <button type="button" id="cs-scope-all" class="active">All</button>
            <button type="button" id="cs-scope-weak">Weak &amp; Due Only</button>
          </div>
          <select id="cs-domain-filter" aria-label="Filter by domain">
            <option value="">All Domains</option>
          </select>
          <input type="text" id="cs-search-input" placeholder="Search rule, trigger, keyword, #ID...">
          <label class="filter-label" style="font-size:0.8rem;">
            <input type="checkbox" id="cs-show-exclude"> Show ⛔ Exclude
          </label>
        </div>
        <div id="cheatsheet-body" class="cheatsheet-body"></div>
      </div>
    `;
    document.body.appendChild(modal);
    return modal;
  }

  async function openCheatSheetModal(questions, userStats, examConfig, opts = {}) {
    const modal = ensureCheatSheetModalDOM();
    const examId = (examConfig && (examConfig.examId || examConfig.id)) || '';
    const examTitle = (examConfig && examConfig.examTitle) || examId.toUpperCase();
    const subEl = document.getElementById('cheatsheet-subtitle');
    if (subEl) {
      subEl.textContent = `${examTitle} — ${questions.length} questions compressed into Concept Clusters & Exclusive Keywords.`;
    }

    const clustersByExam = await loadClusters();
    const clusterDefs = (clustersByExam[examId] && clustersByExam[examId].length)
      ? clustersByExam[examId]
      : buildFallbackClusters(questions);

    const clusterMap = new Map(clusterDefs.map(c => [c.id, c]));

    const domainSelect = document.getElementById('cs-domain-filter');
    const uniqueDomains = Array.from(new Set(questions.map(q => q.domain).filter(Boolean))).sort();
    domainSelect.innerHTML = `<option value="">All Domains</option>` +
      uniqueDomains.map(d => `<option value="${escapeHtml(d)}">${escapeHtml(d.toUpperCase())}</option>`).join('');

    const exclCheck = document.getElementById('cs-show-exclude');
    exclCheck.checked = Boolean(opts.showExclude);

    let scope = opts.scope === 'weak' ? 'weak' : 'all';
    const btnAll = document.getElementById('cs-scope-all');
    const btnWeak = document.getElementById('cs-scope-weak');
    const searchInput = document.getElementById('cs-search-input');

    function syncScopeBtns() {
      btnAll.classList.toggle('active', scope === 'all');
      btnWeak.classList.toggle('active', scope === 'weak');
    }

    function renderCheatSheetBody() {
      const domFilter = domainSelect.value;
      const query = (searchInput.value || '').trim().toLowerCase();
      const showExcl = exclCheck.checked;
      const now = Date.now();

      const filteredQs = questions.filter(q => {
        if (domFilter && q.domain !== domFilter) return false;
        if (scope === 'weak') {
          const s = userStats && userStats[q.id];
          const isWeak = s && s.streak === 0 && s.wrong > 0;
          const isDue = global.CertSRS ? global.CertSRS.isQuestionDue(s, now) : isWeak;
          if (!isWeak && !isDue) return false;
        }
        if (query) {
          const m = q.mnemonic || {};
          const numMatch = query.match(/^#?(\d+)$/);
          if (numMatch) return q.id === parseInt(numMatch[1], 10);
          const blob = [
            q.domain,
            m.cluster_title,
            m.rule,
            (m.stem_triggers || []).join(' '),
            (m.keywords || []).join(' '),
            (m.exclude_keywords || []).join(' '),
            q.text
          ].join(' ').toLowerCase();
          if (!blob.includes(query)) return false;
        }
        return true;
      });

      const body = document.getElementById('cheatsheet-body');
      if (!filteredQs.length) {
        body.innerHTML = `<div class="history-empty">No questions match this Cheat Sheet filter.</div>`;
        return;
      }

      const grouped = new Map();
      filteredQs.forEach(q => {
        const m = q.mnemonic || {};
        const cid = m.cluster_id || q.domain || 'general';
        if (!grouped.has(cid)) grouped.set(cid, []);
        grouped.get(cid).push(q);
      });

      let html = '';
      grouped.forEach((qsInCluster, cid) => {
        const meta = clusterMap.get(cid) || {
          id: cid,
          domain: qsInCluster[0].domain || 'general',
          title: (qsInCluster[0].mnemonic && qsInCluster[0].mnemonic.cluster_title) || cid,
          masterRule: ''
        };

        const rowsHtml = qsInCluster.map(q => {
          const m = q.mnemonic || {};
          const trigs = (m.stem_triggers || []).map(t => `<span class="cs-trig">${escapeHtml(t)}</span>`).join(' ');
          const kws = (m.keywords || []).map(k => `<span class="cs-kw">${escapeHtml(k)}</span>`).join(' ');
          const excl = (showExcl && m.exclude_keywords && m.exclude_keywords.length)
            ? m.exclude_keywords.map(k => `<span class="cs-excl">${escapeHtml(k)}</span>`).join(' ')
            : '<span class="cs-muted">—</span>';

          return `
            <tr>
              <td><button type="button" class="cs-id-btn" data-qid="${q.id}">#${q.id}</button></td>
              <td>${trigs}</td>
              <td>${kws}</td>
              ${showExcl ? `<td>${excl}</td>` : ''}
            </tr>
          `;
        }).join('');

        html += `
          <section class="cs-cluster-section">
            <div class="cs-cluster-head">
              <div>
                <span class="badge badge-domain">${escapeHtml((meta.domain || '').toUpperCase())}</span>
                <strong>${escapeHtml(meta.title)}</strong>
              </div>
              <span class="cs-cluster-count">${qsInCluster.length} q</span>
            </div>
            ${meta.masterRule ? `<div class="cs-master-rule"><strong>Master Rule:</strong> ${escapeHtml(meta.masterRule)}</div>` : ''}
            <div class="cs-table-wrap">
              <table class="cheatsheet-table">
                <thead>
                  <tr>
                    <th style="width:64px;">ID</th>
                    <th>Stem Trigger</th>
                    <th>Exclusive Keywords</th>
                    ${showExcl ? '<th>⛔ Exclude</th>' : ''}
                  </tr>
                </thead>
                <tbody>${rowsHtml}</tbody>
              </table>
            </div>
          </section>
        `;
      });

      body.innerHTML = html;
      body.querySelectorAll('.cs-id-btn').forEach(btn => {
        btn.addEventListener('click', () => {
          const qid = parseInt(btn.getAttribute('data-qid'), 10);
          closeCheatSheetModal();
          if (typeof opts.onJumpToId === 'function' && !isNaN(qid)) {
            opts.onJumpToId(qid);
          }
        });
      });
    }

    btnAll.onclick = () => { scope = 'all'; syncScopeBtns(); renderCheatSheetBody(); };
    btnWeak.onclick = () => { scope = 'weak'; syncScopeBtns(); renderCheatSheetBody(); };
    domainSelect.onchange = renderCheatSheetBody;
    searchInput.oninput = renderCheatSheetBody;
    exclCheck.onchange = renderCheatSheetBody;

    syncScopeBtns();
    renderCheatSheetBody();
    modal.classList.add('active');
  }

  function closeCheatSheetModal() {
    const modal = document.getElementById('cheatsheet-modal');
    if (modal) modal.classList.remove('active');
  }

  global.MnemonicUI = {
    highlightKeywords: highlightKeywords,
    highlightStemTriggers: highlightStemTriggers,
    renderMnemonicCard: renderMnemonicCard,
    loadClusters: loadClusters,
    openCheatSheetModal: openCheatSheetModal,
    closeCheatSheetModal: closeCheatSheetModal
  };
})(window);
