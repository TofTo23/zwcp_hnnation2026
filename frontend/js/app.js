import { api } from './api.js';
import { createMap, refitParcel, showParcel, showAnalysis, setAnalysisVisible, focusFeature } from './map.js';
import { renderReport } from './report.js';
import { renderBubbles } from './advice.js';
import { renderAdvice, renderInsights } from './simple.js';
import { ICONS, cropIcon, groupClass } from './icons.js';

/* global Chart */
if (window.Chart) Chart.defaults.animation = false; // reliable printing, faster on phones

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const state = { parcel: null, landuse: null, crop: null, report: null, reportRendered: false };
const STORE = 'hydroplon.reports';

function store(key, val) { try { localStorage.setItem(key, JSON.stringify(val)); } catch { /* private mode */ } }
function load(key, def) { try { return JSON.parse(localStorage.getItem(key)) ?? def; } catch { return def; } }

const mapCtx = createMap($('#map'), async (ll) => {
  if (mapCtx.map.getZoom() < 13) { mapCtx.map.setView(ll, 16); toast('Przybliżono mapę – kliknij teraz w swoją działkę.'); return; }
  await pickByPoint(ll.lat, ll.lng);
});

function toast(msg) {
  const d = document.createElement('div'); d.textContent = msg; d.className = 'toast';
  document.body.appendChild(d); setTimeout(() => d.remove(), 3500);
}
function showError(msg) { const e = $('#error'); e.textContent = msg; e.classList.toggle('hidden', !msg); }

// Soil valuation class from EGiB (POST /api/prepare -> landuse.soil_classes), e.g. "RIVb – średnia retencja"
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
    ${lu && lu.source ? `<p class="pc-src">Źródło: ${esc(lu.source)} · ${esc(p.id)}</p>` : ''}`;
}

async function setParcel(p) {
  state.parcel = p; state.landuse = null; showError('');
  showParcel(mapCtx, p);
  $('#search-results').innerHTML = '';
  const c = $('#parcel-card'); c.classList.remove('hidden');
  c.innerHTML = parcelCard(p, null, true);
  $('#q').value = p.id; updateButton();
  try {
    // land-use check + background download of today's data (makes the analysis ~10x faster)
    const res = await api.prepare(p.id, $('#adate').value || null);
    if (state.parcel !== p) return;
    state.landuse = { ...res.landuse, message: res.message };
  } catch (e) {
    state.landuse = { is_agricultural: null, detail: e.message };
  }
  c.innerHTML = parcelCard(p, state.landuse, false);
  updateButton();
  // go straight to the advice – no extra click needed
  if (state.crop) runAnalysis();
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

// Fallback when /api/crops is unreachable – same ids and groups as backend/app/analysis/crops.py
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
// chip label = name without the examples in brackets (full name stays in the tooltip and the hint line)
let selectCrop = () => {};
const shortName = (n) => n.replace(/\s*\(.*\)\s*$/, '');

(async () => {
  let crops;
  try {
    crops = await api.crops();
  } catch (e) {
    crops = DEFAULT_CROPS;
  }
  // Crop picker: one dropdown, options grouped by crop type with an icon and group colour
  const grid = $('#crop-grid');
  if (!state.crop && crops.length > 0) state.crop = (crops.find(c => c.id === 'ziemniak') || crops[0]).id;
  const groups = [];
  crops.forEach(c => {
    const g = c.group || 'Inne';
    let grp = groups.find(x => x.name === g);
    if (!grp) { grp = { name: g, items: [] }; groups.push(grp); }
    grp.items.push(c);
  });
  const label = (c) => `<span class="ci ${groupClass(c.group)}">${cropIcon(c.id)}</span><span class="dd-name">${esc(shortName(c.name))}</span>`;
  grid.innerHTML = `<details class="dd" id="crop-dd">
      <summary aria-label="Wybierz uprawę"><span class="dd-sel"></span><span class="dd-chev">${ICONS.chev}</span></summary>
      <div class="dd-list" role="listbox" aria-label="Uprawa">${groups.map(g => `
        <div class="${groupClass(g.name)}" role="group" aria-label="${esc(g.name)}"><div class="dd-g">${esc(g.name)}</div>
        ${g.items.map(c => `<button type="button" class="opt" role="option" data-id="${esc(c.id)}" title="${esc(c.name)}">${label(c)}</button>`).join('')}</div>`).join('')}
      </div></details>`;
  const dd = grid.querySelector('#crop-dd');
  selectCrop = (id, rerun = false) => {
    const c = crops.find(x => x.id === id); if (!c) return;
    state.crop = id;
    dd.querySelector('.dd-sel').innerHTML = label(c);
    dd.querySelectorAll('.opt').forEach(o => { const on = o.dataset.id === id; o.classList.toggle('on', on); o.setAttribute('aria-selected', String(on)); });
    $('#crop-hint').textContent = `Wybrano: ${c.name}`;
    updateButton();
    if (rerun && state.parcel) runAnalysis();
  };
  dd.querySelectorAll('.opt').forEach(o => o.addEventListener('click', () => { const changed = o.dataset.id !== state.crop; dd.open = false; selectCrop(o.dataset.id, changed); }));
  document.addEventListener('click', (e) => { if (dd.open && !dd.contains(e.target)) dd.open = false; });
  selectCrop(state.crop);
})();

const today = new Date(); const iso = (d) => d.toISOString().slice(0, 10);
$('#adate').max = iso(today); $('#adate').min = iso(new Date(today.getFullYear() - 10, 0, 1));
$('#planting').max = iso(today);
$('#btn-today').addEventListener('click', () => { $('#adate').value = ''; prefetchForDate(); });
// changing the analysis date starts background download for that date (analysis then takes ~2-3 s)
function prefetchForDate() { if (state.parcel) api.prepare(state.parcel.id, $('#adate').value || null).catch(() => {}); }
$('#adate').addEventListener('change', prefetchForDate);

function updateButton() {
  const ok = state.parcel && state.crop;
  $('#btn-analyze').disabled = !ok;
}

function startProgress() {
  const p = $('#progress'); p.classList.remove('hidden');
  p.innerHTML = '<b>Sprawdzam wodę w glebie, pogodę i zdjęcia satelitarne…</b><div class="bar"><i></i></div>';
  const bar = p.querySelector('.bar i'); let w = 5; bar.style.width = '5%';
  const t = setInterval(() => { w = Math.min(95, w + (95 - w) * 0.08); bar.style.width = `${w}%`; }, 400);
  return () => { clearInterval(t); bar.style.width = '100%'; setTimeout(() => p.classList.add('hidden'), 400); };
}

async function runAnalysis() {
  if (!state.parcel || !state.crop) return;
  showError('');
  $('#btn-analyze').disabled = true;
  const stop = startProgress();
  try {
    const body = { parcel_id: state.parcel.id, crop: state.crop, date: $('#adate').value || null, planting_date: $('#planting').value || null, compaction: $('#compaction')?.value || 'none' };
    const rep = await api.analyze(body);
    stop(); showReport(rep);
    const saved = load(STORE, []).filter(x => x.id !== rep.id);
    saved.unshift({ id: rep.id, parcel: rep.parcel.id, crop: rep.crop.name, date: rep.analysis_date, headline: rep.advice?.headline });
    store(STORE, saved.slice(0, 30));
  } catch (e) { stop(); showError(e.message); } finally { updateButton(); }
}
$('#btn-analyze').addEventListener('click', runAnalysis);

function renderAdvanced() {
  if (state.reportRendered || !state.report) return;
  renderReport($('#report'), state.report, { focus: (k) => focusFeature(mapCtx, k), toast, bindObservations });
  state.reportRendered = true;
}

function makeQrSvg(text) {
  try {
    const qr = window.qrcode(0, 'M');
    window.qrcode.stringToBytes = window.qrcode.stringToBytesFuncs['UTF-8'];
    qr.addData(text, 'Byte');
    qr.make();
    return qr.createSvgTag({ cellSize: 4, margin: 4, scalable: true, alt: 'Kod QR konfiguracji działki' });
  } catch (e) {
    return '<p class="hint">Nie udało się wygenerować kodu QR.</p>';
  }
}

function toggleFieldMode(force) {
  const on = force === undefined ? !document.body.classList.contains('field-mode') : Boolean(force);
  document.body.classList.toggle('field-mode', on);
  if (on && state.report) {
    setAnalysisVisible(mapCtx, true);
    toast('Włączono Tryb Polowy (wysoki kontrast + warstwy spływu NMT).');
  }
  const btn = document.getElementById('btn-field-mode');
  if (btn) btn.textContent = on ? 'Wyjdź z Trybu Polowego' : 'Tryb Polowy';
}

function showReport(rep) {
  state.report = rep; state.reportRendered = false;
  const res = $('#result'); res.classList.remove('hidden');
  renderAdvice(res, rep, {
    onShowMapLayers: () => {
      setAnalysisVisible(mapCtx, true);
      focusFeature(mapCtx, 'depression');
      toast('Włączono warstwy 2D z NMT: zagłębienia retencyjne i linie spływu.');
    },
    onExportJson: () => {
      const blob = new Blob([JSON.stringify(rep, null, 2)], { type: 'application/json' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `hydroplon_${(rep.parcel?.id || 'dzialka').replace(/[^a-zA-Z0-9_-]/g, '_')}_${rep.analysis_date || 'raport'}.json`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    },
    onFieldMode: () => toggleFieldMode(),
  });
  renderBubbles($('#bubbles'), rep);
  renderInsights($('#insights'), rep);
  res.querySelector('#btn-print-simple')?.addEventListener('click', () => { openAdvanced(); setTimeout(() => window.print(), 150); });
  res.querySelector('#btn-mobile-qr')?.addEventListener('click', () => {
    const pwaUrl = `${window.location.origin}/?report=${encodeURIComponent(rep.id)}&field=1`;
    const flutterConfig = {
      api: window.location.origin,
      parcel: rep.parcel.id,
      crop: rep.crop.id,
      crop_name: rep.crop.name,
      region: rep.parcel.region || rep.parcel.commune,
      area_ha: rep.parcel.area_ha
    };
    if (rep.crop.planting_date) flutterConfig.planting_date = rep.crop.planting_date;
    const pwaQr = makeQrSvg(pwaUrl);
    const flutterQr = makeQrSvg(JSON.stringify(flutterConfig));
    const local = ['localhost', '127.0.0.1', '::1', '[::1]'].includes(window.location.hostname);
    const lanHint = local ? `<p class="tip" style="text-align:left;margin-top:1rem">Ten kod zawiera adres <b>${esc(window.location.origin)}</b> – telefon nie połączy się z nim. Uruchom serwer poleceniem <code>.\\run.ps1 -Lan</code> i otwórz stronę pod adresem komputera w sieci Wi-Fi (wypisanym w konsoli), a potem wygeneruj kod ponownie.</p>` : '';
    const dlg = $('#dlg');
    $('#dlg-body').innerHTML = `
      <div style="text-align:center;padding:0.5rem 0;">
        <h2 style="font-size:1.25rem;margin-bottom:0.4rem">Zabierz raport w pole (Kod QR)</h2>
        <p class="hint" style="margin-bottom:0.9rem">Zeskanuj aparatem w telefonie – bez logowania i bez instalacji.</p>
        <div class="qr-mode-tabs" style="display:inline-flex;gap:6px;background:#f1f5f9;padding:4px;border-radius:10px;margin-bottom:1rem;">
          <button type="button" class="hp-btn small" id="qr-tab-pwa">Tryb Polowy (PWA)</button>
          <button type="button" class="hp-btn ghost small" id="qr-tab-flutter">Aplikacja Flutter</button>
        </div>
        <div>
          <div style="display:inline-block;padding:12px;background:#fff;border:1px solid #cbd5e1;border-radius:16px;box-shadow:0 4px 12px rgba(0,0,0,0.06)">
            <div class="qr-box" id="qr-svg-slot" style="width:220px;height:220px">${pwaQr}</div>
          </div>
        </div>
        <div style="margin-top:1rem;background:#f5f7f5;padding:0.9rem;border-radius:12px;font-size:0.85rem;text-align:left;border:1px solid #e4e9e5;">
          <div><b>Działka:</b> ${esc(rep.parcel.id)} (${esc(rep.parcel.region || rep.parcel.commune)})</div>
          <div><b>Uprawa:</b> ${esc(rep.crop.name)} · ${rep.parcel.area_ha} ha</div>
          ${rep.crop.planting_date ? `<div><b>Data siewu:</b> ${esc(rep.crop.planting_date)}</div>` : ''}
          <div id="qr-mode-desc" style="margin-top:0.4rem;color:#475569;font-size:0.8rem">Otwiera Tryb Polowy (wysoki kontrast, mapa spływu NMT i checklista retencyjna) bezpośrednio w przeglądarce telefonu.</div>
        </div>
        ${lanHint}
      </div>
    `;
    const slot = $('#qr-svg-slot');
    const desc = $('#qr-mode-desc');
    const tPwa = $('#qr-tab-pwa');
    const tFlu = $('#qr-tab-flutter');
    tPwa?.addEventListener('click', () => {
      slot.innerHTML = pwaQr;
      desc.textContent = 'Otwiera Tryb Polowy (wysoki kontrast, mapa spływu NMT i checklista retencyjna) bezpośrednio w przeglądarce telefonu.';
      tPwa.classList.remove('ghost'); tFlu.classList.add('ghost');
    });
    tFlu?.addEventListener('click', () => {
      slot.innerHTML = flutterQr;
      desc.textContent = 'Konfiguracja JSON dla natywnej aplikacji mobilnej HydroPlon (Flutter) – skanuj wewnątrz aplikacji.';
      tFlu.classList.remove('ghost'); tPwa.classList.add('ghost');
    });
    dlg.showModal();
  });
  showAnalysis(mapCtx, rep);
  const adv = $('#advanced'); adv.classList.remove('hidden');
  if (adv.open) { renderAdvanced(); setAnalysisVisible(mapCtx, true); } else { $('#report').innerHTML = ''; setAnalysisVisible(mapCtx, document.body.classList.contains('field-mode')); }
  
  // Enable header navigation tabs
  const tabRes = document.getElementById('tab-result');
  if (tabRes) tabRes.disabled = false;
  const tabRep = document.getElementById('tab-report');
  if (tabRep) tabRep.disabled = false;
  window.hpView?.('result');
  refitParcel(mapCtx);
  const qs = new URLSearchParams(location.search);
  const suffix = (qs.get('field') === '1' || document.body.classList.contains('field-mode')) ? '&field=1' : '';
  history.replaceState(null, '', `?report=${rep.id}${suffix}`);
}

function openAdvanced() { const adv = $('#advanced'); if (!adv.open) adv.open = true; renderAdvanced(); }
$('#advanced').addEventListener('toggle', () => {
  const open = $('#advanced').open;
  if (open) renderAdvanced();
  setAnalysisVisible(mapCtx, open);
});
window.addEventListener('beforeprint', openAdvanced);

async function bindObservations(el, rep) {
  const pid = rep.parcel.id; const list = el.querySelector('#obs-list');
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
  el.querySelector('#obs-rerun').addEventListener('click', () => { window.scrollTo({ top: 0, behavior: 'smooth' }); runAnalysis(); });
  refresh();
}

$('#btn-saved').addEventListener('click', () => {
  const local = load(STORE, []);
  const body = $('#dlg-body');
  body.innerHTML = '<h2>Zapisane analizy</h2>' + (local.length ? `<table><thead><tr><th>Data</th><th>Działka</th><th>Uprawa</th><th>Zalecenie</th><th></th></tr></thead><tbody>${local.map(r => `<tr><td>${esc(r.date)}</td><td>${esc(r.parcel)}</td><td>${esc(r.crop)}</td><td>${esc(r.headline || '')}</td><td><button class="link" data-id="${esc(r.id)}">otwórz</button></td></tr>`).join('')}</tbody></table>` : '<p>Nie masz jeszcze zapisanych analiz na tym urządzeniu.</p>');
  body.querySelectorAll('[data-id]').forEach(b => b.addEventListener('click', async () => { $('#dlg').close(); await openReport(b.dataset.id); }));
  $('#dlg').showModal();
});
$('#btn-help').addEventListener('click', () => { $('#dlg-body').innerHTML = $('#tpl-help').innerHTML; $('#dlg').showModal(); });

async function openReport(id) {
  try {
    const rep = await api.report(id);
    state.parcel = { ...rep.parcel }; state.landuse = rep.landuse || null;
    showParcel(mapCtx, rep.parcel);
    const c = $('#parcel-card'); c.classList.remove('hidden'); c.innerHTML = parcelCard(rep.parcel, state.landuse, false);
    $('#q').value = rep.parcel.id;
    state.crop = rep.crop.id;
    const comp = $('#compaction'); if (comp) comp.value = rep.step1_assessment?.soil?.compaction?.level || 'none';
    selectCrop(rep.crop.id);
    updateButton();
    showReport(rep);
  } catch (e) { showError('Nie udało się otworzyć zapisanej analizy: ' + e.message); }
}

const qsInit = new URLSearchParams(location.search);
if (qsInit.get('field') === '1') toggleFieldMode(true);
const rid = qsInit.get('report');
if (rid && /^[a-f0-9]{6,32}$/.test(rid)) openReport(rid);

if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});

// re-fit the parcel when the user switches views (panels change sides)
document.addEventListener('hp:view', () => refitParcel(mapCtx));
