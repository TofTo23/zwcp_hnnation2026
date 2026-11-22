// HydroPlon web client: start → (map picking) → result (map + 4 cards) → detailed analysis; field mode on a phone.
import { api } from './api.js';
import * as P from './parcels.js';
import { createMap, fitPoland, moveMap, refitParcel, showParcel, clearParcel, showCadastre, showSaved, showAddress,
  clearAddress, showAnalysis, setMapView, bindViewTabs, focusFeature, trackPosition } from './map.js';
import { renderReport } from './report.js';
import { esc, riskOf, measureIcon, allMeasures, renderState, renderRetain, renderIrrigation, renderMore, renderDetails,
  flashcard } from './cards.js';
import { ICONS } from './icons.js';

/* global Chart */
if (window.Chart) Chart.defaults.animation = false; // reliable printing, faster on phones

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const params = new URLSearchParams(location.search);
const FIELD = params.get('tryb') === 'pole';
const DEFAULT_CROP = 'zboza_ozime';
const state = { parcel: null, landuse: null, neighbors: null, crop: null, report: null, compaction: 'none', date: null, view: 'home', detailsFor: null };
const iso = (d) => d.toISOString().slice(0, 10);

// no accounts and no saved data: ticks of done measures live only in this page's memory
const MEM = new Map();
function store(key, val) { MEM.set(key, val); }
// remove what earlier versions kept in this browser (report list, parcel outlines, ticks); the anonymous key of
// the farmer's sensor measurements (hydroplon.key) stays
try { Object.keys(localStorage).filter(k => /^hydroplon\.(reports|parcels|done\.|check\.)/.test(k)).forEach(k => localStorage.removeItem(k)); } catch { /* private mode */ }
function load(key, def) { return MEM.has(key) ? MEM.get(key) : def; }
function fillIcons(root = document) { root.querySelectorAll('[data-ico]').forEach(e => { if (!e.innerHTML) e.innerHTML = ICONS[e.dataset.ico] || ''; }); }
fillIcons();

function toast(msg) {
  const d = document.createElement('div'); d.textContent = msg; d.className = 'toast'; d.setAttribute('role', 'status');
  document.body.appendChild(d); setTimeout(() => d.remove(), 4000);
}
function showError(where, msg) { const e = $(`#${where}-error`); if (!e) { if (msg) toast(msg); return; } e.textContent = msg || ''; e.classList.toggle('hidden', !msg); }

/* ---------------- map ---------------- */
const mapEl = document.createElement('div'); mapEl.id = 'map';
$('#pick-map-slot').prepend(mapEl);
const mapCtx = createMap(mapEl, async (ll) => {
  if (state.view !== 'pick') return;
  $('#addr-results').innerHTML = '';
  if (mapCtx.map.getZoom() < 14) { mapCtx.map.setView(ll, 16); toast('Przybliżono mapę – kliknij teraz swoje pole.'); return; }
  await pickByPoint(ll.lat, ll.lng);
});
bindViewTabs(mapCtx);
function setWide(on) {
  document.body.classList.toggle('map-wide', on);
  const b = $('#btn-wide'); b.setAttribute('aria-pressed', String(on));
  b.querySelector('span:last-child').textContent = on ? 'Pokaż wyniki' : 'Powiększ mapę';
  b.title = on ? 'Zmniejsz mapę i pokaż karty wyników' : 'Powiększ mapę na prawie cały ekran';
  setTimeout(() => { mapCtx.map.invalidateSize(); refitParcel(mapCtx); }, 220);
}
$('#btn-wide').addEventListener('click', () => setWide(!document.body.classList.contains('map-wide')));
$('#res-rail').addEventListener('click', () => setWide(false));
showSaved(mapCtx, P.all(), null);

/* ---------------- views and navigation ---------------- */
const SLOT = { pick: '#pick-map-slot', result: '#res-map-slot', field: '#field-map-slot' };
function setView(view, push = true) {
  if (FIELD && view === 'result') view = 'field';
  if ((view === 'result' || view === 'details' || view === 'field') && !state.report) view = 'home';
  state.view = view;
  document.body.dataset.view = view;
  if (SLOT[view] && $(SLOT[view])) moveMap(mapCtx, $(SLOT[view]));
  showCadastre(mapCtx, view === 'pick');
  if (view === 'details') renderDetailsView();
  if (view === 'result' || view === 'field') setTimeout(() => refitParcel(mapCtx), 60);
  if (view === 'pick' && !state.parcel && !state.addr) setTimeout(() => { if (!state.parcel && !state.addr) fitPoland(mapCtx, true); }, 60);
  window.scrollTo({ top: 0 });
  if (push && !FIELD) {
    const url = view === 'home' ? location.pathname : view === 'pick' ? '?mapa' : resultUrl(view);
    history.pushState({ view }, '', url);
  }
}
function resultUrl(view) {
  const r = state.report; const u = new URLSearchParams({ dzialka: r.parcel.id, uprawa: r.crop.id });
  if (!isToday(r.analysis_date)) u.set('data', r.analysis_date);
  if (view === 'details') u.set('widok', 'raport');
  return `?${u}`;
}
const isToday = (d) => d >= iso(new Date(Date.now() - 86400000));
window.addEventListener('popstate', () => {
  const p = new URLSearchParams(location.search);
  setView(p.has('mapa') ? 'pick' : p.get('dzialka') ? (p.get('widok') === 'raport' ? 'details' : 'result') : 'home', false);
});
document.addEventListener('click', (e) => {
  const home = e.target.closest('[data-home]');
  if (home) { e.preventDefault(); if (FIELD) { location.href = location.pathname; return; } setView('home'); return; }
  const go = e.target.closest('[data-go]');
  if (go) { setView(go.dataset.go); if (go.dataset.focus) setTimeout(() => $(`#${go.dataset.focus}`)?.focus(), 50); return; }
  const act = e.target.closest('[data-act]');
  if (act) onAction(act.dataset.act);
  const smp = e.target.closest('[data-sample]');
  if (smp) { $('#home-q').value = smp.dataset.sample; $('#home-form').requestSubmit(); }
});

/* ---------------- crops ---------------- */
const FALLBACK_CROPS = [
  ['zboza_ozime', 'Zboża ozime', 'Zboża i kukurydza'], ['zboza_jare', 'Zboża jare', 'Zboża i kukurydza'], ['kukurydza_ziarno', 'Kukurydza na ziarno', 'Zboża i kukurydza'],
  ['kukurydza_kiszonka', 'Kukurydza na kiszonkę', 'Zboża i kukurydza'], ['ziemniak_wczesny', 'Ziemniak wczesny', 'Okopowe'], ['ziemniak', 'Ziemniak', 'Okopowe'],
  ['burak', 'Burak cukrowy', 'Okopowe'], ['rzepak', 'Rzepak ozimy i rzepik', 'Oleiste i strączkowe'], ['straczkowe', 'Rośliny strączkowe', 'Oleiste i strączkowe'],
  ['warzywa', 'Warzywa gruntowe', 'Warzywa i truskawki'], ['truskawki', 'Truskawki', 'Warzywa i truskawki'], ['drzewa_owocowe', 'Drzewa owocowe', 'Sady i krzewy owocowe'],
  ['krzewy_owocowe', 'Krzewy owocowe', 'Sady i krzewy owocowe'], ['chmiel', 'Chmiel', 'Uprawy specjalne'], ['tyton', 'Tytoń', 'Uprawy specjalne'],
].map(([id, name, group]) => ({ id, name, group }));
const shortName = (n) => n.replace(/\s*\(.*\)\s*$/, '');
let CROPS = FALLBACK_CROPS;
const cropName = (id) => shortName((CROPS.find(c => c.id === id) || {}).name || id);
// the three most common crops in Poland (cereals, rapeseed, maize); the rest after "Pozostałe uprawy"
const POPULAR = ['zboza_ozime', 'rzepak', 'kukurydza_ziarno'];
const MORE = '__more';
const CROP_SELECTS = ['#home-crop', '#pick-crop', '#tb-crop'];
function fillCropSelect(sel, full) {
  const blank = sel.id === 'tb-crop' ? '' : '<option value="">Wybierz uprawę</option>';
  const opt = (c) => `<option value="${esc(c.id)}">${esc(shortName(c.name))}</option>`;
  if (full) {
    const groups = [];
    CROPS.forEach(c => { let g = groups.find(x => x.name === c.group); if (!g) { g = { name: c.group || 'Inne', items: [] }; groups.push(g); } g.items.push(c); });
    sel.innerHTML = blank + groups.map(g => `<optgroup label="${esc(g.name)}">${g.items.map(opt).join('')}</optgroup>`).join('');
  } else {
    const shown = POPULAR.map(id => CROPS.find(c => c.id === id)).filter(Boolean);
    const cur = CROPS.find(c => c.id === state.crop);
    if (cur && !POPULAR.includes(cur.id)) shown.push(cur);
    sel.innerHTML = blank + shown.map(opt).join('') + `<option value="${MORE}">Pozostałe uprawy…</option>`;
  }
  sel.dataset.full = full ? '1' : '';
}
function fillCropSelects() { CROP_SELECTS.forEach(s => fillCropSelect($(s), false)); syncCrop(); }
function syncCrop() {
  CROP_SELECTS.forEach(s => {
    const sel = $(s);
    if (sel.dataset.full !== '1' && state.crop && !POPULAR.includes(state.crop)) fillCropSelect(sel, false);
    sel.value = s === '#tb-crop' ? (state.crop || DEFAULT_CROP) : (state.crop || '');
  });
}
CROP_SELECTS.forEach(s => $(s).addEventListener('change', (e) => {
  const sel = e.target;
  if (sel.value === MORE) { // show the full list and open it again
    fillCropSelect(sel, true); sel.value = s === '#tb-crop' ? (state.crop || DEFAULT_CROP) : (state.crop || '');
    try { sel.showPicker?.(); } catch { sel.focus(); }
    return;
  }
  state.crop = sel.value || null; syncCrop();
  if (s === '#tb-crop' && state.parcel) runAnalysis('res');
}));
api.crops().then(c => { if (Array.isArray(c) && c.length) CROPS = c; }).catch(() => {}).finally(fillCropSelects);

// analysis date (today by default, any day of the last 10 years = archive analysis) – next to the crop choice
const DATE_INPUTS = ['#home-date', '#pick-date'];
DATE_INPUTS.forEach(s => {
  const el = $(s); const t = new Date();
  el.max = iso(t); el.min = iso(new Date(t.getFullYear() - 10, 0, 1)); el.value = iso(t);
  el.addEventListener('change', () => {
    const v = el.value; state.date = v && v < iso(t) ? v : null;
    DATE_INPUTS.forEach(o => { $(o).value = state.date || iso(t); });
    if (state.parcel) api.prepare(state.parcel.id, state.date).catch(() => {});
  });
});

/* ---------------- parcel choice ---------------- */
function neighborhoodText(lu, nb) {
  const ctx = lu?.context_1km || {};
  const items = [];
  (nb?.tuz || []).forEach(t => items.push(`${esc(t.kind)} (${esc(t.directions.join(', '))})`));
  (nb?.waters || []).forEach(w => items.push(`${esc(w.kind)} (${esc(w.directions.join(', '))})`));
  if ((ctx.organic_soils || 0) >= 0.03) items.push(`gleby organiczne – ${Math.round(ctx.organic_soils * 100)}% w promieniu 1 km`);
  if (items.length) return `<li><span data-ico="drop"></span>Cenne wodnie w sąsiedztwie: ${items.join('; ')}</li>`;
  if (nb === null && lu) return '<li class="muted"><span data-ico="clock"></span>Sprawdzam sąsiedztwo w ewidencji…</li>';
  return '';
}
function renderPickSide() {
  const p = state.parcel, lu = state.landuse;
  const sel = $('#pick-sel');
  if (!p) { sel.className = 'pick-sel empty'; sel.innerHTML = `${ICONS.cursor}Nie wybrano jeszcze działki`; $('#pick-facts').innerHTML = ''; $('#pick-run').disabled = true; return; }
  sel.className = 'pick-sel';
  sel.innerHTML = `<span class="ps-lbl">${ICONS.ok}Wybrana działka</span><div class="ps-row"><b>${esc(p.parcel)}</b><span>${p.area_ha.toLocaleString('pl-PL', { maximumFractionDigits: 2 })} ha</span></div>
    <small>obręb ${esc(p.region)} · gm. ${esc(p.commune)}</small>`;
  const cls = Object.keys(lu?.soil_classes || {});
  $('#pick-facts').innerHTML = `<ul class="facts">
    ${!lu ? '<li class="muted"><span data-ico="clock"></span>Sprawdzam użytek w ewidencji gruntów…</li>'
      : lu.is_agricultural === false ? `<li class="warn"><span data-ico="warn"></span>Prawdopodobnie nie jest to działka rolna – wynik będzie orientacyjny.</li>`
        : lu.is_agricultural === true ? `<li><span data-ico="check"></span>Działka rolna${lu.label ? ` – ${esc(lu.label)}` : ''}</li>` : ''}
    ${cls.length ? `<li><span data-ico="layers"></span>Klasa gleby: ${esc(lu.soil_class_text || cls.join(', '))}</li>` : ''}
    ${neighborhoodText(lu, state.neighbors)}</ul>`;
  fillIcons($('#pick-facts'));
  $('#pick-run').disabled = false;
}

async function setParcel(p) {
  state.parcel = p; state.landuse = null; state.neighbors = null;
  P.remember(p); showSaved(mapCtx, P.all(), p.id);
  clearAddress(mapCtx);
  showParcel(mapCtx, p, state.view === 'pick');
  renderPickSide();
  api.neighborhood(p.id).then(nb => { if (state.parcel === p) { state.neighbors = nb; renderPickSide(); } })
    .catch(() => { if (state.parcel === p) { state.neighbors = { sampled_points: 0 }; renderPickSide(); } });
  try {
    // land-use check + background download of all data (the analysis afterwards takes 1–3 s)
    const res = await api.prepare(p.id, state.date);
    if (state.parcel !== p) return;
    state.landuse = { ...res.landuse, message: res.message };
  } catch (e) { if (state.parcel === p) state.landuse = { is_agricultural: null, detail: e.message }; }
  renderPickSide();
}

async function pickByPoint(lat, lon) {
  showError('pick', '');
  const cached = P.atPoint(lat, lon); // remembered outline – no request to the cadastral service
  if (cached) { setParcel(cached); return; }
  $('#pick-sel').innerHTML = `${ICONS.clock}Szukam działki w ewidencji gruntów…`;
  try { await setParcel(await api.point(lat.toFixed(6), lon.toFixed(6))); } catch (e) { renderPickSide(); showError('pick', e.message); }
}

async function findParcels(q) {
  const hit = P.byQuery(q);
  if (hit) return [hit];
  return api.search(q);
}

function choiceList(box, list, onPick, label) {
  box.innerHTML = `<span class="hint">${esc(label)}</span>`;
  list.forEach((p) => {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'res-opt';
    b.innerHTML = p.label ? `${ICONS.pin}<span>${esc(p.label)}</span>` : `${ICONS.pin}<span><b>${esc(p.parcel)}</b> – obręb ${esc(p.region)}, gm. ${esc(p.commune)} (${p.area_ha.toFixed(2)} ha)</span>`;
    b.addEventListener('click', () => { box.innerHTML = ''; onPick(p); });
    box.appendChild(b);
  });
}

// start screen: number → analysis; an address typed instead of a number → map of that area
$('#home-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const q = $('#home-q').value.trim(); if (q.length < 3) return;
  showError('home', '');
  const box = $('#home-results'); box.innerHTML = '<span class="hint">Szukam działki w ewidencji gruntów…</span>';
  let list = null;
  try { list = await findParcels(q); } catch (e) { list = null; box.innerHTML = ''; if (!/^\d{6}_/.test(q)) { await addressSearch(q, true, true); return; } showError('home', e.message); return; }
  box.innerHTML = '';
  const go = async (p) => { state.parcel = null; await Promise.race([setParcel(p), new Promise(r => setTimeout(r, 50))]); runAnalysis('home'); };
  if (list.length === 1) go(list[0]);
  else choiceList(box, list, go, 'Znaleziono kilka działek – wybierz właściwą:');
});

async function addressSearch(q, fromHome = false, notParcel = false) {
  const box = $('#addr-results');
  if (fromHome) { setView('pick'); $('#addr-q').value = q; }
  box.innerHTML = '<span class="hint">Szukam adresu…</span>';
  showError('pick', '');
  try {
    const res = await api.geocode(q);
    box.innerHTML = '';
    toast(notParcel ? 'Nie znaleziono działki o takim numerze – pokazuję okolicę adresu. Kliknij swoje pole.' : 'Pokazuję okolicę adresu – kliknij swoje pole.');
    state.addr = res[0]; showAddress(mapCtx, res[0]);
    if (res.length > 1) {
      choiceList(box, res.slice(1, 5), (r) => showAddress(mapCtx, r), `Pokazano: ${res[0].label.split(',').slice(0, 3).join(',')}. Inne miejsca o tej nazwie:`);
      const x = document.createElement('button'); x.type = 'button'; x.className = 'addr-x'; x.setAttribute('aria-label', 'Zamknij listę'); x.textContent = '×';
      x.addEventListener('click', () => { box.innerHTML = ''; }); box.prepend(x);
    }
  } catch (e) { box.innerHTML = ''; showError('pick', e.message); }
}
$('#addr-banner').addEventListener('submit', (ev) => {
  ev.preventDefault();
  const q = $('#banner-addr').value.trim();
  if (q.length >= 3) addressSearch(q, true); else { setView('pick'); setTimeout(() => $('#addr-q').focus(), 50); }
});
$('#addr-form').addEventListener('submit', (ev) => { ev.preventDefault(); const q = $('#addr-q').value.trim(); if (q.length >= 3) addressSearch(q); });
$('#btn-gps').addEventListener('click', () => {
  if (!navigator.geolocation) { showError('pick', 'Przeglądarka nie udostępnia lokalizacji.'); return; }
  navigator.geolocation.getCurrentPosition((pos) => { mapCtx.map.setView([pos.coords.latitude, pos.coords.longitude], 16); pickByPoint(pos.coords.latitude, pos.coords.longitude); },
    () => showError('pick', 'Nie udało się pobrać lokalizacji – wpisz adres lub kliknij pole na mapie.'), { enableHighAccuracy: true, timeout: 10000 });
});
$('#pick-run').addEventListener('click', () => runAnalysis('pick'));

// result top bar: another parcel number, other crop, re-run
$('#tb-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const q = $('#tb-q').value.trim(); if (q.length < 3 || (state.parcel && (q === state.parcel.id))) { runAnalysis('res'); return; }
  try {
    const list = await findParcels(q);
    const go = (p) => { setParcel(p); runAnalysis('res'); };
    if (list.length === 1) go(list[0]);
    else { const box = document.createElement('div'); box.className = 'results'; choiceList(box, list, (p) => { $('#dlg').close(); go(p); }, 'Znaleziono kilka działek:'); $('#dlg-body').replaceChildren(box); $('#dlg').showModal(); }
  } catch (e) { showError('res', e.message); }
});
$('#tb-run').addEventListener('click', () => runAnalysis('res'));

/* ---------------- analysis ---------------- */
const STEPS = ['Pobieram granice działki (ULDK GUGiK)…', 'Analizuję 10 lat opadów i temperatur IMGW…', 'Sprawdzam radar Sentinel-1…',
  'Sprawdzam zdjęcia satelitarne Sentinel-2…', 'Liczę spływ wody z modelu terenu (NMT)…', 'Sprawdzam glebę (IUNG-PIB, SoilGrids, EGiB)…',
  'Liczę bilans wody FAO-56 dla uprawy…', 'Dobieram działania do pory roku…'];
function startProgress(where) {
  const p = $(`#${where}-progress`); if (!p) return () => {};
  p.classList.remove('hidden');
  p.innerHTML = '<b class="prog-msg"></b><div class="bar"><i></i></div><small>Wszystkie źródła sprawdzamy równolegle.</small>';
  const bar = p.querySelector('.bar i'); const msg = p.querySelector('.prog-msg'); let w = 5, k = 0;
  msg.textContent = STEPS[0]; bar.style.width = '5%';
  const t = setInterval(() => { w = Math.min(95, w + (95 - w) * 0.1); bar.style.width = `${w}%`; }, 300);
  const m = setInterval(() => { k = Math.min(k + 1, STEPS.length - 1); msg.textContent = STEPS[k]; }, 1100);
  return () => { clearInterval(t); clearInterval(m); bar.style.width = '100%'; setTimeout(() => p.classList.add('hidden'), 300); };
}

let running = false;
async function runAnalysis(where = 'res') {
  if (!state.parcel || running) return;
  if (!state.crop) { state.crop = DEFAULT_CROP; syncCrop(); toast(`Nie wybrano uprawy – przyjęto: ${cropName(DEFAULT_CROP)}. Możesz ją zmienić na górze.`); }
  running = true; showError(where, '');
  $$('#home-run, #pick-run, #tb-run').forEach(b => { b.disabled = true; });
  const stop = startProgress(where);
  try {
    const rep = await api.analyze({ parcel_id: state.parcel.id, crop: state.crop, date: state.date, compaction: state.compaction });
    stop(); showReport(rep);
  } catch (e) { stop(); showError(where, e.message); if (FIELD) renderFieldError(e.message); } finally {
    running = false;
    $$('#home-run, #tb-run').forEach(b => { b.disabled = false; });
    $('#pick-run').disabled = !state.parcel;
  }
}

/* ---------------- result screen ---------------- */
const doneKey = () => `hydroplon.done.${state.report?.parcel?.id}`;
const isDone = (m) => load(doneKey(), []).includes(m.title);
function toggleDone(m) {
  const s = new Set(load(doneKey(), [])); if (s.has(m.title)) s.delete(m.title); else s.add(m.title); store(doneKey(), [...s]);
}

function showReport(rep) {
  state.report = rep; state.detailsFor = null;
  state.parcel = { ...rep.parcel }; state.crop = rep.crop.id; state.compaction = rep.step1_assessment?.soil?.compaction?.level || 'none';
  P.remember(rep.parcel); showSaved(mapCtx, P.all(), rep.parcel.id);
  syncCrop();
  $('#tb-q').value = `${rep.parcel.region} ${rep.parcel.parcel}`;
  const cls = Object.keys(rep.step1_assessment?.soil?.bonitation?.classes || rep.landuse?.soil_classes || {});
  $('#res-parcel-chip').textContent = `Działka ${rep.parcel.parcel} • ${rep.parcel.area_ha.toLocaleString('pl-PL', { maximumFractionDigits: 2 })} ha${cls.length ? ` • Klasa ${cls.join(' / ')}` : ''}`;
  renderState($('#card-state'), rep);
  renderRetain($('#card-retain'), rep, { onOpen: (list, i) => openFlash(list, i), isDone });
  renderIrrigation($('#card-irr'), rep);
  renderMore($('#card-more'), rep);
  clearAddress(mapCtx);
  showParcel(mapCtx, rep.parcel, false);
  showAnalysis(mapCtx, rep);
  if (FIELD) renderField(rep);
  setView(FIELD ? 'field' : state.view === 'details' ? 'details' : 'result', !FIELD && !['result', 'details'].includes(state.view));
  if (!FIELD) history.replaceState({ view: state.view }, '', resultUrl(state.view));
}

/* ---------------- flashcards ---------------- */
const fc = { list: [], i: 0 };
function openFlash(list, i) {
  fc.list = list; fc.i = i;
  drawFlash();
  $('#fc').classList.remove('hidden');
  document.body.classList.add('no-scroll');
  $('#fc-close').focus();
}
function closeFlash() { $('#fc').classList.add('hidden'); document.body.classList.remove('no-scroll'); }
function drawFlash() {
  const m = fc.list[fc.i]; if (!m) return;
  const card = $('#fc-card');
  card.classList.remove('flipped');
  card.innerHTML = flashcard(m, { done: isDone(m), field: FIELD });
  $('#fc-count').textContent = `${fc.i + 1}/${fc.list.length}`;
  $('#fc-prev').disabled = fc.i === 0; $('#fc-next').disabled = fc.i === fc.list.length - 1;
  card.querySelectorAll('[data-flip]').forEach(b => b.addEventListener('click', () => card.classList.toggle('flipped')));
  card.querySelector('[data-done]')?.addEventListener('click', () => { toggleDone(m); drawFlash(); refreshLists(); });
  card.querySelector('[data-map]')?.addEventListener('click', (e) => { closeFlash(); if (!focusFeature(mapCtx, e.currentTarget.dataset.map)) toast('Brak tego elementu na mapie działki.'); });
}
function refreshLists() {
  if (!state.report) return;
  if (FIELD) renderFieldMeasures(state.report);
  else renderRetain($('#card-retain'), state.report, { onOpen: (list, i) => openFlash(list, i), isDone });
}
$('#fc-close').addEventListener('click', closeFlash);
$('#fc').addEventListener('click', (e) => { if (e.target.id === 'fc') closeFlash(); });
$('#fc-prev').addEventListener('click', () => { if (fc.i > 0) { fc.i--; drawFlash(); } });
$('#fc-next').addEventListener('click', () => { if (fc.i < fc.list.length - 1) { fc.i++; drawFlash(); } });
document.addEventListener('keydown', (e) => {
  if ($('#fc').classList.contains('hidden')) return;
  if (e.key === 'Escape') closeFlash(); else if (e.key === 'ArrowRight') $('#fc-next').click(); else if (e.key === 'ArrowLeft') $('#fc-prev').click();
});
let touchX = null; // swipe between flashcards on a phone
$('#fc-card').addEventListener('touchstart', (e) => { touchX = e.touches[0].clientX; }, { passive: true });
$('#fc-card').addEventListener('touchend', (e) => {
  if (touchX === null) return; const dx = e.changedTouches[0].clientX - touchX; touchX = null;
  if (dx < -60) $('#fc-next').click(); else if (dx > 60) $('#fc-prev').click();
});

/* ---------------- detailed analysis ("Raport") ---------------- */
function renderDetailsView() {
  const rep = state.report; if (!rep || state.detailsFor === rep.id) return;
  state.detailsFor = rep.id;
  $('#det-h').textContent = `Analiza szczegółowa • Działka ${rep.parcel.parcel}`;
  renderDetails($('#det-grid'), $('#det-meta'), rep);
  renderReport($('#report'), rep, { focus: (k) => { setView('result'); setTimeout(() => focusFeature(mapCtx, k), 300); }, toast, bindObservations });
}

async function bindObservations(el, rep) {
  const pid = rep.parcel.id; const list = el.querySelector('#obs-list');
  if (!list) return;
  const refresh = async () => {
    try {
      const obs = await api.observations(pid);
      list.innerHTML = obs.length ? `Zapisane pomiary (${obs.length}): ` + obs.slice(-8).map(o => `${esc(o.date)}: ${esc(o.value)} ${o.type === 'irrigation' ? 'mm nawadniania' : o.type === 'rainfall_mm' ? 'mm opadu' : '% obj.'}`).join(' · ') + ' <button class="link" id="obs-clear" type="button">usuń wszystkie</button>' : 'Brak zapisanych pomiarów dla tej działki.';
      list.querySelector('#obs-clear')?.addEventListener('click', async () => { await api.clearObservations(pid); refresh(); });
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
  el.querySelector('#obs-rerun')?.addEventListener('click', () => { state.view = 'result'; runAnalysis('res'); });
  refresh();
}

/* ---------------- actions ---------------- */
function fieldUrl(rep) {
  const u = new URL(location.pathname, location.origin);
  // api/parcel/crop/… also let the HydroPlon Flutter app read the same code
  Object.entries({ tryb: 'pole', api: location.origin, parcel: rep.parcel.id, crop: rep.crop.id,
    ...(isToday(rep.analysis_date) ? {} : { date: rep.analysis_date }),
    crop_name: rep.crop.name, region: rep.parcel.region || rep.parcel.commune, area_ha: rep.parcel.area_ha,
    ...(rep.crop.planting_date ? { planting_date: rep.crop.planting_date } : {}) }).forEach(([k, v]) => u.searchParams.set(k, v));
  u.hash = `k=${api.key()}`; // anonymous measurement key – the fragment is never sent to the server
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
  $('#dlg-body').innerHTML = `<div class="qr-dlg"><h2>Otwórz w telefonie</h2>
      <p>Zeskanuj aparatem telefonu – otworzy się <b>Tryb Polowy</b> tej działki, bez instalacji i logowania: mapa z Twoją pozycją GPS, spływ wody i 3 najważniejsze działania z fiszkami.</p>
      <div class="qr-box">${qrSvg}</div>
      <p class="hint">Działka ${esc(rep.parcel.id)} · ${esc(rep.crop.name)}. Kod zawiera anonimowy klucz Twoich pomiarów – pomiary wpisane w polu trafią do tej samej działki. Nie udostępniaj go obcym.</p>
      ${local ? `<p class="note warn">${ICONS.warn}<span>Ten kod zawiera adres <b>${esc(location.origin)}</b>, z którym telefon się nie połączy. Uruchom serwer poleceniem <code>.\\run.ps1 -Lan</code>, otwórz stronę pod adresem komputera w sieci Wi-Fi i wygeneruj kod ponownie.</span></p>` : ''}
      <p><a class="link" href="${esc(url)}" target="_blank" rel="noopener">Otwórz Tryb Polowy na tym urządzeniu</a></p></div>`;
  $('#dlg').showModal();
}
function onAction(act) {
  const rep = state.report; if (!rep) return;
  if (act === 'details') setView('details');
  else if (act === 'qr') showQr(rep);
  else if (act === 'print') { if (state.view !== 'details') setView('details'); setTimeout(() => window.print(), 300); }
  else if (act === 'obs') document.getElementById('obs-form')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  else if (act === 'json') {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(rep, null, 1)], { type: 'application/json' }));
    a.download = `hydroplon_${rep.parcel.id.replace(/[^\w.-]/g, '_')}_${rep.analysis_date}.json`;
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }
}
window.addEventListener('beforeprint', () => { if (state.report && state.view !== 'details') { state.view = 'details'; document.body.dataset.view = 'details'; renderDetailsView(); } });

// a link or QR code carries the inputs of the analysis – it is simply computed again (data are cached)
function openFromUrl(pid, crop, date, view) {
  state.parcel = { id: pid }; state.crop = crop || DEFAULT_CROP; state.date = date || null; state.view = view;
  DATE_INPUTS.forEach(o => { $(o).value = state.date || iso(new Date()); });
  if (FIELD) $('#v-field').innerHTML = '<div class="fm-card"><h2>Wczytuję działkę…</h2><div class="progress" id="field-progress"></div></div>';
  if (FIELD) document.body.dataset.view = 'field';
  runAnalysis(FIELD ? 'field' : 'res');
}

/* ---------------- field mode (phone, opened from the QR code) ---------------- */
function renderFieldError(msg) {
  document.body.dataset.view = 'field';
  $('#v-field').innerHTML = `<div class="fm-card"><h2>Nie udało się otworzyć działki</h2><p>${esc(msg)}</p><p>Wygeneruj kod QR ponownie na komputerze.</p></div>`;
}
function daysWithoutRain(rep) {
  const ch = rep.chart || {}; const ia = ch.analysis_index; const pr = ch.precip;
  if (!Array.isArray(pr) || ia === undefined) return null;
  let n = 0; for (let i = ia; i >= 0 && (pr[i] ?? 0) < 1; i--) n++;
  return n;
}
function renderFieldMeasures(rep) {
  const box = $('#fm-measures'); if (!box) return;
  const { top, rest, all } = allMeasures(rep);
  const row = (m, i) => `<button type="button" class="fm-m${isDone(m) ? ' done' : ''}" data-m="${i}"><span class="m-ico">${measureIcon(m.title)}</span>
    <span class="m-body"><b>${esc(m.short || m.title)}</b>${m.timing ? `<span class="tag ${m.timing.now ? 'tag-now' : 'tag-later'}">${esc(m.timing.label)}</span>` : ''}</span>
    <span class="m-go">${isDone(m) ? ICONS.check : ICONS.chevR}</span></button>`;
  box.innerHTML = `${top.map(row).join('')}
    ${rest.length ? `<details class="fm-rest"><summary>Pozostałe sposoby (${rest.length})${ICONS.chev}</summary>${rest.map((m, i) => row(m, top.length + i)).join('')}</details>` : ''}`;
  box.querySelectorAll('[data-m]').forEach(b => b.addEventListener('click', () => openFlash(all, Number(b.dataset.m))));
}
function renderField(rep) {
  const rk = riskOf(rep);
  const d = rep.step1_assessment?.diagnosis || {};
  const dry = daysWithoutRain(rep);
  const se = rep.step2_recommendations?.season;
  $('#v-field').innerHTML = `
    <header class="fm-head"><a class="fm-brand" href="./" data-home>${ICONS.drop}HydroPlon – Tryb Polowy</a>
      <div class="fm-sub">Działka ${esc(rep.parcel.parcel)} • ${esc(cropName(rep.crop.id))}</div>
      <span class="fm-badge">${ICONS.check}Zapisano z QR</span></header>
    <section class="fm-risk ${rk.cls}">${ICONS[rk.cls === 'r-low' ? 'ok' : 'warn']}<div><small>Ryzyko suszy:</small><b>${esc(rk.field)}${d.score !== undefined && d.score !== null ? ` (${d.score}/100)` : ''}</b>
      <span>${dry !== null && dry >= 3 ? `Brak opadu od ${dry} dni` : esc((d.causes || [])[0] || '')}</span></div></section>
    <section class="fm-card"><h2>Co zrobić na tym polu</h2>${se ? `<p class="small muted">${esc(se.month_name)} · ${esc(se.period)} – dotknij, aby zobaczyć fiszkę</p>` : ''}<div id="fm-measures"></div></section>
    <section class="fm-mapwrap"><div class="map-card" id="field-map-slot">
      <div class="map-chip chip-tl">Spływ wody</div>
      <button type="button" class="map-chip chip-br fm-full" id="fm-full">${ICONS.expand}<span>Pełny ekran</span></button>
      <button type="button" class="map-round chip-gps" id="fm-gps" aria-pressed="false" title="Moja pozycja" aria-label="Moja pozycja">${ICONS.gps}</button></div></section>
    <section class="fm-card fm-plan" id="fm-plan-card"><details class="c-irr" id="fm-irr" open></details>
      <details class="fm-obs"><summary>Dodaj pomiar z czujnika wilgotności${ICONS.chev}</summary>
        <form id="fs-obs"><label for="fs-val">Wilgotność gleby (% obj.)</label>
          <div class="row"><input id="fs-val" type="number" inputmode="decimal" min="0" max="100" step="0.1" required><button class="btn btn-primary" type="submit">Zapisz</button></div></form></details></section>
    <nav class="fm-bottom"><button type="button" class="btn btn-ghost" id="fm-plan">Plan podlewania</button>
      <button type="button" class="btn btn-primary" data-act="print">${ICONS.download}Raport PDF</button></nav>`;
  renderFieldMeasures(rep);
  moveMap(mapCtx, $('#field-map-slot'));
  setMapView(mapCtx, 'water');
  const gps = $('#fm-gps');
  const setGps = (on, silent = false) => {
    gps.setAttribute('aria-pressed', String(on));
    trackPosition(mapCtx, on, (coords, err) => { if (err) { if (!silent) toast(err); trackPosition(mapCtx, false); gps.setAttribute('aria-pressed', 'false'); } });
  };
  gps.addEventListener('click', () => setGps(gps.getAttribute('aria-pressed') !== 'true'));
  setGps(true, true); // start quietly – a refused permission shows no error
  $('#fm-full').addEventListener('click', () => {
    const slot = $('#field-map-slot'); const on = !slot.classList.contains('fs');
    slot.classList.toggle('fs', on); document.body.classList.toggle('no-scroll', on);
    $('#fm-full span').textContent = on ? 'Zamknij' : 'Pełny ekran';
    setTimeout(() => { mapCtx.map.invalidateSize(); refitParcel(mapCtx, 18); }, 60);
  });
  // irrigation plan in place of the former soil compaction choice; the bottom button jumps to it
  renderIrrigation($('#fm-irr'), rep);
  $('#fm-plan').addEventListener('click', () => {
    $('#fm-irr').open = true;
    $('#fm-plan-card').scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  $('#fs-obs').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    try {
      await api.addObservations(rep.parcel.id, [{ date: iso(new Date()), type: 'soil_moisture_pct', value: parseFloat($('#fs-val').value) }]);
      ev.target.reset(); toast('Zapisano pomiar – uwzględnimy go przy kolejnej analizie.');
    } catch (e) { toast(e.message); }
  });
}

/* ---------------- start ---------------- */
const pid = params.get('dzialka') || params.get('parcel');
const okDate = (d) => (d && /^\d{4}-\d{2}-\d{2}$/.test(d) ? d : null);
if (FIELD) document.body.classList.add('field-mode');
if (pid && pid.length <= 120) openFromUrl(pid, params.get('uprawa') || params.get('crop'), okDate(params.get('data') || params.get('date')), params.get('widok') === 'raport' ? 'details' : 'result');
else if (FIELD) renderFieldError('Brak numeru działki w adresie.');
else if (params.has('mapa')) setView('pick', false);
else setView('home', false);

if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
