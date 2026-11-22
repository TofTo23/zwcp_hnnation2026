// Result cards (state of water, how to keep water, optional irrigation, details), the detailed-analysis cards and
// the flashcards of the water-keeping methods. Everything shown comes from the analysis report; a missing value
// hides an element instead of being guessed.
import { ICONS } from './icons.js';

/* global Chart */
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const ok = (v) => v !== null && v !== undefined && !Number.isNaN(Number(v));
const n0 = (v) => ok(v) ? Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 0 }) : '–';
const n1 = (v) => ok(v) ? Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 1 }) : '–';
const n2 = (v) => ok(v) ? Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 2 }) : '–';
const fmtDate = (s) => s ? new Date(String(s).slice(0, 10) + 'T12:00:00').toLocaleDateString('pl-PL') : '–';
const DAY = (s) => new Date(s + 'T12:00:00').toLocaleDateString('pl-PL', { weekday: 'short', day: 'numeric', month: 'numeric' });
const isToday = (d) => d >= new Date(Date.now() - 86400000).toISOString().slice(0, 10);
let charts = [];
function destroyCharts(group) { charts = charts.filter(c => { if (c.group === group) { c.chart.destroy(); return false; } return true; }); }
function addChart(group, canvas, cfg) { if (!window.Chart || !canvas) return; charts.push({ group, chart: new Chart(canvas, cfg) }); }

const RISK = {
  alert: { cls: 'r-high', txt: 'Wysokie ryzyko suszy', field: 'WYSOKIE' },
  watch: { cls: 'r-mid', txt: 'Podwyższone ryzyko suszy', field: 'PODWYŻSZONE' },
  ok: { cls: 'r-low', txt: 'Niskie ryzyko suszy', field: 'NISKIE' },
};
export const riskOf = (r) => RISK[r.step1_assessment?.diagnosis?.level] || { cls: 'r-none', txt: 'Brak pełnych danych', field: 'BRAK DANYCH' };

const head = (num, title, extra = '') => `<div class="c-head"><span class="c-num">${num}</span><h2>${esc(title)}</h2>${extra}</div>`;

/* ---------------- card 1: state of water ---------------- */
export function renderState(el, r) {
  const d = r.step1_assessment?.diagnosis || {};
  const rk = riskOf(r);
  const score = d.score;
  const title = isToday(r.analysis_date) ? 'Stan wody dziś' : `Stan wody na ${fmtDate(r.analysis_date)}`;
  const causes = (d.causes || []).slice(0, 2);
  el.innerHTML = `<div class="st-top"><div>
      ${head(1, title)}
      <span class="risk ${rk.cls}">${ICONS[rk.cls === 'r-low' ? 'ok' : 'warn']}${esc(rk.txt)}</span></div>
      <div class="st-score" role="img" aria-label="Zapas wody w glebie ${score ?? 'brak'} na 100">
        <div><b>${score ?? '–'}</b><small>/100</small></div>
        <div class="st-bar ${rk.cls}"><i style="width:${Math.max(3, Math.min(100, score ?? 0))}%"></i></div>
        <small>Zapas wody w glebie</small></div></div>
    ${causes.length ? `<p class="st-why">${causes.map(esc).join(' ')}</p>` : ''}
    ${!isToday(r.analysis_date) ? '<p class="small muted">Analiza archiwalna – wynik dla wybranej daty, nie na dziś.</p>' : ''}
    ${d.history ? `<p class="small muted">${esc(d.history)}${d.confidence ? ` Pewność oceny: ${esc(d.confidence)}.` : ''}</p>` : ''}`;
}

/* ---------------- card 2: how to keep water ---------------- */
const MEASURE_ICON = [
  [/zagłębien|zbiornik/i, 'pond'], [/spływ/i, 'retain'], [/zastawk|odpływ z dren/i, 'gate'], [/śnieg/i, 'snow'],
  [/resztki|parowanie|mulcz|ściółk/i, 'stubble'], [/zagęszcz/i, 'tractor'], [/międzyplon|próchnic|materii/i, 'sprout'],
  [/dob[óo]r|odmian|kukurydza|siew/i, 'wheat'], [/zadrzew|wiatro/i, 'tree'], [/mokre|łąki|torf|organiczn/i, 'drop'], [/wilgoć/i, 'stubble'],
];
export const measureIcon = (t) => ICONS[(MEASURE_ICON.find(([re]) => re.test(t)) || [0, 'leaf'])[1]];
export function shortWhy(why) {
  const t = String(why || '').replace(/\s+/g, ' ').trim();
  const cut = t.search(/(;|\.)\s/);
  let s = cut > 15 ? t.slice(0, cut) : t;
  if (s.length > 90) s = s.slice(0, 88).replace(/\s\S*$/, '') + '…';
  return s;
}
// top 3 first, then every other retention / agrotechnical measure (each once)
export function allMeasures(r) {
  const s2 = r.step2_recommendations || {};
  const top = s2.top || [];
  const key = (m) => m.title;
  const seen = new Set(top.map(key));
  const rest = [...(s2.agrotechnika || []), ...(s2.retencja || [])].filter(m => !seen.has(key(m)) && seen.add(key(m)));
  rest.sort((a, b) => ((b.timing?.now ? 1 : 0) - (a.timing?.now ? 1 : 0)) || (a.priority - b.priority));
  return { top, rest, all: [...top, ...rest] };
}
const measureTitle = (m) => `${m.short || m.title}`;
function measureRow(m, i, done) {
  const t = m.timing || {};
  return `<button type="button" class="m-row${done ? ' done' : ''}" data-m="${i}">
    <span class="m-ico">${measureIcon(m.title)}</span>
    <span class="m-body"><b>${esc(measureTitle(m))}</b>
      <span class="m-tags">${t.label ? `<span class="tag ${t.now ? 'tag-now' : 'tag-later'}">${esc(t.label)}</span>` : ''}<span class="why-chip">Dlaczego? ${esc(shortWhy(m.why))}</span></span></span>
    <span class="m-go">${done ? ICONS.check : ICONS.chevR}</span></button>`;
}
export function renderRetain(el, r, { onOpen, isDone = () => false } = {}) {
  const { top, rest, all } = allMeasures(r);
  const se = r.step2_recommendations?.season;
  const rot = r.step2_recommendations?.rotation || {};
  const crops = (rot.top_crops || []).map(c => c.crop).slice(0, 3);
  el.innerHTML = `${head(2, 'Jak zatrzymać wodę', se ? `<span class="c-season">${ICONS.clock}${esc(se.month_name)} · ${esc(se.period)}</span>` : '')}
    ${top.length ? `<div class="m-list">${top.map((m, i) => measureRow(m, i, isDone(m))).join('')}</div>`
      : '<p class="muted">Przy obecnych danych brak działań do zalecenia.</p>'}
    ${se && se.n_now === 0 ? '<p class="small muted">W tym okresie roku niewiele da się zrobić na polu – pokazujemy działania, które warto zaplanować.</p>' : ''}
    ${rest.length ? `<details class="m-more"><summary>Pozostałe sposoby (${rest.length})${ICONS.chev}</summary>
      <div class="m-list">${rest.map((m, i) => measureRow(m, top.length + i, isDone(m))).join('')}</div></details>` : ''}
    ${crops.length || rot.zone ? `<details class="m-more"><summary>Dobór uprawy i płodozmian${ICONS.chev}</summary><div class="rot">
      ${crops.length ? `<p>Najbezpieczniejsze uprawy na tej działce (najrzadziej susza w ostatnich ${n0(rot.top_crops[0].years)} latach): <b>${crops.map(esc).join(', ')}</b>.</p>` : ''}
      ${rot.zone ? `<p>${esc(rot.zone.text)}</p>` : ''}
      ${(rot.rules || []).length ? `<ul>${rot.rules.map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : ''}
      ${(rot.variety || []).map(t => `<p class="small">${esc(t)}</p>`).join('')}</div></details>` : ''}`;
  el.querySelectorAll('[data-m]').forEach(b => b.addEventListener('click', () => onOpen && onOpen(all, Number(b.dataset.m))));
}

/* ---------------- flashcards ---------------- */
export function flashcard(m, { done = false, field = false } = {}) {
  const t = m.timing || {};
  return `<div class="fc-inner">
    <div class="fc-face fc-front">
      <span class="fc-ico">${measureIcon(m.title)}</span>
      ${t.label ? `<span class="tag ${t.now ? 'tag-now' : 'tag-later'}">${esc(t.label)}</span>` : ''}
      <h2 id="fc-title">${esc(measureTitle(m))}</h2>
      <h3>${t.now ? 'Co zrobić teraz' : 'Kiedy i co zrobić'}</h3>
      <p class="fc-step">${esc(t.step || m.action)}</p>
      ${m.benefit ? `<p class="fc-benefit">${ICONS.check}<span>${esc(m.benefit)}</span></p>` : ''}
      <button type="button" class="btn btn-ghost btn-block" data-flip>Dlaczego to działa?</button>
    </div>
    <div class="fc-face fc-back">
      <h3>Dlaczego działa</h3>
      <p>${esc(m.works || m.effect || '')}</p>
      <h3>Na Twojej działce</h3>
      <p class="small">${esc(m.why)}</p>
      ${m.effect && m.works ? `<p class="small"><b>Efekt:</b> ${esc(m.effect)}</p>` : ''}
      <details class="fc-more"><summary>Dokładny opis i źródło</summary><p class="small">${esc(m.action)}</p>${m.ref ? `<p class="small muted">${esc(m.ref)}</p>` : ''}</details>
      <button type="button" class="btn btn-ghost btn-block" data-flip>Wróć do opisu</button>
    </div>
  </div>
  <div class="fc-acts">
    ${m.map_feature && m.map_feature !== 'ndmi_grid' ? `<button type="button" class="btn btn-ghost" data-map="${esc(m.map_feature)}">${ICONS.pin}Pokaż na mapie</button>` : ''}
    ${field ? `<button type="button" class="btn ${done ? 'btn-done' : 'btn-primary'}" data-done aria-pressed="${done}">${ICONS.check}${done ? 'Zrobione' : 'Oznacz jako zrobione'}</button>` : ''}
  </div>`;
}

/* ---------------- card 3: irrigation (optional) ---------------- */
function irrigationSummary(r) {
  const a = r.advice || {};
  if (a.decision === 'now') return `Jeśli posiadasz deszczownię: zalecana dawka ${n0(a.dose_net_mm)} mm (${n0(a.m3_parcel)} m³ na działkę) w ciągu 1–2 dni.`;
  if (a.decision === 'later' && a.next_date) return `Jeśli posiadasz deszczownię: kolejne nawadnianie ok. ${fmtDate(a.next_date)}, dawka ok. ${n0(a.dose_net_mm)} mm (${n0(a.m3_parcel)} m³ na działkę), jeśli nie spadnie deszcz.`;
  if (a.decision === 'none') return 'Nawadnianie nie będzie potrzebne w ciągu 14 dni – wystarczy woda w glebie i prognozowany deszcz.';
  return `${a.headline || 'Nie nawadniaj'}. Teraz najważniejsze jest zatrzymanie wody na polu.`;
}

export function renderIrrigation(el, r) {
  const a = r.advice || {};
  const pol = r.step3_irrigation?.policy;
  const plan = r.step3_irrigation?.plan || {};
  const se = r.step3_irrigation?.season;
  const ch = r.chart || {};
  const area = r.parcel.area_ha;
  const hasChart = Array.isArray(ch.dates) && ch.dates.length > 2 && a.decision !== 'off';
  const events = a.events || plan.events || [];
  const gross = a.dose_gross_mm;
  destroyCharts('irr');
  el.innerHTML = `<summary>${head(3, 'Plan nawadniania (opcjonalnie)', `<span class="c-chev">${ICONS.chev}</span>`)}
      <p class="irr-sum">${esc(irrigationSummary(r))}</p></summary>
    <div class="irr-body">
      ${a.dose_net_mm ? `<p class="irr-calc">${n0(a.dose_net_mm)} mm = ${n0(a.dose_net_mm)} l/m² dla roślin${gross && gross !== a.dose_net_mm ? ` • z deszczowni ustaw ok. ${n0(gross)} mm (straty)` : ''} • ${n2(area)} ha × ${n0(gross || a.dose_net_mm)} l/m² ≈ ${n0(a.m3_parcel)} m³</p>` : ''}
      ${pol ? `<p class="irr-pol"><b>${esc(r.crop.name)}: zapotrzebowanie na nawadnianie ${esc(pol.label)}</b> – ${esc(pol.text)}. Pojedyncza dawka do ${n0(pol.max_dose_mm)} mm.</p>` : ''}
      <p class="small muted">${esc(a.reason || '')}</p>
      <p class="small">Nawadnianie uzupełnia retencję. Najpierw ogranicz spływ i parowanie; dawkę dostosuj do pogody i obserwacji pola.</p>
      ${hasChart ? `<div class="chart-h"><b>Woda w glebie – 30 dni wstecz i 14 dni naprzód</b><span><i class="l-blue"></i>zapas dla korzeni <i class="l-red"></i>próg stresu</span></div>
        <div class="chartbox small"><canvas id="irr-canvas" aria-label="Wykres zapasu wody w glebie"></canvas></div>` : ''}
      ${events.length ? `<h3 class="h3">Plan na 14 dni</h3><ul class="irr-plan">${events.map(e => `<li><span>${DAY(e.date)}</span><b>${n0(e.net_mm)} mm</b><small>brutto ${n0(e.gross_mm ?? e.net_mm)} mm</small></li>`).join('')}</ul>` : ''}
      ${se ? `<h3 class="h3">Woda na cały sezon</h3><div class="irr-season">
          <div><small>Typowy rok (mediana)</small><b>${n0(se.median_mm)} mm</b><span>${n0(se.m3_ha_median)} m³/ha</span></div>
          <div><small>Rok suchy (P80)</small><b>${n0(se.p80_mm)} mm</b><span>${n0(se.m3_parcel_p80)} m³ na działkę</span></div>
          ${se.capacity_m3_day ? `<div><small>Wydajność źródła wody</small><b>${n1(se.capacity_m3_day)} m³/dobę</b><span>ok. ${n1(se.capacity_m3_h_10h)} m³/h przy 10 h pracy</span></div>` : ''}</div>
        ${se.permit_text ? `<p class="note ${se.permit_required ? 'warn' : ''}">${ICONS[se.permit_required ? 'warn' : 'info']}<span>${esc(se.permit_text)}</span></p>` : ''}
        ${se.profitability ? `<p class="note">${ICONS.info}<span>${esc(se.profitability)}</span></p>` : ''}` : ''}
    </div>`;
  if (hasChart) {
    const draw = () => { if (!charts.some(c => c.group === 'irr')) waterChart(el.querySelector('#irr-canvas'), ch); };
    el.addEventListener('toggle', () => { if (el.open) draw(); });
    if (el.open) draw();
  }
}

function waterChart(canvas, ch) {
  const ai = ch.analysis_index ?? ch.dates.length - 1;
  const i0 = Math.max(0, ai - 30), iEnd = Math.min(ch.dates.length, ai + 15);
  const idx = [...Array(iEnd - i0).keys()].map(k => k + i0);
  const labels = idx.map(i => { const d = new Date(ch.dates[i] + 'T12:00:00Z'); return `${d.getUTCDate()}.${String(d.getUTCMonth() + 1).padStart(2, '0')}`; });
  const today = idx.indexOf(ai);
  addChart('irr', canvas, { type: 'line',
    data: { labels, datasets: [
      { label: 'Zapas wody', data: idx.map(i => i <= ai ? ch.rel_water[i] : null), borderColor: '#1f6fb2', backgroundColor: 'rgba(31,111,178,.12)', fill: true, tension: .35, pointRadius: 0, borderWidth: 3 },
      { label: 'Prognoza z planem', data: idx.map(i => i >= ai ? (ch.rel_water_plan?.[i] ?? ch.rel_water[i]) : null), borderColor: '#1f6fb2', borderDash: [6, 5], tension: .35, pointRadius: 0, borderWidth: 2.5 },
      ...(Array.isArray(ch.threshold) ? [{ label: 'Próg stresu', data: idx.map(i => ch.threshold[i]), borderColor: '#b42318', borderDash: [3, 4], pointRadius: 0, borderWidth: 1.5 }] : [])] },
    options: { responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${n0(c.parsed.y)}%` } } },
      scales: { y: { min: 0, max: 100, ticks: { callback: (v) => v + '%', stepSize: 50 }, grid: { color: '#e7ebe5' } }, x: { ticks: { maxTicksLimit: 6, maxRotation: 0 }, grid: { display: false } } } },
    plugins: [{ id: 'today', afterDatasetsDraw(c) {
      if (today < 0) return;
      const x = c.scales.x.getPixelForValue(today); const { top, bottom } = c.chartArea; const g = c.ctx;
      g.save(); g.strokeStyle = '#1b2a1e'; g.setLineDash([2, 3]); g.beginPath(); g.moveTo(x, top); g.lineTo(x, bottom); g.stroke();
      g.fillStyle = '#1b2a1e'; g.font = '600 11px system-ui, sans-serif'; g.textAlign = 'center'; g.fillText('dziś', x, top + 10); g.restore();
    } }] });
}

/* ---------------- card 4: details, history, AI, sources ---------------- */
export function renderMore(el, r) {
  const s1 = r.step1_assessment || {};
  const vul = s1.vulnerability || {};
  const srcOk = (r.data_sources || []).filter(s => s.status === 'ok').length;
  el.innerHTML = `<summary><div class="c-head"><span class="c-num c-info">${ICONS.info}</span><h2 class="h-more">Szczegóły, historia 10 lat, model AI i źródła danych (IMGW, IUNG, Sentinel-1/2)</h2><span class="c-chev">${ICONS.chev}</span></div>
      <p class="small muted">Dane są szacunkowe; satelita nie mierzy wilgoci bezpośrednio. Wynik potwierdź obserwacją pola.</p></summary>
    <div class="more-body">
      <ul class="more-list">
        ${vul.n_seasons ? `<li>Susza wg KBW w <b>${(vul.kbw_drought_years || []).length} z ${(vul.kbw_years_considered || []).length}</b> ostatnich lat; największe ryzyko: <b>${esc(vul.risk_period_text || '–')}</b>.</li>` : ''}
        ${s1.ml_forecast ? `<li>Prognoza AI (sieć TFT) wilgotności na 14 dni z przedziałem niepewności P10–P90.</li>` : ''}
        <li>${srcOk} z ${(r.data_sources || []).length} źródeł danych dostępnych; ${(r.limitations || []).length} opisanych ograniczeń raportu.</li>
      </ul>
      <button type="button" class="btn btn-ghost" data-act="details">${ICONS.doc}Otwórz analizę szczegółową${ICONS.arrowRight}</button>
    </div>`;
}

/* ---------------- detailed analysis: four cards ---------------- */
const MONTHS = { 3: 'Mar', 4: 'Kwi', 5: 'Maj', 6: 'Cze', 7: 'Lip', 8: 'Sie', 9: 'Wrz', 10: 'Paź' };
const COMP = { water_balance: 'Bilans FAO-56', kbw: 'KBW 60 dni', spi90: 'SPI-90', satellite: 'Sentinel-2 NDMI', soil_moisture_model: 'Wilgotność NASA POWER' };

export function renderDetails(grid, meta, r) {
  destroyCharts('det');
  const s1 = r.step1_assessment || {};
  const vul = s1.vulnerability || {};
  const ml = s1.ml_forecast;
  const sit = s1.situation || {};
  const radar = s1.sentinel1?.used_in_balance;
  meta.innerHTML = `${ICONS.info}<span>Działka ${esc(r.parcel.id)} • ${esc(r.crop.name)} • dane z analizy na ${fmtDate(r.analysis_date)} • wygenerowano ${new Date(r.generated_at).toLocaleString('pl-PL')} • obliczono w ${n1(r.timings_s?.total)} s</span>`;
  const ms = vul.monthly_stress || {};
  const keys = Object.keys(ms).map(Number).filter(k => MONTHS[k]).sort((a, b) => a - b);
  const risk = new Set((vul.risk_months || []).map(Number));
  const comps = Object.entries(sit.components || {}).filter(([, c]) => c);
  const src = (r.data_sources || []);
  grid.innerHTML = `
    <section class="card det-card"><div class="dc-head"><div><h2>Historia suszy (ostatnie ${n0(vul.n_seasons || 10)} lat)</h2><p class="small muted">Odsetek sezonów z co najmniej 5 dniami stresu wodnego w miesiącu • skala 0–100</p></div>
      ${vul.risk_period_text ? `<span class="risk r-high">Największe ryzyko: ${esc(vul.risk_period_text)}</span>` : ''}</div>
      ${keys.length ? '<div class="chartbox"><canvas id="det-hist"></canvas></div>' : '<p class="muted">Za mało danych historycznych.</p>'}
      <div class="dc-stats"><div><small>Lata suszy KBW</small><b class="t-risk">${(vul.kbw_drought_years || []).length}/${(vul.kbw_years_considered || []).length || '–'}</b></div>
        <div><small>Śr. spadek plonu bez nawadniania</small><b class="t-risk">${ok(vul.median_yield_reduction_pct) ? `−${n0(vul.median_yield_reduction_pct)}%` : '–'}</b></div></div></section>

    <section class="card det-card"><div class="dc-head"><div><h2>Prognoza AI (14 dni) i niepewność</h2><p class="small muted">Wilgotność strefy korzeniowej • % (skala NASA POWER GWETROOT)</p></div></div>
      ${ml ? `<div class="chartbox"><canvas id="det-ml"></canvas></div>
        <p class="small muted">${esc(ml.summary || '')} Model: ${esc(ml.model || '')}.</p>` : '<p class="muted">Prognoza modelu AI niedostępna dla tej analizy.</p>'}
      <button type="button" class="cta-soft" data-act="obs">${ICONS.drop}<span>Masz czujnik? Dodaj pomiar, aby douczyć model</span>${ICONS.arrowRight}</button></section>

    <section class="card det-card"><div class="dc-head"><div><h2>Składowe oceny wilgotności (${comps.length} wskaźników)</h2><p class="small muted">Skala 0–100: im wyżej, tym większy zapas wody</p></div></div>
      <div class="comp-list">${comps.map(([k, c]) => `<div class="cmp"><span class="cmp-n"><i style="background:${(c.score ?? 0) < 40 ? '#c2410c' : '#1f78b4'}"></i>${esc(k === 'water_balance' && radar ? 'Bilans FAO-56 (korekta radar Sentinel-1)' : COMP[k] || k)}</span>
        <span class="cmp-b"><i style="width:${c.score ?? 0}%;background:${(c.score ?? 0) < 40 ? '#c2410c' : '#1f78b4'}"></i></span><b style="color:${(c.score ?? 0) < 40 ? '#c2410c' : '#1f78b4'}">${c.score ?? '–'}</b>
        <small>${esc(c.label || '')}</small></div>`).join('')}</div>
      <p class="small muted">Wskaźniki są przeskalowane do wspólnej skali; nie stanowią niezależnych pomiarów. Rozrzut: ${n0(sit.spread)} pkt.</p></section>

    <section class="card det-card"><div class="dc-head"><div><h2>Źródła danych i ograniczenia</h2><p class="small muted">Dostępność i data danych w tej analizie</p></div></div>
      <div class="tbl-wrap"><table class="src-tbl"><thead><tr><th>Źródło</th><th>Status</th><th>Dane</th></tr></thead><tbody>
        ${src.map(s => `<tr><td>${esc(s.name)}</td><td>${s.status === 'ok' ? `<span class="st-ok">${ICONS.ok}Dostępne</span>` : `<span class="st-bad">${ICONS.warn}${esc(s.status)}</span>`}</td><td class="small">${esc(s.mode || '')}</td></tr>`).join('')}
      </tbody></table></div>
      ${(r.limitations || []).length ? `<p class="note warn">${ICONS.warn}<span><b>Ograniczenia:</b> ${(r.limitations || []).slice(0, 3).map(esc).join(' ')} ${(r.limitations || []).length > 3 ? `(pełna lista: ${r.limitations.length} – w raporcie poniżej)` : ''}</span></p>` : ''}</section>`;

  if (keys.length) {
    const vals = keys.map(k => Math.round((ms[k].probability || 0) * 100));
    addChart('det', grid.querySelector('#det-hist'), { type: 'bar',
      data: { labels: keys.map(k => MONTHS[k]), datasets: [{ data: vals, borderRadius: 4,
        backgroundColor: vals.map((v, i) => risk.has(keys[i]) ? (v >= 70 ? '#b4441c' : '#d98026') : '#8aa995') }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false, layout: { padding: { top: 20 } }, plugins: { legend: { display: false },
        tooltip: { callbacks: { label: (c) => `${c.parsed.y}% sezonów ze stresem` } } },
        scales: { y: { min: 0, max: 100, ticks: { stepSize: 25 }, grid: { color: '#eef1ec' } }, x: { grid: { display: false } } } },
      plugins: [{ id: 'vals', afterDatasetsDraw(c) {
        const g = c.ctx; g.save(); g.font = '600 12px system-ui, sans-serif'; g.textAlign = 'center';
        c.getDatasetMeta(0).data.forEach((b, i) => { g.fillStyle = risk.has(keys[i]) ? '#8a3412' : '#3c4a40'; g.fillText(vals[i], b.x, b.y - 6); });
        g.restore();
      } }] });
  }
  if (ml && ml.trajectory?.length) {
    const t = ml.trajectory; const p = (v) => ok(v) ? Math.round(v * 1000) / 10 : null;
    const labels = ['Dziś', ...t.map((x, i) => `+${i + 1} d`)];
    addChart('det', grid.querySelector('#det-ml'), { type: 'line',
      data: { labels, datasets: [
        { label: 'P90', data: [p(ml.current_value), ...t.map(x => p(x.q90))], borderColor: 'rgba(31,120,180,.15)', backgroundColor: 'rgba(31,120,180,.16)', fill: '+1', pointRadius: 0 },
        { label: 'P10', data: [p(ml.current_value), ...t.map(x => p(x.q10))], borderColor: 'rgba(31,120,180,.15)', pointRadius: 0 },
        { label: 'Prognoza (mediana)', data: [p(ml.current_value), ...t.map(x => p(x.q50))], borderColor: '#1f78b4', borderWidth: 2.5, tension: .3,
          pointRadius: (c) => (c.dataIndex === 0 || c.dataIndex === t.length) ? 4 : 0, pointBackgroundColor: '#fff' }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { labels: { boxWidth: 14, filter: (i) => i.text.startsWith('Prognoza') } }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${n1(c.parsed.y)}%` } } },
        scales: { y: { ticks: { callback: (v) => v + '%' }, grid: { color: '#eef1ec' } }, x: { ticks: { maxTicksLimit: 6 }, grid: { display: false } } } } });
  }
}

export function destroyDetails() { destroyCharts('det'); }
