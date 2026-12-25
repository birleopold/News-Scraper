'use strict';
// Add an advert from a photo, screenshot, PDF or pasted text; and past winners for tenders.

const advert = {files: [], noticeId: null, busy: false};

function openAdvert(noticeId = null) {
  if ($('#detail').open) $('#detail').close();
  Object.assign(advert, {files: [], noticeId, busy: false});
  $('#advert-target').textContent = noticeId ? 'It will be added to the disposal you were looking at, to fill in “Can I bid?”.' : '';
  $('#advert-file').value = ''; $('#advert-paste').value = '';
  $('#advert-pick').hidden = false; $('#advert-check').hidden = true; $('#advert-status').textContent = '';
  if (!$('#advert').open) $('#advert').showModal();
}

async function readAdvert(files, text = '') {
  if (advert.busy) return;
  advert.busy = true;
  $('#advert-status').textContent = files.length ? 'Reading… a photo takes a few seconds.' : 'Reading…';
  try {
    const form = new FormData();
    for (const f of files) form.append('file', f);
    form.append('text', text);
    const r = await fetch('/api/adverts/read', {method: 'POST', headers: {'X-CSRF-Token': csrf}, body: form});
    const data = await r.json().catch(() => ({error: 'Those files are too large. Try one photo at a time.'}));
    if (!r.ok) throw new Error(data.error || 'The advert could not be read.');
    checkAdvert(data);
  } catch (e) { $('#advert-status').textContent = e.message; }
  finally { advert.busy = false; }
}

function checkAdvert(data) {
  advert.files = data.files;
  const choices = advert.noticeId ? '' : data.similar.map(s => `<option value="${s.id}">Add to: ${esc(s.title.slice(0, 90))}</option>`).join('');
  const pictures = data.files.filter(f => f.endsWith('.jpg')).map(f => `<a href="/adverts/${f}" target="_blank" rel="noopener"><img src="/adverts/${f}" alt="The advert you added"></a>`).join('');
  $('#advert-pick').hidden = true; $('#advert-check').hidden = false; $('#advert-status').textContent = '';
  $('#advert-check').innerHTML = `<p class="${data.words < 25 ? 'advert-warn' : 'muted'}">${data.words < 25
      ? 'Very little could be read. A straight, close photo in good light works best; you can also type the details below.'
      : 'Check these before saving: text recognition makes mistakes, especially in dates and numbers.'}</p>
    ${pictures ? `<div class="advert-pictures">${pictures}</div>` : ''}
    ${choices ? `<label>This looks like one already listed<select name="notice_id"><option value="">Save as a new notice</option>${choices}</select></label>` : ''}
    ${advert.noticeId ? '' : `<label>What is being sold<input name="title" required maxlength="200" value="${esc(data.title)}"></label>
    <label>Seller<input name="organization" maxlength="150" value="${esc(data.organization)}" placeholder="who is selling"></label>
    <label class="checkbox"><input type="checkbox" name="disposal" ${data.disposal || data.words < 25 ? 'checked' : ''}> This is a disposal or auction</label>`}
    <label>Closing or auction date<input name="deadline" type="date" value="${esc(data.deadline || '')}"></label>
    <label>Text of the advert<textarea name="text" required maxlength="12000" rows="8">${esc(data.text)}</textarea></label>
    <div class="detail-actions"><button class="primary">Save advert</button><button type="button" class="secondary" id="advert-again">Start again</button></div>`;
  $('#advert-again').onclick = () => openAdvert(advert.noticeId);
}

async function saveAdvert(e) {
  e.preventDefault();
  const form = e.target;
  const f = Object.fromEntries(new FormData(form));
  try {
    const r = await api('/api/adverts', 'POST', {text: f.text, title: f.title || '', organization: f.organization || '', deadline: f.deadline || null,
      disposal: !!form.disposal?.checked, files: advert.files, notice_id: advert.noticeId || Number(f.notice_id) || null});
    $('#advert').close();
    toast('Saved. You will be reminded of its dates.');
    await refresh(); await openNotice(r.id);
  } catch (error) { toast(error.message); }
}

// Open a notice's details even when it is not on the current page.
async function openNotice(id) {
  if (!state.items.some(n => n.id === id)) state.items = [...state.items, await api('/api/notices/' + id)];
  showDetail(id);
}

function wireAdverts() {
  $('#add-advert').onclick = () => openAdvert();
  $('#close-advert').onclick = () => $('#advert').close();
  $('#advert-file').onchange = e => { if (e.target.files.length) readAdvert([...e.target.files]); };
  $('#advert-read').onclick = () => {
    const text = $('#advert-paste').value.trim();
    if (text) readAdvert([], text); else $('#advert-status').textContent = 'Paste the advert’s text or picture first.';
  };
  // Ctrl+V works with a picture copied from WhatsApp Web, a screenshot, or text.
  $('#advert').addEventListener('paste', e => {
    const files = [...(e.clipboardData?.files || [])];
    if (files.length && !$('#advert-pick').hidden) { e.preventDefault(); readAdvert(files); }
  });
  $('#advert-check').onsubmit = saveAdvert;
}

const awardSection = r => ['Tender', 'Bid'].includes(r.category) && r.source_kind !== 'search'
  ? '<h3 class="detail-heading">Who won similar tenders</h3><div id="awards"><p class="muted">Looking…</p></div>' : '';

async function loadAwards(id) {
  const box = $('#awards');
  if (!box) return;
  try {
    const data = await api(`/api/notices/${id}/awards`);
    if (!box.isConnected) return;
    box.innerHTML = data.items.map(a => `<div class="sale-row"><div><strong>${esc(a.title)}</strong>
      <p>${esc([a.supplier, a.buyer, dateLabel(a.date, true)].filter(Boolean).join(' · '))}</p></div><b>${ugx(a.amount)}</b></div>`).join('')
      + (data.items.length ? '<p class="fine-print">Quantities differ, so treat these as a guide. ' : `<p class="muted">${data.total ? 'No close match in the published awards.' : 'The award data has not been downloaded yet; it comes with the next automatic fetch.'}</p><p class="fine-print">`)
      + `Source: <a href="${esc(data.source)}" target="_blank" rel="noopener noreferrer">PPDA open data</a> (ODC-By)${data.updated ? ', read ' + dateLabel(data.updated, true) : ''}.</p>`;
  } catch (e) { box.innerHTML = '<p class="muted">Past awards could not be loaded.</p>'; }
}
