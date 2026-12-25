'use strict';
// Backups, the second folder, bringing data back, and the newer-version notice.

const when = s => new Date(s).toLocaleString('en-GB', {day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'});
const KINDS = {daily: 'daily', manual: 'made by you', before: 'before a change'};

// Shown on every page, because these need you to act or know.
function renderSafety(o) {
  const s = o.safety;
  $('#safety-banner').hidden = !(s.notice || s.error);
  $('#safety-text').textContent = s.notice || s.error || '';
  $('#safety-dismiss').hidden = !s.notice;
  $('#update-banner').hidden = !s.newer;
  $('#update-text').textContent = s.newer ? `Version ${s.newer} is available (you have ${s.version}). ` : '';
  $('#app-version').textContent = 'Version ' + s.version;
}

function backupOptions(list) {
  return list.map(b => `<option value="${esc(b.path)}">${esc(when(b.made))} · ${b.records.toLocaleString()} records, ${b.yours} saved or noted · ${KINDS[b.kind]}</option>`).join('');
}

function showBackups(list) {
  $('#restore-choice').innerHTML = backupOptions(list) || '<option value="">No backups found there</option>';
  $('#restore-go').disabled = !list.length;
}

async function loadBackups() {
  const s = await api('/api/backups');
  const latest = s.backups[0];
  $('#backup-latest').textContent = latest ? `Newest backup: ${when(latest.made)}, checked, ${latest.records.toLocaleString()} records.` : 'No backup yet. The first is made within a minute of starting.';
  if (document.activeElement !== $('#backup-folder')) $('#backup-folder').value = s.folder;
  const parts = [];
  if (!s.folder) parts.push('No second folder yet: if this computer’s disk fails, the backups go with it.');
  else {
    parts.push(s.copied_at ? `Last copied ${when(s.copied_at)}.` : 'Nothing copied yet.');
    if (!s.connected) parts.push('The drive is not connected now; the copy is made when it is back.');
    if (s.copy_error) parts.push(s.copy_error);
    if (s.same_disk) parts.push('This folder is on the same physical disk as the app, so it does not protect you if that disk fails. A USB drive or OneDrive does.');
  }
  $('#backup-second').textContent = parts.join(' ');
  $('#backup-second').classList.toggle('advert-warn', !s.folder || s.same_disk || !!s.copy_error);
  $('#use-onedrive').hidden = !s.online_folder || !!s.folder;
  $('#use-onedrive').dataset.path = s.online_folder || '';
  $('#data-folder').textContent = s.data_folder;
  showBackups(s.backups);
}

function wireSafety() {
  const run = (button, work) => async e => {
    e?.preventDefault(); const b = $(button); b.disabled = true;
    try { await work(); } catch (error) { toast(error.message); } finally { b.disabled = false; }
  };
  $('#backup-now').onclick = run('#backup-now', async () => { await api('/api/backups', 'POST', {}); await loadBackups(); await loadOverview(); toast('Backup made and checked.'); });
  $('#backup-form').onsubmit = run('#backup-save', async () => {
    const r = await api('/api/backups/folder', 'PUT', {folder: $('#backup-folder').value});
    $('#backup-folder').blur(); await loadBackups(); toast(r.state === 'ok' ? 'Saved, and a copy was made.' : 'Saved.');
  });
  $('#use-onedrive').onclick = () => { $('#backup-folder').value = $('#use-onedrive').dataset.path; $('#backup-folder').focus(); };
  $('#restore-find').onclick = run('#restore-find', async () => {
    const r = await api('/api/backups/find', 'POST', {folder: $('#restore-folder').value});
    showBackups(r.items); toast(r.items.length ? `${r.items.length} backups found.` : 'No backups found there.');
  });
  $('#restore-form').onsubmit = async e => {
    e.preventDefault();
    const choice = $('#restore-choice'); if (!choice.value) return;
    if (!confirm(`Replace what is in the app now with this backup?\n\n${choice.selectedOptions[0].textContent}\n\nWhat you have now is backed up first.`)) return;
    $('#restore-go').disabled = true;
    try {
      const r = await api('/api/backups/restore', 'POST', {path: choice.value});
      state.page = 1; await refresh(); await loadBackups(); toast(`Your data is back: ${r.records.toLocaleString()} records.`);
    } catch (error) { toast(error.message); $('#restore-go').disabled = false; }
  };
  $('#safety-dismiss').onclick = run('#safety-dismiss', async () => { await api('/api/backups/notice', 'DELETE'); await loadOverview(); });
}
