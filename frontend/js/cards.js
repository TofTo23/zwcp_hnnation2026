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

// small "i" icon; the explanation shows on hover or keyboard focus (and on tap on phones)
export const infoTip = (text) => `<span class="tip" tabindex="0" role="button" aria-label="Wyjaśnienie: ${esc(text)}">${ICONS.info}<span class="tip-box" role="tooltip">${esc(text)}</span></span>`;
const TIP_STATE = 'Zapas wody w glebie (0–100) to wskaźnik sytuacji wodnej działki: średnia ważona 5 wskaźników – bilansu wody w strefie korzeni FAO-56 (korygowanego radarem Sentinel-1), klimatycznego bilansu wodnego z 60 dni, opadów z 90 dni (SPI), wilgotności gleby z modelu NASA POWER i wilgotności roślin z satelity Sentinel-2. 0 = silny niedobór, 100 = brak niedoboru; poniżej 40 brakuje wody, 40–59 obserwuj, od 60 woda wystarcza.';
const head = (num, title, extra = '') => `<div class="c-head"><span class="c-num">${num}</span><h2>${esc(title)}</h2>${extra}</div>`;

/* ---------------- card 1: state of water ---------------- */
export function renderState(el, r) {
  const d = r.step1_assessment?.diagnosis || {};
  const rk = riskOf(r);
  const score = d.score;
  const title = isToday(r.analysis_date) ? 'Stan wody dziś' : `Stan wody na ${fmtDate(r.analysis_date)}`;
  const causes = (d.causes || []).slice(0, 2);
  const u = r.data_quality?.index_uncertainty;
  el.innerHTML = `<div class="st-top"><div>
      ${head(1, title, infoTip(TIP_STATE))}
      <span class="risk ${rk.cls}">${ICONS[rk.cls === 'r-low' ? 'ok' : 'warn']}${esc(rk.txt)}</span></div>
      <div class="st-score" role="img" aria-label="Zapas wody w glebie ${score ?? 'brak'} na 100${u ? `, zakres ${u.low}–${u.high}` : ''}">
        <div><b>${esc(u ? u.display : (score ?? '–'))}</b><small>/100</small></div>
        <div class="st-bar ${rk.cls}">${u ? `<span class="st-range" style="left:${u.low}%;width:${u.high - u.low}%"></span>` : ''}<i style="width:${Math.max(3, Math.min(100, score ?? 0))}%"></i></div>
        <small>Zapas wody w glebie${u ? ` · zakres ${u.low}–${u.high}` : ''}</small></div></div>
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
      ${m.action && t.step && m.action !== t.step ? `<h3>Dokładny opis</h3><p class="small">${esc(m.action)}</p>` : ''}
      <button type="button" class="btn btn-ghost btn-block" data-flip>Dlaczego to działa?</button>
    </div>
    <div class="fc-face fc-back">
      <h3>Dlaczego działa</h3>
      <p>${esc(m.works || m.effect || '')}</p>
      <h3>Na Twojej działce</h3>
      <p class="small">${esc(m.why)}</p>
      ${m.effect && m.works ? `<p class="small"><b>Efekt:</b> ${esc(m.effect)}</p>` : ''}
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

// only the amount of water: the dose now (mm, l/m², m³ for the parcel) and the water needed in a season
export function renderIrrigation(el, r) {
  const a = r.advice || {};
  const se = r.step3_irrigation?.season;
  const area = r.parcel.area_ha;
  const gross = a.dose_gross_mm || a.dose_net_mm;
  el.innerHTML = `<summary>${head(3, 'Plan nawadniania (opcjonalnie)', `<span class="c-chev">${ICONS.chev}</span>`)}
      <p class="irr-sum">${esc(irrigationSummary(r))}</p></summary>
    <div class="irr-body">
      ${a.dose_net_mm ? `<div class="irr-amt"><div><small>Dawka dla roślin</small><b>${n0(a.dose_net_mm)} mm</b><span>= ${n0(a.dose_net_mm)} l/m²</span></div>
        <div><small>Z deszczowni (ze stratami)</small><b>${n0(gross)} mm</b><span>${n0(a.m3_per_ha)} m³/ha</span></div>
        <div><small>Cała działka (${n2(area)} ha)</small><b>${n0(a.m3_parcel)} m³</b><span>${n2(area)} ha × ${n0(gross)} l/m²</span></div></div>` : ''}
      ${se ? `<p class="irr-season-line">Na cały sezon: typowo <b>${n0(se.median_mm)} mm</b> (${n0(se.m3_ha_median)} m³/ha), w roku suchym <b>${n0(se.p80_mm)} mm</b> (${n0(se.m3_parcel_p80)} m³ na działkę).</p>` : ''}
    </div>`;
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

const GROUPS = [['retencja', 'Zatrzymanie wody w glebie i na działce'], ['agrotechnika', 'Agrotechnika – ograniczenie strat wody'],
  ['nawadnianie', 'Nawadnianie (opcjonalnie)']];
export function detailMeasures(r) {
  const s2 = r.step2_recommendations || {};
  return GROUPS.map(([k, name]) => ({ key: k, name, items: (k === 'nawadnianie' ? r.step3_irrigation?.recommendations : s2[k]) || [] }))
    .filter(g => g.items.length);
}
// sources with their web pages, date and age of the newest data, accuracy, quality score; uncertainty of the
// result; missing data stated explicitly; factors not taken into account
const QCOL = (q) => q === null || q === undefined ? '#9aa39c' : q >= 80 ? '#1f6f3a' : q >= 50 ? '#c27c0e' : '#b42318';
const ageTxt = (a) => a === null || a === undefined ? '–' : a === 0 ? 'aktualne' : a === 1 ? '1 dzień' : `${a} dni`;
function qualityCard(r) {
  const q = r.data_quality; if (!q) return '';
  const u = q.index_uncertainty;
  const host = (url) => { try { return new URL(url).host.replace(/^www\./, ''); } catch { return ''; } };
  return `<section class="card det-card det-wide"><div class="dc-head"><div><h2>Źródła danych, aktualność i niepewność ${infoTip(q.method)}</h2>
      <p class="small muted">Skąd pochodzą dane, z jakiego dnia, jak są dokładne i jak bardzo można im ufać</p></div>
      ${u ? `<span class="risk ${u.level === 'niska' ? 'r-low' : u.level === 'umiarkowana' ? 'r-mid' : 'r-high'}">Niepewność wyniku: ${esc(u.level)}</span>` : ''}</div>
    ${u ? `<p class="dq-unc">${esc(u.text)}</p>` : '<p class="dq-unc">Nie można oszacować niepewności – za mało wskaźników.</p>'}
    <div class="tbl-wrap"><table class="dq-tbl"><thead><tr><th>Źródło</th><th>Dane</th><th>Dane z dnia</th><th>Wiek</th><th>Dokładność</th><th>Jakość</th></tr></thead><tbody>
      ${q.sources.map(s => `<tr class="${s.status === 'ok' ? '' : 'dq-off'}"><td><b>${esc(s.name)}</b>${s.url ? `<br><a class="link small" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(host(s.url))}</a>` : ''}</td>
        <td class="small">${esc(s.provides)}</td><td class="small">${esc(s.data_date || '–')}</td><td class="small">${ageTxt(s.age_days)}</td>
        <td class="small">${esc(s.accuracy)}${s.note ? `<br><span class="muted">${esc(s.note)}</span>` : ''}</td>
        <td>${s.status === 'ok' && s.quality_pct !== null && s.quality_pct !== undefined
          ? `<span class="dq-q"><span class="dq-bar"><i style="width:${s.quality_pct}%;background:${QCOL(s.quality_pct)}"></i></span><b style="color:${QCOL(s.quality_pct)}">${s.quality_pct}%</b></span><small class="muted">${esc(s.quality)}</small>`
          : `<span class="st-bad">${ICONS.warn}${esc(s.status)}</span>`}</td></tr>`).join('')}
    </tbody></table></div>
    <div class="sum-grid">
      <div><h3 class="h3">Brak danych w tej analizie</h3>${q.missing.length ? `<ul class="sum-list dq-miss">${q.missing.map(m => `<li>${esc(m)}</li>`).join('')}</ul>` : '<p class="small">Wszystkie potrzebne źródła odpowiedziały.</p>'}</div>
      <div><h3 class="h3">Czego analiza nie uwzględnia</h3><ul class="sum-list">${q.not_considered.map(m => `<li>${esc(m)}</li>`).join('')}</ul></div>
    </div>
    ${(r.limitations || []).length ? `<details class="dq-lim"><summary>Wszystkie ograniczenia dokładności (${r.limitations.length})${ICONS.chev}</summary><ul class="sum-list">${r.limitations.map(l => `<li>${esc(l)}</li>`).join('')}</ul></details>` : ''}
  </section>`;
}

export function renderDetails(grid, meta, r, { onOpen, isDone = () => false } = {}) {
  destroyCharts('det');
  const s1 = r.step1_assessment || {};
  const vul = s1.vulnerability || {};
  const ml = s1.ml_forecast;
  const d = s1.diagnosis || {};
  const rk = riskOf(r);
  meta.innerHTML = `${ICONS.info}<span>Działka ${esc(r.parcel.id)} • ${esc(r.crop.name)} • dane z analizy na ${fmtDate(r.analysis_date)} • wygenerowano ${new Date(r.generated_at).toLocaleString('pl-PL')}</span>`;
  const ms = vul.monthly_stress || {};
  const keys = Object.keys(ms).map(Number).filter(k => MONTHS[k]).sort((a, b) => a - b);
  const risk = new Set((vul.risk_months || []).map(Number));
  const groups = detailMeasures(r);
  const flat = groups.flatMap(g => g.items);
  const top = r.step2_recommendations?.top || [];
  let n = 0;
  const row = (m) => { const i = n++; return `<button type="button" class="m-row${isDone(m) ? ' done' : ''}" data-dm="${i}"><span class="m-ico">${measureIcon(m.title)}</span>
    <span class="m-body"><b>${esc(m.short || m.title)}</b>${m.timing ? `<span class="m-tags"><span class="tag ${m.timing.now ? 'tag-now' : 'tag-later'}">${esc(m.timing.label)}</span></span>` : ''}</span>
    <span class="m-go">${ICONS.chevR}</span></button>`; };
  grid.innerHTML = `
    <section class="card det-card det-wide"><div class="dc-head"><div><h2>Podsumowanie</h2></div>
      <span class="risk ${rk.cls}">${ICONS[rk.cls === 'r-low' ? 'ok' : 'warn']}${esc(rk.txt)} – zapas wody ${esc(r.data_quality?.index_uncertainty?.display ?? d.score ?? '–')}/100${r.data_quality?.index_uncertainty ? ` (zakres ${r.data_quality.index_uncertainty.low}–${r.data_quality.index_uncertainty.high})` : ''} ${infoTip(TIP_STATE)}</span></div>
      <div class="sum-grid">
        <div><h3 class="h3">Dlaczego taki wynik</h3>${(d.causes || []).length ? `<ul class="sum-list">${d.causes.map(c => `<li>${esc(c)}</li>`).join('')}</ul>` : '<p class="muted">Brak danych.</p>'}
          ${d.history ? `<p class="small muted">${esc(d.history)}</p>` : ''}</div>
        <div><h3 class="h3">Co zrobić</h3>${top.length ? `<ol class="sum-list">${top.map(m => `<li><b>${esc(m.short || m.title)}</b>${m.timing ? ` – ${esc(m.timing.label.toLowerCase())}` : ''}</li>`).join('')}</ol>` : ''}
          <p class="small"><b>Nawadnianie:</b> ${esc(irrigationSummary(r))}</p></div>
      </div></section>

    <section class="card det-card"><div class="dc-head"><div><h2>Historia suszy (ostatnie ${n0(vul.n_seasons || 10)} lat)</h2><p class="small muted">Odsetek sezonów z co najmniej 5 dniami stresu wodnego w miesiącu • skala 0–100</p></div>
      ${vul.risk_period_text ? `<span class="risk r-high">Największe ryzyko: ${esc(vul.risk_period_text)}</span>` : ''}</div>
      ${keys.length ? '<div class="chartbox"><canvas id="det-hist"></canvas></div>' : '<p class="muted">Za mało danych historycznych.</p>'}
      <div class="dc-stats"><div><small>Lata suszy KBW</small><b class="t-risk">${(vul.kbw_drought_years || []).length}/${(vul.kbw_years_considered || []).length || '–'}</b></div>
        <div><small>Śr. spadek plonu bez nawadniania</small><b class="t-risk">${ok(vul.median_yield_reduction_pct) ? `−${n0(vul.median_yield_reduction_pct)}%` : '–'}</b></div></div></section>

    <section class="card det-card"><div class="dc-head"><div><h2>Wilgotność strefy korzeniowej ${ml ? infoTip(`Prognoza modelu AI (Temporal Fusion Transformer) na 14 dni: linia – najbardziej prawdopodobna wartość, pas – przedział niepewności P10–P90. Skala NASA POWER GWETROOT (0–100%). ${ml.summary || ''}`) : ''}</h2>
      <p class="small muted">Prognoza na 14 dni • %</p></div></div>
      ${ml ? '<div class="chartbox"><canvas id="det-ml"></canvas></div>' : '<p class="muted">Prognoza modelu AI niedostępna dla tej analizy.</p>'}</section>

    <section class="card det-card det-wide"><div class="dc-head"><div><h2>Wszystkie sposoby zatrzymania wody i nawadniania</h2><p class="small muted">Dotknij, aby zobaczyć fiszkę: co zrobić, kiedy i dlaczego to działa</p></div></div>
      <div class="det-groups">${groups.map(g => `<div><h3 class="h3">${esc(g.name)} (${g.items.length})</h3><div class="m-list">${g.items.map(row).join('')}</div></div>`).join('')}</div></section>
    ${qualityCard(r)}`;
  grid.querySelectorAll('[data-dm]').forEach(b => b.addEventListener('click', () => onOpen && onOpen(flat, Number(b.dataset.dm))));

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
