// Default (simple) view: one clear watering decision for today.
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const n0 = (v) => (v === null || v === undefined) ? '–' : Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 0 });
const DAY = (s) => new Date(s).toLocaleDateString('pl-PL', { weekday: 'short', day: 'numeric', month: 'numeric' });
const STYLE = { now: ['go', '💧'], later: ['soon', '🕒'], none: ['wait', '✓'], off: ['off', '⏸'] };

export function renderAdvice(el, r) {
  const a = r.advice || {};
  const [cls, ico] = STYLE[a.decision] || ['off', 'ℹ'];
  const today = new Date().toISOString().slice(0, 10);
  const when = r.analysis_date === today ? `Zalecenie na dziś, ${new Date(r.analysis_date).toLocaleDateString('pl-PL')}`
    : `Analiza archiwalna na dzień ${new Date(r.analysis_date).toLocaleDateString('pl-PL')}`;
  const pct = Math.max(0, Math.min(100, a.water_pct ?? 0));
  const barColor = pct >= 60 ? '#2e8b57' : pct >= 40 ? '#c9a100' : pct >= 25 ? '#e07b00' : '#c62828';
  const dose = a.dose_net_mm ? `
    <div class="dose">
      <div><span class="t">Dawka na pole</span><b>${n0(a.dose_net_mm)} mm</b><span class="s">tyle wody ma dotrzeć do gleby</span></div>
      <div><span class="t">Ustaw na ${esc(a.method)}</span><b>${n0(a.dose_gross_mm)} mm</b><span class="s">z uwzględnieniem strat (${n0(a.m3_per_ha)} m³/ha)</span></div>
      <div><span class="t">Na całą działkę</span><b>${n0(a.m3_parcel)} m³</b><span class="s">${(r.parcel.area_ha).toLocaleString('pl-PL', { maximumFractionDigits: 2 })} ha</span></div>
    </div>` : '';
  const plan = (a.events || []).length > 1 || (a.decision === 'now' && (a.events || []).length) ? `
    <div class="plan"><b>Plan na 14 dni</b> (jeśli pogoda będzie jak w prognozie):
      <ul>${a.events.map(e => `<li>${DAY(e.date)} – ${n0(e.net_mm)} mm</li>`).join('')}</ul></div>` : '';
  el.innerHTML = `
    <div class="advice-head">
      <div><div class="small-note">${esc(when)} · działka ${esc(r.parcel.id)} (gm. ${esc(r.parcel.commune)}) · ${esc(r.crop.name)}</div></div>
      <button class="btn ghost small" type="button" id="btn-print-simple">Drukuj / PDF</button>
    </div>
    <div class="decision big ${cls}"><span class="ico">${ico}</span><div><h3>${esc(a.headline)}</h3><div>${esc(a.reason)}</div></div></div>
    ${dose}
    <div class="facts">
      <div class="fact"><span class="t">${esc(a.water_label)}</span>
        <div class="wbar" role="img" aria-label="${pct}%"><i style="width:${pct}%;background:${barColor}"></i></div><b>${n0(pct)}%</b></div>
      <div class="fact"><span class="t">${a.forecast_source === 'prognoza' ? 'Deszcz w prognozie' : 'Deszcz w kolejnych dniach'}</span><b>${n0(a.rain_next3_mm)} mm</b><span class="s">w 3 dni · ${n0(a.rain_next14_mm)} mm w 14 dni</span></div>
      <div class="fact"><span class="t">Parowanie</span><b>${n0(a.et0_next7_mm)} mm</b><span class="s">w najbliższe 7 dni</span></div>
    </div>
    ${a.tip ? `<p class="tip">💡 ${esc(a.tip)}</p>` : ''}
    ${(a.notes || []).map(n => `<p class="tip">ℹ ${esc(n)}</p>`).join('')}
    ${plan}
    ${r.landuse && r.landuse.warning ? `<p class="tip">⚠ ${esc(r.landuse.warning)}</p>` : r.landuse && r.landuse.is_agricultural === null ? `<p class="tip">⚠ ${esc(r.landuse.detail)}</p>` : ''}
    <p class="small-note">Faza uprawy: ${esc(a.stage)}. Obliczono z danych IMGW, NASA POWER (pogoda na kolejne dni: ${esc(a.forecast_source)}), gleby IUNG/SoilGrids i zdjęć Sentinel-2. Szczegóły i ograniczenia – w panelu Zaawansowane poniżej.</p>`;
}
