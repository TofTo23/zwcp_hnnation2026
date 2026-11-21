// Farmer views: (1) advice = message + soil-water chart, (2) report = dry months chart + tip flashcards.
// Everything shown comes from the analysis report; missing data hides the element instead of guessing.
import { ICONS } from './icons.js';

/* global Chart */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const n0 = (v) => Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 0 });
const MONTHS = ['sty', 'lut', 'mar', 'kwi', 'maj', 'cze', 'lip', 'sie', 'wrz', 'paź', 'lis', 'gru'];
const charts = {};
const draw = (key, canvas, cfg) => {
  charts[key]?.destroy();
  if (!window.Chart || !canvas) return;
  charts[key] = new Chart(canvas, cfg);
};
const C = { ink: '#0f172a', muted: '#475569', line: '#e2e8f0', blue: '#1d4ed8', blueFill: 'rgba(29,78,216,.12)', red: '#b91c1c', green: '#15803d' };

/* ---------- Advice: message + chart ---------- */
export function renderAdvice(el, r) {
  const a = r.advice || {};
  const cls = { now: 'go', later: 'soon', none: 'wait', off: 'off' }[a.decision] || 'off';
  const ico = { now: 'drop', later: 'clock', none: 'check', off: 'pause' }[a.decision] || 'info';
  const today = new Date().toISOString().slice(0, 10);
  const when = r.analysis_date === today ? 'Zalecenie na dziś'
    : `Analiza na dzień ${new Date(r.analysis_date).toLocaleDateString('pl-PL')}`;
  const dose = a.dose_net_mm ? `<div class="dose2">
      <div><small>Ustaw na urządzeniu</small><b>${n0(a.dose_gross_mm)} mm</b></div>
      <div><small>Na całą działkę</small><b>${n0(a.m3_parcel)} m³</b></div></div>` : '';
  const ch = r.chart || {};
  const hasChart = Array.isArray(ch.dates) && Array.isArray(ch.rel_water) && ch.dates.length > 2;

  el.innerHTML = `
    <div class="small-note">${esc(when)}</div>
    <div class="dec ${cls}"><span class="ico">${ICONS[ico]}</span><div><h2>${esc(a.headline)}</h2><p>${esc(a.reason)}</p></div></div>
    ${dose}
    ${hasChart ? `<div class="sw-chart">
      <div class="sw-head"><b>Woda w glebie</b><span class="sw-leg"><i class="l-blue"></i>zapas dla korzeni <i class="l-red"></i>próg stresu</span></div>
      <div class="sw-canvas"><canvas id="sw-canvas" aria-label="Wykres zapasu wody w glebie: ostatnie 30 dni i prognoza"></canvas></div>
    </div>` : ''}
    <div class="fm-actions"><button class="hp-btn ghost small" type="button" id="btn-mobile-qr">Wyślij na telefon (QR)</button></div>`;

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
  // swipe on touch screens
  let x0 = null;
  card.addEventListener('touchstart', (e) => { x0 = e.touches[0].clientX; }, { passive: true });
  card.addEventListener('touchend', (e) => { if (x0 === null) return; const dx = e.changedTouches[0].clientX - x0; if (Math.abs(dx) > 40) show(i + (dx < 0 ? 1 : -1)); x0 = null; });
  show(0);
}
