import { api } from './api.js';

const number = value => Number(value).toLocaleString('pl-PL', { maximumFractionDigits: 1 });
const dayAfter = (day, offset) => {
  const date = new Date(day + 'T12:00:00Z');
  date.setUTCDate(date.getUTCDate() + offset);
  return date.toISOString().slice(0, 10);
};
const localToday = () => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Warsaw' }).format(new Date());

function parcelCentroid(rep) {
  const geom = rep.parcel?.geometry;
  const ring = geom?.type === 'Polygon' ? geom.coordinates?.[0]
    : geom?.type === 'MultiPolygon' ? geom.coordinates?.[0]?.[0] : null;
  if (!ring || !ring.length) return null;
  let lon = 0, lat = 0;
  for (const pt of ring) { lon += pt[0]; lat += pt[1]; }
  return { lat: lat / ring.length, lon: lon / ring.length };
}

function renderRainBanner(box, rain) {
  if (!rain) return;
  const prob = rain.prob_pct !== null && rain.prob_pct !== undefined ? `${Math.round(rain.prob_pct)}%` : 'brak danych';
  const mm = number(rain.precip_mm ?? 0);
  const daysHtml = (rain.days || []).map((d, i) => {
    const label = i === 0 ? 'Jutro' : i === 1 ? 'Pojutrze' : d.date;
    const pTxt = d.prob_pct !== null && d.prob_pct !== undefined ? `${Math.round(d.prob_pct)}%` : '–';
    return `<span class="rf-day-chip">${label}: <b>${pTxt}</b> · ${number(d.precip_mm)} mm</span>`;
  }).join('');
  box.innerHTML = `
    <div class="rain-forecast-48h">
      <div class="rf-top">
        <span class="rf-title">Prognoza opadów na 48h (${rain.source || 'Open-Meteo'})</span>
        <span class="rf-pill">Szansa deszczu: <b>${prob}</b> · Opad: <b>${mm} mm</b></span>
      </div>
      ${daysHtml ? `<div class="rf-days">${daysHtml}</div>` : ''}
    </div>`;
}

function compare(el, rep) {
  const sim = rep.advice?.comparison;
  if (!sim) return;
  el.innerHTML = `<h3>Podlać czy poczekać 48 godzin?</h3>
    <p>Przykładowa dawka na ${rep.analysis_date}: ${number(sim.net_mm)} mm do gleby. Po 48 godzinach oba warianty uzupełniają wodę, jeśli wymaga tego bilans.</p>
    <div class="rain-forecast-slot"></div>
    <label><input type="checkbox"> Jeśli deszcz ominie pole przez kolejne dwa dni</label>
    <div class="sim-table-slot" aria-live="polite"></div>`;
  const rainSlot = el.querySelector('.rain-forecast-slot');
  if (sim.rain_48h) {
    renderRainBanner(rainSlot, sim.rain_48h);
  } else {
    const pt = parcelCentroid(rep);
    if (pt) {
      const url = `https://api.open-meteo.com/v1/forecast?latitude=${pt.lat.toFixed(4)}&longitude=${pt.lon.toFixed(4)}&daily=precipitation_sum,precipitation_probability_max&forecast_days=3&timezone=Europe/Warsaw`;
      fetch(url).then(r => r.ok ? r.json() : null).then(data => {
        const d = data?.daily;
        if (!d || !d.time || d.time.length < 3) return;
        const p1 = d.precipitation_probability_max?.[1] ?? 0;
        const p2 = d.precipitation_probability_max?.[2] ?? 0;
        const m1 = d.precipitation_sum?.[1] ?? 0;
        const m2 = d.precipitation_sum?.[2] ?? 0;
        const combined = Math.round((1 - (1 - p1 / 100) * (1 - p2 / 100)) * 100);
        renderRainBanner(rainSlot, {
          prob_pct: combined,
          precip_mm: Math.round((m1 + m2) * 10) / 10,
          source: 'Open-Meteo API',
          days: [
            { date: d.time[1], prob_pct: p1, precip_mm: m1 },
            { date: d.time[2], prob_pct: p2, precip_mm: m2 }
          ]
        });
      }).catch(() => {});
    }
  }
  const checkbox = el.querySelector('input');
  const tableSlot = el.querySelector('.sim-table-slot');
  function update() {
    const data = checkbox.checked ? sim.dry : sim.expected;
    const rows = [['Podlej od razu', data.now], ['Poczekaj 48 godzin', data.wait]];
    const difference = data.wait.water_m3 - data.now.water_m3;
    const stress = data.wait.stress_days - data.now.stress_days;
    const waterText = Math.abs(difference) < 0.05 ? 'takie samo zużycie wody' :
      number(Math.abs(difference)) + ' m³ wody ' + (difference > 0 ? 'więcej' : 'mniej');
    const stressText = stress === 0 ? 'tyle samo dni stresu' : Math.abs(stress) + ' dni stresu ' + (stress > 0 ? 'więcej' : 'mniej');
    tableSlot.innerHTML = `<p><b>Jeśli poczekasz: ${waterText}, ${stressText}.</b></p><table><caption>Bilans od ${rep.analysis_date} do ${dayAfter(rep.analysis_date, 2)}</caption>
    <thead><tr><th>Wariant</th><th>Woda na pole</th><th>Dni stresu uprawy</th></tr></thead>
    <tbody>${rows.map(([name, row]) => `<tr><th>${name}</th><td>${number(row.water_m3)} m³</td><td>${row.stress_days}</td></tr>`).join('')}</tbody></table>`;
  }
  checkbox.onchange = update;
  update();
}

export function wateringTools(container, rep) {
  const block = document.createElement('section');
  block.className = 'watering-tools';
  container.append(block);
  const simulation = document.createElement('div');
  block.append(simulation);
  compare(simulation, rep);
  const plan = rep.step3_irrigation?.plan;
  if (!plan?.efficiency) return;
  const day = rep.analysis_date;
  const defaults = plan.irrigate_now ? Math.round(plan.dose_gross_mm) : '';
  const log = document.createElement('section');
  log.innerHTML = `<h3>Podlewanie na działce</h3>
    <form><label>Łączna dawka z urządzenia za ${day} (mm)
    <input name="gross" type="number" min="0.1" max="500" step="0.1" value="${defaults}" required></label>
    <button class="btn" type="submit">Zapisz podlewanie</button></form>
    <p role="status"></p><div class="effect" aria-live="polite"></div>`;
  block.append(log);
  const form = log.querySelector('form');
  const status = log.querySelector('[role=status]');
  const effect = log.querySelector('.effect');
  const button = form.querySelector('button');
  const pid = rep.parcel.id;
  let current = null;

  async function refresh(recalculate = false) {
    const obs = await api.observations(pid);
    const irrigations = obs.filter(o => o.type === 'irrigation' && o.date <= day);
    const event = irrigations.at(-1);
    if (!event) return;
    if (event.date === day) {
      form.elements.gross.value = Math.round(event.value / plan.efficiency * 10) / 10;
      button.textContent = 'Zapisz poprawioną dawkę';
    }
    const before = dayAfter(event.date, -1), after = dayAfter(event.date, 1);
    effect.replaceChildren();
    const title = document.createElement('h4');
    title.textContent = 'Czy podlewanie z ' + event.date + ' zadziałało?';
    effect.append(title);
    const describe = text => {
      const p = document.createElement('p');
      p.textContent = text;
      effect.append(p);
    };
    if (after > localToday()) {
      describe('Wróć ' + after + '. Porównamy wilgotność przed i po zabiegu.');
      return;
    }
    const moisture = date => obs.filter(o => o.type === 'soil_moisture_pct' && o.date === date).at(-1);
    const missing = [before, after].filter(d => !moisture(d));
    if (missing.length) {
      describe('Użyj odczytów z tego samego miejsca i głębokości pod koniec dnia. Dane z podłączonej sondy pojawią się po odświeżeniu.');
      const entry = document.createElement('form');
      entry.innerHTML = missing.map(d => `<label>Wilgotność ${d} (% obj.) <input name="${d}" type="number" step="0.1" min="0" max="100" required></label>`).join('') + '<button class="btn">Zapisz odczyty</button>';
      effect.append(entry);
      entry.onsubmit = async ev => {
        ev.preventDefault();
        entry.querySelector('button').disabled = true;
        try {
          await api.addObservations(pid, missing.map(d => ({date: d, type: 'soil_moisture_pct', value: Number(entry.elements[d].value)})));
          await refresh(true);
        } catch (e) { status.textContent = e.message; entry.querySelector('button').disabled = false; }
      };
      return;
    }
    if (!current || current.analysis_date !== after) {
      const check = document.createElement('button');
      check.className = 'btn';
      check.textContent = 'Sprawdź efekt podlewania';
      effect.append(check);
      const calculate = async () => {
        check.disabled = true;
        check.textContent = 'Sprawdzam…';
        try {
          current = await api.analyze({parcel_id: pid, crop: rep.crop.id, planting_date: rep.crop.planting_date, date: after, save: false});
          await refresh();
        } catch (e) { status.textContent = e.message; check.disabled = false; check.textContent = 'Spróbuj ponownie'; }
      };
      check.onclick = calculate;
      if (recalculate) await calculate();
      return;
    }
    const chart = current.chart;
    const i = chart.dates.indexOf(event.date);
    const expected = chart.root_water_vol[i + 1] - chart.root_water_vol[i - 1];
    const measured = moisture(after).value - moisture(before).value;
    describe(`Zmiana wilgotności od ${before} do ${after}: sonda ${number(measured)} p.p., model strefy korzeni ${number(expected)} p.p. Opad w bilansie przez te dwa dni: ${number(chart.precip[i] + chart.precip[i + 1])} mm.`);
    describe(expected > 0 && measured <= 0 ? 'Model przewidywał wzrost, a sonda go nie odnotowała. Sprawdź miejsce sondy i czy woda dociera do korzeni.' :
      'Sonda mierzy wilgotność punktowo. Na zmianę wpływają również opad i parowanie.');
  }
  async function load() {
    button.disabled = true;
    try { await refresh(); } catch (e) { status.textContent = e.message; }
    finally { button.disabled = false; }
  }
  form.onsubmit = async ev => {
    ev.preventDefault();
    button.disabled = true;
    try {
      current = null;
      await api.addObservations(pid, [{date: day, type: 'irrigation', value: Number(form.elements.gross.value) * plan.efficiency, unit: 'mm'}]);
      status.textContent = 'Zapisano łączną dawkę za ' + day + '.';
      await refresh();
    } catch (e) { status.textContent = e.message; }
    finally { button.disabled = false; }
  };
  load();
}
