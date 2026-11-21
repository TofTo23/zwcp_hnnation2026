// Farmer views: 3-step KOWR flow (1. Diagnosis, 2. Retention without irrigation, 3. Optional irrigation plan)
// + Field Mode (PWA checklist) + Report charts & flashcards.
// Everything shown comes strictly from the live API report; missing fields are omitted instead of guessed.
import { ICONS } from './icons.js';

/* global Chart */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const n0 = (v) => Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 0 });
const n1 = (v) => Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 1 });
const DAY = (s) => new Date(s + 'T12:00:00Z').toLocaleDateString('pl-PL', { day: 'numeric', month: 'short' });
const MONTHS = ['sty', 'lut', 'mar', 'kwi', 'maj', 'cze', 'lip', 'sie', 'wrz', 'paź', 'lis', 'gru'];
const charts = {};
const draw = (key, canvas, cfg) => {
  charts[key]?.destroy();
  if (!window.Chart || !canvas) return;
  charts[key] = new Chart(canvas, cfg);
};
const C = { ink: '#0f172a', muted: '#475569', line: '#e2e8f0', blue: '#1d4ed8', blueFill: 'rgba(29,78,216,.12)', red: '#b91c1c', green: '#15803d' };

/* ---------- Default 3-step KOWR view ---------- */
export function renderAdvice(el, r, opts = {}) {
  const a = r.advice || {};
  const s1 = r.step1_assessment || {};
  const sit = s1.situation || {};
  const vul = s1.vulnerability || {};
  const terr = s1.terrain || null;
  const causes = Array.isArray(s1.causes) ? s1.causes.filter(Boolean).slice(0, 2) : [];

  const today = new Date().toISOString().slice(0, 10);
  const when = r.analysis_date === today ? 'Analiza na dziś'
    : `Analiza archiwalna na dzień ${new Date(r.analysis_date + 'T12:00:00Z').toLocaleDateString('pl-PL')}`;

  // --- KARTA 1: Stan wody dziś (Diagnoza) ---
  const hasScore = typeof sit.score === 'number' && Number.isFinite(sit.score);
  const score = hasScore ? Math.max(0, Math.min(100, Math.round(sit.score))) : null;
  const scoreLvl = score === null ? 'wait' : score < 35 ? 'bad' : score < 55 ? 'warn' : 'ok';
  const droughtYrs = Array.isArray(vul.kbw_drought_years) ? vul.kbw_drought_years.length : null;
  const nSeasons = vul.n_seasons || (Array.isArray(vul.kbw_years_considered) ? vul.kbw_years_considered.length : null);
  const vulParts = [];
  if (droughtYrs !== null && nSeasons) vulParts.push(`Susza w ${droughtYrs} z ${nSeasons} lat`);
  if (vul.risk_period_text) vulParts.push(`najczęściej: ${vul.risk_period_text}`);
  if (vul.median_yield_reduction_pct > 0) vulParts.push(`mediana strat plonu: ${n0(vul.median_yield_reduction_pct)}%`);

  const ch = r.chart || {};
  const hasChart = Array.isArray(ch.dates) && Array.isArray(ch.rel_water) && ch.dates.length > 2;

  const card1 = `
    <div class="kowr-card kowr-diag">
      <div class="kowr-head">
        <span class="kowr-step">1</span>
        <div>
          <h3>Stan wody dziś</h3>
          <small>${esc(when)} · ${esc(r.crop?.name || '')}</small>
        </div>
        ${score !== null ? `<span class="kowr-score ${scoreLvl}">${score} / 100</span>` : ''}
      </div>
      ${score !== null ? `
        <div class="sit-meter" role="img" aria-label="Indeks sytuacji wodnej ${score} na 100">
          <div class="sit-bar"><i class="sb-r"></i><i class="sb-y"></i><i class="sb-g"></i></div>
          <span class="sit-pin" style="left:${score}%"></span>
        </div>
        <div class="sit-lbl"><b>${esc(sit.label || '')}</b>${sit.confidence ? ` <span>(pewność: ${esc(sit.confidence)})</span>` : ''}</div>
      ` : ''}
      ${causes.length ? `<ul class="kowr-causes">${causes.map(c => `<li>${esc(c)}</li>`).join('')}</ul>` : ''}
      ${vulParts.length ? `<p class="kowr-vul"><b>Historia 10 lat na tej działce:</b> ${esc(vulParts.join(' · '))}</p>` : ''}
      ${hasChart ? `<div class="sw-chart">
        <div class="sw-head"><b>Woda w glebie</b><span class="sw-leg"><i class="l-blue"></i>zapas dla korzeni <i class="l-red"></i>próg stresu</span></div>
        <div class="sw-canvas"><canvas id="sw-canvas" aria-label="Wykres zapasu wody w glebie: ostatnie 30 dni i prognoza"></canvas></div>
      </div>` : ''}
    </div>`;

  // --- KARTA 2: Jak zatrzymać wodę bez podlewania (Retencja i agrotechnika) ---
  const retRecs = [
    ...(r.step2_recommendations?.retencja || []),
    ...(r.step2_recommendations?.agrotechnika || []),
  ].filter(x => x && x.title).sort((x, y) => (x.priority ?? 9) - (y.priority ?? 9)).slice(0, 3);

  const terrChips = [];
  if (terr && Number(terr.depression_volume_m3) > 0) {
    terrChips.push(`<span><b>${n0(terr.depression_volume_m3)} m³</b> pojemności zagłębień</span>`);
  }
  if (terr && terr.downslope_direction) {
    const slp = terr.slope_mean_pct != null ? ` (spadek śr. ${n1(terr.slope_mean_pct)}%)` : '';
    terrChips.push(`<span>Spływ: <b>${esc(terr.downslope_direction)}</b>${esc(slp)}</span>`);
  }
  const hasNmtFeatures = Boolean(terr?.features?.features?.length);
  const checkKey = `hydroplon.fieldcheck.${r.parcel?.id || 'x'}`;
  let checkedMap = {};
  try { checkedMap = JSON.parse(localStorage.getItem(checkKey) || '{}') || {}; } catch { checkedMap = {}; }

  const card2 = `
    <div class="kowr-card kowr-ret">
      <div class="kowr-head">
        <span class="kowr-step">2</span>
        <div>
          <h3>Jak zatrzymać wodę bez podlewania</h3>
          <small>Retencja i agrotechnika policzone z NMT i gleby tej działki</small>
        </div>
      </div>
      ${terrChips.length ? `<div class="ret-metrics">${terrChips.join('')}</div>` : ''}
      ${retRecs.length ? `
        <ul class="ret-list">
          ${retRecs.map((item, idx) => {
            const id = `rc-${idx}`;
            const isChecked = Boolean(checkedMap[item.title]);
            return `<li class="ret-item ${isChecked ? 'done' : ''}">
              <label class="ret-check-wrap">
                <input type="checkbox" class="ret-chk" data-title="${esc(item.title)}" id="${id}" ${isChecked ? 'checked' : ''}>
                <div>
                  <b>${esc(item.title)}</b>
                  ${item.action ? `<p>${esc(item.action)}</p>` : ''}
                </div>
              </label>
            </li>`;
          }).join('')}
        </ul>` : '<p class="hint">Brak dodatkowych zaleceń retencyjnych dla tej daty.</p>'}
      ${hasNmtFeatures ? `<button type="button" class="hp-btn ghost small ret-map-btn" id="btn-show-nmt-2d">${ICONS.pin} Pokaż spływ i zagłębienia na mapie 2D</button>` : ''}
    </div>`;

  // --- KARTA 3: Plan nawadniania (opcjonalnie – dla upraw z deszczownią) ---
  const cls = { now: 'go', later: 'soon', none: 'wait', off: 'off' }[a.decision] || 'off';
  const ico = { now: 'drop', later: 'clock', none: 'check', off: 'pause' }[a.decision] || 'info';
  const dose = a.dose_net_mm ? `<div class="dose2">
      <div><small>Dawka netto / na maszynę</small><b>${n0(a.dose_net_mm)} / ${n0(a.dose_gross_mm)} mm</b></div>
      <div><small>Na całą działkę</small><b>${n0(a.m3_parcel)} m³</b></div></div>` : '';
  const nextEvents = (a.events || []).slice(0, 3);
  const eventsHtml = nextEvents.length ? `<div class="kowr-events"><span>Terminy (14 dni):</span>${nextEvents.map(e => `<b>${DAY(e.date)} · ${n0(e.net_mm)} mm</b>`).join('')}</div>` : '';
  const notesHtml = (a.notes || []).map(n => `<p class="kowr-note">${esc(n)}</p>`).join('');

  const card3 = `
    <div class="kowr-card kowr-irr">
      <div class="kowr-head">
        <span class="kowr-step">3</span>
        <div>
          <h3>Plan nawadniania</h3>
          <small>Opcjonalnie – dla upraw z deszczownią lub linią kroplującą</small>
        </div>
      </div>
      <div class="dec ${cls}"><span class="ico">${ICONS[ico]}</span><div><h4>${esc(a.headline)}</h4><p>${esc(a.reason)}</p></div></div>
      ${dose}
      ${eventsHtml}
      ${notesHtml}
    </div>`;

  const isField = document.body.classList.contains('field-mode');
  el.innerHTML = `
    <div class="kowr-stack">
      ${card1}
      ${card2}
      ${card3}
    </div>
    <div class="fm-actions">
      <button class="hp-btn small" type="button" id="btn-mobile-qr">Zabierz w pole (Kod QR)</button>
      <button class="hp-btn ghost small" type="button" id="btn-field-mode">${isField ? 'Wyjdź z Trybu Polowego' : 'Tryb Polowy'}</button>
      <button class="hp-btn ghost small" type="button" id="btn-print-simple">Drukuj / PDF</button>
      <button class="hp-btn ghost small" type="button" id="btn-export-json">JSON</button>
    </div>`;

  // Persist field checklist items locally (no login / no personal data)
  el.querySelectorAll('.ret-chk').forEach(chk => {
    chk.addEventListener('change', () => {
      const t = chk.dataset.title;
      if (chk.checked) checkedMap[t] = true; else delete checkedMap[t];
      chk.closest('.ret-item')?.classList.toggle('done', chk.checked);
      try { localStorage.setItem(checkKey, JSON.stringify(checkedMap)); } catch { /* ignore */ }
    });
  });

  el.querySelector('#btn-show-nmt-2d')?.addEventListener('click', () => opts.onShowMapLayers?.());
  el.querySelector('#btn-export-json')?.addEventListener('click', () => opts.onExportJson?.());
  el.querySelector('#btn-field-mode')?.addEventListener('click', () => opts.onFieldMode?.());

  if (!hasChart) return;
  const i0 = Math.max(0, (ch.analysis_index ?? ch.dates.length - 1) - 30);
  const iEnd = Math.min(ch.dates.length, (ch.analysis_index ?? 0) + 15);
  const idx = [...Array(iEnd - i0).keys()].map(k => k + i0);
  const ai = ch.analysis_index ?? -1;
  const labels = idx.map(i => { const d = new Date(ch.dates[i] + 'T12:00:00Z'); return `${d.getUTCDate()}.${String(d.getUTCMonth() + 1).padStart(2, '0')}`; });
  const past = idx.map(i => i <= ai ? ch.rel_water[i] : null);
  const future = idx.map(i => i >= ai ? (ch.rel_water_plan?.[i] ?? ch.rel_water[i]) : null);
  const thr = Array.isArray(ch.threshold) ? idx.map(i => ch.threshold[i]) : [];
  const todayLabel = idx.indexOf(ai);
  draw('sw', el.querySelector('#sw-canvas'), {
    type: 'line',
    data: {
      labels,
      datasets: [
        { label: 'Zapas wody', data: past, borderColor: C.blue, backgroundColor: C.blueFill, fill: true, tension: .35, pointRadius: 0, borderWidth: 3 },
        { label: 'Prognoza', data: future, borderColor: C.blue, borderDash: [6, 5], fill: false, tension: .35, pointRadius: 0, borderWidth: 2.5 },
        ...(thr.length ? [{ label: 'Próg stresu', data: thr, borderColor: C.red, borderDash: [3, 4], pointRadius: 0, borderWidth: 1.5, fill: false }] : [])
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${n0(c.parsed.y)}%` } } },
      scales: {
        y: { min: 0, max: 100, ticks: { callback: (v) => v + '%', color: C.muted, font: { size: 11 }, stepSize: 50 }, grid: { color: C.line } },
        x: { ticks: { color: C.muted, font: { size: 11 }, maxTicksLimit: 6, maxRotation: 0 }, grid: { display: false } }
      }
    },
    plugins: [{
      id: 'today', afterDatasetsDraw(chart) {
        if (todayLabel < 0) return;
        const x = chart.scales.x.getPixelForValue(todayLabel); const { top, bottom } = chart.chartArea; const ctx = chart.ctx;
        ctx.save(); ctx.strokeStyle = C.ink; ctx.lineWidth = 1; ctx.setLineDash([2, 3]);
        ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, bottom); ctx.stroke(); ctx.setLineDash([]);
        ctx.fillStyle = C.ink; ctx.font = '600 11px Inter, sans-serif'; ctx.textAlign = 'center'; ctx.fillText('dziś', x, top + 10); ctx.restore();
      }
    }]
  });
}

/* ---------- Report: dry months + tips as flashcards ---------- */
export function renderInsights(el, r) {
  const v = r.step1_assessment?.vulnerability || {};
  const ms = v.monthly_stress || {};
  const months = Object.keys(ms).map(Number).sort((a, b) => a - b);
  const recs = Object.values(r.step2_recommendations || {}).flat()
    .filter(x => x && x.title)
    .sort((a, b) => (a.priority ?? 9) - (b.priority ?? 9));

  el.innerHTML = `
    ${months.length ? `<section class="hp-card ins-card">
      <h3>Kiedy najczęściej brakuje wody</h3>
      <p class="ins-sub">${v.risk_period_text ? `Najczęściej <b>${esc(v.risk_period_text)}</b>. ` : ''}Na podstawie ostatnich ${n0(v.n_seasons || months.length)} sezonów na tej działce.</p>
      <div class="ins-canvas"><canvas id="dry-canvas" aria-label="Wykres: w ilu latach brakowało wody w danym miesiącu"></canvas></div>
    </section>` : ''}
    ${recs.length ? `<section class="hp-card ins-card">
      <div class="fc-head"><h3>Porady dla Twojego pola</h3><span class="fc-count" aria-live="polite"></span></div>
      <div class="fc-card" tabindex="0"></div>
      <div class="fc-nav">
        <button type="button" class="hp-round fc-prev" aria-label="Poprzednia porada">${ICONS.chev}</button>
        <div class="fc-dots"></div>
        <button type="button" class="hp-round fc-next" aria-label="Następna porada">${ICONS.chev}</button>
      </div>
    </section>` : ''}`;

  if (months.length) {
    const pct = months.map(m => Math.round((ms[m].probability || 0) * 100));
    draw('dry', el.querySelector('#dry-canvas'), {
      type: 'bar',
      data: {
        labels: months.map(m => MONTHS[m - 1]),
        datasets: [{ data: pct, borderRadius: 10, maxBarThickness: 34,
          backgroundColor: pct.map(p => p >= 70 ? C.red : p >= 40 ? '#c2410c' : '#93c5fd') }]
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `brak wody w ${c.parsed.y}% lat` } } },
        scales: {
          y: { min: 0, max: 100, ticks: { callback: (x) => x + '%', color: C.muted, stepSize: 50, font: { size: 11 } }, grid: { color: C.line } },
          x: { ticks: { color: C.ink, font: { size: 12, weight: '600' } }, grid: { display: false } }
        }
      }
    });
  }

  if (!recs.length) return;
  const card = el.querySelector('.fc-card'), count = el.querySelector('.fc-count'), dots = el.querySelector('.fc-dots');
  const CAT = { retencja: ['Zatrzymaj wodę', 'i-blue', 'drop'], agrotechnika: ['Uprawa i gleba', 'i-green', 'sprout'], monitoring: ['Obserwuj', 'i-orange', 'info'] };
  dots.innerHTML = recs.map((_, i) => `<i data-i="${i}"></i>`).join('');
  let i = 0;
  const show = (k) => {
    i = (k + recs.length) % recs.length;
    const x = recs[i];
    const [cat, cc, ci] = CAT[x.category] || ['Porada', 'i-green', 'info'];
    card.innerHTML = `<div class="fc-tag"><span class="ico ${cc}">${ICONS[ci]}</span>${esc(cat)}</div>
      <h4>${esc(x.title)}</h4>
      ${x.action ? `<p class="fc-do">${esc(x.action)}</p>` : ''}
      ${x.why ? `<p class="fc-why"><b>Dlaczego:</b> ${esc(x.why)}</p>` : ''}
      ${x.when ? `<p class="fc-why"><b>Kiedy:</b> ${esc(x.when)}</p>` : ''}`;
    count.textContent = `${i + 1} / ${recs.length}`;
    dots.querySelectorAll('i').forEach((d, j) => d.classList.toggle('on', j === i));
  };
  el.querySelector('.fc-prev').addEventListener('click', () => show(i - 1));
  el.querySelector('.fc-next').addEventListener('click', () => show(i + 1));
  dots.addEventListener('click', (e) => { const d = e.target.closest('i'); if (d) show(Number(d.dataset.i)); });
  card.addEventListener('keydown', (e) => { if (e.key === 'ArrowRight') show(i + 1); if (e.key === 'ArrowLeft') show(i - 1); });
  let x0 = null;
  card.addEventListener('touchstart', (e) => { x0 = e.touches[0].clientX; }, { passive: true });
  card.addEventListener('touchend', (e) => { if (x0 === null) return; const dx = e.changedTouches[0].clientX - x0; if (Math.abs(dx) > 40) show(i + (dx < 0 ? 1 : -1)); x0 = null; });
  show(0);
}
