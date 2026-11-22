// Rendering of the analysis report (screen + print/PDF).
/* global Chart */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const n0 = (v, d = 0) => (v === null || v === undefined || Number.isNaN(v)) ? '–' : Number(v).toLocaleString('pl-PL', { maximumFractionDigits: d, minimumFractionDigits: d });
const fmtDate = (s) => s ? new Date(s).toLocaleDateString('pl-PL') : '–';
const LVL_COLORS = { ok: '#2e8b57', watch: '#c9a100', warning: '#e07b00', alert: '#c62828', unknown: '#8a948d' };
const COMP_NAMES = { water_balance: 'Bilans wody w glebie', kbw: 'Klimatyczny bilans wodny', spi90: 'Opady 90 dni (SPI)', soil_moisture_model: 'Wilgotność gleby (model)', satellite: 'Satelita (NDMI)' };
const MONTHS = { 3: 'III', 4: 'IV', 5: 'V', 6: 'VI', 7: 'VII', 8: 'VIII', 9: 'IX', 10: 'X' };
let charts = [];

function scoreColor(s) { return s === null || s === undefined ? '#8a948d' : s >= 60 ? '#2e8b57' : s >= 40 ? '#c9a100' : s >= 25 ? '#e07b00' : '#c62828'; }

function gauge(score, level) {
  const s = score ?? 0; const a = Math.PI * (1 - s / 100);
  const x = 100 + 80 * Math.cos(a), y = 105 - 80 * Math.sin(a);
  return `<svg viewBox="0 0 200 120" role="img" aria-label="Indeks sytuacji wodnej ${score ?? 'brak'} na 100">
    <path d="M20 105 A80 80 0 0 1 180 105" fill="none" stroke="#e3e9e5" stroke-width="18" stroke-linecap="round"/>
    <path d="M20 105 A80 80 0 0 1 ${x.toFixed(1)} ${y.toFixed(1)}" fill="none" stroke="${LVL_COLORS[level] || '#8a948d'}" stroke-width="18" stroke-linecap="round"/>
    <text x="100" y="98" text-anchor="middle" font-size="34" font-weight="800" fill="#1d2b22">${score ?? '–'}</text>
    <text x="100" y="116" text-anchor="middle" font-size="10" fill="#5d6b62">0 = susza · 100 = brak niedoboru</text></svg>`;
}

function sketch(report) {
  const geom = report.parcel.geometry; const feats = report.step1_assessment.terrain?.features?.features || [];
  const rings = geom.type === 'Polygon' ? [geom.coordinates[0]] : geom.coordinates.map(p => p[0]);
  const all = rings.flat();
  const lat0 = all.reduce((a, c) => a + c[1], 0) / all.length; const k = Math.cos(lat0 * Math.PI / 180);
  let minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity;
  all.forEach(([x, y]) => { minx = Math.min(minx, x * k); maxx = Math.max(maxx, x * k); miny = Math.min(miny, y); maxy = Math.max(maxy, y); });
  const pad = 0.15 * Math.max(maxx - minx, maxy - miny);
  minx -= pad; maxx += pad; miny -= pad; maxy += pad;
  const W = 600, Hh = 260, sc = Math.min(W / (maxx - minx), Hh / (maxy - miny));
  const P = ([x, y]) => `${((x * k - minx) * sc + (W - (maxx - minx) * sc) / 2).toFixed(1)},${((maxy - y) * sc + (Hh - (maxy - miny) * sc) / 2).toFixed(1)}`;
  const poly = (ring, attrs) => `<polygon points="${ring.map(P).join(' ')}" ${attrs}/>`;
  const polys = (g, attrs) => (g.type === 'Polygon' ? [g.coordinates] : g.type === 'MultiPolygon' ? g.coordinates : []).map(p => poly(p[0], attrs)).join('');
  let out = '';
  feats.forEach(f => {
    const kind = f.properties.kind;
    if (kind === 'wet_zone') out += polys(f.geometry, 'fill="#7fd3ea" fill-opacity=".5" stroke="none"');
    if (kind === 'flow_path') out += polys(f.geometry, 'fill="#1565c0" fill-opacity=".7" stroke="none"');
    if (kind === 'depression') out += polys(f.geometry, 'fill="#3d8bfd" fill-opacity=".7" stroke="#0b5ed7"');
  });
  rings.forEach(r => { out += poly(r, 'fill="none" stroke="#c49a00" stroke-width="3"'); });
  feats.filter(f => f.properties.kind === 'outlet').forEach(f => { const [x, y] = P(f.geometry.coordinates).split(','); out += `<circle cx="${x}" cy="${y}" r="6" fill="#d32f2f" stroke="#fff" stroke-width="2"/>`; });
  const mPerPx = 111320 / sc; const bar = Math.pow(10, Math.floor(Math.log10(mPerPx * 120))); const bpx = bar / mPerPx;
  return `<svg viewBox="0 0 ${W} ${Hh}" role="img" aria-label="Szkic działki z elementami retencji">${out}
    <g transform="translate(${W - 30},30)"><path d="M0 -18 L7 6 L0 0 L-7 6 Z" fill="#333"/><text y="20" text-anchor="middle" font-size="12">N</text></g>
    <g transform="translate(15,${Hh - 15})"><rect width="${bpx.toFixed(1)}" height="5" fill="#333"/><text y="-4" font-size="11">${bar >= 1000 ? bar / 1000 + ' km' : bar + ' m'}</text></g></svg>`;
}

// EGiB soil valuation class: e.g. "RIIIa (gleby orne dobre, wyższa retencja) → 192–202 mm w granicach kategorii IUNG"
function bonitationText(b) {
  if (!b) return '–';
  const cls = Object.keys(b.classes || {});
  if (!cls.length) return `brak – ${esc(b.reason || 'brak danych')}`;
  let t = esc(b.text || cls.join(', '));
  if (b.applied && b.subrange_mm) t += `<br><small>retencja doprecyzowana do ${n0(b.subrange_mm[0])}–${n0(b.subrange_mm[1])} mm w granicach kategorii IUNG (${n0(b.iung_range_mm[0])}–${n0(b.iung_range_mm[1])} mm)${b.shift_mm ? `, korekta ${b.shift_mm > 0 ? '+' : ''}${n0(b.shift_mm)} mm` : ''}${b.equal_shares ? '; ewidencja nie podaje powierzchni konturów – równe udziały klas' : ''}</small>`;
  else if (!b.applied) t += '<br><small>nie użyto – brak kategorii IUNG</small>';
  return t;
}

// Soil compaction chosen in the advanced options and its effect computed for this parcel
function compactionText(c) {
  if (!c || c.level === 'none') return 'brak (nie wskazano w opcjach analizy)';
  const rows = [`<b>${esc(c.label)}</b> (współczynnik gęstości DF = ${n0(c.df, 1)})`];
  if (c.taw_100cm_loss_mm !== undefined) rows.push(`woda użyteczna 0–100 cm: ${n0(c.taw_100cm_uncompacted_mm)} → ${n0(c.taw_100cm_uncompacted_mm - c.taw_100cm_loss_mm)} mm (−${n0(c.taw_100cm_loss_mm)} mm, −${n0(c.taw_100cm_loss_pct)}%)`);
  if (c.taw_root_zone_mm !== undefined && c.taw_root_zone_mm !== null) rows.push(`w strefie korzeni (${n0(c.root_depth_m, 1)} m): ${n0(c.taw_root_zone_uncompacted_mm)} → ${n0(c.taw_root_zone_mm)} mm`);
  if (c.ks_0_50cm_mm_h_uncompacted) rows.push(`przewodnictwo nasycone (0–50 cm): ${n0(c.ks_0_50cm_mm_h_uncompacted, 1)} → ${n0(c.ks_0_50cm_mm_h, 1)} mm/h`);
  if (c.cn2_uncompacted !== undefined) rows.push(`CN ${n0(c.cn2_uncompacted)} → ${n0(c.cn2)}; spływ ${n0(c.runoff_mm_year_uncompacted)} → ${n0(c.runoff_mm_year)} mm/rok; dni stresu w sezonie ${n0(c.stress_days_uncompacted)} → ${n0(c.stress_days)}`);
  rows.push(`próg stresu p niższy o ${n0(c.p_reduction, 2)} (przybliżenie)`);
  return rows[0] + rows.slice(1).map(r => `<br><small>${r}</small>`).join('');
}

function stat(title, value, sub) { return `<div class="stat"><div class="t">${esc(title)}</div><div class="v">${value}</div><div class="s">${sub || ''}</div></div>`; }

function recCard(r) {
  return `<article class="rec p${r.priority}">
    <h4><span>${esc(r.title)}</span><span class="pill ${r.priority === 1 ? 'lvl-alert' : r.priority === 2 ? 'lvl-warning' : 'lvl-ok'}">${r.priority === 1 ? 'pilne / ważne' : r.priority === 2 ? 'zalecane' : 'do rozważenia'}</span></h4>
    <p class="act">${esc(r.action)}</p>
    <div class="why"><b>Dlaczego (dane z Twojej działki):</b> ${esc(r.why)}</div>
    ${r.effect ? `<div class="meta2"><b>Efekt:</b> ${esc(r.effect)}</div>` : ''}
    ${r.when ? `<div class="meta2"><b>Kiedy:</b> ${esc(r.when)}</div>` : ''}
    ${r.ref ? `<div class="meta2"><b>Podstawa:</b> ${esc(r.ref)}</div>` : ''}
    ${r.map_feature && r.map_feature !== 'ndmi_grid' ? `<button class="link no-print" data-focus="${esc(r.map_feature)}">Pokaż na mapie</button>` : ''}
  </article>`;
}

const vline = {
  id: 'vline', afterDraw(chart, args, opts) {
    if (opts.index === undefined) return;
    const x = chart.scales.x.getPixelForValue(opts.index); const { top, bottom } = chart.chartArea; const c = chart.ctx;
    c.save(); c.strokeStyle = '#333'; c.setLineDash([4, 4]); c.beginPath(); c.moveTo(x, top); c.lineTo(x, bottom); c.stroke();
    c.fillStyle = '#333'; c.font = '11px sans-serif'; c.fillText(opts.label || 'data analizy', x + 4, top + 12); c.restore();
  },
};

function waterChart(el, ch) {
  const ia = ch.analysis_index;
  const labels = ch.dates.map(d => d.slice(5));
  const fut = ch.rel_water_plan.map((v, i) => i >= ia ? v : null);
  const irr = ch.irrigation_plan.map((v, i) => (i >= ia && v > 0) ? v : null);
  charts.push(new Chart(el, {
    data: {
      labels, datasets: [
        { type: 'line', label: 'Woda dostępna w strefie korzeni [%]', data: ch.rel_water, borderColor: '#2e8b57', backgroundColor: 'rgba(46,139,87,.12)', fill: true, pointRadius: 0, tension: .2, yAxisID: 'y' },
        { type: 'line', label: 'Z planem nawadniania [%]', data: fut, borderColor: '#1f6fb2', borderDash: [6, 4], pointRadius: 0, yAxisID: 'y' },
        { type: 'line', label: 'Próg stresu wodnego (1 − p)', data: ch.threshold, borderColor: '#c62828', borderDash: [3, 3], pointRadius: 0, yAxisID: 'y' },
        ...(ch.rel_water_open ? [{ type: 'line', label: 'Bilans bez korekty radarowej [%]', data: ch.rel_water_open.map((v, i) => i <= ia ? v : null), borderColor: '#8a948d', borderDash: [2, 3], pointRadius: 0, yAxisID: 'y' }] : []),
        ...(ch.s1_obs ? [{ type: 'line', label: 'Radar Sentinel-1 (przeskalowany) [%]', data: ch.s1_obs, borderColor: '#7b1fa2', backgroundColor: '#7b1fa2', showLine: false, pointRadius: 4, pointStyle: 'triangle', yAxisID: 'y' }] : []),
        { type: 'bar', label: 'Opad [mm]', data: ch.precip, backgroundColor: 'rgba(31,111,178,.45)', yAxisID: 'y2' },
        { type: 'bar', label: 'Planowane nawadnianie [mm]', data: irr, backgroundColor: '#ff8f00', yAxisID: 'y2' },
      ] },
    options: { responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
      scales: { y: { min: 0, max: 105, title: { display: true, text: '% wody dostępnej' } }, y2: { position: 'right', beginAtZero: true, grid: { drawOnChartArea: false }, title: { display: true, text: 'mm' } }, x: { ticks: { maxTicksLimit: 12 } } },
      plugins: { vline: { index: ia }, legend: { labels: { boxWidth: 12, font: { size: 11 } } } } },
    plugins: [vline],
  }));
}

function radarCard(rad) {
  if (!rad) return '';
  const l = rad.latest;
  const corr = rad.used_in_balance
    ? `${rad.correction_mm >= 0 ? '+' : ''}${n0(rad.correction_mm, 0)} mm (deficyt w strefie korzeni: ${n0(rad.dr_open_mm)} → ${n0(rad.dr_assim_mm)} mm)`
    : `bez korekty – ${esc(rad.reason || 'brak danych')}`;
  return `<div class="card" style="margin-top:1rem"><h3>Radar Sentinel-1 – wilgotność gleby przez chmury</h3>
    ${rad.available ? `<p>${esc(rad.short || '')}</p><dl class="kv">
      ${l ? `<dt>Ostatnia obserwacja</dt><dd>${fmtDate(l.date)} (${l.days_ago} dni temu, orbita ${esc(l.orbit)})</dd>
      <dt>Wierzchnia warstwa (0–5 cm)</dt><dd>${n0(l.ssm_pct)}% skali sucho–mokro tej działki</dd>
      <dt>Strefa korzeni (SWI)</dt><dd>${l.swi_pct === null || l.swi_pct === undefined ? '–' : n0(l.swi_pct) + '%'}</dd>
      <dt>Roślinność (VH−VV ${n0(l.cross_ratio_db, 1)} dB)</dt><dd>${esc(l.vegetation)}</dd>` : ''}
      <dt>Korekta bilansu wodnego</dt><dd>${corr}</dd>
      <dt>Zgodność radaru z bilansem (3 lata)</dt><dd>${rad.r_swi_model === null || rad.r_swi_model === undefined ? '–' : 'r = ' + n0(rad.r_swi_model, 2)}${rad.n_updates ? ` · korekt w 60 dniach: ${rad.n_updates}` : ''}</dd>
      <dt>Dane</dt><dd>${n0(rad.scenes_found)} scen w 3 latach, odczytano ${n0(rad.scenes_read)} (z widoczną glebą: ${n0(rad.n_soil)}); odniesienia sucho/mokro ${n0(rad.dry_db, 1)} / ${n0(rad.wet_db, 1)} dB</dd></dl>
      <p class="small-note">${esc(rad.method || '')}. ${esc(rad.qc || '')}. Fioletowe trójkąty na wykresie wody w glebie to obserwacje radaru przeskalowane do bilansu.</p>`
    : `<p>${esc(rad.reason || 'brak danych')}</p>`}</div>`;
}

function satChart(el, sat) {
  const s = sat.series || [];
  charts.push(new Chart(el, { type: 'line', data: { labels: s.map(x => x.date.slice(5)), datasets: [
    { label: 'NDVI (zieleń łanu)', data: s.map(x => x.ndvi), borderColor: '#2e8b57', tension: .2 },
    { label: 'NDVI oczekiwane dla fazy uprawy', data: s.map(x => x.ndvi_expected), borderColor: '#9ccc65', borderDash: [5, 4] },
    { label: 'NDMI (uwodnienie)', data: s.map(x => x.ndmi), borderColor: '#1f6fb2', tension: .2 } ] },
    options: { responsive: true, maintainAspectRatio: false, scales: { y: { min: -0.2, max: 1 } }, plugins: { legend: { labels: { boxWidth: 12, font: { size: 11 } } } } } }));
}

function riskChart(el, vul) {
  const ms = vul.monthly_stress || {}; const keys = Object.keys(ms).sort((a, b) => a - b);
  charts.push(new Chart(el, { type: 'bar', data: { labels: keys.map(k => MONTHS[k]), datasets: [
    { label: '% sezonów z ≥5 dniami stresu wodnego', data: keys.map(k => Math.round(ms[k].probability * 100)), backgroundColor: keys.map(k => ms[k].probability >= .6 ? '#c62828' : ms[k].probability >= .4 ? '#e07b00' : '#9ccc65') } ] },
    options: { responsive: true, maintainAspectRatio: false, scales: { y: { min: 0, max: 100, title: { display: true, text: '%' } } }, plugins: { legend: { display: false } } } }));
}

function mlChart(el, ml) {
  const t = ml.trajectory; const labels = [ml.issued_from.slice(5), ...t.map(x => x.date.slice(5))];
  const ds = [
    { label: 'P90', data: [ml.current_value, ...t.map(x => x.q90)], borderColor: 'rgba(31,111,178,.2)', backgroundColor: 'rgba(31,111,178,.15)', fill: '+1', pointRadius: 0 },
    { label: 'P10', data: [ml.current_value, ...t.map(x => x.q10)], borderColor: 'rgba(31,111,178,.2)', pointRadius: 0 },
    { label: 'Prognoza AI (mediana)', data: [ml.current_value, ...t.map(x => x.q50)], borderColor: '#1f6fb2', pointRadius: 2 },
  ];
  charts.push(new Chart(el, { type: 'line', data: { labels, datasets: ds }, options: { responsive: true, maintainAspectRatio: false,
    scales: { y: { title: { display: true, text: 'wilgotność strefy korzeniowej (0–1)' } } }, plugins: { legend: { labels: { boxWidth: 12, font: { size: 11 }, filter: i => i.text.startsWith('Prognoza') } } } } }));
}

export function renderReport(el, r, handlers) {
  charts.forEach(c => c.destroy()); charts = [];
  const s1 = r.step1_assessment; const sit = s1.situation; const wb = s1.water_balance; const vul = s1.vulnerability || {};
  const plan = r.step3_irrigation.plan; const sat = s1.satellite || {}; const iung = s1.soil?.iung || {}; const prof = s1.soil?.profile || {};
  const terr = s1.terrain || {}; const ml = s1.ml_forecast; const p = r.parcel; const kbw = s1.kbw_current_period; const roll = s1.kbw_rolling_60d;
  const decision = !wb.in_season ? { cls: 'off', ico: '⏸', t: 'Poza sezonem – nie nawadniaj', s: 'Skup się na zatrzymaniu wody zimowej (krok 2).' }
    : plan.late_stage_stop ? { cls: 'off', ico: '⏸', t: 'Faza dojrzewania – nie nawadniaj', s: `Zużyto ${n0(plan.depletion_pct)}% wody dostępnej, ale w tej fazie nawadnianie jest niecelowe.` }
    : plan.irrigate_now ? { cls: 'go', ico: '💧', t: `Nawadniaj teraz: ok. ${n0(plan.dose_net_mm)} mm netto`, s: `brutto ok. ${n0(plan.dose_gross_mm)} mm (${n0(plan.dose_gross_mm * 10)} m³/ha), ${esc(plan.method)}` }
      : { cls: 'wait', ico: '✓', t: 'Na razie nie nawadniaj', s: plan.next_irrigation_date ? `Prognozowany termin: ${fmtDate(plan.next_irrigation_date)} (ok. ${n0(plan.next_dose_net_mm)} mm)` : 'W ciągu 14 dni nawadnianie nie powinno być potrzebne.' };
  const comps = Object.entries(sit.components || {}).map(([k, c]) => c ? `<div class="comp"><span>${esc(COMP_NAMES[k] || k)}${c.weight ? ` <span class="tag">waga ${Math.round(c.weight * 100)}%</span>` : ''}</span>
      <span class="b"><i style="width:${c.score ?? 0}%;background:${scoreColor(c.score)}"></i></span><b>${c.score ?? '–'}</b>
      <small>${esc(c.label)} · ${esc(c.source || '')}</small></div>` : '').join('');
  const seasons = (vul.seasons || []).map(s => `<tr class="${(vul.kbw_drought_years || []).includes(s.year) ? 'drought' : ''}"><td>${s.year}</td><td class="r">${n0(s.precip_mm)}</td><td class="r">${n0(s.etc_mm)}</td><td class="r">${n0(s.deficit_mm)}</td><td class="r">${s.stress_days}</td><td class="r">${n0(s.yield_reduction_pct, 0)}%</td><td class="r">${n0(s.irrigation_need_mm)}</td><td class="r">${(vul.kbw_drought_years || []).includes(s.year) ? 'tak' : '–'}</td></tr>`).join('');
  const kbwYear = (s1.kbw_history || {})[String(new Date(r.analysis_date).getFullYear())] || [];
  const kbwRows = kbwYear.map(k => `<tr class="${k.drought ? 'drought' : ''}"><td>${esc(k.period)}</td><td class="r">${n0(k.precip_mm)}</td><td class="r">${n0(k.et0_mm)}</td><td class="r"><b>${n0(k.kbw_mm)}</b></td><td class="r">${k.threshold_mm ?? '–'}</td><td>${k.threshold_mm === null ? 'brak progu' : k.drought ? '<b>susza</b>' : 'brak suszy'}</td></tr>`).join('');
  const ranking = (s1.crop_drought_ranking || []).map(x => `<tr><td>${esc(x.crop)}</td><td class="r">${Math.round(x.share * 100)}%</td></tr>`).join('');
  const gauges = (s1.hydrology?.gauges || []).map(g => `<li>${esc(g.station)} (${esc(g.river)}), ${g.distance_km} km: stan ${g.level_cm ?? '–'} cm${g.pct_of_warning ? ` (${g.pct_of_warning}% stanu ostrzegawczego)` : ''}</li>`).join('');
  const warns = (s1.hydrology?.warnings || []).map(w => `<li><b>${esc(w.event)}</b> – ${esc((w.areas || []).join('; '))}</li>`).join('');
  const lat = sat.latest;
  const srcRows = (r.data_sources || []).map(s => `<tr><td><b>${esc(s.name)}</b><br><small>${esc(s.category)}</small></td><td>${esc(s.used_for)}${s.details ? `<br><small>${esc(s.details)}</small>` : ''}</td><td>${esc(s.mode)}</td><td><small>${esc(s.licence)}</small></td><td>${s.status === 'ok' ? '✓' : esc(s.status)}</td></tr>`).join('');
  const recsHtml = (arr) => arr && arr.length ? `<div class="recs">${arr.map(recCard).join('')}</div>` : '<p class="small-note">Brak rekomendacji w tej grupie dla bieżących warunków.</p>';
  const evRows = (plan.events || []).map(e => `<tr><td>${fmtDate(e.date)}</td><td class="r">${n0(e.net_mm)}</td><td class="r">${n0(e.gross_mm)}</td><td class="r">${n0(e.gross_mm * 10)}</td></tr>`).join('');
  const pers = ml?.personalized;

  el.innerHTML = `
  <div class="rhead">
    <div>
      <h2>Raport wodny działki ${esc(p.id)}</h2>
      <div class="meta">${esc(p.voivodeship)} · gm. ${esc(p.commune)} · obręb ${esc(p.region)} · dz. ${esc(p.parcel)} · ${n0(p.area_ha, 2)} ha<br>
      Uprawa: <b>${esc(r.crop.name)}</b> · data analizy: <b>${fmtDate(r.analysis_date)}</b> · wygenerowano ${new Date(r.generated_at).toLocaleString('pl-PL')} · czas obliczeń ${n0(r.timings_s.total, 1)} s</div>
    </div>
    <div class="actions">
      <button class="btn" data-act="print">Drukuj / zapisz PDF</button>
      <button class="btn ghost" data-act="json">Pobierz dane (JSON)</button>
      <button class="btn ghost" data-act="link">Kopiuj link do raportu</button>
    </div>
  </div>

  <section class="sec">
    <h2>Podsumowanie</h2>
    <div class="summary">
      <div class="gauge">${gauge(sit.score, sit.level)}<div class="lbl" style="color:${LVL_COLORS[sit.level]}">${esc(sit.label)}</div>
        <div class="small-note">pewność oceny: <b>${esc(sit.confidence || '–')}</b> (zgodność ${Object.values(sit.components || {}).filter(c => c && c.score !== null && c.score !== undefined).length} niezależnych wskaźników)</div></div>
      <div>
        <div class="grid3">
          ${stat(wb.in_season ? 'Woda dostępna dla roślin' : 'Zapas wody w profilu gleby', `${n0(wb.in_season ? wb.rel_water_pct : wb.profile_fill_pct)}%`, wb.in_season ? `${n0(wb.dr_mm)} z ${n0(wb.taw_root_mm)} mm zużyte · faza: ${esc(wb.stage_name)}` : `brakuje ok. ${n0(wb.profile_deficit_mm)} mm do pełnego nasycenia · ${esc(wb.stage_name)}`)}
          ${stat('KBW – bilans opad − parowanie', `${n0(kbw ? kbw.kbw_mm : roll.kbw_mm)} mm`, kbw ? `okres ${esc(kbw.period)}, próg suszy ${kbw.threshold_mm ?? '–'} mm → <b>${kbw.threshold_mm === null ? 'brak progu' : kbw.drought ? 'SUSZA' : 'brak suszy'}</b>` : `ostatnie 60 dni (poza okresem monitoringu suszy 21.III–30.IX)`)}
          ${stat('Ryzyko suszy (10 sezonów)', esc(vul.level || '–'), vul.n_seasons ? `susza wg KBW w ${(vul.kbw_drought_years || []).length}/${(vul.kbw_years_considered || []).length} lat · ryzyko: ${esc(vul.risk_period_text || '–')}` : '')}
        </div>
        <div class="decision ${decision.cls}" style="margin-top:.8rem"><span class="ico">${decision.ico}</span><div><h3>${decision.t}</h3><div>${decision.s}</div></div></div>
        <h3 style="margin-top:.8rem">Przyczyny sytuacji</h3>
        <ul class="causes">${(s1.causes || []).map(c => `<li>${esc(c)}</li>`).join('')}</ul>
        ${sit.disagreement ? `<p class="why" style="margin-top:.5rem"><b>Uwaga – niezgodność danych:</b> ${esc(sit.disagreement)}</p>` : ''}
      </div>
    </div>
  </section>

  <section class="sec">
    <h2><span class="num">1</span> Ocena stanu wilgotności</h2>
    <div class="grid2">
      <div><h3>Składowe oceny</h3>${comps}
        <p class="small-note">Indeks jest średnią ważoną niezależnych wskaźników (0–100). Rozrzut wskaźników: ${n0(sit.spread)} pkt – im mniejszy, tym większa pewność.</p></div>
      <div><h3>Woda w glebie: 90 dni wstecz i 14 dni naprzód</h3><div class="chartbox"><canvas id="ch-water"></canvas></div>
        <p class="small-note">Kolejne dni: ${esc(r.horizon_kind)}. Bilans FAO-56 z uwzględnieniem fazy rozwoju (Kc = ${n0(wb.kc, 2)}, korzenie ${n0(wb.root_depth_m, 2)} m).</p></div>
    </div>
    <div class="grid3" style="margin-top:1rem">
      <div class="card"><h3>Gleba</h3><dl class="kv">
        <dt>Kategoria IUNG</dt><dd>${esc(iung.dominant_label || 'brak danych')}</dd>
        <dt>Udział kategorii</dt><dd>${Object.entries(iung.parcel_shares || {}).map(([k, v]) => `${esc(iung.legend?.[k]?.label?.split('–')[0] || k)}: ${Math.round(v * 100)}%`).join(', ') || '–'}</dd>
        <dt>Woda użyteczna 0–100 cm</dt><dd>${n0(prof.taw_100cm_mm)} mm</dd>
        <dt>Klasa bonitacyjna (EGiB)</dt><dd>${bonitationText(s1.soil?.bonitation)}</dd>
        <dt>Zagęszczenie gleby</dt><dd>${compactionText(s1.soil?.compaction)}</dd>
        <dt>Uziarnienie (SoilGrids)</dt><dd>${esc(prof.texture_class || '–')} (piasek ${n0(prof.sand_topsoil_pct)}%, ił ${n0(prof.clay_topsoil_pct)}%)</dd>
        <dt>C org. (0–30 cm)</dt><dd>${n0(prof.soc_topsoil_pct, 1)}%</dd>
        <dt>Grupa hydrologiczna</dt><dd>${prof.hsg_effective && prof.hsg_effective !== prof.hsg ? `${esc(prof.hsg)} → ${esc(prof.hsg_effective)} (zagęszczenie)` : esc(prof.hsg)} (CN = ${n0(wb.cn2)})</dd></dl>
        ${(prof.notes || []).map(n => `<p class="small-note">${esc(n)}</p>`).join('')}</div>
      <div class="card"><h3>Satelita Sentinel-2</h3>${lat ? `<dl class="kv">
        <dt>Zobrazowanie</dt><dd>${fmtDate(lat.date)} (${lat.age_days} dni temu)</dd>
        <dt>NDVI / oczekiwane</dt><dd>${n0(lat.ndvi, 2)} / ${n0(lat.ndvi_expected, 2)}</dd>
        <dt>NDMI</dt><dd>${n0(lat.ndmi, 2)} – ${esc(lat.ndmi_class)}</dd>
        <dt>Anomalia vs lata ubiegłe</dt><dd>${lat.ndmi_anomaly_z !== undefined ? `NDMI z = ${n0(lat.ndmi_anomaly_z, 1)}, NDVI z = ${n0(lat.ndvi_anomaly_z, 1)}` : 'za mało danych'}</dd></dl>
        <p class="small-note">${esc(lat.canopy_comment || '')}. ${esc(lat.ndmi_explanation || '')}</p>
        <div class="chartbox small"><canvas id="ch-sat"></canvas></div>` : `<p>${esc(sat.status || 'brak danych')}</p>`}</div>
      <div class="card"><h3>Teren i wody</h3><dl class="kv">
        <dt>Model terenu</dt><dd>${esc(terr.source || 'brak')}</dd>
        <dt>Wysokość</dt><dd>${n0(terr.elevation_min)}–${n0(terr.elevation_max)} m n.p.m.</dd>
        <dt>Spadek średni / P90</dt><dd>${n0(terr.slope_mean_pct, 1)}% / ${n0(terr.slope_p90_pct, 1)}% (w kierunku ${esc(terr.downslope_direction || '–')})</dd>
        <dt>Zagłębienia</dt><dd>${n0((terr.depression_share || 0) * 100, 1)}% działki, ~${n0(terr.depression_volume_m3)} m³</dd>
        <dt>Spływ powierzchniowy</dt><dd>~${n0(s1.annual_runoff_mm)} mm/rok</dd>
        <dt>Las / wody w promieniu 1 km</dt><dd>${n0((iung.context_1km?.forest || 0) * 100)}% / ${n0((iung.context_1km?.water || 0) * 100, 1)}%</dd></dl>
        ${gauges ? `<p class="small-note"><b>Wodowskazy IMGW:</b></p><ul class="small-note">${gauges}</ul>` : ''}
        ${warns ? `<p class="small-note"><b>Ostrzeżenia IMGW:</b></p><ul class="small-note">${warns}</ul>` : ''}
        <div class="sketch">${sketch(r)}</div></div>
    </div>
    ${radarCard(s1.sentinel1)}
    <div class="grid2" style="margin-top:1rem">
      <div><h3>Klimatyczny bilans wodny ${new Date(r.analysis_date).getFullYear()} – metodyka SMSR (IUNG-PIB)</h3>
        ${kbwRows ? `<table><thead><tr><th>Okres 6 dekad</th><th class="r">Opad</th><th class="r">ET0</th><th class="r">KBW</th><th class="r">Próg</th><th>Ocena</th></tr></thead><tbody>${kbwRows}</tbody></table>` : '<p class="small-note">Brak zakończonych okresów monitoringu suszy (21.III–30.IX) przed datą analizy.</p>'}
        <p class="small-note">SPI-30: ${s1.spi30 ? `${n0(s1.spi30.value, 2)} (${esc(s1.spi30.class)}; ${n0(s1.spi30.precip_mm)} mm wobec ${n0(s1.spi30.normal_mm)} mm)` : '–'} · SPI-90: ${s1.spi90 ? `${n0(s1.spi90.value, 2)} (${esc(s1.spi90.class)})` : '–'} · ET0 30 dni: ${n0(s1.et0_30d_mm)} mm (${n0(s1.et0_30d_percentile)}. percentyl)</p></div>
      <div><h3>Prognoza AI wilgotności gleby (14 dni)</h3>${ml ? `<div class="chartbox small"><canvas id="ch-ml"></canvas></div>
        <p class="small-note">${esc(ml.summary || '')} ${esc(ml.agreement_text)}. Model: ${esc(ml.model)}; trafność na danych testowych 2023–2025: poprawa względem prognozy „bez zmian” o ${n0((ml.test_skill_vs_persistence || 0) * 100)}%, pokrycie przedziału 80%: ${n0((ml.test_coverage_80 || 0) * 100)}%.</p>
        ${pers?.scores_rmse ? `<h4>Prognoza dla Twojej działki</h4>
          <p><b>${esc(pers.method)}</b> · ${pers.n_observations} dni z pomiarem. Na ${fmtDate(pers.forecast[0].date)}: ${n0(pers.forecast[0].value, 1)} % obj.</p>
          ${pers.validation_days ? `<p class="small-note">Wybrano metodę z najmniejszym błędem jednodniowym na ${pers.validation_days} późniejszych dniach pomiarowych. Porównanie retrospektywne wykorzystuje historyczną pogodę.</p>
          <table><thead><tr><th>Metoda</th><th>RMSE (p.p.)</th></tr></thead><tbody>${Object.entries(pers.scores_rmse).map(([method, score]) => `<tr><td>${esc(method)}</td><td>${n0(score, 3)}</td></tr>`).join('')}</tbody></table>` : '<p class="small-note">Kalibracja wstępna. Porównanie metod rozpocznie się po sześciu dniach z użytecznym pomiarem.</p>'}` : pers ? `<p class="small-note"><b>Model douczony na ${pers.n_observations} pomiarach z działki</b> (${esc(pers.method)}): błąd LOO ${n0(pers.loo_rmse, 1)} ${esc(pers.unit)} wobec ${n0(pers.rmse_mean_only, 1)} bez modelu. Prognoza na ${fmtDate(pers.forecast[pers.forecast.length - 1].date)}: ${n0(pers.forecast[pers.forecast.length - 1].value, 1)} ${esc(pers.unit)}.</p>` : ''}`
        : '<p class="small-note">Prognoza modelu AI niedostępna dla tej analizy.</p>'}</div>
    </div>
  </section>

  <section class="sec">
    <h2>Podatność działki na niedobory wody – ostatnie ${vul.n_seasons || 0} sezonów</h2>
    <div class="grid2">
      <div>
        <div class="grid3">
          ${stat('Poziom podatności', esc(vul.level || '–'), `lata z suszą wg KBW: ${(vul.kbw_drought_years || []).join(', ') || 'brak'}`)}
          ${stat('Typowy spadek plonu bez nawadniania', `${n0(vul.median_yield_reduction_pct)}%`, `najgorszy rok ${vul.worst_year || '–'}: ${n0(vul.worst_yield_reduction_pct)}% (FAO-33)`)}
          ${stat('Potrzeby nawadniania netto', `${n0(vul.irrigation_need_median_mm)} mm`, `rok suchy (P80): ${n0(vul.irrigation_need_p80_mm)} mm`)}
        </div>
        <h3 style="margin-top:.8rem">Kiedy brakuje wody? ${vul.risk_period_text ? `– najczęściej ${esc(vul.risk_period_text)}` : ''}</h3>
        <div class="chartbox small"><canvas id="ch-risk"></canvas></div>
      </div>
      <div>
        <div style="overflow-x:auto"><table><thead><tr><th>Rok</th><th class="r">Opad w sezonie</th><th class="r">ETc</th><th class="r">Niedobór</th><th class="r">Dni stresu</th><th class="r">Spadek plonu</th><th class="r">Nawadn. [mm]</th><th class="r">Susza KBW</th></tr></thead><tbody>${seasons}</tbody></table></div>
        <p class="small-note">Symulacja bilansu wodnego dla wybranej uprawy w każdym z sezonów (ten sam kalendarz uprawy). Wiersze wyróżnione: susza wg progów KBW dla tej uprawy i kategorii gleby.</p>
        ${ranking ? `<details><summary>Częstość suszy (KBW) dla innych upraw na tej glebie</summary><table><thead><tr><th>Grupa upraw</th><th class="r">% lat z suszą</th></tr></thead><tbody>${ranking}</tbody></table></details>` : ''}
      </div>
    </div>
  </section>

  <section class="sec">
    <h2><span class="num">2</span> Rekomendacje: zatrzymanie wody i agrotechnika</h2>
    <h3>Retencja – zatrzymanie wody na działce i w gospodarstwie</h3>${recsHtml(r.step2_recommendations.retencja)}
    <h3 style="margin-top:1rem">Agrotechnika – ograniczenie strat wilgoci</h3>${recsHtml(r.step2_recommendations.agrotechnika)}
    <h3 style="margin-top:1rem">Monitoring</h3>${recsHtml(r.step2_recommendations.monitoring)}
  </section>

  <section class="sec">
    <h2><span class="num">3</span> Nawadnianie</h2>
    <div class="decision ${decision.cls}"><span class="ico">${decision.ico}</span><div><h3>${decision.t}</h3><div>${decision.s}</div></div></div>
    ${evRows ? `<h3 style="margin-top:.8rem">Plan na 14 dni (jeśli nie spadnie więcej deszczu niż w prognozie)</h3><table><thead><tr><th>Data</th><th class="r">Dawka netto [mm]</th><th class="r">Dawka brutto [mm]</th><th class="r">m³/ha</th></tr></thead><tbody>${evRows}</tbody></table>` : ''}
    <div style="margin-top:.8rem">${recsHtml(r.step3_irrigation.recommendations)}</div>
    <div class="card no-print"><h3>Masz czujnik wilgotności gleby? Douczaj model na swojej działce</h3>
      <p class="small-note">Wpisz pomiary (wilgotność objętościowa w %, np. z sondy TDR/FDR na 20 cm) lub wykonane nawadnianie. Model AI dopasuje prognozę do Twojej działki (sieć pozostaje zamrożona, dopasowywana jest warstwa wyjściowa). Nie zapisujemy danych osobowych – tylko numer działki i wartości.</p>
      <form class="obsform" id="obs-form">
        <div><label for="obs-date">Data</label><input type="date" id="obs-date" required></div>
        <div><label for="obs-type">Rodzaj</label><select id="obs-type"><option value="soil_moisture_pct">Wilgotność gleby [% obj.]</option><option value="rainfall_mm">Dobowa suma opadu [mm]</option><option value="irrigation">Nawadnianie netto [mm do gleby]</option></select></div>
        <div><label for="obs-val">Wartość</label><input type="number" id="obs-val" min="0" max="500" step="0.1" required></div>
        <button class="btn small" type="submit">Dodaj</button>
      </form>
      <div id="obs-list" class="small-note"></div>
      <button class="btn small ghost" id="obs-rerun" type="button">Przelicz analizę z moimi danymi</button>
    </div>
  </section>

  <section class="sec">
    <h2>Źródła danych, ograniczenia i niepewność</h2>
    <div style="overflow-x:auto"><table><thead><tr><th>Źródło</th><th>Do czego użyto</th><th>Tryb / data danych</th><th>Licencja</th><th>Status</th></tr></thead><tbody>${srcRows}</tbody></table></div>
    <h3 style="margin-top:1rem">Ograniczenia tego raportu</h3>
    <ul class="causes">${(r.limitations || []).map(l => `<li>${esc(l)}</li>`).join('')}</ul>
    <h3 style="margin-top:1rem">Jak zweryfikować wynik?</h3>
    <ul class="causes"><li>Porównaj KBW i ocenę suszy z komunikatem SMSR IUNG-PIB dla swojej gminy (susza.iung.pulawy.pl).</li>
      <li>Sprawdź wilgotność gleby w terenie (próba „na wałeczek” / tensjometr) w strefach zaznaczonych na mapie.</li>
      <li>Zapisz pomiary z czujnika w sekcji „Douczaj model” – raport pokaże błąd prognozy względem Twoich pomiarów.</li></ul>
    <p class="small-note">Raport ma charakter doradczy i nie zastępuje oficjalnych komunikatów o suszy ani decyzji administracyjnych. Identyfikator raportu: ${esc(r.id)}.</p>
  </section>`;

  waterChart(el.querySelector('#ch-water'), r.chart);
  if (lat && sat.series?.length) satChart(el.querySelector('#ch-sat'), sat);
  if (vul.monthly_stress) riskChart(el.querySelector('#ch-risk'), vul);
  if (ml) mlChart(el.querySelector('#ch-ml'), ml);
  el.querySelectorAll('[data-focus]').forEach(b => b.addEventListener('click', () => handlers.focus(b.dataset.focus)));
  el.querySelector('[data-act=print]').addEventListener('click', () => window.print());
  el.querySelector('[data-act=json]').addEventListener('click', () => {
    const blob = new Blob([JSON.stringify(r, null, 1)], { type: 'application/json' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `raport_${r.parcel.id.replace(/[^\w.-]/g, '_')}_${r.analysis_date}.json`; a.click();
  });
  el.querySelector('[data-act=link]').addEventListener('click', async () => {
    const url = location.href; // the link carries parcel, crop and date – the analysis is computed again
    try { await navigator.clipboard.writeText(url); handlers.toast('Skopiowano link do raportu.'); } catch { handlers.toast(url); }
  });
  handlers.bindObservations(el, r);
}
