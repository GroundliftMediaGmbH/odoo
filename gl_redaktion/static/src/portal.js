(() => {
  'use strict';
  const form = document.querySelector('form[data-dirty="1"]');
  const status = document.getElementById('save-status');
  const fileStatus = document.getElementById('file-status');
  let dirty = false, changeNumber = 0, saving = false, blocked = false;
  let timer = null, fileBusy = false, refreshNeeded = false;
  let savedName = form?.querySelector('[name="name"]')?.value || '';
  const ajaxHeaders = {'X-Redaktion-Ajax': '1', 'Accept': 'application/json'};

  function showSave(message, state = '') {
    if (!status) return;
    status.textContent = message;
    status.dataset.state = state;
  }
  function showFile(message, state = '') {
    if (!fileStatus) return;
    fileStatus.hidden = false;
    fileStatus.dataset.state = state;
    fileStatus.textContent = message;
    if (refreshNeeded) {
      const button = document.createElement('button');
      button.type = 'button'; button.className = 'button secondary';
      button.textContent = 'Dateiliste aktualisieren';
      button.addEventListener('click', refreshFilesOnly);
      fileStatus.append(' ', button);
    }
  }
  async function post(url, data) {
    const response = await fetch(url, {method: 'POST', credentials: 'same-origin', headers: ajaxHeaders, body: data, cache: 'no-store'});
    if (response.redirected || !response.headers.get('content-type')?.includes('application/json')) {
      throw new Error('Keine gültige Serverantwort. Bitte Anmeldung und Verbindung prüfen.');
    }
    const result = await response.json();
    if (!response.ok || !result.ok) {
      const error = new Error(result.message || 'Die Aktion ist fehlgeschlagen.');
      error.conflict = response.status === 409;
      error.endpoint = result.endpoint;
      throw error;
    }
    return result;
  }
  function showPreviewFallback(root = document) {
    root.querySelectorAll('.press-preview img').forEach(img => {
      if (img.complete && !img.naturalWidth) img.closest('.press-preview').classList.add('preview-error');
    });
  }
  document.addEventListener('error', event => {
    if (event.target.matches?.('.press-preview img')) event.target.closest('.press-preview').classList.add('preview-error');
  }, true);
  showPreviewFallback();

  async function refreshFiles(includeHeading = false) {
    if (!form) throw new Error('Keine Folge geöffnet.');
    const response = await fetch(form.action, {credentials: 'same-origin', cache: 'no-store'});
    if (!response.ok || response.redirected) throw new Error('Dateiliste konnte nicht geladen werden.');
    const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
    const newArea = doc.querySelector('#file-area');
    const oldArea = document.querySelector('#file-area');
    if (!newArea?.querySelector('.files-grid') || !oldArea) throw new Error('Dateiliste konnte nicht geladen werden.');
    oldArea.replaceWith(newArea);
    if (includeHeading || !document.querySelector('#episode-heading .actions')) {
      const heading = doc.querySelector('#episode-heading');
      if (heading) {
        document.querySelector('#episode-heading')?.replaceWith(heading);
        heading.querySelector('h1').textContent = savedName;
      }
    }
    showPreviewFallback(newArea);
    refreshNeeded = false;
  }
  async function refreshFilesOnly() {
    if (fileBusy) return;
    fileBusy = true; setFilesDisabled(true);
    try { await refreshFiles(); showFile('Dateiliste aktualisiert.', 'success'); }
    catch (error) { refreshNeeded = true; showFile(error.message, 'error'); }
    finally { fileBusy = false; setFilesDisabled(false); }
  }
  function schedule(delay = 1500) {
    clearTimeout(timer);
    if (!blocked) timer = setTimeout(() => save(false), delay);
  }
  async function save(manual) {
    if (!form || blocked || saving || (!dirty && !manual)) return;
    clearTimeout(timer);
    if (!form.checkValidity() || !form.elements.namedItem('name').value.trim()) {
      showSave('Bitte einen Namen der Folge und gültige Datumsangaben eingeben.', 'error');
      if (manual) form.reportValidity();
      return;
    }
    // Never start a second save until the first response supplied its exact revision.
    saving = true;
    const captured = changeNumber;
    const payload = new FormData(form);
    showSave('Wird gespeichert …', 'busy');
    try {
      const result = await post(form.action, payload);
      form.elements.namedItem('revision').value = result.revision;
      savedName = result.name;
      dirty = changeNumber !== captured;
      document.querySelector('#episode-heading h1').textContent = savedName;
      document.title = savedName + ' | Redaktion';
      if (result.created) {
        form.action = result.endpoint;
        form.elements.namedItem('creation_key')?.remove();
        history.replaceState(null, '', result.endpoint);
        try { await refreshFiles(true); }
        catch (error) { refreshNeeded = true; showFile('Folge angelegt. ' + error.message, 'error'); }
      }
      showSave(dirty ? 'Weitere Änderungen werden gespeichert …' : 'Gespeichert · ' + new Date().toLocaleTimeString('de-DE'), dirty ? 'busy' : 'success');
    } catch (error) {
      dirty = true;
      blocked = Boolean(error.conflict);
      showSave(error.message + (blocked ? '' : ' Änderungen bleiben in dieser Maske.'), 'error');
      if (blocked) {
        const link = document.createElement('a');
        link.href = error.endpoint || form.action;
        link.textContent = 'Folge neu öffnen'; link.className = 'button secondary';
        status.append(' ', link);
      }
    } finally {
      saving = false;
      if (dirty && !blocked && changeNumber !== captured) schedule(300);
    }
  }
  if (form) {
    function markChanged() {
      dirty = true; changeNumber++;
      if (!blocked) { showSave('Ungespeicherte Änderungen …', 'busy'); schedule(); }
    }
    form.addEventListener('input', markChanged);
    form.addEventListener('change', markChanged);
    // Also save during uninterrupted typing; periodic retry on connection failures.
    setInterval(() => { if (dirty && !blocked) save(false); }, 10000);
    form.addEventListener('submit', event => { event.preventDefault(); save(true); });
  }
  function setFilesDisabled(disabled) {
    document.querySelectorAll('#file-area input[type=file], #file-area button').forEach(el => { el.disabled = disabled; });
  }
  async function fileAction(actionForm, submitter) {
    if (fileBusy) return;
    const payload = new FormData(actionForm);
    if (submitter?.name) payload.set(submitter.name, submitter.value);
    const selected = actionForm.querySelector('input[type=file]');
    if (selected && !selected.files.length) return;
    if (selected) {
      const files = [...selected.files];
      const total = files.reduce((sum, item) => sum + item.size, 0);
      if (files.length > 20 || total > 75 * 1024 * 1024 || files.some(item => !item.size || item.size > 25 * 1024 * 1024)) {
        showFile('Maximal 25 MiB pro Datei, 75 MiB und 20 Dateien pro Upload.', 'error');
        selected.value = ''; return;
      }
    }
    fileBusy = true; setFilesDisabled(true);
    showFile(selected ? 'Dateien werden hochgeladen …' : 'Datei wird geändert …', 'busy');
    try {
      const result = await post(actionForm.action, payload);
      try { await refreshFiles(); showFile(result.message, 'success'); }
      catch (error) { refreshNeeded = true; showFile(result.message + ' ' + error.message, 'error'); }
    } catch (error) {
      refreshNeeded = true;
      showFile(error.message + ' Bitte Dateiliste prüfen, bevor der Vorgang wiederholt wird.', 'error');
    } finally {
      if (selected) selected.value = '';
      fileBusy = false; setFilesDisabled(false);
    }
  }
  document.addEventListener('change', event => {
    const input = event.target;
    if (form && input.matches('#file-area .upload input[type=file]') && input.files.length) fileAction(input.form);
  });
  document.addEventListener('click', event => {
    const button = event.target.closest?.('#file-area .upload-more');
    if (!button || !form) return;
    event.preventDefault();
    if (!fileBusy) button.form.querySelector('input[type=file]').click();
  });
  document.addEventListener('submit', event => {
    const actionForm = event.target;
    if (actionForm.dataset.confirm && !window.confirm(actionForm.dataset.confirm)) { event.preventDefault(); return; }
    if (form && actionForm.closest('#file-area')) {
      event.preventDefault(); fileAction(actionForm, event.submitter);
    }
  });
  window.addEventListener('beforeunload', event => {
    if (dirty || saving || fileBusy) { event.preventDefault(); event.returnValue = ''; }
  });
})();
