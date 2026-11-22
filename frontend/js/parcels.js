// Parcel outlines kept in memory and in this browser (localStorage): a parcel chosen once is shown again on the
// map, found again by a click inside it or by its number without asking the cadastral service (ULDK) again.
const KEY = 'hydroplon.parcels';
const MAX = 60;
const mem = new Map();

function readStore() {
  try { return JSON.parse(localStorage.getItem(KEY)) || []; } catch { return []; }
}
function writeStore() {
  try { localStorage.setItem(KEY, JSON.stringify([...mem.values()].slice(-MAX))); } catch { /* quota / private mode */ }
}
readStore().forEach(p => { if (p && p.id && p.geometry) mem.set(p.id, p); });

const slim = (p) => ({ id: p.id, voivodeship: p.voivodeship, county: p.county, commune: p.commune, region: p.region,
  parcel: p.parcel, area_ha: p.area_ha, geometry: p.geometry, saved: Date.now() });

export function remember(p) {
  if (!p || !p.id || !p.geometry) return;
  mem.delete(p.id); // keep the newest last
  mem.set(p.id, slim(p));
  while (mem.size > MAX) mem.delete(mem.keys().next().value);
  writeStore();
}

export const all = () => [...mem.values()];
export const byId = (id) => mem.get(id) || null;

// "Zielonka 273/12" or a full identifier – only exact matches of a remembered parcel
export function byQuery(q) {
  const t = q.trim().toLowerCase().replace(/\s+/g, ' ');
  if (mem.has(q.trim())) return mem.get(q.trim());
  return all().find(p => `${p.region} ${p.parcel}`.toLowerCase() === t) || null;
}

function inRing(lon, lat, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if (((yi > lat) !== (yj > lat)) && (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi)) inside = !inside;
  }
  return inside;
}
function inGeom(lon, lat, g) {
  const polys = g.type === 'Polygon' ? [g.coordinates] : g.type === 'MultiPolygon' ? g.coordinates : [];
  return polys.some(rings => inRing(lon, lat, rings[0]) && !rings.slice(1).some(h => inRing(lon, lat, h)));
}

// remembered parcel containing the clicked point
export function atPoint(lat, lon) {
  return all().find(p => inGeom(lon, lat, p.geometry)) || null;
}
