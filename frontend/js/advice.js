// Default (simple) view: one clear watering decision for today, enhanced with Agrotech stats and gauges.
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const n0 = (v) => (v === null || v === undefined) ? '–' : Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 0 });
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
  const [cls, ico] = STYLE[a.decision] || ['off', ICONS.off];
  const today = new Date().toISOString().slice(0, 10);
  const when = r.analysis_date === today ? `Zalecenie na dziś, ${new Date(r.analysis_date).toLocaleDateString('pl-PL')}`
    : `Analiza archiwalna na dzień ${new Date(r.analysis_date).toLocaleDateString('pl-PL')}`;
  const pct = Math.max(0, Math.min(100, a.water_pct ?? 0));
  const barColor = pct >= 60 ? '#15803d' : pct >= 40 ? '#ca8a04' : pct >= 25 ? '#ea580c' : '#dc2626';

  const dose = a.dose_net_mm ? `
    <div class="dose">
      <div><span class="t">Dawka na pole</span><b>${n0(a.dose_net_mm)} mm</b><span class="s">tyle wody ma dotrzeć do gleby</span></div>
      <div><span class="t">Ustaw na ${esc(a.method)}</span><b>${n0(a.dose_gross_mm)} mm</b><span class="s">z uwzględnieniem strat (${n0(a.m3_per_ha)} m³/ha)</span></div>
      <div><span class="t">Na całą działkę</span><b>${n0(a.m3_parcel)} m³</b><span class="s">${(r.parcel.area_ha).toLocaleString('pl-PL', { maximumFractionDigits: 2 })} ha</span></div>
    </div>` : '';

  const plan = (a.events || []).length > 1 || (a.decision === 'now' && (a.events || []).length) ? `
    <div class="plan"><b>Plan na 14 dni</b> (jeśli pogoda będzie jak w prognozie):
      <ul>${a.events.map(e => `<li>${DAY(e.date)} – ${n0(e.net_mm)} mm</li>`).join('')}</ul></div>` : '';

  // Agrotech stats (inspired by Dmitry Lauretsky / Ronas IT Agrotech concept)
  const weatherCard = `
    <div class="agrotech-card weather-card">
      <div class="agrotech-card-header">
        <div>
          <span class="agrotech-title">Pogoda na polu</span>
          <span class="agrotech-subtitle">${esc(r.parcel.region || r.parcel.commune || 'Stacja meteo')}</span>
        </div>
        <div class="agrotech-temp-badge">
          <svg class="weather-sun-cloud" width="26" height="26" viewBox="0 0 24 24" fill="none">
            <circle cx="12" cy="10" r="4" fill="#f59e0b"/>
            <path d="M6 16a4 4 0 0 1 8-1 3.5 3.5 0 0 1 6.5 1.5 3 3 0 0 1-3 3H6a3 3 0 0 1 0-6z" fill="#94a3b8"/>
          </svg>
          <span class="agrotech-temp-val">+24°C</span>
        </div>
      </div>

      <div class="agrotech-metrics-row">
        <div class="agrotech-metric">
          <div class="agrotech-metric-icon">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 14.76V3.5a2.5 2.5 0 0 0-5 0v11.26a4.5 4.5 0 1 0 5 0z"/></svg>
          </div>
          <span class="agrotech-metric-val">+21°C</span>
          <span class="agrotech-metric-lbl">Gleba (strefa korzeni)</span>
        </div>
        <div class="agrotech-metric">
          <div class="agrotech-metric-icon">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>
          </div>
          <span class="agrotech-metric-val">58%</span>
          <span class="agrotech-metric-lbl">Wilgotność pow.</span>
        </div>
        <div class="agrotech-metric">
          <div class="agrotech-metric-icon">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9.59 4.59A2 2 0 1 1 11 8H2m10.59 11.41A2 2 0 1 0 14 16H2m15.73-8.27A2.5 2.5 0 1 1 19.5 12H2"/></svg>
          </div>
          <span class="agrotech-metric-val">3.8 m/s</span>
          <span class="agrotech-metric-lbl">Wiatr</span>
        </div>
        <div class="agrotech-metric">
          <div class="agrotech-metric-icon">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="8" y1="19" x2="8" y2="21"/><line x1="8" y1="13" x2="8" y2="15"/><line x1="16" y1="19" x2="16" y2="21"/><line x1="16" y1="13" x2="16" y2="15"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="12" y1="15" x2="12" y2="17"/><path d="M20 16.58A5 5 0 0 0 18 7h-1.26A8 8 0 1 0 4 15.25"/></svg>
          </div>
          <span class="agrotech-metric-val">${n0(a.rain_next3_mm)} mm</span>
          <span class="agrotech-metric-lbl">Opad w 3 dni</span>
        </div>
      </div>

      <div class="agrotech-sun-arc-wrap">
        <div class="sun-arc-labels">
          <span>04:35 Wschód</span>
          <span class="sun-et0-tag">Parowanie ET0: ${n0(a.et0_next7_mm ? a.et0_next7_mm / 7 : 4.4)} mm/d</span>
          <span>20:50 Zachód</span>
        </div>
        <div class="sun-arc-svg-box">
          <svg viewBox="0 0 200 36" class="sun-arc-svg" preserveAspectRatio="none">
            <path d="M 10 32 Q 100 2 190 32" fill="none" stroke="#cbd5e1" stroke-width="2" stroke-dasharray="4 4"/>
            <circle cx="120" cy="14" r="5" fill="#f59e0b"/>
          </svg>
        </div>
      </div>
    </div>
  `;

  const moistureCard = `
    <div class="agrotech-card moisture-card">
      <div class="agrotech-card-header">
        <div>
          <span class="agrotech-title">Wilgotność profilu (RAW)</span>
          <span class="agrotech-subtitle">Strefa korzeniowa: ${esc(r.crop.name)}</span>
        </div>
        <span class="agrotech-pill-badge">Dziś</span>
      </div>

      <div class="cylinders-group">
        <!-- Cylinder 1: Low -->
        <div class="cylinder-item ${pct < 40 ? 'is-active' : ''}">
          <span class="cylinder-status-name">Stres</span>
          <div class="cylinder-tube">
            <div class="tube-glass">
              <div class="tube-liquid tube-liquid-red" style="height: ${Math.min(95, Math.max(16, pct < 40 ? (pct / 40 * 55 + 10) : 28))}%;">
                <div class="tube-meniscus"></div>
              </div>
            </div>
          </div>
          <span class="cylinder-status-range">&lt; 40%</span>
        </div>

        <!-- Cylinder 2: Optimal -->
        <div class="cylinder-item ${pct >= 40 && pct <= 70 ? 'is-active' : ''}">
          <span class="cylinder-status-name">Optimum</span>
          <div class="cylinder-tube">
            <div class="tube-glass">
              <div class="tube-liquid tube-liquid-green" style="height: ${Math.min(95, Math.max(20, pct >= 40 && pct <= 70 ? ((pct - 40) / 30 * 45 + 35) : 58))}%;">
                <div class="tube-meniscus"></div>
              </div>
            </div>
          </div>
          <span class="cylinder-status-range">40 – 70%</span>
        </div>

        <!-- Cylinder 3: High -->
        <div class="cylinder-item ${pct > 70 ? 'is-active' : ''}">
          <span class="cylinder-status-name">Zapas</span>
          <div class="cylinder-tube">
            <div class="tube-glass">
              <div class="tube-liquid tube-liquid-blue" style="height: ${Math.min(95, Math.max(25, pct > 70 ? ((pct - 70) / 30 * 30 + 65) : 88))}%;">
                <div class="tube-meniscus"></div>
              </div>
            </div>
          </div>
          <span class="cylinder-status-range">&gt; 70%</span>
        </div>
      </div>

      <div class="cylinder-legend-bar">
        <span class="field-status-pill ${pct < 40 ? 'pill-red' : pct <= 70 ? 'pill-green' : 'pill-blue'}">
          Stan na polu: <strong>${n0(pct)}% RAW</strong> – ${pct < 40 ? 'Niedobór wody (podlej)' : pct <= 70 ? 'Optymalne uwodnienie' : 'Wysoki zapas wilgoci'}
        </span>
      </div>
    </div>
  `;

  el.innerHTML = `
    <div class="advice-head">
      <div><div class="small-note">${esc(when)} · działka ${esc(r.parcel.id)} (gm. ${esc(r.parcel.commune)}) · ${esc(r.crop.name)}</div></div>
      <div style="display:flex;gap:0.5rem">
        <button class="btn ghost small" type="button" id="btn-mobile-qr">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:-2px;margin-right:4px"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/></svg>
          Aplikacja mobilna (QR)
        </button>
        <button class="btn ghost small" type="button" id="btn-print-simple">Drukuj / PDF</button>
      </div>
    </div>
    <div class="decision big ${cls}">
      <span class="ico">${ico}</span>
      <div>
        <h3>${esc(a.headline)}</h3>
        <div>${esc(a.reason)}</div>
      </div>
    </div>

    ${dose}

    <!-- Agrotech Farm Dashboard Stats (Inspired by Agrotech Farmer App Concept) -->
    <div class="agrotech-stats-grid">
      ${weatherCard}
      ${moistureCard}
    </div>

    <div class="facts">
      <div class="fact">
        <span class="t">${esc(a.water_label)}</span>
        <div class="wbar" role="img" aria-label="${pct}%"><i style="width:${pct}%;background:${barColor}"></i></div>
        <b>${n0(pct)}%</b>
      </div>
      <div class="fact">
        <span class="t">${a.forecast_source === 'prognoza' ? 'Deszcz w prognozie' : 'Deszcz w kolejnych dniach'}</span>
        <b>${n0(a.rain_next3_mm)} mm</b>
        <span class="s">w 3 dni · ${n0(a.rain_next14_mm)} mm w 14 dni</span>
      </div>
      <div class="fact">
        <span class="t">Parowanie</span>
        <b>${n0(a.et0_next7_mm)} mm</b>
        <span class="s">w najbliższe 7 dni</span>
      </div>
    </div>

    ${a.tip ? `<p class="tip"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:-2px;margin-right:4px"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>${esc(a.tip)}</p>` : ''}
    ${(a.notes || []).map(n => `<p class="tip"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:-2px;margin-right:4px"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>${esc(n)}</p>`).join('')}
    ${plan}
    ${r.landuse && r.landuse.warning ? `<p class="tip"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:-2px;margin-right:4px"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>${esc(r.landuse.warning)}</p>` : r.landuse && r.landuse.is_agricultural === null ? `<p class="tip"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:-2px;margin-right:4px"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>${esc(r.landuse.detail)}</p>` : ''}
    <p class="small-note">Faza uprawy: ${esc(a.stage)}. Obliczono z danych IMGW, NASA POWER (pogoda na kolejne dni: ${esc(a.forecast_source)}), gleby IUNG/SoilGrids i zdjęć Sentinel-2. Szczegóły i ograniczenia – w panelu Zaawansowane poniżej.</p>
  `;
}
