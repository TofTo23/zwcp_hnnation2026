// Default report view – exactly three decision cards in the KOWR order (Miller's law, progressive disclosure):
// 1. Diagnosis (water situation index 0–100 on a 3-level scale), 2. Keep water without irrigation + crop choice,
// 3. Irrigation plan. Everything shown comes from the analysis report; missing data hides an element (no guessing).
import { ICONS } from './icons.js';

/* global Chart */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const n0 = (v) => (v === null || v === undefined || Number.isNaN(Number(v))) ? '–' : Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 0 });
const n1 = (v) => (v === null || v === undefined || Number.isNaN(Number(v))) ? '–' : Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 1 });
const fmtDate = (s) => s ? new Date(s + 'T12:00:00').toLocaleDateString('pl-PL') : '–';
const DAY = (s) => new Date(s + 'T12:00:00').toLocaleDateString('pl-PL', { weekday: 'short', day: 'numeric', month: 'numeric' });
let chart = null;

const LEVEL = {
  ok: { cls: 'lv-ok', ico: 'check', txt: 'Woda wystarcza' },
  watch: { cls: 'lv-watch', ico: 'info', txt: 'Obserwuj – zaczyna brakować' },
  alert: { cls: 'lv-alert', ico: 'warn', txt: 'Brakuje wody' },
};

function head(num, title, sub) {
  return `<div class="k-head"><span class="k-num" aria-hidden="true">${num}</span><div><h2>${esc(title)}</h2>${sub ? `<p class="k-sub">${esc(sub)}</p>` : ''}</div></div>`;
}

/* ---------- Card 1: diagnosis ---------- */
export function renderDiagnosis(el, r) {
  const d = r.step1_assessment?.diagnosis || {};
  const lv = LEVEL[d.level] || { cls: 'lv-unknown', ico: 'info', txt: 'Brak danych' };
  const today = new Date().toISOString().slice(0, 10);
  const when = r.analysis_date >= today ? 'stan na dziś' : `analiza archiwalna na ${fmtDate(r.analysis_date)} (tryb retrospektywny)`;
  const score = d.score;
  el.innerHTML = `${head(1, 'Stan wody na działce', when)}
    <div class="dx-index ${lv.cls}" role="img" aria-label="Indeks sytuacji wodnej ${score ?? 'brak'} na 100 – ${esc(lv.txt)}">
      <span class="dx-ico">${ICONS[lv.ico]}</span>
      <div class="dx-num"><b>${score ?? '–'}</b><small>/100</small></div>
      <div class="dx-txt"><b>${esc(lv.txt)}</b><small>Indeks sytuacji wodnej · pewność oceny: ${esc(d.confidence || '–')}</small></div>
    </div>
    <div class="dx-scale" aria-hidden="true"><i class="s-alert"></i><i class="s-watch"></i><i class="s-ok"></i>
      ${score !== null && score !== undefined ? `<span class="dx-pin" style="left:${Math.max(0, Math.min(100, score))}%"></span>` : ''}</div>
    <div class="dx-scale-l" aria-hidden="true"><span>brakuje (0–39)</span><span>obserwuj (40–59)</span><span>wystarcza (60–100)</span></div>
    ${(d.causes || []).length ? `<h3 class="k-h3">Główne przyczyny</h3><ul class="dx-causes">${d.causes.map(c => `<li>${esc(c)}</li>`).join('')}</ul>` : ''}
    ${d.history ? `<p class="dx-hist"><span class="ico i-blue">${ICONS.clock}</span>${esc(d.history)}</p>` : ''}`;
}

/* ---------- Card 2: keep water without irrigation + crop choice and rotation ---------- */
export function renderRetention(el, r, { onFocus } = {}) {
  const s2 = r.step2_recommendations || {};
  const top = s2.top || [];
  const rot = s2.rotation || {};
  const lvl = { 1: 'Poziom 1 · Gleba i agrotechnika', 2: 'Poziom 2 · Krajobraz i teren', 3: 'Poziom 3 · Inwestycja' };
  const measures = top.map((x, i) => `<li class="m-item m-l${x.level || 1}">
      <span class="m-lvl">${esc(lvl[x.level] || x.level_name || '')}</span>
      <h3>${i + 1}. ${esc(x.title)}</h3>
      ${x.benefit ? `<p class="m-ben">${ICONS.check}<b>${esc(x.benefit)}</b></p>` : ''}
      <p class="m-act">${esc(x.action)}</p>
      ${x.map_feature && x.map_feature !== 'ndmi_grid' ? `<button type="button" class="hp-btn ghost small m-map" data-feature="${esc(x.map_feature)}">Pokaż na mapie</button>` : ''}
    </li>`).join('');
  const cur = rot.current;
  el.innerHTML = `${head(2, 'Jak zatrzymać wodę bez podlewania', 'od najtańszych działań do inwestycji')}
    ${measures ? `<ol class="m-list">${measures}</ol>` : '<p class="small-note">Brak działań do zalecenia przy obecnych danych.</p>'}
    <h3 class="k-h3">Dobór uprawy i płodozmianu</h3>
    ${(rot.top_crops || []).length ? `<p class="rot-lead">Najbezpieczniejsze uprawy na tej działce (najrzadziej susza w ostatnich ${n0(rot.top_crops[0].years)} latach):</p>
      <ol class="rot-top">${rot.top_crops.map(c => `<li><b>${esc(c.crop)}</b><span>susza w ${n0(c.drought_share_pct)}% lat</span></li>`).join('')}</ol>` : ''}
    ${cur ? `<p class="small-note">Wybrana uprawa (${esc(cur.crop)}): susza w ${n0(cur.drought_share_pct)}% lat – ${n0(cur.rank)}. miejsce na ${n0(cur.of)} grup upraw.</p>` : ''}
    ${rot.zone ? `<p class="rot-zone"><span class="ico i-orange">${ICONS.pin}</span>${esc(rot.zone.text)}</p>` : ''}
    ${(rot.rules || []).length ? `<details class="rot-rules"><summary>Zasady płodozmianu zatrzymującego wodę (${rot.rules.length})</summary>
      <ul>${rot.rules.map(t => `<li>${esc(t)}</li>`).join('')}</ul></details>` : ''}
    ${(rot.variety || []).map(t => `<p class="rot-var"><span class="ico i-green">${ICONS.sprout}</span>${esc(t)}</p>`).join('')}
    <p class="small-note">Mapa obok: przełącz widok „Gdzie ucieka woda”, „Wilgotność z satelity” lub „Gleba”.</p>`;
  el.querySelectorAll('[data-feature]').forEach(b => b.addEventListener('click', () => onFocus && onFocus(b.dataset.feature)));
}

/* ---------- Card 3: irrigation plan ---------- */
export function renderIrrigation(el, r) {
  const a = r.advice || {};
  const plan = r.step3_irrigation?.plan || {};
  const se = r.step3_irrigation?.season;
  const dec = a.decision === 'now' ? { cls: 'go', ico: 'drop', t: 'Nawadniaj teraz' }
    : a.decision === 'off' ? { cls: 'off', ico: 'pause', t: 'Poza sezonem' }
      : { cls: 'wait', ico: 'clock', t: 'Jeszcze nie' };
  const ch = r.chart || {};
  const hasChart = Array.isArray(ch.dates) && Array.isArray(ch.rel_water) && ch.dates.length > 2 && a.decision !== 'off';
  const events = (a.events || plan.events || []);
  el.innerHTML = `${head(3, 'Plan nawadniania', 'dla gospodarstw z deszczownią lub kroplowaniem')}
    <div class="ir-dec ${dec.cls}"><span class="ico">${ICONS[dec.ico]}</span><div><b>${esc(dec.t)}</b><p>${esc(a.headline || '')}. ${esc(a.reason || '')}</p></div></div>
    ${a.dose_net_mm ? `<div class="ir-dose">
      <div><small>Dawka netto</small><b>${n0(a.dose_net_mm)} mm</b></div>
      <div><small>Brutto (${esc(a.method || 'deszczownia')})</small><b>${n0(a.dose_gross_mm)} mm</b></div>
      <div><small>Na hektar</small><b>${n0(a.m3_per_ha)} m³</b></div>
      <div><small>Cała działka</small><b>${n0(a.m3_parcel)} m³</b></div></div>` : ''}
    ${plan.next_irrigation_date && a.decision !== 'now' ? `<p class="ir-next">${ICONS.clock}<span>Kolejne nawadnianie: <b>${fmtDate(plan.next_irrigation_date)}</b> (ok. ${n0(plan.next_dose_net_mm)} mm netto), jeśli nie spadnie deszcz.</span></p>` : ''}
    ${hasChart ? `<div class="sw-chart"><div class="sw-head"><b>Woda w glebie – 30 dni wstecz i 14 dni naprzód</b>
      <span class="sw-leg"><i class="l-blue"></i>zapas dla korzeni <i class="l-red"></i>próg stresu</span></div>
      <div class="sw-canvas"><canvas id="sw-canvas" aria-label="Wykres zapasu wody w glebie"></canvas></div></div>` : ''}
    ${events.length ? `<h3 class="k-h3">Plan na 14 dni</h3><ul class="ir-plan">${events.map(e => `<li><span>${DAY(e.date)}</span><b>${n0(e.net_mm)} mm</b><small>brutto ${n0(e.gross_mm ?? e.net_mm)} mm</small></li>`).join('')}</ul>` : ''}
    ${se ? `<h3 class="k-h3">Woda na cały sezon</h3>
      <div class="ir-season">
        <div><small>Typowy rok (mediana)</small><b>${n0(se.median_mm)} mm</b><span>${n0(se.m3_ha_median)} m³/ha</span></div>
        <div><small>Rok suchy (P80)</small><b>${n0(se.p80_mm)} mm</b><span>${n0(se.m3_ha_p80)} m³/ha · ${n0(se.m3_parcel_p80)} m³ na działkę</span></div>
        ${se.capacity_m3_day ? `<div><small>Wydajność źródła wody</small><b>${n1(se.capacity_m3_day)} m³/dobę</b><span>ok. ${n1(se.capacity_m3_h_10h)} m³/h przy 10 h pracy</span></div>` : ''}
      </div>
      ${se.permit_text ? `<p class="ir-note ${se.permit_required ? 'warn' : ''}">${ICONS[se.permit_required ? 'warn' : 'info']}<span>${esc(se.permit_text)}</span></p>` : ''}
      ${se.profitability ? `<p class="ir-note">${ICONS.info}<span>${esc(se.profitability)}</span></p>` : ''}
      <p class="small-note">Symulacja ${n0(se.seasons)} ostatnich sezonów, sprawność nawadniania ${n0(se.efficiency * 100)}%.</p>` : ''}
    ${(a.notes || []).map(n => `<p class="ir-note">${ICONS.info}<span>${esc(n)}</span></p>`).join('')}`;
  if (hasChart) drawWaterChart(el.querySelector('#sw-canvas'), ch);
}

function drawWaterChart(canvas, ch) {
  chart?.destroy();
  if (!window.Chart || !canvas) return;
  const ai = ch.analysis_index ?? ch.dates.length - 1;
  const i0 = Math.max(0, ai - 30);
  const iEnd = Math.min(ch.dates.length, ai + 15);
  const idx = [...Array(iEnd - i0).keys()].map(k => k + i0);
  const labels = idx.map(i => { const d = new Date(ch.dates[i] + 'T12:00:00Z'); return `${d.getUTCDate()}.${String(d.getUTCMonth() + 1).padStart(2, '0')}`; });
  const past = idx.map(i => i <= ai ? ch.rel_water[i] : null);
  const future = idx.map(i => i >= ai ? (ch.rel_water_plan?.[i] ?? ch.rel_water[i]) : null);
  const thr = Array.isArray(ch.threshold) ? idx.map(i => ch.threshold[i]) : [];
  const today = idx.indexOf(ai);
  chart = new Chart(canvas, {
    type: 'line',
    data: { labels, datasets: [
      { label: 'Zapas wody', data: past, borderColor: '#1d4ed8', backgroundColor: 'rgba(29,78,216,.12)', fill: true, tension: .35, pointRadius: 0, borderWidth: 3 },
      { label: 'Prognoza z planem', data: future, borderColor: '#1d4ed8', borderDash: [6, 5], fill: false, tension: .35, pointRadius: 0, borderWidth: 2.5 },
      ...(thr.length ? [{ label: 'Próg stresu', data: thr, borderColor: '#b91c1c', borderDash: [3, 4], pointRadius: 0, borderWidth: 1.5, fill: false }] : [])] },
    options: { responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${n0(c.parsed.y)}%` } } },
      scales: { y: { min: 0, max: 100, ticks: { callback: (v) => v + '%', color: '#334155', stepSize: 50 }, grid: { color: '#e2e8f0' } },
        x: { ticks: { color: '#334155', maxTicksLimit: 6, maxRotation: 0 }, grid: { display: false } } } },
    plugins: [{ id: 'today', afterDatasetsDraw(c) {
      if (today < 0) return;
      const x = c.scales.x.getPixelForValue(today); const { top, bottom } = c.chartArea; const ctx = c.ctx;
      ctx.save(); ctx.strokeStyle = '#0f172a'; ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, bottom); ctx.stroke();
      ctx.setLineDash([]); ctx.fillStyle = '#0f172a'; ctx.font = '600 11px Inter, sans-serif'; ctx.textAlign = 'center'; ctx.fillText('dziś', x, top + 10); ctx.restore();
    } }]
  });
}

/* ---------- Action bar above the report ---------- */
export function renderActions(el) {
  el.innerHTML = `
    <button type="button" class="hp-btn act-qr" data-act="qr">${ICONS.pin}Zabierz w pole (kod QR)</button>
    <button type="button" class="hp-btn ghost" data-act="print">Drukuj / PDF</button>
    <button type="button" class="hp-btn ghost" data-act="link">Zapisz link</button>
    <button type="button" class="hp-btn ghost" data-act="json">Pobierz JSON</button>
    <button type="button" class="hp-btn ghost" data-act="saved">Zapisane raporty</button>`;
}
