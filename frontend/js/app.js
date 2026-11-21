import { api } from './api.js';
import { createMap, refitParcel, showParcel, showAnalysis, focusFeature, setMapView, trackPosition } from './map.js';
import { renderReport } from './report.js';
import { renderBubbles } from './advice.js';
import { renderDiagnosis, renderRetention, renderIrrigation, renderActions } from './cards.js';
import { ICONS, cropIcon, groupClass } from './icons.js';

/* global Chart */
if (window.Chart) Chart.defaults.animation = false; // reliable printing, faster on phones

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const state = { parcel: null, landuse: null, neighbors: null, crop: null, report: null, reportRendered: false };
const STORE = 'hydroplon.reports';
const params = new URLSearchParams(location.search);
const FIELD = params.get('tryb') === 'pole';
if (FIELD) document.body.classList.add('field-mode');

function store(key, val) { try { localStorage.setItem(key, JSON.stringify(val)); } catch { /* private mode */ } }
function load(key, def) { try { return JSON.parse(localStorage.getItem(key)) ?? def; } catch { return def; } }

const mapCtx = createMap($('#map'), async (ll) => {
  if (FIELD) return;
  if (mapCtx.map.getZoom() < 13) { mapCtx.map.setView(ll, 16); toast('Przybliżono mapę – kliknij teraz w swoją działkę.'); return; }
  await pickByPoint(ll.lat, ll.lng);
});

function toast(msg) {
  const d = document.createElement('div'); d.textContent = msg; d.className = 'toast'; d.setAttribute('role', 'status');
  document.body.appendChild(d); setTimeout(() => d.remove(), 3500);
}
function showError(msg) { const e = $('#error'); e.textContent = msg; e.classList.toggle('hidden', !msg); }

/* ---------------- Screen 1: parcel card (land use, soil class, neighbourhood) ---------------- */
function neighborhoodHtml(lu, nb) {
  const ctx = lu?.context_1km || {};
  const items = [];
  (nb?.tuz || []).forEach(t => items.push(`${esc(t.kind)} (${esc(t.directions.join(', '))})`));
  (nb?.waters || []).forEach(w => items.push(`${esc(w.kind)} (${esc(w.directions.join(', '))})`));
  if ((ctx.organic_soils || 0) >= 0.03) items.push(`gleby organiczne/torfowe – ${Math.round(ctx.organic_soils * 100)}% w promieniu 1 km`);
  if ((ctx.water || 0) >= 0.01) items.push(`wody – ${Math.round(ctx.water * 100)}% w promieniu 1 km`);
  if (items.length) return `<div class="pc-nb"><b>Cenne wodnie w sąsiedztwie:</b> ${items.join('; ')}.</div>`;
  if (nb && nb.sampled_points) return '<div class="pc-nb muted">W sąsiedztwie (50 m) brak łąk, pastwisk, oczek i rowów w ewidencji.</div>';
  if (nb === null && lu) return '<div class="pc-nb muted">Sprawdzam sąsiedztwo działki w ewidencji…</div>';
  return '';
}

function parcelCard(p, lu, checking) {
  const status = checking ? '<span class="pc-chip wait">Sprawdzam w ewidencji gruntów…</span>'
    : !lu ? '' : lu.is_agricultural === true ? `<span class="pc-chip ok">${ICONS.check}Działka rolna${lu.label ? ` – ${esc(lu.label)}` : ''}</span>`
      : lu.is_agricultural === false ? `<span class="pc-chip warn">${ICONS.warn}Prawdopodobnie nie jest to działka rolna</span>`
        : `<span class="pc-chip warn">${ICONS.warn}Nie udało się potwierdzić użytku</span>`;
  const cls = Object.keys(lu?.soil_classes || {});
  const soil = cls.length ? `<span class="pc-chip soil">Klasa gleby: ${esc(lu.soil_class_text || cls.join(', '))}</span>` : '';
  return `<div class="pc-top">
      <span class="ico i-green">${ICONS.pin}</span>
      <div class="pc-name"><b>Działka ${esc(p.parcel)}</b><small>${esc(p.region)} · gm. ${esc(p.commune)}</small></div>
      <div class="pc-area"><small>Powierzchnia</small><b>${p.area_ha.toLocaleString('pl-PL', { maximumFractionDigits: 2 })} ha</b></div>
    </div>
    <button type="button" class="hp-btn ghost small pc-edit" data-edit-parcel>Zmień działkę lub uprawę</button>
    <div class="pc-chips">${status}${soil}</div>
    ${lu && lu.is_agricultural === false ? `<p class="pc-note">${esc(lu.detail)}. Analizę można wykonać – wynik będzie orientacyjny.</p>` : ''}
    ${checking ? '' : neighborhoodHtml(lu, state.neighbors)}
    ${lu && lu.source ? `<p class="pc-src">Źródło: ${esc(lu.source)} · ${esc(p.id)}</p>` : ''}`;
}

function refreshCard() {
  if (!state.parcel) return;
  const c = $('#parcel-card'); c.innerHTML = parcelCard(state.parcel, state.landuse, false);
}

async function setParcel(p) {
  state.parcel = p; state.landuse = null; state.neighbors = null; showError('');
  showParcel(mapCtx, p);
  $('#search-results').innerHTML = '';
  const c = $('#parcel-card'); c.classList.remove('hidden');
  c.innerHTML = parcelCard(p, null, true);
  $('#q').value = p.id; updateButton();
  // neighbourhood from the (slow) cadastral service – filled in when it answers
  api.neighborhood(p.id).then(nb => { if (state.parcel === p) { state.neighbors = nb; refreshCard(); } })
    .catch(() => { if (state.parcel === p) { state.neighbors = { sampled_points: 0 }; refreshCard(); } });
  try {
    // land-use check + background download of all data (the analysis after choosing the crop takes 1–3 s)
    const res = await api.prepare(p.id, $('#adate').value || null);
    if (state.parcel !== p) return;
    state.landuse = { ...res.landuse, message: res.message };
  } catch (e) {
    state.landuse = { is_agricultural: null, detail: e.message };
  }
  refreshCard();
  updateButton();
  $('#btn-analyze').focus({ preventScroll: true });
}

async function pickByPoint(lat, lon) {
  try { showError(''); await setParcel(await api.point(lat.toFixed(6), lon.toFixed(6))); } catch (e) { showError(e.message); }
}

$('#search-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const q = $('#q').value.trim(); if (q.length < 3) return;
  const box = $('#search-results'); box.innerHTML = '<span class="hint">Szukam w ewidencji gruntów…</span>';
  try {
    const res = await api.search(q);
    if (res.length === 1) { setParcel(res[0]); return; }
    box.innerHTML = '<span class="hint">Znaleziono kilka działek – wybierz właściwą:</span>';
    res.forEach(p => {
      const b = document.createElement('button'); b.type = 'button';
      b.textContent = `${p.parcel} – obręb ${p.region}, gm. ${p.commune} (${p.area_ha.toFixed(2)} ha)`;
      b.addEventListener('click', () => setParcel(p)); box.appendChild(b);
    });
  } catch (e) { box.innerHTML = ''; showError(e.message); }
});

$('#btn-locate').addEventListener('click', () => {
  if (!navigator.geolocation) { showError('Przeglądarka nie udostępnia lokalizacji.'); return; }
  navigator.geolocation.getCurrentPosition((pos) => { mapCtx.map.setView([pos.coords.latitude, pos.coords.longitude], 16); pickByPoint(pos.coords.latitude, pos.coords.longitude); },
    () => showError('Nie udało się pobrać lokalizacji – wpisz numer działki lub kliknij na mapie.'), { enableHighAccuracy: true, timeout: 10000 });
});

/* ---------------- Screen 1: crop choice – popular on top + filterable list (Hick's law) ---------------- */
const DEFAULT_CROPS = [
  { id: 'zboza_ozime', name: 'Zboża ozime (pszenica, żyto, jęczmień, pszenżyto)', group: 'Zboża i kukurydza' },
  { id: 'zboza_jare', name: 'Zboża jare (jęczmień, pszenica, owies)', group: 'Zboża i kukurydza' },
  { id: 'kukurydza_ziarno', name: 'Kukurydza na ziarno', group: 'Zboża i kukurydza' },
  { id: 'kukurydza_kiszonka', name: 'Kukurydza na kiszonkę', group: 'Zboża i kukurydza' },
  { id: 'ziemniak_wczesny', name: 'Ziemniak wczesny (młode ziemniaki)', group: 'Okopowe' },
  { id: 'ziemniak', name: 'Ziemniak (średniopóźny)', group: 'Okopowe' },
  { id: 'burak', name: 'Burak cukrowy', group: 'Okopowe' },
  { id: 'rzepak', name: 'Rzepak ozimy i rzepik', group: 'Oleiste i strączkowe' },
  { id: 'straczkowe', name: 'Rośliny strączkowe (groch, bobik, łubin, soja)', group: 'Oleiste i strączkowe' },
  { id: 'warzywa', name: 'Warzywa gruntowe (np. kapusta, marchew, cebula)', group: 'Warzywa i truskawki' },
  { id: 'truskawki', name: 'Truskawki', group: 'Warzywa i truskawki' },
  { id: 'drzewa_owocowe', name: 'Drzewa owocowe (sad z murawą)', group: 'Sady i krzewy owocowe' },
  { id: 'krzewy_owocowe', name: 'Krzewy owocowe (porzeczka, agrest, borówka, malina)', group: 'Sady i krzewy owocowe' },
  { id: 'chmiel', name: 'Chmiel', group: 'Uprawy specjalne' },
  { id: 'tyton', name: 'Tytoń', group: 'Uprawy specjalne' }
];
// the most common crops in Poland, pinned on top
const POPULAR = [['zboza_ozime', 'Pszenica i zboża ozime'], ['rzepak', 'Rzepak'], ['kukurydza_ziarno', 'Kukurydza'], ['ziemniak', 'Ziemniak']];
let selectCrop = () => {};
const shortName = (n) => n.replace(/\s*\(.*\)\s*$/, '');

(async () => {
  let crops;
  try { crops = await api.crops(); } catch { crops = DEFAULT_CROPS; }
  const pop = $('#crop-pop');
  pop.innerHTML = POPULAR.filter(([id]) => crops.some(c => c.id === id)).map(([id, label]) =>
    `<button type="button" class="pop-opt" role="radio" aria-checked="false" data-id="${esc(id)}"><span class="ci">${cropIcon(id)}</span>${esc(label)}</button>`).join('');
  const groups = [];
  crops.forEach(c => {
    const g = c.group || 'Inne';
    let grp = groups.find(x => x.name === g);
    if (!grp) { grp = { name: g, items: [] }; groups.push(grp); }
    grp.items.push(c);
  });
  const label = (c) => `<span class="ci ${groupClass(c.group)}">${cropIcon(c.id)}</span><span class="dd-name">${esc(shortName(c.name))}</span>`;
  const grid = $('#crop-grid');
  grid.innerHTML = `<details class="dd" id="crop-dd">
      <summary aria-label="Inne uprawy"><span class="dd-sel">Inne uprawy (${crops.length})</span><span class="dd-chev">${ICONS.chev}</span></summary>
      <div class="dd-list" role="listbox" aria-label="Wszystkie uprawy">
        <input type="search" class="dd-filter" id="crop-filter" placeholder="Szukaj uprawy, np. burak, owies" aria-label="Filtruj uprawy">
        ${groups.map(g => `<div class="${groupClass(g.name)} dd-grp" role="group" aria-label="${esc(g.name)}"><div class="dd-g">${esc(g.name)}</div>
        ${g.items.map(c => `<button type="button" class="opt" role="option" data-id="${esc(c.id)}" data-search="${esc((c.name + ' ' + g.name).toLowerCase())}" title="${esc(c.name)}">${label(c)}</button>`).join('')}</div>`).join('')}
      </div></details>`;
  const dd = grid.querySelector('#crop-dd');
  const filter = grid.querySelector('#crop-filter');
  filter.addEventListener('input', () => {
    const q = filter.value.trim().toLowerCase();
    dd.querySelectorAll('.opt').forEach(o => { o.hidden = !!q && !o.dataset.search.includes(q); });
    dd.querySelectorAll('.dd-grp').forEach(g => { g.hidden = ![...g.querySelectorAll('.opt')].some(o => !o.hidden); });
  });
  dd.addEventListener('toggle', () => { if (dd.open) setTimeout(() => filter.focus(), 0); });
  selectCrop = (id, rerun = false) => {
    const c = crops.find(x => x.id === id); if (!c) return;
    state.crop = id;
    const isPop = POPULAR.some(([pid]) => pid === id);
    pop.querySelectorAll('.pop-opt').forEach(b => b.setAttribute('aria-checked', String(b.dataset.id === id)));
    dd.querySelector('.dd-sel').innerHTML = isPop ? `Inne uprawy (${crops.length})` : label(c);
    dd.classList.toggle('has-sel', !isPop);
    dd.querySelectorAll('.opt').forEach(o => { const on = o.dataset.id === id; o.classList.toggle('on', on); o.setAttribute('aria-selected', String(on)); });
    $('#crop-hint').textContent = `Wybrano: ${c.name}`;
    updateButton();
    if (rerun && state.report && state.parcel) runAnalysis();
  };
  pop.querySelectorAll('.pop-opt').forEach(b => b.addEventListener('click', () => selectCrop(b.dataset.id, b.dataset.id !== state.crop)));
  dd.querySelectorAll('.opt').forEach(o => o.addEventListener('click', () => { const changed = o.dataset.id !== state.crop; dd.open = false; selectCrop(o.dataset.id, changed); }));
  document.addEventListener('click', (e) => { if (dd.open && !dd.contains(e.target)) dd.open = false; });
  if (state.crop) selectCrop(state.crop); else updateButton();
})();

const today = new Date(); const iso = (d) => d.toISOString().slice(0, 10);
$('#adate').max = iso(today); $('#adate').min = iso(new Date(today.getFullYear() - 10, 0, 1));
$('#planting').max = iso(today);
$('#btn-today').addEventListener('click', () => { $('#adate').value = ''; prefetchForDate(); });
// changing the analysis date starts the background download for that date
function prefetchForDate() { if (state.parcel) api.prepare(state.parcel.id, $('#adate').value || null).catch(() => {}); }
$('#adate').addEventListener('change', prefetchForDate);
const compaction = () => document.querySelector('input[name="compaction"]:checked')?.value || 'none';

function updateButton() {
  const b = $('#btn-analyze');
  b.disabled = !(state.parcel && state.crop);
  b.textContent = !state.parcel ? 'Wskaż działkę' : !state.crop ? 'Wybierz uprawę' : 'Sprawdź wodę na działce';
}

// Doherty threshold: live messages while the sources are read (cold analysis 7–10 s, after pre-fetch 1–3 s)
const STEPS = ['Pobieram granice działki (ULDK GUGiK)…', 'Analizuję 10 lat opadów i temperatur IMGW…', 'Sprawdzam radar Sentinel-1…',
  'Sprawdzam zdjęcia satelitarne Sentinel-2…', 'Liczę spływ wody z modelu terenu (NMT)…', 'Sprawdzam glebę (IUNG-PIB, SoilGrids, EGiB)…',
  'Liczę bilans wody FAO-56 dla uprawy…', 'Przygotowuję zalecenia…'];
function startProgress() {
  const p = $('#progress'); p.classList.remove('hidden');
  p.innerHTML = '<b id="prog-msg"></b><div class="bar"><i></i></div><small>Wszystkie źródła sprawdzamy równolegle.</small>';
  const bar = p.querySelector('.bar i'); const msg = p.querySelector('#prog-msg'); let w = 5, k = 0;
  msg.textContent = STEPS[0]; bar.style.width = '5%';
  const t = setInterval(() => { w = Math.min(95, w + (95 - w) * 0.1); bar.style.width = `${w}%`; }, 300);
  const m = setInterval(() => { k = Math.min(k + 1, STEPS.length - 1); msg.textContent = STEPS[k]; }, 1100);
  return () => { clearInterval(t); clearInterval(m); bar.style.width = '100%'; setTimeout(() => p.classList.add('hidden'), 400); };
}

async function runAnalysis() {
  if (!state.parcel || !state.crop) return;
  showError('');
  $('#btn-analyze').disabled = true;
  const stop = startProgress();
  try {
    const body = { parcel_id: state.parcel.id, crop: state.crop, date: $('#adate').value || null, planting_date: $('#planting').value || null, compaction: compaction() };
    const rep = await api.analyze(body);
    stop(); showReport(rep);
    const saved = load(STORE, []).filter(x => x.id !== rep.id);
    saved.unshift({ id: rep.id, parcel: rep.parcel.id, crop: rep.crop.name, date: rep.analysis_date, headline: rep.advice?.headline });
    store(STORE, saved.slice(0, 30));
  } catch (e) { stop(); showError(e.message); } finally { updateButton(); }
}
$('#btn-analyze').addEventListener('click', runAnalysis);

/* ---------------- Screen 2: three cards, action bar, "why" panel ---------------- */
function renderAdvanced() {
  if (state.reportRendered || !state.report) return;
  renderReport($('#report'), state.report, { focus: (k) => focusFeature(mapCtx, k), toast, bindObservations });
  state.reportRendered = true;
}

function fieldUrl(rep) {
  const u = new URL(location.pathname, location.origin);
  // api/parcel/crop/… also let the HydroPlon Flutter app read the same code
  Object.entries({ report: rep.id, tryb: 'pole', api: location.origin, parcel: rep.parcel.id, crop: rep.crop.id,
    crop_name: rep.crop.name, region: rep.parcel.region || rep.parcel.commune, area_ha: rep.parcel.area_ha,
    ...(rep.crop.planting_date ? { planting_date: rep.crop.planting_date } : {}) }).forEach(([k, v]) => u.searchParams.set(k, v));
  u.hash = `k=${api.key()}`; // anonymous measurement key – fragment is never sent to the server
  return u.href;
}

function showQr(rep) {
  const url = fieldUrl(rep);
  let qrSvg = '<p class="hint">Nie udało się wygenerować kodu QR.</p>';
  try {
    const qr = window.qrcode(0, 'L');
    window.qrcode.stringToBytes = window.qrcode.stringToBytesFuncs['UTF-8'];
    qr.addData(url, 'Byte'); qr.make();
    qrSvg = qr.createSvgTag({ cellSize: 4, margin: 4, scalable: true, alt: 'Kod QR – Tryb Polowy tej działki' });
  } catch { /* hint above */ }
  const local = ['localhost', '127.0.0.1', '::1', '[::1]'].includes(location.hostname);
  $('#dlg-body').innerHTML = `<div class="qr-dlg">
      <h2>Zabierz w pole</h2>
      <p>Zeskanuj aparatem telefonu – otworzy się <b>Tryb Polowy</b> tej działki w przeglądarce, bez instalacji i logowania: mapa z Twoją pozycją GPS, spływ wody i lista rzeczy do sprawdzenia.</p>
      <div class="qr-box">${qrSvg}</div>
      <p class="hint">Działka ${esc(rep.parcel.id)} · ${esc(rep.crop.name)}. Kod zawiera anonimowy klucz Twoich pomiarów – pomiary wpisane w polu trafią do tej samej działki. Nie udostępniaj go obcym.</p>
      ${local ? `<p class="tip">Ten kod zawiera adres <b>${esc(location.origin)}</b>, z którym telefon się nie połączy. Uruchom serwer poleceniem <code>.\\run.ps1 -Lan</code>, otwórz stronę pod adresem komputera w sieci Wi-Fi (wypisanym w konsoli) i wygeneruj kod ponownie.</p>` : ''}
      <p><a class="link" href="${esc(url)}" target="_blank" rel="noopener">Otwórz Tryb Polowy na tym urządzeniu</a></p>
    </div>`;
  $('#dlg').showModal();
}

function savedDialog() {
  const local = load(STORE, []);
  const body = $('#dlg-body');
  body.innerHTML = '<h2>Zapisane raporty</h2>' + (local.length ? `<table><thead><tr><th>Data</th><th>Działka</th><th>Uprawa</th><th>Zalecenie</th><th></th></tr></thead><tbody>${local.map(r => `<tr><td>${esc(r.date)}</td><td>${esc(r.parcel)}</td><td>${esc(r.crop)}</td><td>${esc(r.headline || '')}</td><td><button class="link" data-id="${esc(r.id)}">otwórz</button></td></tr>`).join('')}</tbody></table>` : '<p>Nie masz jeszcze zapisanych raportów na tym urządzeniu.</p>');
  body.querySelectorAll('[data-id]').forEach(b => b.addEventListener('click', async () => { $('#dlg').close(); await openReport(b.dataset.id); }));
  $('#dlg').showModal();
}

function onAction(act) {
  const rep = state.report; if (!rep) return;
  if (act === 'qr') showQr(rep);
  else if (act === 'print') { openAdvanced(); setTimeout(() => window.print(), 200); }
  else if (act === 'link') {
    const url = `${location.origin}${location.pathname}?report=${rep.id}`;
    (navigator.clipboard?.writeText(url) || Promise.reject()).then(() => toast('Skopiowano link do raportu.'), () => toast(url));
  } else if (act === 'json') {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(rep, null, 1)], { type: 'application/json' }));
    a.download = `hydroplon_${rep.parcel.id.replace(/[^\w.-]/g, '_')}_${rep.analysis_date}.json`;
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  } else if (act === 'saved') savedDialog();
}
renderActions($('#actions'));
$('#actions').addEventListener('click', (e) => { const b = e.target.closest('[data-act]'); if (b) onAction(b.dataset.act); });

function showReport(rep) {
  state.report = rep; state.reportRendered = false;
  $('#actions').classList.remove('hidden');
  $('#result').classList.remove('hidden');
  renderDiagnosis($('#card-diag'), rep);
  renderRetention($('#card-ret'), rep, { onFocus: (k) => focusFeature(mapCtx, k) });
  renderIrrigation($('#card-irr'), rep);
  renderBubbles($('#bubbles'), rep);
  showAnalysis(mapCtx, rep);
  const adv = $('#advanced'); adv.classList.remove('hidden');
  if (adv.open) renderAdvanced(); else $('#report').innerHTML = '';
  ['tab-result', 'tab-report'].forEach(id => { const t = document.getElementById(id); if (t) t.disabled = false; });
  if (FIELD) renderField(rep);
  else { window.hpView?.('result'); refitParcel(mapCtx); }
  history.replaceState(null, '', FIELD ? location.search : `?report=${rep.id}`);
}

function openAdvanced() { const adv = $('#advanced'); if (!adv.open) adv.open = true; renderAdvanced(); }
$('#advanced').addEventListener('toggle', () => { if ($('#advanced').open) renderAdvanced(); });
window.addEventListener('beforeprint', openAdvanced);
document.addEventListener('hp:view', (e) => { if (e.detail === 'report') openAdvanced(); refitParcel(mapCtx); });

async function bindObservations(el, rep) {
  const pid = rep.parcel.id; const list = el.querySelector('#obs-list');
  if (!list) return;
  const refresh = async () => {
    try {
      const obs = await api.observations(pid);
      list.innerHTML = obs.length ? `Zapisane pomiary (${obs.length}): ` + obs.slice(-8).map(o => `${esc(o.date)}: ${esc(o.value)} ${o.type === 'irrigation' ? 'mm nawadniania' : o.type === 'rainfall_mm' ? 'mm opadu' : '% obj.'}`).join(' · ') + ' <button class="link" id="obs-clear" type="button">usuń wszystkie</button>' : 'Brak zapisanych pomiarów dla tej działki.';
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
  el.querySelector('#obs-rerun')?.addEventListener('click', () => { window.scrollTo({ top: 0, behavior: 'smooth' }); runAnalysis(); });
  refresh();
}

$('#btn-saved').addEventListener('click', savedDialog);
$('#btn-help').addEventListener('click', () => { $('#dlg-body').innerHTML = $('#tpl-help').innerHTML; $('#dlg').showModal(); });

async function openReport(id) {
  try {
    const rep = await api.report(id);
    state.parcel = { ...rep.parcel }; state.landuse = rep.landuse || null;
    const nb = rep.step1_assessment?.neighborhood; state.neighbors = nb && nb.sampled_points !== undefined ? nb : null;
    showParcel(mapCtx, rep.parcel);
    const c = $('#parcel-card'); c.classList.remove('hidden'); c.innerHTML = parcelCard(rep.parcel, state.landuse, false);
    $('#q').value = rep.parcel.id;
    state.crop = rep.crop.id;
    const lvl = rep.step1_assessment?.soil?.compaction?.level || 'none';
    const r = document.querySelector(`input[name="compaction"][value="${lvl}"]`); if (r) r.checked = true;
    selectCrop(rep.crop.id);
    updateButton();
    showReport(rep);
  } catch (e) { showError('Nie udało się otworzyć raportu: ' + e.message); if (FIELD) renderFieldError(e.message); }
}

/* ---------------- Screen 3: field mode (phone, opened from the QR code) ---------------- */
function renderFieldError(msg) {
  const fs = $('#field-sheet'); fs.classList.remove('hidden');
  fs.innerHTML = `<h2>Nie udało się otworzyć działki</h2><p>${esc(msg)}</p><p>Wygeneruj kod QR ponownie na komputerze.</p>`;
}

function renderField(rep) {
  const a = rep.advice || {};
  const fs = $('#field-sheet'); fs.classList.remove('hidden');
  const items = rep.field_checklist || [];
  const doneKey = `hydroplon.check.${rep.id}`;
  const done = new Set(load(doneKey, []));
  const dec = a.decision === 'now' ? 'go' : a.decision === 'off' ? 'off' : 'wait';
  fs.innerHTML = `
    <div class="fs-head ${dec}"><b>${esc(a.headline || '')}</b><small>Działka ${esc(rep.parcel.parcel)} · ${esc(rep.parcel.region)} · ${esc(rep.crop.name)}</small></div>
    ${items.length ? `<h2>Do sprawdzenia na polu</h2><ul class="fs-check">${items.map((it, i) => `<li><label><input type="checkbox" data-i="${i}" ${done.has(i) ? 'checked' : ''}><span>${esc(it.text)}</span></label></li>`).join('')}</ul>` : ''}
    <form class="fs-obs hidden" id="fs-obs">
      <label for="fs-val">Wilgotność gleby z czujnika (% obj.)</label>
      <div class="row"><input id="fs-val" type="number" inputmode="decimal" min="0" max="100" step="0.1" required><button class="hp-btn" type="submit">Zapisz</button></div>
    </form>
    <div class="fs-actions">
      <button type="button" class="hp-btn ghost" id="fs-gps" aria-pressed="false">${ICONS.pin}Moja pozycja</button>
      <button type="button" class="hp-btn ghost" id="fs-add">${ICONS.drop}Dodaj pomiar</button>
      <a class="hp-btn ghost" href="?report=${esc(rep.id)}">Pełny raport</a>
    </div>`;
  fs.querySelectorAll('.fs-check input').forEach(cb => cb.addEventListener('change', () => {
    const i = Number(cb.dataset.i); if (cb.checked) done.add(i); else done.delete(i); store(doneKey, [...done]);
  }));
  const gps = fs.querySelector('#fs-gps');
  gps.addEventListener('click', () => {
    const on = gps.getAttribute('aria-pressed') !== 'true';
    gps.setAttribute('aria-pressed', String(on));
    trackPosition(mapCtx, on, (coords, err) => { if (err) { toast(err); gps.setAttribute('aria-pressed', 'false'); } });
  });
  const form = fs.querySelector('#fs-obs');
  fs.querySelector('#fs-add').addEventListener('click', () => { form.classList.toggle('hidden'); if (!form.classList.contains('hidden')) form.querySelector('input').focus(); });
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    try {
      await api.addObservations(rep.parcel.id, [{ date: iso(new Date()), type: 'soil_moisture_pct', value: parseFloat(form.querySelector('input').value) }]);
      form.reset(); form.classList.add('hidden'); toast('Zapisano pomiar – uwzględnimy go przy kolejnej analizie.');
    } catch (e) { toast(e.message); }
  });
  setMapView(mapCtx, 'water');
  refitParcel(mapCtx);
}

const rid = params.get('report');
if (rid && /^[a-f0-9]{6,32}$/.test(rid)) openReport(rid);
else if (FIELD) renderFieldError('Brak identyfikatora raportu w adresie.');

if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
