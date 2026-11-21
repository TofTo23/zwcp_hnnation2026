// Default (simple) view: one clear watering decision for today, with original HydroPlon Modern SaaS + Agrotech stats.
import { ICONS as LI } from './icons.js';
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const n0 = (v) => (v === null || v === undefined) ? '–' : Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 0 });
const n1 = (v) => (v === null || v === undefined) ? '–' : Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 1 });
const DAY = (s) => new Date(s).toLocaleDateString('pl-PL', { weekday: 'short', day: 'numeric', month: 'numeric' });

const ICONS = {
  now: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>',
  later: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
  none: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>',
  off: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="10"/><line x1="10" y1="15" x2="10" y2="9"/><line x1="14" y1="15" x2="14" y2="9"/></svg>'
};

const STYLE = {
  now: ['go', ICONS.now],
  later: ['soon', ICONS.later],
  none: ['wait', ICONS.none],
  off: ['off', ICONS.off]
};

export function renderAdvice(el, r) {
  const a = r.advice || {};
  const wb = r.step1_assessment?.water_balance || {};
  const [cls, ico] = STYLE[a.decision] || ['off', ICONS.off];
  const today = new Date().toISOString().slice(0, 10);
  const when = r.analysis_date === today ? `Zalecenie na dziś, ${new Date(r.analysis_date).toLocaleDateString('pl-PL')}`
    : `Analiza archiwalna na dzień ${new Date(r.analysis_date).toLocaleDateString('pl-PL')}`;
  const pct = Math.max(0, Math.min(100, a.water_pct ?? 0));
  const dailyEt0 = (a.et0_next7_mm !== null && a.et0_next7_mm !== undefined) ? a.et0_next7_mm / 7 : null;
  // bar scale: 7 mm/day ≈ upper range of daily reference evapotranspiration in Poland
  const et0Pct = dailyEt0 === null ? 0 : Math.max(3, Math.min(100, (dailyEt0 / 7) * 100));
  const rootCm = wb.root_depth_m ? Math.round(wb.root_depth_m * 100) : null;
  const tawMm = wb.taw_root_mm ?? null;
  const availMm = tawMm === null ? null : Math.max(0, Math.round(tawMm * (pct / 100)));
  const pFrac = r.step3_irrigation?.plan?.p;
  const stressPct = (pFrac !== undefined && pFrac !== null) ? Math.round((1 - pFrac) * 100) : null;
  // Gauge zones from the water balance of this crop and stage: stress below (1 − p)·100 % of available water
  // (FAO-56 Ks < 1); "full" above 90 % – the refill target of the irrigation plan.
  const FULL = 90;
  const thr = wb.in_season && stressPct !== null ? Math.min(stressPct, FULL - 5) : null;
  const statusCls = thr === null ? (pct >= FULL ? 'hp-badge-blue' : 'hp-badge-green')
    : pct < thr ? 'hp-badge-red' : pct < FULL ? 'hp-badge-green' : 'hp-badge-blue';
  const statusTxt = thr === null ? (pct >= FULL ? 'Pełny zapas' : 'Poza sezonem uprawy')
    : pct < thr ? 'Stres wodny' : pct < FULL ? 'Bez stresu' : 'Pełny zapas';
  const synop = r.step1_assessment?.hydrology?.synop || null;
  const s1 = r.step1_assessment?.sentinel1 || {};
  const s1l = s1.latest || null;
  const s1Date = s1l ? new Date(s1l.date).toLocaleDateString('pl-PL', { day: 'numeric', month: 'numeric' }) : '';

  const dose = a.dose_net_mm ? `
    <div class="dose">
      <div><span class="t">Dawka na pole</span><b>${n0(a.dose_net_mm)} mm</b><span class="s">tyle wody ma dotrzeć do gleby</span></div>
      <div><span class="t">Ustaw na ${esc(a.method)}</span><b>${n0(a.dose_gross_mm)} mm</b><span class="s">z uwzględnieniem strat (${n0(a.m3_per_ha)} m³/ha)</span></div>
      <div><span class="t">Na całą działkę</span><b>${n0(a.m3_parcel)} m³</b><span class="s">${(r.parcel.area_ha).toLocaleString('pl-PL', { maximumFractionDigits: 2 })} ha</span></div>
    </div>` : '';

  const plan = (a.events || []).length > 1 || (a.decision === 'now' && (a.events || []).length) ? `
    <div class="plan"><b>Plan na 14 dni</b> (jeśli pogoda będzie jak w prognozie):
      <ul>${a.events.map(e => `<li>${DAY(e.date)} – ${n0(e.net_mm)} mm</li>`).join('')}</ul></div>` : '';

  const soilProfileCard = `
    <div class="hp-stat-card">
      <div class="hp-card-head">
        <div>
          <span class="hp-card-title">Profil wilgotności (FAO-56)</span>
          <span class="hp-card-sub">Strefa korzeniowa · ${esc(r.crop.name)}</span>
        </div>
        <span class="hp-status-badge ${statusCls}">${statusTxt}</span>
      </div>

      <div class="hp-hero-readout">
        <strong>${n0(pct)}%</strong>
        <span>${esc(a.water_label || 'woda dostępna dla korzeni')}</span>
      </div>

      <div class="hp-seg-wrap" role="img" aria-label="Wilgotność gleby ${n0(pct)}%">
        <div class="hp-seg-bar">
          <div class="hp-seg-red" style="flex:${thr === null ? 0 : thr}"></div>
          <div class="hp-seg-green" style="flex:${thr === null ? FULL : FULL - thr}"></div>
          <div class="hp-seg-blue" style="flex:${100 - FULL}"></div>
        </div>
        <div class="hp-seg-pin" style="left: ${pct}%"></div>
      </div>

      <div class="hp-seg-labels">
        <span class="lbl-red">${thr === null ? '' : `Stres (&lt;${thr}%)`}</span>
        <span class="lbl-green">${thr === null ? 'Zapas w profilu glebowym' : `Bez stresu (${thr}–${FULL}%)`}</span>
        <span class="lbl-blue">Pełny (&gt;${FULL}%)</span>
      </div>

      <div class="hp-mini-strip">
        <div><span class="ms-l">Głębokość korzeni</span><strong class="ms-v">${rootCm === null ? '–' : rootCm + ' cm'}</strong></div>
        <div><span class="ms-l">Zapas w glebie</span><strong class="ms-v">${availMm === null ? '–' : `${availMm} / ${n0(tawMm)} mm`}</strong></div>
        <div><span class="ms-l">Próg stresu</span><strong class="ms-v">${stressPct === null ? '–' : stressPct + '%'}</strong></div>
      </div>
    </div>
  `;

  const tempColor = (c) => c < 10 ? '#0284c7' : c < 20 ? '#16a34a' : c <= 27 ? '#ea580c' : '#dc2626';
  const humColor = (h) => h < 40 ? '#ea580c' : h <= 70 ? '#0d9488' : '#2563eb';
  const airTemp = (synop && synop.temperature_c !== null && synop.temperature_c !== undefined) ? synop.temperature_c : null;
  const ssmPct = s1l ? s1l.ssm_pct : null;
  const rain3 = Number(a.rain_next3_mm ?? 0);
  const rain14 = Number(a.rain_next14_mm ?? 0);
  const hasRain = rain3 > 0.1 || rain14 > 0.1;
  const rainSvg = hasRain
    ? '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#2563eb" stroke-width="2"><path d="M20 16.58A5 5 0 0 0 18 7h-1.26A8 8 0 1 0 4 15.25"/><line x1="8" y1="19" x2="8" y2="21"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="16" y1="19" x2="16" y2="21"/></svg>'
    : '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#64748b" stroke-width="2"><path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z"/></svg>';

  const agrometeoCard = `
    <div class="hp-stat-card">
      <div class="hp-card-head">
        <div>
          <span class="hp-card-title">Warunki agrometeo</span>
          <span class="hp-card-sub">${synop ? `IMGW ${esc(synop.station)} (${n0(synop.distance_km)} km) · ${esc(synop.date)} ${esc(synop.hour)}:00` : `IMGW &amp; NASA POWER · ${esc(r.parcel.commune || r.parcel.region || '')}`}</span>
        </div>
        ${airTemp !== null ? `<span class="hp-temp-pill">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="${tempColor(airTemp)}" stroke-width="2"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/></svg>
          ${airTemp > 0 ? '+' : ''}${n1(airTemp)}°C
        </span>` : ''}
      </div>

      <div class="hp-bento-grid">
        <div class="hp-kpi-tile">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#16a34a" stroke-width="2"><path d="M14 14.76V3.5a2.5 2.5 0 0 0-5 0v11.26a4.5 4.5 0 1 0 5 0z"/></svg>
          <div><span class="kl">Zużycie wody przez uprawę</span><strong class="kv">${wb.in_season ? n1(wb.etc_mm_day) + ' mm/d' : '–'}</strong></div>
        </div>
        <div class="hp-kpi-tile">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="${ssmPct !== null ? humColor(ssmPct) : '#64748b'}" stroke-width="2"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>
          <div><span class="kl">Wierzchnia gleba (radar${s1Date ? ', ' + esc(s1Date) : ''})</span><strong class="kv">${ssmPct !== null ? n0(ssmPct) + '%' : '–'}</strong></div>
        </div>
        <div class="hp-kpi-tile">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#0284c7" stroke-width="2"><path d="M9.59 4.59A2 2 0 1 1 11 8H2m10.59 11.41A2 2 0 1 0 14 16H2m15.73-8.27A2.5 2.5 0 1 1 19.5 12H2"/></svg>
          <div><span class="kl">Wiatr (IMGW)</span><strong class="kv">${synop && synop.wind_ms !== null && synop.wind_ms !== undefined ? n1(synop.wind_ms) + ' m/s' : '–'}</strong></div>
        </div>
        <div class="hp-kpi-tile">
          ${rainSvg}
          <div><span class="kl">Opad (3 / 14 dni)</span><strong class="kv">${n0(a.rain_next3_mm)} / ${n0(a.rain_next14_mm)} mm</strong></div>
        </div>
      </div>

      <div class="hp-et0-box">
        <div class="hp-et0-head">
          <span>Parowanie dzienne (ET0)</span>
          <strong>${dailyEt0 === null ? '–' : `${n1(dailyEt0)} mm/d (${n0(a.et0_next7_mm)} mm / 7 dni)`}</strong>
        </div>
        <div class="hp-et0-track"><div class="hp-et0-fill" style="width:${et0Pct}%"></div></div>
      </div>
    </div>
  `;

  const ic = (k) => LI[k];
  const landWarn = r.landuse && r.landuse.warning ? r.landuse.warning : r.landuse && r.landuse.is_agricultural === null ? r.landuse.detail : '';
  const decIcon = { now: 'drop', later: 'clock', none: 'check', off: 'pause' }[a.decision] || 'info';
  const statusColor = statusCls === 'hp-badge-red' ? 'var(--red)' : statusCls === 'hp-badge-blue' ? 'var(--blue)' : 'var(--g)';

  // next 14 days from the analysis date; a day shows a dose only if the plan has an event on it
  const ev = new Map((a.events || []).map(e => [e.date, e.net_mm]));
  const start = new Date(r.analysis_date + 'T12:00:00Z');
  const days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(start); d.setUTCDate(d.getUTCDate() + i);
    const iso = d.toISOString().slice(0, 10);
    const mm = ev.get(iso);
    return `<div class="day${mm ? ' w' : ''}">${d.toLocaleDateString('pl-PL', { weekday: 'short', timeZone: 'UTC' })}
      <b>${d.toLocaleDateString('pl-PL', { day: '2-digit', month: '2-digit', timeZone: 'UTC' })}</b><div class="mm">${mm ? n0(mm) + ' mm' : '–'}</div></div>`;
  }).join('');
  // first planned irrigation beyond the 7 visible days
  const end = new Date(start); end.setUTCDate(end.getUTCDate() + 7);
  const nxt = (a.events || []).find(e => e.date >= end.toISOString().slice(0, 10));
  const later = nxt ? `<p class="small-note">Kolejne podlewanie: ${new Date(nxt.date + 'T12:00:00Z').toLocaleDateString('pl-PL', { day: 'numeric', month: 'long', timeZone: 'UTC' })} – ${n0(nxt.net_mm)} mm</p>` : '';

  el.innerHTML = `
    <div class="small-note">${esc(when)}</div>
    <div class="dec ${cls}"><span class="ico">${ic(decIcon)}</span><div><h2>${esc(a.headline)}</h2><p>${esc(a.reason)}</p></div></div>
    <div class="ringrow">
      <div class="ring" style="--p:${pct}%" role="img" aria-label="Woda dostępna dla korzeni ${n0(pct)}%"><div><b>${n0(pct)}%</b><small>woda dla korzeni</small></div></div>
      <div class="kv">
        <div>Uprawa <b>${esc(r.crop.name.replace(/\s*\(.*\)\s*$/, ''))}</b></div>
        ${a.stage ? `<div>Faza <b>${esc(a.stage)}</b></div>` : ''}
        <div>Stan <b style="color:${statusColor}">${esc(statusTxt)}</b></div>
      </div>
    </div>
    ${a.dose_net_mm ? `<div class="dose2">
      <div><small>Ustaw na urządzeniu${a.method ? ` (${esc(a.method)})` : ''}</small><b>${n0(a.dose_gross_mm)} mm</b></div>
      <div><small>Na całą działkę</small><b>${n0(a.m3_parcel)} m³</b></div></div>` : ''}
    <div class="plan2"><h3>Plan podlewania – 7 dni</h3><div class="days">${days}</div>
      ${later}</div>
    ${landWarn ? `<p class="tip2"><span class="ico i-orange">${ic('warn')}</span>${esc(landWarn)}</p>` : ''}
    <div class="fm-actions">
      <button class="hp-btn ghost small" type="button" id="btn-mobile-qr">Na telefon (QR)</button>
      <button class="hp-btn ghost small" type="button" id="btn-print-simple">Drukuj / PDF</button>
    </div>
    <details class="hp-more" id="fm-log"><summary>Zapisz podlewanie / porównaj z czekaniem</summary><div class="hp-more-body" id="fm-log-body"></div></details>
    <details class="hp-more" id="fm-more"><summary>Więcej szczegółów</summary>
      <div class="hp-more-body" id="fm-more-body">
        ${a.tip ? `<p class="tip2"><span class="ico i-blue">${ic('info')}</span>${esc(a.tip)}</p>` : ''}
        <p class="small-note">Plan zakłada pogodę jak w prognozie${a.forecast_source ? ` (${esc(a.forecast_source)})` : ''}.</p>
        ${dose}
        <div class="hp-stats-grid">${soilProfileCard}${agrometeoCard}</div>
        ${(a.notes || []).map(n => `<p class="tip2"><span class="ico i-blue">${ic('info')}</span>${esc(n)}</p>`).join('')}
        ${a.radar ? `<p class="tip2"><span class="ico i-blue">${ic('info')}</span>${esc(a.radar)}</p>` : ''}
        <p class="small-note">Obliczono z danych IMGW, NASA POWER (prognoza: ${esc(a.forecast_source)}), gleby IUNG/SoilGrids, Sentinel-2 i Sentinel-1.</p>
      </div>
    </details>
  `;
}

// Weather card: big temperature + simple line icons in a 3-column grid. Only values present in the report are shown.
export function renderBubbles(el, r) {
  const a = r.advice || {};
  const synop = r.step1_assessment?.hydrology?.synop || null;
  const has = (v) => v !== null && v !== undefined;
  const temp = synop && has(synop.temperature_c) ? synop.temperature_c : null;
  const rain3 = has(a.rain_next3_mm) ? a.rain_next3_mm : null;
  const items = [];
  if (synop && has(synop.wind_ms)) items.push(['wind', `${n1(synop.wind_ms)} m/s`, 'Wiatr']);
  if (has(a.water_pct)) items.push(['drop', `${n0(a.water_pct)}%`, 'Wilgotność gleby']);
  if (rain3 !== null) items.push(['rain', `${n0(rain3)} mm`, 'Deszcz 3 dni']);
  if (has(a.rain_next14_mm)) items.push(['rain', `${n0(a.rain_next14_mm)} mm`, 'Deszcz 14 dni']);
  if (has(a.et0_next7_mm)) items.push(['sun', `${n1(a.et0_next7_mm / 7)} mm`, 'Parowanie / dzień']);
  if (temp === null && !items.length) { el.innerHTML = ''; el.classList.add('hidden'); return; }
  // picture follows the rain forecast only (no cloud-cover data is claimed)
  const rainy = rain3 !== null && rain3 >= 1;
  const src = synop ? `IMGW ${esc(synop.station)}` : 'prognoza i bilans wody';
  el.innerHTML = `<div class="wx hp-card">
      <div class="wx-top">
        <div><span class="wx-title">Pogoda dziś</span>
          ${temp !== null ? `<div class="wx-temp">${n0(temp)}°</div>` : `<div class="wx-sub">${rainy ? 'Deszcz w prognozie' : 'Bez deszczu w 3 dni'}</div>`}
          <small class="wx-src">${src}</small></div>
        <span class="wx-art" aria-hidden="true">${rainy ? LI.cloudRain : LI.cloudSun}</span>
      </div>
      <div class="wx-grid">${items.map(([k, v, t]) => `<div class="wx-it">${LI[k]}<b>${v}</b><small>${t}</small></div>`).join('')}</div>
    </div>`;
  el.classList.remove('hidden');
}
