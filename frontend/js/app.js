import { api } from './api.js';
import { createMap, showParcel, showAnalysis, focusFeature } from './map.js';
import { renderReport } from './report.js';

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const state = { parcel: null, crop: null, report: null };
const STORE = 'hydroplon.reports';

function store(key, val) { try { localStorage.setItem(key, JSON.stringify(val)); } catch { /* private mode */ } }
function load(key, def) { try { return JSON.parse(localStorage.getItem(key)) ?? def; } catch { return def; } }

const mapCtx = createMap($('#map'), async (ll) => {
  if (mapCtx.map.getZoom() < 13) { mapCtx.map.setView(ll, 16); toast('Przybliżono mapę – kliknij teraz w swoją działkę.'); return; }
  await pickByPoint(ll.lat, ll.lng);
});

function toast(msg) {
  const d = document.createElement('div'); d.textContent = msg;
  Object.assign(d.style, { position: 'fixed', bottom: '20px', left: '50%', transform: 'translateX(-50%)', background: '#1d2b22', color: '#fff', padding: '.6rem 1rem', borderRadius: '10px', zIndex: 3000, maxWidth: '90vw' });
  document.body.appendChild(d); setTimeout(() => d.remove(), 3500);
}
function showError(msg) { const e = $('#error'); e.textContent = msg; e.classList.toggle('hidden', !msg); }

function setParcel(p) {
  state.parcel = p; showError('');
  showParcel(mapCtx, p);
  $('#search-results').innerHTML = '';
  const c = $('#parcel-card'); c.classList.remove('hidden');
  c.innerHTML = `<h3>Wybrana działka</h3><dl class="kv"><dt>Identyfikator</dt><dd>${esc(p.id)}</dd><dt>Gmina / obręb</dt><dd>${esc(p.commune)} / ${esc(p.region)}</dd>
    <dt>Nr działki</dt><dd>${esc(p.parcel)}</dd><dt>Powierzchnia</dt><dd>${p.area_ha.toLocaleString('pl-PL', { maximumFractionDigits: 2 })} ha</dd></dl>`;
  $('#q').value = p.id; updateButton();
}

async function pickByPoint(lat, lon) {
  try { showError(''); setParcel(await api.point(lat.toFixed(6), lon.toFixed(6))); } catch (e) { showError(e.message); }
}

$('#search-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const q = $('#q').value.trim(); if (q.length < 3) return;
  const box = $('#search-results'); box.innerHTML = '<span class="hint">Szukam w ewidencji gruntów (ULDK GUGiK)…</span>';
  try {
    const res = await api.search(q);
    if (res.length === 1) { setParcel(res[0]); return; }
    box.innerHTML = '<span class="hint">Znaleziono kilka działek – wybierz właściwą:</span>';
    res.forEach(p => {
      const b = document.createElement('button'); b.type = 'button';
      b.textContent = `${p.id} – gm. ${p.commune}, obręb ${p.region} (${p.area_ha.toFixed(2)} ha)`;
      b.addEventListener('click', () => setParcel(p)); box.appendChild(b);
    });
  } catch (e) { box.innerHTML = ''; showError(e.message); }
});

$('#btn-locate').addEventListener('click', () => {
  if (!navigator.geolocation) { showError('Przeglądarka nie udostępnia lokalizacji.'); return; }
  navigator.geolocation.getCurrentPosition((pos) => { mapCtx.map.setView([pos.coords.latitude, pos.coords.longitude], 16); pickByPoint(pos.coords.latitude, pos.coords.longitude); },
    () => showError('Nie udało się pobrać lokalizacji – wpisz numer działki lub kliknij na mapie.'), { enableHighAccuracy: true, timeout: 10000 });
});

// crops
(async () => {
  try {
    const crops = await api.crops();
    const grid = $('#crop-grid');
    crops.forEach(c => {
      const b = document.createElement('button'); b.type = 'button'; b.setAttribute('role', 'radio'); b.setAttribute('aria-checked', 'false');
      b.textContent = c.name; b.dataset.id = c.id;
      b.addEventListener('click', () => { grid.querySelectorAll('button').forEach(x => x.setAttribute('aria-checked', 'false')); b.setAttribute('aria-checked', 'true'); state.crop = c.id; updateButton(); });
      grid.appendChild(b);
    });
  } catch (e) { showError('Nie udało się pobrać listy upraw: ' + e.message); }
})();

// dates
const today = new Date(); const iso = (d) => d.toISOString().slice(0, 10);
const minDate = new Date(today.getFullYear() - 10, 0, 1);
$('#adate').value = iso(today); $('#adate').max = iso(today); $('#adate').min = iso(minDate);
$('#planting').max = iso(today);
$('#btn-today').addEventListener('click', () => { $('#adate').value = iso(new Date()); });

function updateButton() { $('#btn-analyze').disabled = !(state.parcel && state.crop); }

const STEPS = ['Pobieranie granic działki (ULDK GUGiK)', 'Opady i temperatura – stacje IMGW (10+ lat)', 'Wilgotność gleby i pogoda – NASA POWER, Open-Meteo',
  'Gleba – kategorie IUNG-PIB i SoilGrids', 'Rzeźba terenu – NMT GUGiK / Copernicus DEM', 'Zobrazowania satelitarne Sentinel-2 (NDVI, NDMI)',
  'Bilans wody w glebie dzień po dniu (FAO-56)', 'Wskaźniki suszy KBW, SPI i historia 10 sezonów', 'Prognoza AI i rekomendacje'];

function startProgress() {
  const p = $('#progress'); p.classList.remove('hidden');
  p.innerHTML = `<b>Analizuję dane dla działki…</b><div class="bar"><i></i></div><ul>${STEPS.map(s => `<li>${s}</li>`).join('')}</ul>`;
  const items = p.querySelectorAll('li'); const bar = p.querySelector('.bar i'); let i = 0;
  const step = () => { items.forEach((li, k) => { li.className = k < i ? 'done' : k === i ? 'active' : ''; }); bar.style.width = `${Math.min(95, (i / STEPS.length) * 100)}%`; };
  step();
  const t = setInterval(() => { if (i < STEPS.length - 1) { i++; step(); } }, 2300);
  return () => { clearInterval(t); i = STEPS.length; step(); bar.style.width = '100%'; setTimeout(() => p.classList.add('hidden'), 600); };
}

async function runAnalysis() {
  if (!state.parcel || !state.crop) return;
  showError('');
  $('#btn-analyze').disabled = true;
  const stop = startProgress();
  try {
    const body = { parcel_id: state.parcel.id, crop: state.crop, date: $('#adate').value || null, planting_date: $('#planting').value || null };
    const rep = await api.analyze(body);
    stop(); showReport(rep);
    const saved = load(STORE, []); saved.unshift({ id: rep.id, parcel: rep.parcel.id, crop: rep.crop.name, date: rep.analysis_date, score: rep.step1_assessment.situation.score });
    store(STORE, saved.slice(0, 30));
  } catch (e) { stop(); showError(e.message); } finally { updateButton(); }
}
$('#btn-analyze').addEventListener('click', runAnalysis);

function showReport(rep) {
  state.report = rep;
  const el = $('#report'); el.classList.remove('hidden');
  showAnalysis(mapCtx, rep);
  renderReport(el, rep, { focus: (k) => focusFeature(mapCtx, k), toast, bindObservations });
  el.scrollIntoView({ behavior: 'smooth' });
  history.replaceState(null, '', `?report=${rep.id}`);
}

async function bindObservations(el, rep) {
  const pid = rep.parcel.id; const list = el.querySelector('#obs-list');
  const refresh = async () => {
    try {
      const obs = await api.observations(pid);
      list.innerHTML = obs.length ? `Zapisane pomiary (${obs.length}): ` + obs.slice(-8).map(o => `${o.date}: ${o.value} ${o.type === 'irrigation' ? 'mm nawadniania' : '% obj.'}`).join(' · ') + ' <button class="link" id="obs-clear" type="button">usuń wszystkie</button>' : 'Brak zapisanych pomiarów dla tej działki.';
      const clr = list.querySelector('#obs-clear'); if (clr) clr.addEventListener('click', async () => { await api.clearObservations(pid); refresh(); });
    } catch { list.textContent = ''; }
  };
  el.querySelector('#obs-date').value = rep.analysis_date;
  el.querySelector('#obs-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    try {
      await api.addObservations(pid, [{ date: el.querySelector('#obs-date').value, type: el.querySelector('#obs-type').value, value: parseFloat(el.querySelector('#obs-val').value) }]);
      el.querySelector('#obs-val').value = ''; toast('Zapisano pomiar.'); refresh();
    } catch (e) { toast(e.message); }
  });
  el.querySelector('#obs-rerun').addEventListener('click', () => { window.scrollTo({ top: 0, behavior: 'smooth' }); runAnalysis(); });
  refresh();
}

// saved reports & help dialogs
$('#btn-saved').addEventListener('click', async () => {
  const local = load(STORE, []);
  const body = $('#dlg-body');
  body.innerHTML = '<h2>Zapisane raporty</h2>' + (local.length ? `<table><thead><tr><th>Data analizy</th><th>Działka</th><th>Uprawa</th><th>Indeks</th><th></th></tr></thead><tbody>${local.map(r => `<tr><td>${esc(r.date)}</td><td>${esc(r.parcel)}</td><td>${esc(r.crop)}</td><td>${r.score ?? '–'}</td><td><button class="link" data-id="${esc(r.id)}">otwórz</button></td></tr>`).join('')}</tbody></table>` : '<p>Nie masz jeszcze zapisanych raportów na tym urządzeniu.</p>');
  body.querySelectorAll('[data-id]').forEach(b => b.addEventListener('click', async () => { $('#dlg').close(); await openReport(b.dataset.id); }));
  $('#dlg').showModal();
});
$('#btn-help').addEventListener('click', () => { $('#dlg-body').innerHTML = $('#tpl-help').innerHTML; $('#dlg').showModal(); });

async function openReport(id) {
  try {
    const rep = await api.report(id);
    setParcel({ ...rep.parcel });
    state.crop = rep.crop.id;
    document.querySelectorAll('#crop-grid button').forEach(b => b.setAttribute('aria-checked', String(b.dataset.id === rep.crop.id)));
    $('#adate').value = rep.analysis_date; updateButton();
    showReport(rep);
  } catch (e) { showError('Nie udało się otworzyć raportu: ' + e.message); }
}

const rid = new URLSearchParams(location.search).get('report');
if (rid && /^[a-f0-9]{6,32}$/.test(rid)) openReport(rid);

if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
