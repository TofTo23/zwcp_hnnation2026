import { api } from './api.js';

const catalog = [
  {
    type: 'rainfall_mm', name: 'Deszczomierz DFRobot SEN0575', price: 149,
    url: 'https://botland.com.pl/czujniki-pogodowe/23474-gravity-czujnik-opadow-deszczu-i2c-i-uart-dfrobot-sen0575-6959420923632.html',
    reason: 'Wybierz, jeśli lokalne ulewy omijają najbliższą stację. Dobowa suma z pola zastąpi opad ze stacji lub modelu w bilansie wodnym.',
    setup: 'Podłącz przez I²C lub UART do rejestratora, np. ESP32. Zapewnij zasilanie, osłonę elektroniki i łączność. Przekazuj sumę za zakończoną dobę w mm, także zero w dni suche.',
    value: 4.2, unit: 'mm',
  },
  {
    type: 'soil_moisture_pct', name: 'Sonda glebowa SenseCAP S2104', price: 499,
    url: 'https://botland.com.pl/sensecap-moduly-lorawan/21853-sensecap-s2104-czujnik-temperatury-i-wilgotnosci-gleby-lorawan-seeedstudio-114992870.html',
    reason: 'Wybierz, jeśli prognoza wilgotności odbiega od odczytów w strefie korzeni. Po trzech dniach z użytecznymi pomiarami system kalibruje prognozę wilgotności. Od sześciu porównuje metody i wybiera tę z najmniejszym błędem na późniejszych odczytach.',
    setup: 'Użyj sieci LoRaWAN EU868. Bez zasięgu potrzebujesz bramki z dostępem do internetu. Z dekodera wysyłaj wilgotność objętościową z reprezentatywnego miejsca raz dziennie w procentach, np. 24 dla 0,24 m³/m³.',
    value: 24, unit: '%',
  },
];

// Botland gross prices checked on 21.11.2026 (see hint in index.html); they change – the links are authoritative
const GATEWAY_PRICE = 489;

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

export async function renderSensors(parcelId) {
  const root = document.querySelector('#sensors');
  root.replaceChildren(element('p', parcelId ? 'Konfiguracja działki ' + parcelId : 'Wskaż działkę, aby skonfigurować przekazywanie odczytów.'));
  const summaries = new Map();
  for (const sensor of catalog) {
    const card = element('section', '');
    card.className = 'card';
    const link = element('a', 'Oferta Botland · ' + sensor.price + ' zł');
    link.href = sensor.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    card.append(element('h3', sensor.name), element('p', sensor.reason), link, element('p', sensor.setup));
    if (sensor.type === 'soil_moisture_pct') {
      const gateway = element('a', 'Bramka wewnętrzna SenseCAP M2 EU868 · ' + GATEWAY_PRICE + ' zł');
      gateway.href = 'https://botland.com.pl/sensecap-moduly-lorawan/22110-sensecap-m2-multi-platform-bramka-wewnetrzna-lorawan-sx1302-eu868-seeedstudio-114992981.html';
      gateway.target = '_blank';
      gateway.rel = 'noopener noreferrer';
      card.append(gateway, element('p', 'Koszt sondy z własną bramką: ' + (sensor.price + GATEWAY_PRICE) + ' zł. Przed zakupem sprawdź zasięg z budynku do pola.'));
    }
    root.append(card);
    if (!parcelId) continue;
    const summary = element('p', 'Sprawdzam zapisane odczyty…');
    summaries.set(sensor.type, summary);
    card.append(summary);
    const pref = 'hydroplon.sensor.' + parcelId + '.' + sensor.type;
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    try { checkbox.checked = localStorage.getItem(pref) === '1'; } catch { /* session only */ }
    const label = element('label', '');
    label.append(checkbox, ' Używam tego typu czujnika na działce');
    const connection = element('div', '');
    connection.hidden = !checkbox.checked;
    const { url, key } = api.observationConnection(parcelId);
    const payload = { observations: [{ date: 'RRRR-MM-DD', type: sensor.type, value: sensor.value, unit: sensor.unit }] };
    const sample = element('pre', 'POST ' + url + '\nContent-Type: application/json\nX-Client-Key: <klucz urządzenia>\n\n' + JSON.stringify(payload, null, 2));
    const copy = element('button', 'Kopiuj prywatny klucz urządzenia');
    copy.className = 'btn ghost small';
    copy.type = 'button';
    const status = element('p', '');
    status.setAttribute('role', 'status');
    copy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(key);
        status.textContent = 'Skopiowano klucz dla Twojego rejestratora.';
      } catch { status.textContent = 'Kopiowanie wymaga dostępu do schowka w przeglądarce przez HTTPS lub localhost.'; }
    };
    connection.append(element('p', 'Ustaw w rejestratorze żądanie HTTP z datą i wartością odczytu. Klucz daje dostęp do pomiarów tego urządzenia. Po wysłaniu uruchom analizę ponownie. Odczyt możesz też wpisać w raporcie zaawansowanym.'), sample, copy, status);
    checkbox.onchange = () => {
      connection.hidden = !checkbox.checked;
      try { localStorage.setItem(pref, checkbox.checked ? '1' : '0'); } catch { /* session only */ }
    };
    card.append(label, connection);
  }
  if (!parcelId) return;
  try {
    const readings = await api.observations(parcelId);
    for (const [type, summary] of summaries) {
      const days = new Set(readings.filter(r => r.type === type).map(r => r.date));
      summary.textContent = days.size
        ? 'Ten pomiar jest już dostępny. Liczba dni z odczytem: ' + days.size + '. Ostatni: ' + [...days].sort().at(-1) + '.'
        : 'Brakuje tego pomiaru na działce. Rozważ zakup, jeśli chcesz go uwzględnić w analizie.';
    }
  } catch {
    for (const summary of summaries.values()) summary.textContent = 'Nie udało się sprawdzić historii pomiarów.';
  }
}
