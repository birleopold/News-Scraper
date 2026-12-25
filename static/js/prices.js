'use strict';
// Thumbs up / down, the "Can I bid?" card, and real sale prices.

function voteButtons(r) {
  const button = (value, icon, text) => `<button class="vote ${r.vote === value ? 'on' : ''}" data-vote="${value}" data-vote-id="${r.id}"
    aria-pressed="${r.vote === value}" aria-label="${text}: ${esc(r.title)}" title="${text}">${icon}</button>`;
  return `<span class="votes">${button(1, '👍', 'More like this')}${button(-1, '👎', 'Not for me')}</span>`;
}

async function castVote(button) {
  const id = Number(button.dataset.voteId);
  const value = button.classList.contains('on') ? 0 : Number(button.dataset.vote);   // press again to undo
  await api('/api/notices/' + id, 'PATCH', {vote: value});
  toast(value > 0 ? 'Noted: more like this.' : value < 0 ? 'Noted: less like this. It stays in the full lists.' : 'Opinion removed.');
  await refresh();
}

function because(r) {
  return r.because?.length && r.score > 0 && !r.vote ? `<div class="match-label">👍 Like others you chose: ${r.because.map(esc).join(', ')}</div>` : '';
}

const ORIGINS = {you: 'You added this', advert: 'From the advert', earlier: 'Earlier notice'};

async function loadBidCard(id) {
  const box = $('#bid-card');
  if (!box) return;
  try {
    const card = await api(`/api/notices/${id}/bidcard`);
    if (!box.isConnected) return;
    box.innerHTML = `<p class="muted">${card.known} of ${card.total} answers known. Fill in what you find out; your answers are kept.</p>
      <form id="bid-form">${card.rows.map(row => `<div class="bid-row ${row.answer ? '' : 'missing'}"><label for="bid-${row.key}">${esc(row.label)}
        <small>${row.answer ? ORIGINS[row.origin] : 'Ask the seller'}</small></label>
        <div><input id="bid-${row.key}" name="${row.key}" maxlength="300" value="${row.origin === 'you' ? esc(row.answer) : ''}" placeholder="${esc(row.origin === 'you' ? '' : row.answer || 'Not stated')}">
        ${row.quote ? `<p class="fine-print">${esc(row.quote)}</p>` : ''}</div></div>`).join('')}
        <div class="detail-actions"><button class="secondary">Save answers</button>
        <button type="button" class="text-button" data-fill-advert="${id}">Have the advert? Add a photo or its text</button>
        ${card.message ? '<button type="button" class="text-button" id="copy-questions">Copy questions for the seller</button>' : ''}</div></form>
      <p class="fine-print">Read automatically, so check the advert before paying anyone. The app never contacts the seller.</p>`;
    $('#bid-form').onsubmit = async e => {
      e.preventDefault();
      try { await api('/api/notices/' + id, 'PATCH', {bid_info: Object.fromEntries(new FormData(e.target))}); toast('Answers saved.'); await loadBidCard(id); }
      catch (error) { toast(error.message); }
    };
    if (card.message) $('#copy-questions').onclick = async () => {
      try { await navigator.clipboard.writeText(card.message); toast('Copied. Paste it into WhatsApp, SMS or email.'); }
      catch (error) { toast('Your browser did not allow copying.'); }
    };
  } catch (e) { box.innerHTML = '<p class="muted">This card could not be loaded.</p>'; }
}

function priceSummary(s) {
  if (!s.count) return '';
  const range = s.low === s.high ? ugx(s.low) : `${ugx(s.low)} – ${ugx(s.high)}`;
  return `${s.count} sale${s.count > 1 ? 's' : ''}: ${range}` + (s.typical ? ` · middle price ${ugx(s.typical)}` : ' · too few for a typical price');
}

function saleRow(s, removable = false) {
  const meta = [dateLabel(s.sold_on, true), s.seller, s.place, s.note, s.origin === 'tracker' && 'from your tracker'].filter(Boolean).join(' · ');
  const link = /^https?:/.test(s.notice_url || '') ? ` <a href="${esc(s.notice_url)}" target="_blank" rel="noopener noreferrer">notice ↗</a>` : '';
  return `<div class="sale-row"><div><strong>${esc(s.item)}</strong><p>${esc(meta)}${link}</p></div><b>${ugx(s.amount)}</b>
    ${removable && s.id ? `<button class="text-button" data-delete-sale="${s.id}" aria-label="Remove ${esc(s.item)}">Remove</button>` : ''}</div>`;
}

async function loadSimilarSales(r) {
  const box = $('#similar-sales');
  if (!box) return;
  try {
    const data = await api(`/api/notices/${r.id}/prices`);
    if (!box.isConnected) return;
    const list = (title, items) => items.length ? `<p class="muted">${title}</p>${items.map(s => saleRow(s)).join('')}` : '';
    box.innerHTML = (list('Sold here', data.here) + list('Similar things: ' + priceSummary(data.summary), data.similar))
      || '<p class="muted">No prices recorded for things like this yet.</p>';
  } catch (e) { box.innerHTML = '<p class="muted">Prices could not be loaded.</p>'; }
  $('#sale-here').onsubmit = async e => {
    e.preventDefault();
    try {
      await api('/api/sales', 'POST', {...Object.fromEntries(new FormData(e.target)), notice_id: r.id});
      e.target.reset(); toast('Sale price recorded.'); await loadSimilarSales(r); await refresh();
    } catch (error) { toast(error.message); }
  };
}

const saleSection = r => `<h3 class="detail-heading">What things like this really sold for</h3><div id="similar-sales"><p class="muted">Looking…</p></div>
  <form id="sale-here" class="sale-form"><label>What was sold<input name="item" required maxlength="200" placeholder="e.g. Toyota Hilux 2012"></label>
    <label>Sold for (UGX)<input name="amount" required placeholder="e.g. 14.5m"></label><label>Date<input name="sold_on" type="date"></label>
    <button class="secondary">Record price</button></form>`;

async function loadPrices() {
  const seq = ++state.sequence;
  const p = new URLSearchParams();
  if ($('#price-search').value.trim()) p.set('q', $('#price-search').value.trim());
  if ($('#price-asset').value) p.set('asset', $('#price-asset').value);
  const data = await api('/api/sales?' + p);
  if (seq !== state.sequence) return;
  state.stated = data.stated;
  $('#price-stated').hidden = !data.stated.length;
  $('#price-stated').innerHTML = '<h2>Found in award notices</h2><p>Winning amounts read from published notices. Open the notice to check, then add it.</p>'
    + data.stated.map((s, i) => `<div class="sale-row"><div><strong>${esc(s.item)}</strong><p>${esc([s.seller, dateLabel(s.sold_on, true)].filter(Boolean).join(' · '))}
      <a href="${esc(s.notice_url)}" target="_blank" rel="noopener noreferrer">notice ↗</a></p></div><b>${ugx(s.amount)}</b>
      <button class="secondary" data-accept-sale="${i}">Add this price</button></div>`).join('');
  $('#price-summary').innerHTML = data.groups.map(g => `<div class="price-group"><strong>${esc(g.asset)}</strong><p>${esc(priceSummary(g))}</p></div>`).join('');
  $('#price-list').innerHTML = data.items.map(s => saleRow(s, true)).join('') || `<div class="empty"><h3>${data.total ? 'No matching prices' : 'No sale prices yet'}</h3>
    <p>${data.total ? 'Try another search.' : 'When you hear what something sold for, add it here. After a few sales you will know what is a fair bid.'}</p></div>`;
}

function wirePrices() {
  const names = state.overview.asset_names.map(n => `<option>${esc(n)}</option>`).join('');
  $('#price-asset').innerHTML = '<option value="">All kinds</option>' + names;
  $('#sale-asset').innerHTML = '<option value="">Work it out from the name</option>' + names;
  $('#price-asset').onchange = () => loadPrices().catch(e => toast(e.message));
  $('#price-search').oninput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => loadPrices().catch(e => toast(e.message)), 300); };
  $('#add-sale').onsubmit = async e => {
    e.preventDefault();
    try { await api('/api/sales', 'POST', Object.fromEntries(new FormData(e.target))); e.target.reset(); toast('Sale price recorded.'); await loadPrices(); }
    catch (error) { toast(error.message); }
  };
}

async function acceptSale(index) {
  const s = state.stated[index];
  await api('/api/sales', 'POST', {notice_id: s.notice_id, item: s.item, amount: s.amount, sold_on: s.sold_on, note: 'from the award notice'});
  toast('Price added.'); await loadPrices();
}

async function loadTaste() {
  const t = await api('/api/taste');
  const words = (title, list) => list.length ? `<p>${title}</p><div class="word-list">${list.map(w => `<span class="word">${esc(w)}</span>`).join('')}</div>` : '';
  $('#taste').innerHTML = (words('You seem to like:', t.likes) + words('Less interested in:', t.dislikes))
    || '<p class="muted">Nothing yet. Use 👍 and 👎 on any notice or job.</p>';
  $('#reset-taste').hidden = !(t.up || t.down);
}
