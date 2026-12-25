'use strict';
// Wires the page to the functions in the other scripts and starts the dashboard.

if (!STALE) {
  document.addEventListener('click', async e => {
    const b = e.target.closest('button');
    if (!b) return;
    try {
      if (b.dataset.view) await navigate(b.dataset.view);
      if (b.dataset.sort) { $('#sort').value = b.dataset.sort; await loadNotices(); }
      if (b.dataset.acceptSale) await acceptSale(Number(b.dataset.acceptSale));
      if (b.dataset.fillAdvert) openAdvert(Number(b.dataset.fillAdvert));
      if (b.dataset.deleteAdvert && confirm('Delete this advert and its picture? This cannot be undone.')) {
        await api('/api/adverts/' + b.dataset.deleteAdvert, 'DELETE'); $('#detail').close(); toast('Deleted.'); await refresh();
      }
      if (b.dataset.voteId) await castVote(b);
      if (b.dataset.deleteSale && confirm('Remove this sale price?')) { await api('/api/sales/' + b.dataset.deleteSale, 'DELETE'); await loadPrices(); }
      if (b.dataset.category !== undefined) {
        state.category = b.dataset.category; state.page = 1;
        document.querySelectorAll('[data-category]').forEach(x => x.classList.toggle('selected', x === b));
        await loadNotices();
      }
      if (b.dataset.save) {
        const r = state.items.find(x => x.id === Number(b.dataset.save));
        await api('/api/notices/' + r.id, 'PATCH', {saved: !r.saved}); await refresh();
      }
      if (b.dataset.dismiss) { await api('/api/notices/' + b.dataset.dismiss, 'PATCH', {read: true}); await loadBrief(); }
      if (b.dataset.detail) showDetail(Number(b.dataset.detail));
      if (b.dataset.import) { state.importSource = b.dataset.import; $('#import-file').value = ''; $('#import-file').click(); }
      if (b.dataset.toggle) {
        const s = state.overview.sources.find(s => s.id === Number(b.dataset.toggle));
        await api('/api/sources/' + s.id, 'PATCH', {enabled: !s.enabled}); await loadOverview();
      }
      if (b.dataset.deleteJobword) { await api('/api/jobwords/' + b.dataset.deleteJobword, 'DELETE'); await refresh(); }
      if (b.dataset.deleteWord) { await api('/api/watchwords/' + b.dataset.deleteWord, 'DELETE'); await refresh(); }
      if (b.dataset.stat) {
        for (const id of ['search', 'source', 'from', 'to']) $('#' + id).value = '';
        state.category = '';
        document.querySelectorAll('[data-category]').forEach(x => x.classList.toggle('selected', x.dataset.category === ''));
        await navigate('all');
        state.discovered = b.dataset.stat === 'new' ? 'today' : '';
        $('#status').value = ['open', 'week'].includes(b.dataset.stat) ? b.dataset.stat : '';
        state.page = 1; await loadNotices();
        $('#feed-title').scrollIntoView({behavior: 'smooth', block: 'start'});
      }
    } catch (error) { toast(error.message); }
  });

  const reloadFeed = () => { state.page = 1; loadNotices().catch(e => toast(e.message)); };
  $('#fetch').onclick = async () => {
    try { $('#fetch').disabled = true; await api('/api/fetch', 'POST', {}); await refresh(); }
    catch (e) { toast(e.message); $('#fetch').disabled = false; }
  };
  $('#filters').onsubmit = e => e.preventDefault();
  for (const id of ['status', 'source', 'sort', 'from', 'to', 'disposal-asset', 'disposal-place', 'disposal-pipeline']) $('#' + id).onchange = reloadFeed;
  $('#show-archive').onclick = () => { state.archived = true; reloadFeed(); };
  $('#search').oninput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(reloadFeed, 300); };
  $('#show-hidden').onclick = () => { $('#status').value = ''; reloadFeed(); };
  $('#clear-filters').onclick = () => {
    for (const id of ['search', 'source', 'from', 'to', 'disposal-asset', 'disposal-place', 'disposal-pipeline']) $('#' + id).value = '';
    state.archived = false;
    $('#status').value = state.view === 'disposals' ? '' : 'current';
    $('#sort').value = 'latest'; state.discovered = '';
    reloadFeed();
  };
  $('#prev').onclick = () => { state.page--; loadNotices().catch(e => toast(e.message)); };
  $('#next').onclick = () => { state.page++; loadNotices().catch(e => toast(e.message)); };
  $('#close-detail').onclick = () => $('#detail').close();
  wireJobs();
  wireSettings();
  wireAdverts();
  wireSafety();
  $('#reset-taste').onclick = async () => {
    if (!confirm('Forget every thumbs up and down? Saved and tracked notices stay.')) return;
    try { await api('/api/taste', 'DELETE'); await loadTaste(); toast('Forgotten.'); } catch (e) { toast(e.message); }
  };

  // Alerts open /?view=disposals or /?view=matches; honour it on first load.
  const startView = new URLSearchParams(location.search).get('view');
  const start = ['matches', 'saved', 'unread', 'jobs', 'disposals', 'sources', 'all', 'prices'].includes(startView) ? startView : 'brief';
  loadOverview().then(() => { wirePrices(); return navigate(start); }).catch(e => { toast(e.message); $('#brief-sections').innerHTML = '<div class="empty">Could not load your workspace. Check the Python server and reload.</div>'; });
}
