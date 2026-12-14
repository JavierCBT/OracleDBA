/**
 * CertSRS - Lightweight Hybrid Spaced Repetition (SM-2 Lite) & Exam Readiness Engine
 * Zero DOM dependencies; compatible with existing userStats & GitHub Gist Sync v2.0.
 */

(function (global) {
  'use strict';

  const DEFAULT_EASE = 2.5;
  const MIN_EASE = 1.3;
  const MAX_EASE = 3.0;
  const DAY_MS = 86400000;
  const TEN_MIN_MS = 600000;
  const TWELVE_HOURS_MS = 43200000;

  function clampEase(val) {
    const num = Number(val);
    if (!Number.isFinite(num) || num <= 0) return DEFAULT_EASE;
    return Math.min(MAX_EASE, Math.max(MIN_EASE, Math.round(num * 100) / 100));
  }

  function formatIntervalLabel(intervalDays, rating) {
    if (rating === 'again' || intervalDays === 0) return '10m';
    if (rating === 'hint' || (intervalDays > 0 && intervalDays < 1)) return '12h';
    if (intervalDays === 1) return '1d';
    if (intervalDays < 30) return `${intervalDays}d`;
    const months = Math.round(intervalDays / 30);
    return `${months}mo`;
  }

  function computeNextSchedule(prevEntry, rating, now = Date.now()) {
    const prev = prevEntry && typeof prevEntry === 'object' ? prevEntry : {};
    const prevEase = clampEase(prev.ease);
    const prevInterval = Math.max(0, Number(prev.intervalDays) || 0);
    const prevLapses = Math.max(0, Number(prev.lapses) || 0);

    if (rating === 'again') {
      return {
        ease: clampEase(prevEase - 0.2),
        intervalDays: 0,
        nextReviewAt: now + TEN_MIN_MS,
        lapses: prevLapses + 1,
        lastRating: 'again'
      };
    }

    if (rating === 'hint') {
      return {
        ease: prevEase,
        intervalDays: 0.5,
        nextReviewAt: now + TWELVE_HOURS_MS,
        lapses: prevLapses,
        lastRating: 'hint'
      };
    }

    if (rating === 'hard') {
      const nextDays = prevInterval >= 1 ? Math.max(1, Math.round(prevInterval * 1.2)) : 1;
      return {
        ease: clampEase(prevEase - 0.15),
        intervalDays: nextDays,
        nextReviewAt: now + nextDays * DAY_MS,
        lapses: prevLapses,
        lastRating: 'hard'
      };
    }

    if (rating === 'easy') {
      const nextDays = prevInterval < 1
        ? 4
        : Math.max(4, Math.round(Math.max(prevInterval, 2) * prevEase * 1.3));
      return {
        ease: clampEase(prevEase + 0.15),
        intervalDays: nextDays,
        nextReviewAt: now + nextDays * DAY_MS,
        lapses: prevLapses,
        lastRating: 'easy'
      };
    }

    // Default: 'good'
    let nextDays = 1;
    if (prevInterval >= 1 && prevInterval < 2) {
      nextDays = 3;
    } else if (prevInterval >= 2) {
      nextDays = Math.max(3, Math.round(prevInterval * prevEase));
    }
    return {
      ease: prevEase,
      intervalDays: nextDays,
      nextReviewAt: now + nextDays * DAY_MS,
      lapses: prevLapses,
      lastRating: 'good'
    };
  }

  function previewIntervals(prevEntry, now = Date.now()) {
    return {
      again: formatIntervalLabel(computeNextSchedule(prevEntry, 'again', now).intervalDays, 'again'),
      hard: formatIntervalLabel(computeNextSchedule(prevEntry, 'hard', now).intervalDays, 'hard'),
      good: formatIntervalLabel(computeNextSchedule(prevEntry, 'good', now).intervalDays, 'good'),
      easy: formatIntervalLabel(computeNextSchedule(prevEntry, 'easy', now).intervalDays, 'easy')
    };
  }

  function applyReview(prevEntry, rating, masteryThreshold = 3, now = Date.now()) {
    const prev = prevEntry && typeof prevEntry === 'object' ? prevEntry : {};
    const threshold = Math.max(1, parseInt(masteryThreshold, 10) || 3);
    let streak = Math.max(0, Number(prev.streak) || 0);
    let correct = Math.max(0, Number(prev.correct) || 0);
    let wrong = Math.max(0, Number(prev.wrong) || 0);

    if (rating === 'again') {
      streak = 0;
      wrong += 1;
    } else if (rating === 'hint') {
      correct += 1;
      // Preserves streak & does NOT advance mastery when user needed a hint
    } else if (rating === 'hard') {
      correct += 1;
    } else {
      // 'good' or 'easy'
      streak += 1;
      correct += 1;
    }

    const mastered = streak >= threshold;
    const sched = computeNextSchedule(prev, rating, now);

    return {
      streak: streak,
      correct: correct,
      wrong: wrong,
      mastered: mastered,
      updatedAt: now,
      ease: sched.ease,
      intervalDays: sched.intervalDays,
      nextReviewAt: sched.nextReviewAt,
      lapses: sched.lapses,
      lastRating: sched.lastRating
    };
  }

  function isQuestionDue(statEntry, now = Date.now()) {
    if (!statEntry || typeof statEntry !== 'object') return false;
    const attempts = (Number(statEntry.correct) || 0) + (Number(statEntry.wrong) || 0);
    const nextDue = Number(statEntry.nextReviewAt) || 0;
    if (nextDue > 0) {
      return nextDue <= now;
    }
    // Legacy compatibility: failed items with streak 0 are immediately due
    if ((Number(statEntry.streak) || 0) === 0 && (Number(statEntry.wrong) || 0) > 0) {
      return true;
    }
    return attempts > 0 && !statEntry.mastered && (Number(statEntry.streak) || 0) === 0;
  }

  function getDueQueue(questions, userStats, now = Date.now()) {
    const stats = userStats || {};
    const dueList = [];
    (questions || []).forEach((q, idx) => {
      const s = stats[q.id];
      if (!isQuestionDue(s, now)) return;
      const lapses = Number(s.lapses) || (Number(s.wrong) || 0);
      const nextAt = Number(s.nextReviewAt) || Number(s.updatedAt) || 0;
      const streak = Number(s.streak) || 0;
      dueList.push({ q: q, idx: idx, lapses: lapses, nextAt: nextAt, streak: streak });
    });

    dueList.sort((a, b) => {
      if (b.lapses !== a.lapses) return b.lapses - a.lapses;
      if (a.nextAt !== b.nextAt) return a.nextAt - b.nextAt;
      if (a.streak !== b.streak) return a.streak - b.streak;
      return a.idx - b.idx;
    });

    return dueList.map(item => item.q);
  }

  function classifyReadiness(pct, passingPercent = 65) {
    if (pct >= Math.max(78, passingPercent + 10)) {
      return { label: 'Exam Ready', tierClass: 'readiness-high' };
    }
    if (pct >= passingPercent) {
      return { label: 'Almost Ready', tierClass: 'readiness-good' };
    }
    if (pct >= 35) {
      return { label: 'Building', tierClass: 'readiness-mid' };
    }
    return { label: 'Not Ready', tierClass: 'readiness-low' };
  }

  function computeExamReadiness(questions, userStats, examHistory, catalogExam, now = Date.now()) {
    const list = Array.isArray(questions) ? questions : [];
    const stats = userStats || {};
    const history = Array.isArray(examHistory) ? examHistory : [];
    const weights = (catalogExam && catalogExam.domainWeights) || {};
    const passingPercent = (catalogExam && catalogExam.passingPercent) || 65;

    const byDomain = {};
    list.forEach(q => {
      const dom = String(q.domain || 'general').trim().toLowerCase();
      if (!byDomain[dom]) {
        byDomain[dom] = {
          domain: dom,
          total: 0,
          seen: 0,
          mastered: 0,
          correct: 0,
          wrong: 0,
          weakCount: 0,
          dueCount: 0
        };
      }
      const d = byDomain[dom];
      d.total += 1;
      const s = stats[q.id];
      if (s) {
        const c = Number(s.correct) || 0;
        const w = Number(s.wrong) || 0;
        if (c + w > 0 || s.mastered) d.seen += 1;
        if (s.mastered) d.mastered += 1;
        d.correct += c;
        d.wrong += w;
        if ((Number(s.streak) || 0) === 0 && w > 0) d.weakCount += 1;
        if (isQuestionDue(s, now)) d.dueCount += 1;
      }
    });

    const domains = Object.keys(byDomain).sort().map(dom => {
      const d = byDomain[dom];
      const attempts = d.correct + d.wrong;
      const masteryRatio = d.total > 0 ? d.mastered / d.total : 0;
      const accuracyRatio = attempts > 0 ? d.correct / attempts : 0;
      const coverageRatio = d.total > 0 ? d.seen / d.total : 0;
      const rawScore = (0.45 * masteryRatio + 0.35 * accuracyRatio + 0.20 * coverageRatio) * 100;
      const readinessPct = Math.round(rawScore);
      const weight = Number(weights[dom]) > 0 ? Number(weights[dom]) : (list.length > 0 ? d.total / list.length : 1);
      return {
        domain: dom,
        total: d.total,
        seen: d.seen,
        mastered: d.mastered,
        correct: d.correct,
        wrong: d.wrong,
        accuracyPct: attempts > 0 ? Math.round(accuracyRatio * 100) : 0,
        coveragePct: d.total > 0 ? Math.round(coverageRatio * 100) : 0,
        weakCount: d.weakCount,
        dueCount: d.dueCount,
        readinessPct: readinessPct,
        weight: weight
      };
    });

    let weightSum = 0;
    let weightedDomainScore = 0;
    domains.forEach(d => {
      weightSum += d.weight;
      weightedDomainScore += d.readinessPct * d.weight;
    });
    const baseDomainScore = weightSum > 0 ? weightedDomainScore / weightSum : 0;

    let overallPct;
    let recentMockAvg = null;
    if (history.length > 0) {
      const recent = history.slice(0, 3);
      recentMockAvg = Math.round(recent.reduce((acc, h) => acc + (Number(h.scorePct) || 0), 0) / recent.length);
      overallPct = Math.round(0.70 * baseDomainScore + 0.30 * recentMockAvg);
    } else {
      overallPct = Math.min(85, Math.round(baseDomainScore * 0.85));
    }

    let weakestDomain = null;
    domains.forEach(d => {
      if (!weakestDomain || d.readinessPct < weakestDomain.readinessPct || (d.readinessPct === weakestDomain.readinessPct && d.weakCount > weakestDomain.weakCount)) {
        weakestDomain = d;
      }
    });

    const tier = classifyReadiness(overallPct, passingPercent);
    return {
      overallPct: overallPct,
      passingPercent: passingPercent,
      recentMockAvg: recentMockAvg,
      label: tier.label,
      tierClass: tier.tierClass,
      domains: domains,
      weakestDomain: weakestDomain
    };
  }

  function computePortalReadiness(totalQuestions, userStats, examHistory, passingPercent = 65, now = Date.now()) {
    const total = Math.max(0, Number(totalQuestions) || 0);
    const stats = userStats || {};
    const history = Array.isArray(examHistory) ? examHistory : [];

    let seen = 0;
    let mastered = 0;
    let correct = 0;
    let wrong = 0;
    let dueCount = 0;

    Object.keys(stats).forEach(qid => {
      const s = stats[qid];
      if (!s || typeof s !== 'object') return;
      const c = Number(s.correct) || 0;
      const w = Number(s.wrong) || 0;
      if (c + w > 0 || s.mastered) seen += 1;
      if (s.mastered) mastered += 1;
      correct += c;
      wrong += w;
      if (isQuestionDue(s, now)) dueCount += 1;
    });

    const attempts = correct + wrong;
    const masteryRatio = total > 0 ? Math.min(1, mastered / total) : 0;
    const accuracyRatio = attempts > 0 ? correct / attempts : 0;
    const coverageRatio = total > 0 ? Math.min(1, seen / total) : 0;
    const baseScore = (0.45 * masteryRatio + 0.35 * accuracyRatio + 0.20 * coverageRatio) * 100;

    let overallPct;
    if (history.length > 0) {
      const recent = history.slice(0, 3);
      const mockAvg = recent.reduce((acc, h) => acc + (Number(h.scorePct) || 0), 0) / recent.length;
      overallPct = Math.round(0.70 * baseScore + 0.30 * mockAvg);
    } else {
      overallPct = Math.min(85, Math.round(baseScore * 0.85));
    }

    const tier = classifyReadiness(overallPct, passingPercent);
    return {
      overallPct: overallPct,
      dueCount: dueCount,
      label: tier.label,
      tierClass: tier.tierClass
    };
  }

  global.CertSRS = {
    DEFAULT_EASE: DEFAULT_EASE,
    applyReview: applyReview,
    previewIntervals: previewIntervals,
    formatIntervalLabel: formatIntervalLabel,
    isQuestionDue: isQuestionDue,
    getDueQueue: getDueQueue,
    computeExamReadiness: computeExamReadiness,
    computePortalReadiness: computePortalReadiness
  };
})(window);
