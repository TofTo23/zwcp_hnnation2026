// Thin client for the HydroPlon REST API.
async function call(path, opts = {}, timeoutMs = 60000) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const r = await fetch(path, { ...opts, signal: ctrl.signal, headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) } });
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
};
