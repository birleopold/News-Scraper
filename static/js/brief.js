'use strict';
// Today: the daily brief. A few items per section, each with the reason it is there.

function briefItem(r) {
  const who = [...new Set([r.organization, r.publisher || r.source_name].filter(Boolean))].join(' · ');
  const extra = [r.assets?.join(', '), r.places?.slice(0, 3).join(' / ')].filter(Boolean).join(' · ');
  return `<article class="brief-item"><div class="brief-main">
    <div class="brief-why">${r.why.map(w => `<span class="${/today|tomorrow|in [2-3] days/.test(w) ? 'hot' : ''}">${esc(w)}</span>`).join('')}</div>
    <button class="card-title" data-detail="${r.id}">${esc(r.title)}</button>
    <p>${esc(who)}${extra ? ' · ' + esc(extra) : ''}</p></div>
    <div class="brief-actions">${voteButtons(r)}${saveButton(r)}<button class="text-button" data-dismiss="${r.id}" aria-label="Dismiss: ${esc(r.title)}">Dismiss</button></div></article>`;
}

async function loadBrief() {
  const seq = ++state.sequence;
  const b = await api('/api/brief');
  if (seq !== state.sequence) return;
  state.items = b.sections.flatMap(s => s.items);
  $('#brief-headline').textContent = b.headline;
  $('#brief-sections').innerHTML = b.sections.map(s => `<section class="brief-section ${s.key}">
    <div class="section-heading"><h2>${esc(s.title)}</h2>${s.more > 0 ? `<button class="text-button" data-view="${s.view === 'foryou' ? 'all' : s.view}" ${s.view === 'foryou' ? 'data-sort="foryou"' : ''}>${s.more.toLocaleString()} more →</button>` : ''}</div>
    ${s.items.map(briefItem).join('') || `<p class="muted">${esc(s.empty)}</p>`}</section>`).join('');
  $('#brief-end').textContent = 'That’s everything for today.' + (b.broken.length ? ` Not reporting lately: ${b.broken.join(', ')}.` : '');
}
