// Thin client for the HydroPlon REST API.
// Anonymous device key: random 128-bit token kept only in this browser; isolates the farmer's own soil
// measurements without accounts or personal data.
function clientKey() {
  // Field mode opened from the QR code: the desktop's anonymous key arrives in the URL fragment (never sent
  // to the server) so that measurements typed on the phone belong to the same farmer and parcel.
  const m = /(?:^#|&)k=([a-f0-9]{32})(?:&|$)/.exec(location.hash || '');
  if (m) {
    try { localStorage.setItem('hydroplon.key', m[1]); } catch { /* private mode – used for this session */ }
    history.replaceState(null, '', location.pathname + location.search);
    return m[1];
  }
  let k = null;
  try { k = localStorage.getItem('hydroplon.key'); } catch { /* private mode */ }
  if (!k || !/^[a-f0-9]{32}$/.test(k)) {
    const b = new Uint8Array(16); crypto.getRandomValues(b);
    k = Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
    try { localStorage.setItem('hydroplon.key', k); } catch { /* ignore */ }
  }
  return k;
}
const KEY = clientKey();

async function call(path, opts = {}, timeoutMs = 60000) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const r = await fetch(path, { ...opts, signal: ctrl.signal, headers: { 'Content-Type': 'application/json', 'X-Client-Key': KEY, ...(opts.headers || {}) } });
    const txt = await r.text();
    let data = null;
    try { data = txt ? JSON.parse(txt) : null; } catch { data = null; }
    if (!r.ok) {
      let msg = data && data.detail ? data.detail : `Błąd serwera (${r.status})`;
      if (Array.isArray(msg)) msg = msg.map(m => m.msg).join('; ');
      throw new Error(msg);
    }
    return data;
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('Przekroczono czas oczekiwania – sprawdź połączenie i spróbuj ponownie.');
    if (e instanceof TypeError) throw new Error('Brak połączenia z serwerem aplikacji.');
    throw e;
  } finally { clearTimeout(t); }
}

export const api = {
  observationConnection: (pid) => ({
    url: new URL('/api/observations/' + encodeURIComponent(pid), location.origin).href,
    key: KEY,
  }),
  key: () => KEY,
  crops: () => call('/api/crops'),
  // permanent grassland, waters and ditches around the parcel (EGiB) – slow cadastral service, background call
  neighborhood: (id) => call('/api/parcel/neighborhood?id=' + encodeURIComponent(id), {}, 25000),
  // place / address in Poland (OpenStreetMap) – moves the map to the area of the parcel
  geocode: (q) => call('/api/geocode?q=' + encodeURIComponent(q), {}, 20000),
  search: (q) => call('/api/parcel/search?q=' + encodeURIComponent(q), {}, 20000),
  point: (lat, lon) => call(`/api/parcel/point?lat=${lat}&lon=${lon}`, {}, 20000),
  prepare: (parcelId, date) => call('/api/prepare', { method: 'POST', body: JSON.stringify({ parcel_id: parcelId, date: date || null }) }, 30000),
  // body.compaction: 'none' | 'moderate' | 'strong' – soil compaction declared by the farmer
  analyze: (body) => call('/api/analyze', { method: 'POST', body: JSON.stringify({ compaction: 'none', ...body }) }, 90000),
  report: (id) => call('/api/reports/' + encodeURIComponent(id)),
  reports: () => call('/api/reports'),
  observations: (pid) => call('/api/observations/' + encodeURIComponent(pid)),
  addObservations: (pid, observations) => call('/api/observations/' + encodeURIComponent(pid), { method: 'POST', body: JSON.stringify({ observations }) }),
  clearObservations: (pid) => call('/api/observations/' + encodeURIComponent(pid), { method: 'DELETE' }),
};
