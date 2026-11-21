// Leaflet map: Esri Light Gray Canvas (clean SaaS default, no watermarks), orthophoto (Geoportal), OSM, cadastral parcels (KIEG), IUNG soil categories, analysis layers.
/* global L */

// Example parcels (verified in ULDK) – markers on the start view; click → analysis of that parcel
const EXAMPLES = [
  { id: '040301_2.0010.273/12', name: 'Zielonka 273/12', place: 'gm. Białe Błota, woj. kujawsko-pomorskie', area: 0.3, lat: 53.05014, lon: 17.95032 },
  { id: '302503_2.0017.16', name: 'Skoraczew 16', place: 'gm. Nowe Miasto nad Wartą, woj. wielkopolskie', area: 11.86, lat: 52.01837, lon: 17.31163 },
  { id: '140105_2.0003.148', name: 'Kolonia Bobrek 148', place: 'gm. Stromiec, woj. mazowieckie', area: 1.27, lat: 51.61878, lon: 21.05189 },
  { id: '121405_5.0008.4/5', name: 'Kadzice 4/5', place: 'gm. Proszowice, woj. małopolskie', area: 0.55, lat: 50.24997, lon: 20.34944 }
];

// The app works only for Polish cadastral parcels: the view and every tile layer are limited to Poland
// (with a ~20 km margin), so no tiles outside the country are requested.
const PL_BOUNDS = L.latLngBounds([48.95, 13.95], [54.95, 24.25]);

export function createMap(el, onClick) {
  const map = L.map(el, {
    zoomControl: false, maxZoom: 19, maxBounds: PL_BOUNDS.pad(0.04), maxBoundsViscosity: 1.0,
  });
  map.fitBounds(PL_BOUNDS);
  // cannot zoom out further than "whole Poland" on this screen
  map.setMinZoom(Math.max(5, map.getBoundsZoom(PL_BOUNDS)));

  // Position zoom controls cleanly at bottom right (inspired by Dribbble design)
  L.control.zoom({ position: 'bottomright' }).addTo(map);

  // 1. Clean, minimalist Esri Light Gray Base (no API key required, no watermarks)
  const esriBase = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 16, bounds: PL_BOUNDS,
    attribution: 'Esri, HERE, Garmin, © OpenStreetMap contributors'
  });
  const esriRef = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 16, bounds: PL_BOUNDS,
    pane: 'overlayPane'
  });
  const lightGroup = L.layerGroup([esriBase, esriRef]);

  // 2. OpenStreetMap (full detailed road map)
  const osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19, bounds: PL_BOUNDS,
    attribution: '© OpenStreetMap contributors'
  });

  // 3. Polish Orthophotomapa (GUGiK satellite)
  // Pre-rendered WMTS tiles in Web Mercator (much faster than WMS, which renders every tile on request)
  const orto = L.tileLayer('https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMTS/StandardResolution?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=ORTOFOTOMAPA&STYLE=default&FORMAT=image/jpeg&TILEMATRIXSET=EPSG:3857&TILEMATRIX=EPSG:3857:{z}&TILEROW={y}&TILECOL={x}', {
    maxZoom: 20, maxNativeZoom: 19, bounds: PL_BOUNDS, keepBuffer: 4,
    attribution: 'Ortofotomapa © GUGiK'
  });

  // Overlays
  const parcels = L.tileLayer.wms('https://integracja.gugik.gov.pl/cgi-bin/KrajowaIntegracjaEwidencjiGruntow', {
    layers: 'dzialki,numery_dzialek',
    format: 'image/png',
    transparent: true,
    // a failing municipal server returns a white error picture – ask for an empty tile instead
    exceptions: 'application/vnd.ogc.se_blank',
    // fewer, larger requests: faster on the slow KIEG service
    tileSize: 512,
    minZoom: 15,
    maxZoom: 19, bounds: PL_BOUNDS,
    attribution: 'Działki © GUGiK (KIEG)'
  });

  const soils = L.tileLayer.wms('https://sgeo.iung.pl/geoserver/Susza/wms', {
    layers: 'Susza:katgl_landuse2024',
    format: 'image/png',
    transparent: true,
    opacity: 0.55, bounds: PL_BOUNDS,
    attribution: 'Podatność gleb © IUNG-PIB'
  });

  // Default active layers: clean light gray canvas + parcels overlay
  lightGroup.addTo(map);
  parcels.addTo(map);

  // No base-layer switcher (Hick's law: the map offers exactly three analysis views). The base follows the
  // zoom: light map for the overview, orthophoto from zoom 15 – where parcels are clicked.
  map.on('zoomend', () => {
    const z = map.getZoom();
    if (z >= 15 && !map.hasLayer(orto)) { orto.addTo(map); orto.bringToBack(); }
    else if (z < 14 && map.hasLayer(orto) && !parcelLayer) map.removeLayer(orto);
  });
  void osm;
  L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(map);

  // Markers of the example parcels on the start view (real, verified parcels)
  const clusterGroup = L.layerGroup();
  EXAMPLES.forEach((c, k) => {
    const icon = L.divIcon({
      className: 'map-cluster-pin',
      html: `<span>${k + 1}</span>`,
      iconSize: [40, 40],
      iconAnchor: [20, 20]
    });

    const m = L.marker([c.lat, c.lon], { icon, title: `Przykładowa działka: ${c.name}` }).addTo(clusterGroup);
    m.bindPopup(`
      <div class="cluster-popup">
        <strong>Przykład: ${c.name}</strong>
        <p>${c.place} · ${c.area.toLocaleString('pl-PL')} ha<br><small>${c.id}</small></p>
        <button type="button" class="btn-cluster-pick" data-q="${c.id}">Wybierz tę działkę</button>
      </div>
    `);
  });
  clusterGroup.addTo(map);

  // Wire popup buttons to search
  map.on('popupopen', (e) => {
    const btn = e.popup.getElement()?.querySelector('.btn-cluster-pick');
    if (btn) {
      btn.addEventListener('click', () => {
        const q = btn.dataset.q;
        const qInput = document.getElementById('q');
        if (qInput) {
          qInput.value = q;
          document.getElementById('search-form')?.dispatchEvent(new Event('submit'));
          map.closePopup();
        }
      });
    }
  });

  // Remove clusters when user zooms in close to a specific parcel
  map.on('zoomend', () => {
    if (map.getZoom() >= 13) {
      if (map.hasLayer(clusterGroup)) map.removeLayer(clusterGroup);
    } else {
      if (!map.hasLayer(clusterGroup)) map.addLayer(clusterGroup);
    }
  });

  map.on('click', (e) => onClick && onClick(e.latlng));

  const hint = L.control({ position: 'topleft' });
  hint.onAdd = () => {
    const d = L.DomUtil.create('div', 'map-floating-hint');
    d.innerHTML = '<span>💡 Kliknij działkę na mapie lub wpisz jej numer w panelu po lewej</span>';
    return d;
  };
  // hint hidden: the floating panel already explains it

  map.on('zoomend', () => {
    const c = hint.getContainer();
    if (c) c.style.display = map.getZoom() >= 14 ? 'none' : '';
  });

  return { map, layers: { soils, orto, lightGroup, parcels, clusterGroup } };
}

// Fit the selected parcel into the map area left free by the floating panels.
export function refitParcel(ctx) {
  if (!parcelLayer) return;
  // both views have a ~340–390 px column on each side
  const wide = window.innerWidth > 900;
  ctx.map.invalidateSize();
  ctx.map.fitBounds(parcelLayer.getBounds(), wide
    ? { maxZoom: 17, paddingTopLeft: [380, 90], paddingBottomRight: [430, 30] }
    : { maxZoom: 17, padding: [30, 30] });
}

let parcelLayer = null, analysisLayer = null, ndmiLayer = null, gaugeLayer = null, gpsLayer = null, gpsWatch = null;
let currentView = 'water', viewsReady = false;

export function showParcel(ctx, parcel) {
  const { map, layers } = ctx;
  if (parcelLayer) map.removeLayer(parcelLayer);
  // outline: dark halo under a bright yellow line, readable on aerial photo and on the light map
  const halo = L.geoJSON(parcel.geometry, { interactive: false, style: { color: '#0f172a', weight: 7, opacity: 0.45, fill: false } });
  const line = L.geoJSON(parcel.geometry, { style: { color: '#fde047', weight: 3.5, fillColor: '#fde047', fillOpacity: 0.16 } });
  const area = Number(parcel.area_ha).toLocaleString('pl-PL', { maximumFractionDigits: 2 });
  line.bindTooltip(`Działka ${String(parcel.parcel || parcel.id).replace(/[<>&]/g, '')} · ${area} ha`,
    { permanent: true, direction: 'center', className: 'parcel-label' });
  parcelLayer = L.featureGroup([halo, line]).addTo(map);
  refitParcel(ctx);

  // the selected parcel has its own outline; the KIEG boundaries layer (slow, sometimes returns white
  // error pictures) is switched off – it can be turned back on in the layers control
  if (layers && layers.parcels && map.hasLayer(layers.parcels)) map.removeLayer(layers.parcels);

  // When zooming close to a parcel, automatically switch to satellite orthophoto for rich visual detail if desired
  if (layers && layers.orto && !map.hasLayer(layers.orto)) {
    layers.orto.addTo(map);
  }
}

const STY = {
  depression: { color: '#0284c7', weight: 2, fillColor: '#38bdf8', fillOpacity: 0.5 },
  wet_zone: { color: '#06b6d4', weight: 1.5, fillColor: '#67e8f9', fillOpacity: 0.35, dashArray: '4' },
  flow_path: { color: '#1d4ed8', weight: 2, fillColor: '#2563eb', fillOpacity: 0.7 },
};

function ndmiColor(v) {
  const stops = [[-0.2, [178, 24, 43]], [0.0, [239, 138, 98]], [0.2, [253, 219, 120]], [0.35, [120, 198, 121]], [0.5, [49, 130, 189]]];
  if (v <= stops[0][0]) return stops[0][1];
  for (let i = 1; i < stops.length; i++) {
    if (v <= stops[i][0]) {
      const [a, ca] = stops[i - 1], [b, cb] = stops[i]; const t = (v - a) / (b - a);
      return ca.map((c, k) => Math.round(c + (cb[k] - c) * t));
    }
  }
  return stops[stops.length - 1][1];
}

export function showAnalysis(ctx, report) {
  const { map } = ctx;
  [analysisLayer, ndmiLayer, gaugeLayer].forEach(l => l && map.removeLayer(l));
  const terr = report.step1_assessment.terrain;
  analysisLayer = L.layerGroup();
  if (terr && terr.features) {
    L.geoJSON(terr.features, {
      style: f => STY[f.properties.kind] || {},
      pointToLayer: (f, ll) => L.circleMarker(ll, { radius: 7, color: '#fff', weight: 2, fillColor: '#ef4444', fillOpacity: 1 }),
      onEachFeature: (f, layer) => {
        const p = f.properties;
        const txt = p.kind === 'depression' ? `<b>Zagłębienie terenu</b><br>pow. ok. ${p.area_m2} m², głęb. do ${p.max_depth_m} m<br>pojemność ok. ${p.volume_m3} m³ – miejsce na retencję`
          : p.kind === 'outlet' ? `<b>Punkt odpływu wody z działki</b><br>zlewnia ok. ${(p.contributing_area_m2 / 10000).toFixed(1)} ha – miejsce na pas buforowy`
          : p.kind === 'wet_zone' ? '<b>Strefa najwilgotniejsza</b> (wysoki wskaźnik TWI)' : '<b>Główna linia spływu wody</b>';
        layer.bindPopup(txt);
      },
    }).addTo(analysisLayer);
  }

  const grid = report.step1_assessment.satellite?.latest?.grid;
  if (grid && grid.values && grid.values.length) {
    const h = grid.values.length, w = grid.values[0].length;
    const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
    const g = cv.getContext('2d'); const img = g.createImageData(w, h);
    grid.values.forEach((row, y) => row.forEach((v, x) => {
      const k = (y * w + x) * 4;
      if (v === null) { img.data[k + 3] = 0; return; }
      const [r, gg, b] = ndmiColor(v); img.data[k] = r; img.data[k + 1] = gg; img.data[k + 2] = b; img.data[k + 3] = 200;
    }));
    g.putImageData(img, 0, 0);
    const [lo0, la0, lo1, la1] = grid.bbox;
    ndmiLayer = L.imageOverlay(cv.toDataURL(), [[la0, lo0], [la1, lo1]], { opacity: 0.75, className: 'pixelated' });
  }

  const gauges = report.step1_assessment.hydrology?.gauges || [];
  gaugeLayer = L.layerGroup();
  gauges.forEach(gq => L.marker([gq.lat, gq.lon]).bindPopup(`<b>Wodowskaz IMGW: ${gq.station}</b> (${gq.river})<br>stan wody: ${gq.level_cm ?? '–'} cm, ${gq.distance_km} km od działki<br><small>${gq.measured_at || ''}</small>`).addTo(gaugeLayer));

  ctx.report = report;
  const ndmiBtn = document.querySelector('#map-views [data-view="ndmi"]');
  if (ndmiBtn) { ndmiBtn.disabled = !ndmiLayer; ndmiBtn.title = ndmiLayer ? '' : 'Brak aktualnego bezchmurnego zdjęcia Sentinel-2'; }
  document.getElementById('map-views')?.classList.remove('hidden');
  if (!viewsReady) {
    viewsReady = true;
    document.querySelectorAll('#map-views [data-view]').forEach(b => b.addEventListener('click', () => setMapView(ctx, b.dataset.view)));
  }
  setMapView(ctx, currentView === 'ndmi' && !ndmiLayer ? 'water' : currentView);
}

const LEGEND = {
  water: `<div class="legend-header">Gdzie ucieka woda (model terenu)</div>
    <div><span class="sw" style="background:#38bdf8"></span>zagłębienie – miejsce na retencję</div>
    <div><span class="sw" style="background:#67e8f9"></span>strefa najwilgotniejsza</div>
    <div><span class="sw" style="background:#2563eb"></span>linia spływu wody</div>
    <div><span class="sw" style="background:#ef4444;border-radius:50%"></span>punkt odpływu – miejsce na pas buforowy</div>`,
  ndmi: `<div class="legend-header">Wilgotność roślin z satelity (NDMI)</div>
    <div class="ndmi-scale"><span>sucho</span><i></i><span>wilgotno</span></div>
    <div><small>Sentinel-2, ostatnie bezchmurne zdjęcie</small></div>`,
  soil: `<div class="legend-header">Gleba – podatność na suszę (IUNG-PIB)</div>
    <div><span class="sw" style="background:#FFFF54"></span>kat. I – bardzo podatne (gleby lekkie)</div>
    <div><span class="sw" style="background:#FF9D00"></span>kat. II – podatne</div>
    <div><span class="sw" style="background:#FD4200"></span>kat. III – średnio podatne</div>
    <div><span class="sw" style="background:#804000"></span>kat. IV – mało podatne</div>
    <div><span class="sw" style="background:#64CD6E"></span>gleby organiczne (torf, mursz)</div>
    <div><span class="sw" style="background:#73B2FF"></span>wody</div>`,
};

// One of the three map views: 'water' (terrain: depressions, runoff, outlets), 'ndmi' (Sentinel-2), 'soil' (IUNG).
export function setMapView(ctx, view) {
  const { map, layers } = ctx;
  currentView = view;
  [analysisLayer, gaugeLayer, ndmiLayer, layers?.soils].forEach(l => l && map.hasLayer(l) && map.removeLayer(l));
  if (view === 'water') { [analysisLayer, gaugeLayer].forEach(l => l && l.addTo(map)); }
  if (view === 'ndmi' && ndmiLayer) ndmiLayer.addTo(map);
  if (view === 'soil' && layers?.soils) layers.soils.addTo(map);
  document.querySelectorAll('#map-views [data-view]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.view === view)));
  const lg = document.getElementById('map-legend');
  if (lg) { lg.innerHTML = LEGEND[view] || ''; lg.hidden = !ctx.report; }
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
      L.circle(ll, { radius: pos.coords.accuracy, color: '#2563eb', weight: 1, fillColor: '#3b82f6', fillOpacity: 0.12, interactive: false }),
      L.circleMarker(ll, { radius: 9, color: '#ffffff', weight: 3, fillColor: '#2563eb', fillOpacity: 1 }).bindTooltip('Tu jesteś'),
    ]).addTo(map);
    if (first) { map.setView(ll, Math.max(map.getZoom(), 17)); first = false; }
    onFix && onFix(pos.coords, null);
  }, () => onFix && onFix(null, 'Nie udało się pobrać pozycji – włącz lokalizację w telefonie.'),
  { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 });
}

// Kept for compatibility: the analysis layers now follow the selected map view.
export function setAnalysisVisible(ctx, on) {
  if (on && ctx.report) setMapView(ctx, currentView);
}

export function focusFeature(ctx, kind) {
  if (!analysisLayer) return;
  let target = null;
  analysisLayer.eachLayer(g => g.eachLayer && g.eachLayer(l => { if (!target && l.feature && l.feature.properties.kind === kind) target = l; }));
  if (target) {
    if (currentView !== 'water') setMapView(ctx, 'water');
    document.querySelector('.mapwrap').scrollIntoView({ behavior: 'smooth' });
    if (target.getBounds) ctx.map.fitBounds(target.getBounds(), { maxZoom: 18 }); else ctx.map.setView(target.getLatLng(), 18);
    target.openPopup();
  }
}
