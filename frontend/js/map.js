// Leaflet map shared by the map-picking, result and field screens (one map, moved between the screens).
// Light base map for the overview of Poland, orthophoto (GUGiK) from zoom 13, cadastral parcels (KIEG) from 15,
// IUNG soil categories, analysis layers of the parcel and the outlines of parcels remembered in this browser.
/* global L */
import { ICONS } from './icons.js';

// The app works only for Polish cadastral parcels: view and tiles limited to Poland. At the smallest zoom the
// country fills the map and only thin strips of the neighbouring countries are visible.
const PL_BOUNDS = L.latLngBounds([49.0, 14.12], [54.84, 24.15]);
// the map area: Poland with a wider strip of the neighbouring countries, so border areas are easy to see
const VIEW_BOUNDS = PL_BOUNDS.pad(0.18);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const n0 = (v) => (v === null || v === undefined) ? '–' : Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 0 });

let outletMarkers = [];
let parcelLayer = null, savedLayer = null, addrLayer = null, waterLayer = null, ndmiLayer = null, gpsLayer = null, gpsWatch = null;
let currentView = 'water', report = null, ndmiInfo = null;

// Map symbols (flow arrows, outlet points, labels) shrink when zooming out and grow when zooming in, so that the
// parcel stays readable at every scale: factor 1 at zoom 16, halved every 2 zoom levels (0.3–1.3).
function scaleSymbols(ctx) {
  const k = Math.max(0.3, Math.min(1.3, Math.pow(2, (ctx.map.getZoom() - 16) / 2)));
  ctx.el.style.setProperty('--sym', k.toFixed(2));
  ctx.el.classList.toggle('sym-small', k < 0.5);
  outletMarkers.forEach(m => m.setRadius(Math.max(3, 7 * k)).setStyle({ weight: Math.max(1, 2 * k) }));
}

export function createMap(el, onClick) {
  const map = L.map(el, { zoomControl: false, maxZoom: 19, zoomSnap: 0.25, zoomDelta: 1, maxBoundsViscosity: 1.0, attributionControl: true });
  map.fitBounds(PL_BOUNDS);
  L.control.zoom({ position: 'bottomright', zoomInTitle: 'Przybliż', zoomOutTitle: 'Oddal' }).addTo(map);

  const light = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 16, bounds: VIEW_BOUNDS.pad(0.05), attribution: 'Esri, © OpenStreetMap' });
  const lightRef = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 16, bounds: VIEW_BOUNDS.pad(0.05), pane: 'overlayPane' });
  const base = L.layerGroup([light, lightRef]).addTo(map);
  // aerial photos: GUGiK orthophoto (Polish public data), pre-rendered WMTS tiles in Web Mercator – much faster than
  // the WMS. Note: GUGiK may temporarily block a client that sends very many requests.
  const orto = L.tileLayer('https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMTS/StandardResolution?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=ORTOFOTOMAPA&STYLE=default&FORMAT=image/jpeg&TILEMATRIXSET=EPSG:3857&TILEMATRIX=EPSG:3857:{z}&TILEROW={y}&TILECOL={x}', {
    maxZoom: 20, maxNativeZoom: 19, bounds: PL_BOUNDS.pad(0.05), keepBuffer: 4, attribution: 'Ortofotomapa © GUGiK' });
  const parcels = L.tileLayer.wms('https://integracja.gugik.gov.pl/cgi-bin/KrajowaIntegracjaEwidencjiGruntow', {
    layers: 'dzialki,numery_dzialek', format: 'image/png', transparent: true, exceptions: 'application/vnd.ogc.se_blank',
    tileSize: 512, minZoom: 15, maxZoom: 19, bounds: PL_BOUNDS, attribution: 'Działki © GUGiK (KIEG)' });
  const soils = L.tileLayer.wms('https://sgeo.iung.pl/geoserver/Susza/wms', {
    layers: 'Susza:katgl_landuse2024', format: 'image/png', transparent: true, opacity: 0.6, bounds: PL_BOUNDS,
    attribution: 'Kategorie gleb © IUNG-PIB' });

  const ctx = { map, layers: { base, orto, parcels, soils }, el };
  const syncBase = () => {
    const z = map.getZoom();
    // light overview map ↔ aerial photos (the light base is opaque, so only one of them is shown)
    if (z >= 13 && !map.hasLayer(orto)) { orto.addTo(map); orto.bringToBack(); map.removeLayer(base); }
    else if (z < 12.5 && map.hasLayer(orto)) { map.removeLayer(orto); base.addTo(map); }
    if (savedLayer) { if (z >= 11 && !map.hasLayer(savedLayer)) savedLayer.addTo(map); else if (z < 11 && map.hasLayer(savedLayer)) map.removeLayer(savedLayer); }
    document.querySelectorAll('[data-basemap]').forEach(b => { b.textContent = map.hasLayer(orto) ? 'Ortofotomapa GUGiK' : 'Mapa poglądowa'; });
  };
  map.on('zoomend', syncBase);
  map.on('zoomend', () => scaleSymbols(ctx));
  map.on('click', (e) => onClick && onClick(e.latlng));
  L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(map);
  fitPoland(ctx);
  syncBase();
  return ctx;
}

// Smallest zoom = the whole of Poland in the current map size (recomputed after every move / resize).
export function fitPoland(ctx, reset = false) {
  const { map } = ctx;
  // drop the area limit while resizing / zooming: its check after any move (also the end of an old pan) would start
  // an animated zoom to the new minimum, finishing later and overriding a parcel fit made right afterwards
  map.setMaxBounds(null);
  if (map._panAnim) map._panAnim.stop();
  map.invalidateSize();
  // smallest zoom at which the map view lies entirely inside the Poland box: zoomed out fully, the map fills the
  // whole area (no empty margins); the box includes only thin strips of the neighbouring countries
  const z = Math.max(4, map.getBoundsZoom(VIEW_BOUNDS, true));
  // set directly: map.setMinZoom() would start an animated zoom that ends after (and overrides) a parcel fit
  map.options.minZoom = z;
  // zoom first, then limit the area: setMaxBounds() at a zoom below the new minimum would itself start an
  // animated zoom (in the next animation frame) that overrides a parcel fit made right afterwards
  if (reset || !(map.getZoom() >= z)) map.setView(PL_BOUNDS.getCenter(), z, { animate: false });
  map.setMaxBounds(VIEW_BOUNDS);
}

// Move the one map into another screen's slot.
export function moveMap(ctx, slot) {
  if (!slot || ctx.el.parentElement === slot) { fitPoland(ctx); return; }
  slot.prepend(ctx.el);
  setTimeout(() => { fitPoland(ctx); if (parcelLayer) refitParcel(ctx); }, 30);
}

export function refitParcel(ctx, maxZoom = 17) {
  if (!parcelLayer) return;
  ctx.map.invalidateSize();
  const small = ctx.map.getSize().y < 360; // field-mode mini map: little room for padding
  ctx.map.fitBounds(parcelLayer.getBounds(), small ? { maxZoom, animate: false, padding: [16, 16] }
    : { maxZoom, animate: false, paddingTopLeft: [40, 90], paddingBottomRight: [70, 60] });
}

export function showParcel(ctx, parcel, fit = true) {
  const { map } = ctx;
  if (parcelLayer) map.removeLayer(parcelLayer);
  const halo = L.geoJSON(parcel.geometry, { interactive: false, style: { color: '#10240f', weight: 7, opacity: 0.35, fill: false } });
  const line = L.geoJSON(parcel.geometry, { interactive: false, style: { color: '#c8f26b', weight: 3.5, fillColor: '#c8f26b', fillOpacity: 0.08 } });
  parcelLayer = L.featureGroup([halo, line]).addTo(map);
  if (fit) refitParcel(ctx);
  // the KIEG layer is slow; with the parcel outline known it is not needed on the result screen
  if (map.hasLayer(ctx.layers.parcels)) map.removeLayer(ctx.layers.parcels);
}

export function parcelLabel(ctx, text) {
  if (!parcelLayer) return;
  const line = parcelLayer.getLayers()[1];
  line.unbindTooltip();
  if (text) line.bindTooltip(text, { permanent: true, direction: 'center', className: 'parcel-label' }).openTooltip();
}

export function clearParcel(ctx) {
  if (parcelLayer) ctx.map.removeLayer(parcelLayer);
  parcelLayer = null;
}

// KIEG boundaries help while picking a parcel (from zoom 15)
export function showCadastre(ctx, on) {
  const { map, layers } = ctx;
  if (on && !map.hasLayer(layers.parcels)) layers.parcels.addTo(map);
  if (!on && map.hasLayer(layers.parcels)) map.removeLayer(layers.parcels);
}

// Outlines of the parcels remembered in this browser
export function showSaved(ctx, list, currentId) {
  const { map } = ctx;
  if (savedLayer) map.removeLayer(savedLayer);
  savedLayer = L.layerGroup();
  list.filter(p => p.id !== currentId).forEach(p => {
    L.geoJSON(p.geometry, { interactive: false, style: { color: '#ffffff', weight: 2, dashArray: '5 5', opacity: 0.9, fillColor: '#ffffff', fillOpacity: 0.06 } })
      .bindTooltip(`Zapamiętana działka ${esc(p.region)} ${esc(p.parcel)}`, { sticky: true }).addTo(savedLayer);
  });
  if (map.getZoom() >= 11) savedLayer.addTo(map);
}

// Result of an address search: marker "Okolica adresu" and zoom to the area
export function showAddress(ctx, res) {
  const { map } = ctx;
  if (addrLayer) map.removeLayer(addrLayer);
  const icon = L.divIcon({ className: 'addr-pin', html: `${ICONS.pin}<span>Okolica adresu</span>`, iconSize: [24, 24], iconAnchor: [12, 22] });
  addrLayer = L.marker([res.lat, res.lon], { icon, interactive: false, keyboard: false }).addTo(map);
  const b = res.bbox;
  if (b && Math.abs(b[2] - b[0]) > 0.004) map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { maxZoom: 16, padding: [30, 30] });
  else map.setView([res.lat, res.lon], 16);
}
export function clearAddress(ctx) { if (addrLayer) ctx.map.removeLayer(addrLayer); addrLayer = null; }

/* ---------------- analysis layers ---------------- */
const STY = {
  depression: { color: '#ffffff', weight: 2, dashArray: '6 5', fillColor: '#1f7fb8', fillOpacity: 0.55 },
  wet_zone: { color: '#5ec5e8', weight: 1, fillColor: '#5ec5e8', fillOpacity: 0.28 },
  flow_path: { color: '#2b8fd6', weight: 1, fillColor: '#2b8fd6', fillOpacity: 0.75 },
};

function geomPolys(g) { return g.type === 'Polygon' ? [g.coordinates] : g.type === 'MultiPolygon' ? g.coordinates : []; }
function inGeom(lon, lat, g) {
  const inRing = (ring) => { let ins = false; for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) { const [xi, yi] = ring[i], [xj, yj] = ring[j]; if (((yi > lat) !== (yj > lat)) && (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi)) ins = !ins; } return ins; };
  return geomPolys(g).some(r => inRing(r[0]));
}

// arrows of the main downslope direction (real DEM azimuth), spread over the parcel
function flowArrows(parcel, az) {
  const g = L.geoJSON(parcel.geometry).getBounds();
  const out = [];
  const n = 4;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
    if ((i + j) % 2) continue;
    const lat = g.getSouth() + (g.getNorth() - g.getSouth()) * (i + 0.5) / n;
    const lon = g.getWest() + (g.getEast() - g.getWest()) * (j + 0.5) / n;
    if (!inGeom(lon, lat, parcel.geometry)) continue;
    const icon = L.divIcon({ className: 'flow-arrow', iconSize: [44, 44], iconAnchor: [22, 22],
      html: `<svg viewBox="0 0 44 44" style="transform:rotate(${az}deg)" aria-hidden="true"><path d="M22 38V9M12 18l10-10 10 10" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/><path d="M22 38V9M12 18l10-10 10 10" fill="none" stroke="#2b8fd6" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/></svg>` });
    out.push(L.marker([lat, lon], { icon, interactive: false, keyboard: false }));
  }
  return out;
}

// relative NDMI colours inside the parcel (brown = drier, teal = middle, blue = wetter)
function relColor(t) {
  const stops = [[0, [185, 119, 47]], [0.5, [108, 195, 192]], [1, [31, 120, 180]]];
  const k = t <= 0.5 ? 0 : 1; const [a, ca] = stops[k], [b, cb] = stops[k + 1]; const u = Math.max(0, Math.min(1, (t - a) / (b - a)));
  return ca.map((c, m) => Math.round(c + (cb[m] - c) * u));
}
const quant = (arr, q) => { const s = [...arr].sort((a, b) => a - b); return s[Math.min(s.length - 1, Math.max(0, Math.round(q * (s.length - 1))))]; };

function buildNdmi(r) {
  const lat = r.step1_assessment.satellite?.latest;
  const grid = lat?.grid;
  if (!grid || !grid.values || !grid.values.length) return null;
  const vals = grid.values.flat().filter(v => v !== null && v !== undefined);
  if (vals.length < 4) return null;
  const lo = quant(vals, 0.1), hi = quant(vals, 0.9), span = Math.max(hi - lo, 0.02);
  const h = grid.values.length, w = grid.values[0].length;
  const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
  const g = cv.getContext('2d'); const img = g.createImageData(w, h);
  const p33 = quant(vals, 0.33), p67 = quant(vals, 0.67);
  const acc = { dry: [0, 0, 0], wet: [0, 0, 0] };
  const [lo0, la0, lo1, la1] = grid.bbox;
  grid.values.forEach((row, y) => row.forEach((v, x) => {
    const k = (y * w + x) * 4;
    if (v === null || v === undefined) { img.data[k + 3] = 0; return; }
    const [rr, gg, bb] = relColor((v - lo) / span);
    img.data[k] = rr; img.data[k + 1] = gg; img.data[k + 2] = bb; img.data[k + 3] = 175;
    const la = la1 - (y + 0.5) / h * (la1 - la0), lo_ = lo0 + (x + 0.5) / w * (lo1 - lo0);
    if (v <= p33) { acc.dry[0] += la; acc.dry[1] += lo_; acc.dry[2]++; }
    if (v >= p67) { acc.wet[0] += la; acc.wet[1] += lo_; acc.wet[2]++; }
  }));
  g.putImageData(img, 0, 0);
  const group = L.layerGroup([L.imageOverlay(cv.toDataURL(), [[la0, lo0], [la1, lo1]], { opacity: 0.85, className: 'pixelated' })]);
  if (p67 - p33 >= 0.015) {
    const side = r.step2_recommendations?.rotation?.zone?.side;
    [['dry', side ? `${side[0].toUpperCase()}${side.slice(1)}: niższa wilgotność` : 'Niższa wilgotność', 'lbl-dry'], ['wet', 'Względnie wilgotniej', 'lbl-wet']].forEach(([k, txt, cls]) => {
      const a = acc[k]; if (!a[2]) return;
      L.marker([a[0] / a[2], a[1] / a[2]], { opacity: 0, interactive: false, keyboard: false, icon: L.divIcon({ className: 'blank', iconSize: [1, 1] }) })
        .bindTooltip(txt, { permanent: true, direction: 'center', className: `map-label ${cls}` }).addTo(group);
    });
  }
  ndmiInfo = { date: lat.date };
  return group;
}

export function showAnalysis(ctx, r) {
  const { map } = ctx;
  [waterLayer, ndmiLayer].forEach(l => l && map.removeLayer(l));
  report = r; ndmiInfo = null;
  const terr = r.step1_assessment.terrain || {};
  waterLayer = L.layerGroup();
  outletMarkers = [];
  const feats = terr.features?.features || [];
  if (feats.length) {
    L.geoJSON(terr.features, {
      style: f => STY[f.properties.kind] || {},
      pointToLayer: (f, ll) => { const m = L.circleMarker(ll, { radius: 7, color: '#fff', weight: 2, fillColor: '#e2553b', fillOpacity: 1 }); outletMarkers.push(m); return m; },
      onEachFeature: (f, layer) => {
        const p = f.properties;
        const txt = (p.kind === 'depression' ? `<b>Naturalne zagłębienie</b><br>pow. ok. ${n0(p.area_m2)} m², głęb. do ${p.max_depth_m} m<br>pojemność ok. ${n0(p.volume_m3)} m³ – miejsce na retencję`
          : p.kind === 'outlet' ? `Zlewnia ok. ${(p.contributing_area_m2 / 10000).toFixed(1)} ha – miejsce na pas buforowy`
            : p.kind === 'wet_zone' ? '<b>Strefa najwilgotniejsza</b> (wysoki wskaźnik TWI)' : null);
        if (txt) layer.bindPopup(txt);
      },
    }).addTo(waterLayer);
    const deps = feats.filter(f => f.properties.kind === 'depression').sort((a, b) => (b.properties.volume_m3 || 0) - (a.properties.volume_m3 || 0));
    if (deps.length && deps[0].properties.volume_m3 >= 5) {
      const c = L.geoJSON(deps[0]).getBounds().getCenter();
      L.marker(c, { opacity: 0, interactive: false, keyboard: false, icon: L.divIcon({ className: 'blank', iconSize: [1, 1] }) })
        .bindTooltip(`Zagłębienie: ok. ${n0(deps[0].properties.volume_m3)} m³`, { permanent: true, direction: 'top', offset: [0, -14], className: 'map-label lbl-dep' }).addTo(waterLayer);
    }
  }
  if (terr.downslope_azimuth_deg !== null && terr.downslope_azimuth_deg !== undefined && (terr.slope_mean_pct ?? 0) >= 0.3) {
    flowArrows(r.parcel, terr.downslope_azimuth_deg).forEach(m => m.addTo(waterLayer));
  }
  scaleSymbols(ctx);
  ndmiLayer = buildNdmi(r);
  const nb = document.querySelector('.map-tabs [data-view="ndmi"]');
  if (nb) {
    nb.classList.toggle('is-cloudy', !ndmiLayer);
    nb.textContent = ndmiLayer ? 'Wilgotność z satelity' : 'Satelita (chmury)';
    nb.title = ndmiLayer ? '' : 'Brak bezchmurnego zdjęcia Sentinel-2 – kliknij, aby sprawdzić ocenę radarową Sentinel-1';
  }
  setMapView(ctx, currentView === 'ndmi' && !ndmiLayer ? 'water' : currentView);
}

// IUNG-PIB soil map categories (used when the analysis returned no legend)
const SOIL_LEGEND = {
  1: { color: '#FFFF54', label: 'Kategoria I – bardzo podatna na suszę' }, 2: { color: '#FF9D00', label: 'Kategoria II – podatna na suszę' },
  3: { color: '#FD4200', label: 'Kategoria III – średnio podatna na suszę' }, 4: { color: '#804000', label: 'Kategoria IV – mało podatna na suszę' },
  5: { color: '#64CD6E', label: 'Gleby organiczne' }, 11: { color: '#267300', label: 'Lasy, zadrzewienia' }, 12: { color: '#73B2FF', label: 'Wody' },
  13: { color: '#828282', label: 'Tereny zabudowane' }, 14: { color: '#CCCCCC', label: 'Tereny komunikacyjne, nieużytki' },
  19: { color: '#111111', label: 'Tereny niesklasyfikowane' },
};
function legend(view) {
  const r = report; if (!r) return '';
  const s1 = r.step1_assessment; const terr = s1.terrain || {};
  if (view === 'water') {
    const flat = (terr.slope_mean_pct ?? 0) < 0.3;
    return `<div class="lg-items">
      ${flat ? '' : `<span><i class="lg-arrow">${ICONS.arrowRight}</i>Kierunek spływu</span>`}
      <span><i class="lg-dot" style="background:#1f7fb8"></i>Naturalne zagłębienie</span>
      <span><i class="lg-sq" style="background:#5ec5e8;opacity:.6"></i>Strefa najwilgotniejsza</span>
      <span><i class="lg-sq" style="background:#2b8fd6"></i>Linia spływu</span>
      <span><i class="lg-dot" style="background:#e2553b"></i>Odpływ z działki</span>
      <span><i class="lg-sq lg-parcel"></i>Granica działki</span></div>
      <p>${flat ? 'Teren jest prawie płaski – woda raczej stoi w zagłębieniach, niż spływa.' : `Niebieskie strzałki pokazują, dokąd spływa woda po deszczu (spadek średnio ${String(terr.slope_mean_pct).replace('.', ',')}%, w kierunku ${esc(terr.downslope_direction || '–')}).`} Źródło: ${esc(terr.source || 'NMT GUGiK')}.</p>`;
  }
  if (view === 'ndmi') {
    if (!ndmiLayer) {
      const satLbl = s1.situation?.components?.satellite?.label
        || 'Zachmurzenie lub okres poza sezonem wegetacji – brak aktualnego zdjęcia optycznego Sentinel-2.';
      const s1Txt = s1.sentinel1?.short || 'Stan wilgotności gleby uzupełniono radarem Sentinel-1 (widzi przez chmury) i bilansem wodnym.';
      return `<p><b>Satelita w chmurach:</b> ${esc(satLbl)} ${esc(s1Txt)}</p>`;
    }
    return `<div class="lg-items"><span><i class="lg-sq" style="background:#b9772f"></i>Niższa</span><span><i class="lg-sq" style="background:#6cc3c0"></i>Pośrednia</span><span><i class="lg-sq" style="background:#1f78b4"></i>Wyższa</span></div>
      <p>Względna wilgotność roślin w obrębie działki (NDMI, Sentinel-2${ndmiInfo ? ` z ${new Date(ndmiInfo.date).toLocaleDateString('pl-PL')}` : ''}), nie bezpośredni pomiar wody w glebie.</p>`;
  }
  const iung = s1.soil?.iung || {};
  // every category of the IUNG map is listed (also with 0% on this parcel), so the colours can be read on the map
  const LEG = iung.legend || SOIL_LEGEND;
  const shares = iung.parcel_shares || {};
  const items = Object.entries(LEG).filter(([k]) => k !== '0').sort((a, b) => Number(a[0]) - Number(b[0])).map(([k, l]) => {
    const pct = Math.round((shares[k] || 0) * 100);
    return `<span class="${pct ? 'lg-on' : 'lg-zero'}"><i class="lg-sq" style="background:${esc(l.color)}"></i>${esc(l.label.replace(/^Kategoria /, 'Kat. '))} • ${pct}%</span>`;
  }).join('');
  const cls = Object.keys(s1.soil?.bonitation?.classes || r.landuse?.soil_classes || {});
  return `<div class="lg-items">${items || '<span>Brak danych IUNG dla tej działki</span>'}${cls.length ? `<span class="lg-cls">Klasy bonitacyjne: ${esc(cls.join(', '))}</span>` : ''}</div>
    <p>Kategorie podatności gleb na suszę (IUNG-PIB) – poglądowe; dokładny skład gleby potwierdź badaniem.</p>`;
}

// One of the three map views: 'water' (terrain), 'ndmi' (Sentinel-2), 'soil' (IUNG).
export function setMapView(ctx, view) {
  const { map, layers } = ctx;
  currentView = view;
  [waterLayer, ndmiLayer, layers.soils].forEach(l => l && map.hasLayer(l) && map.removeLayer(l));
  if (view === 'water' && waterLayer) waterLayer.addTo(map);
  if (view === 'ndmi' && ndmiLayer) ndmiLayer.addTo(map);
  if (view === 'soil') layers.soils.addTo(map);
  document.querySelectorAll('.map-tabs [data-view]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.view === view)));
  const lg = document.getElementById('map-legend');
  if (lg) lg.innerHTML = legend(view);
}

export function bindViewTabs(ctx) {
  document.querySelectorAll('.map-tabs [data-view]').forEach(b => b.addEventListener('click', () => setMapView(ctx, b.dataset.view)));
}

export function focusFeature(ctx, kind) {
  if (kind === 'ndmi_grid') {
    setMapView(ctx, 'ndmi');
    ctx.el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    refitParcel(ctx);
    return true;
  }
  if (!waterLayer) return false;
  let target = null;
  waterLayer.eachLayer(g => g.eachLayer && g.eachLayer(l => { if (!target && l.feature && l.feature.properties.kind === kind) target = l; }));
  if (!target) return false;
  if (currentView !== 'water') setMapView(ctx, 'water');
  ctx.el.scrollIntoView({ behavior: 'smooth', block: 'center' });
  if (target.getBounds) ctx.map.fitBounds(target.getBounds(), { maxZoom: 18, padding: [60, 60] }); else ctx.map.setView(target.getLatLng(), 18);
  target.openPopup();
  return true;
}

// Field mode: live GPS position (blue dot + accuracy circle) over the parcel and the runoff layers.
export function trackPosition(ctx, on, onFix) {
  const { map } = ctx;
  if (!on) {
    if (gpsWatch !== null) navigator.geolocation.clearWatch(gpsWatch);
    gpsWatch = null;
    if (gpsLayer) map.removeLayer(gpsLayer);
    gpsLayer = null;
    return;
  }
  if (!navigator.geolocation) { onFix && onFix(null, 'Telefon nie udostępnia lokalizacji.'); return; }
  let first = true;
  gpsWatch = navigator.geolocation.watchPosition((pos) => {
    const ll = [pos.coords.latitude, pos.coords.longitude];
    if (gpsLayer) map.removeLayer(gpsLayer);
    gpsLayer = L.featureGroup([
      L.circle(ll, { radius: pos.coords.accuracy, color: '#1d6fd8', weight: 1, fillColor: '#3b82f6', fillOpacity: 0.12, interactive: false }),
      L.circleMarker(ll, { radius: 9, color: '#ffffff', weight: 3, fillColor: '#1d6fd8', fillOpacity: 1 })
        .bindTooltip('Tu jesteś', { permanent: true, direction: 'right', offset: [10, 0], className: 'map-label' }),
    ]).addTo(map);
    // follow the farmer only on (or next to) the parcel – at the desk the map stays on the field
    if (first && (!parcelLayer || parcelLayer.getBounds().pad(1.5).contains(ll))) map.setView(ll, Math.max(map.getZoom(), 17));
    first = false;
    onFix && onFix(pos.coords, null);
  }, () => onFix && onFix(null, 'Nie udało się pobrać pozycji – włącz lokalizację w telefonie.'),
  { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 });
}
