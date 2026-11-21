import { wateringTools } from './watering.js';
import { renderTerrain3D } from './terrain3d.js';
import { api } from './api.js';
import { createMap, showParcel, showAnalysis, setAnalysisVisible, focusFeature } from './map.js';
import { renderReport } from './report.js';
import { renderAdvice } from './advice.js';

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
function soilClassLine(lu) {
  const cls = Object.keys(lu?.soil_classes || {});
  if (!cls.length) return '';
  const many = cls.length > 1;
  return `<div class="small-note" style="margin-top:.35rem"><b>Klas${many ? 'y' : 'a'} bonitacyjn${many ? 'e' : 'a'} (EGiB):</b> ${esc(lu.soil_class_text || cls.join(', '))}</div>`;
}

function parcelCard(p, lu, checking) {
  const badge = checking ? '<span class="badge wait">sprawdzam w ewidencji gruntów…</span>'
    : !lu ? '' : lu.is_agricultural === true ? `<span class="badge ok">✓ działka rolna – ${esc(lu.label || '')}</span>`
      : lu.is_agricultural === false ? `<span class="badge warn">⚠ prawdopodobnie nie jest to działka rolna</span>`
        : '<span class="badge warn">? nie udało się potwierdzić użytku</span>';
  return `<div class="pc-head"><b>Działka ${esc(p.parcel)}</b> · ${esc(p.region)}, gm. ${esc(p.commune)} · ${p.area_ha.toLocaleString('pl-PL', { maximumFractionDigits: 2 })} ha</div>
    <div>${badge}</div>
    ${soilClassLine(lu)}
    ${lu && lu.is_agricultural === false ? `<p class="tip" style="margin:.5rem 0 0">${esc(lu.detail)}. Analizę można wykonać – wynik będzie orientacyjny.</p>` : ''}
    ${lu && lu.source ? `<div class="small-note">źródło: ${esc(lu.source)} · id: ${esc(p.id)}</div>` : ''}`;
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
const shortName = (n) => n.replace(/\s*\(.*\)\s*$/, '');

(async () => {
  let crops;
  try {
    crops = await api.crops();
  } catch (e) {
    crops = DEFAULT_CROPS;
  }
  const grid = $('#crop-grid');
  const hint = $('#crop-hint');
  grid.innerHTML = '';
  // Default to the potato (main irrigated field crop) to keep the flow at 2 clicks
  if (!state.crop && crops.length > 0) {
    state.crop = (crops.find(c => c.id === 'ziemniak') || crops[0]).id;
  }
  const showHint = (c) => { if (hint) hint.textContent = c ? `Wybrano: ${c.name}` : ''; };
  const groups = [];
  crops.forEach(c => {
    const g = c.group || 'Inne';
    let grp = groups.find(x => x.name === g);
    if (!grp) { grp = { name: g, items: [] }; groups.push(grp); }
    grp.items.push(c);
  });
  groups.forEach(grp => {
    const box = document.createElement('div');
    box.className = 'crop-group';
    box.setAttribute('role', 'group');
    box.setAttribute('aria-label', grp.name);
    const title = document.createElement('div');
    title.className = 'crop-group-title';
    title.textContent = grp.name;
    const chips = document.createElement('div');
    chips.className = 'crop-chips';
    grp.items.forEach(c => {
      const b = document.createElement('button');
      b.type = 'button';
      b.setAttribute('role', 'radio');
      b.setAttribute('aria-checked', state.crop === c.id ? 'true' : 'false');
      b.setAttribute('aria-label', c.name);
      b.title = c.name;
      b.textContent = shortName(c.name);
      b.dataset.id = c.id;
      b.addEventListener('click', () => {
        grid.querySelectorAll('button').forEach(x => x.setAttribute('aria-checked', 'false'));
        b.setAttribute('aria-checked', 'true');
        state.crop = c.id;
        showHint(c);
        updateButton();
      });
      chips.appendChild(b);
    });
    box.append(title, chips);
    grid.appendChild(box);
  });
  showHint(crops.find(c => c.id === state.crop));
  updateButton();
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

function showReport(rep) {
  state.report = rep; state.reportRendered = false;
  const res = $('#result'); res.classList.remove('hidden');
  renderAdvice(res, rep);
  wateringTools(res.querySelector('#fm-log-body'), rep);
  renderTerrain3D(res.querySelector('#fm-more-body'), rep);
  res.querySelector('#btn-print-simple').addEventListener('click', () => { openAdvanced(); setTimeout(() => window.print(), 150); });
  res.querySelector('#btn-mobile-qr')?.addEventListener('click', () => {
    const config = {
      api: window.location.origin,
      parcel: rep.parcel.id,
      crop: rep.crop.id,
      crop_name: rep.crop.name,
      region: rep.parcel.region || rep.parcel.commune,
      area_ha: rep.parcel.area_ha
    };
    // sowing date typed by the farmer in the browser – the phone then computes the same crop stage
    if (rep.crop.planting_date) config.planting_date = rep.crop.planting_date;
    // QR generated locally (vendor/qrcode, MIT) – no third-party service, nothing leaves the browser
    let qrSvg = '<p class="hint">Nie udało się wygenerować kodu QR.</p>';
    try {
      const qr = window.qrcode(0, 'M');
      window.qrcode.stringToBytes = window.qrcode.stringToBytesFuncs['UTF-8'];
      qr.addData(JSON.stringify(config), 'Byte');
      qr.make();
      qrSvg = qr.createSvgTag({ cellSize: 4, margin: 4, scalable: true, alt: 'Kod QR konfiguracji działki' });
    } catch (e) { /* shown as the hint above */ }
    const local = ['localhost', '127.0.0.1', '::1', '[::1]'].includes(window.location.hostname);
    const lanHint = local ? `<p class="tip" style="text-align:left;margin-top:1rem">Ten kod zawiera adres <b>${esc(window.location.origin)}</b> – telefon nie połączy się z nim. Uruchom serwer poleceniem <code>.\\run.ps1 -Lan</code> i otwórz stronę pod adresem komputera w sieci Wi-Fi (wypisanym w konsoli), a potem wygeneruj kod ponownie.</p>` : '';
    const dlg = $('#dlg');
    $('#dlg-body').innerHTML = `
      <div style="text-align:center;padding:1rem 0;">
        <h2 style="font-size:1.3rem;margin-bottom:0.5rem">Połącz z aplikacją mobilną HydroPlon</h2>
        <p class="hint" style="margin-bottom:1.25rem">Zeskanuj kod QR aparatem w aplikacji mobilnej Flutter, aby przenieść tę działkę na swój telefon.</p>
        <div style="display:inline-block;padding:12px;background:#fff;border:1px solid #cbd5e1;border-radius:16px;box-shadow:0 4px 12px rgba(0,0,0,0.06)">
          <div class="qr-box" style="width:220px;height:220px">${qrSvg}</div>
        </div>
        <div style="margin-top:1.25rem;background:#f5f7f5;padding:0.9rem;border-radius:12px;font-size:0.85rem;text-align:left;border:1px solid #e4e9e5;">
          <div><b>Działka:</b> ${esc(rep.parcel.id)} (${esc(rep.parcel.region || rep.parcel.commune)})</div>
          <div><b>Uprawa:</b> ${esc(rep.crop.name)} · ${rep.parcel.area_ha} ha</div>
          ${rep.crop.planting_date ? `<div><b>Data siewu:</b> ${esc(rep.crop.planting_date)}</div>` : ''}
          <div style="margin-top:0.4rem;color:#6b7c71;font-size:0.8rem">Konfiguracja automatycznie wczyta prognozę pogody i odczyty wilgotności gleby dla tego pola w aplikacji mobilnej.</div>
        </div>
        ${lanHint}
        <div style="margin-top:1rem;display:flex;flex-wrap:wrap;gap:0.6rem;justify-content:center;">
          <a class="btn primary" href="https://github.com/TofTo23/zwcp_hnnation2026/releases/latest" target="_blank" rel="noopener" style="text-decoration:none;display:inline-flex;align-items:center;gap:0.4rem;padding:0.6rem 1.1rem;border-radius:10px;background:#146c43;color:#fff;font-weight:600;font-size:0.85rem;">
            Pobierz aplikację Android (.apk)
          </a>
        </div>
      </div>
    `;
    dlg.showModal();
  });
  showAnalysis(mapCtx, rep);
  const adv = $('#advanced'); adv.classList.remove('hidden');
  if (adv.open) { renderAdvanced(); setAnalysisVisible(mapCtx, true); } else { $('#report').innerHTML = ''; setAnalysisVisible(mapCtx, false); }
  
  // Enable header navigation tabs
  const tabRes = document.getElementById('tab-result');
  if (tabRes) tabRes.disabled = false;
  const tabRep = document.getElementById('tab-report');
  if (tabRep) tabRep.disabled = false;
  document.querySelectorAll('.head-tab').forEach(t => t.classList.remove('active'));
  tabRes?.classList.add('active');

  res.scrollTop = 0; if (window.innerWidth <= 1024) res.scrollIntoView({ behavior: 'smooth', block: 'start' });
  history.replaceState(null, '', `?report=${rep.id}`);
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
    document.querySelectorAll('#crop-grid button').forEach(b => b.setAttribute('aria-checked', String(b.dataset.id === rep.crop.id)));
    updateButton();
    showReport(rep);
  } catch (e) { showError('Nie udało się otworzyć zapisanej analizy: ' + e.message); }
}

const rid = new URLSearchParams(location.search).get('report');
if (rid && /^[a-f0-9]{6,32}$/.test(rid)) openReport(rid);

if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
