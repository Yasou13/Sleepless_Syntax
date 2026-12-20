"use strict";
// H07 (first stage): code that site.js (public pages, studio) and app.js (panel) both need, kept once so
// the same budget/threshold choice opens the same ready plan everywhere. Load before site.js or app.js.

const DATA = "public/data";

function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Exact budget and threshold if present; otherwise the closest budget at the same threshold, never a plan
// of another threshold.
function pickPlan(doc, budget, threshold) {
  const ths = [...new Set(doc.plans.map(p => p.threshold_min))];
  const th = ths.includes(threshold) ? threshold : ths[0];
  return doc.plans.find(p => p.budget_units === budget && p.threshold_min === th)
    || doc.plans.filter(p => p.threshold_min === th).sort((a, b) => Math.abs(a.budget_units - budget) - Math.abs(b.budget_units - budget))[0];
}
