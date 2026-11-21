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
  const orto = L.tileLayer.wms('https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMS/StandardResolution', {
    layers: 'Raster',
    format: 'image/jpeg',
    maxZoom: 19, bounds: PL_BOUNDS,
    attribution: 'Ortofotomapa © GUGiK'
  });

  // Overlays
  const parcels = L.tileLayer.wms('https://integracja.gugik.gov.pl/cgi-bin/KrajowaIntegracjaEwidencjiGruntow', {
    layers: 'dzialki,numery_dzialek',
    format: 'image/png',
    transparent: true,
    minZoom: 14,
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

  const baseLayers = {
    'Jasna mapa': lightGroup,
    'Zdjęcie lotnicze (GUGiK)': orto,
    'Mapa drogowa OpenStreetMap': osm
  };

  const overlayLayers = {
    'Granice działek (KIEG)': parcels,
    'Podatność gleb na suszę (IUNG)': soils
  };

  // Floating modern layers control
  L.control.layers(baseLayers, overlayLayers, { collapsed: true, position: 'topright' }).addTo(map);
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

let parcelLayer = null, analysisLayer = null, ndmiLayer = null, gaugeLayer = null;

export function showParcel(ctx, parcel) {
  const { map, layers } = ctx;
  if (parcelLayer) map.removeLayer(parcelLayer);
  parcelLayer = L.geoJSON(parcel.geometry, {
    style: { color: '#15803d', weight: 3, fillColor: '#22c55e', fillOpacity: 0.18 }
  }).addTo(map);
  map.fitBounds(parcelLayer.getBounds(), { maxZoom: 17, padding: [40, 40] });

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

  const lg = document.getElementById('map-legend');
  lg.innerHTML = `<div class="legend-header">Elementy analizy terenu</div>
    <div><span class="sw" style="background:#15803d"></span>granica działki</div>
    <div><span class="sw" style="background:#38bdf8"></span>zagłębienie – potencjalna retencja</div>
    <div><span class="sw" style="background:#67e8f9"></span>strefa najwilgotniejsza (TWI)</div>
    <div><span class="sw" style="background:#2563eb"></span>linia spływu powierzchniowego</div>
    <div><span class="sw" style="background:#ef4444;border-radius:50%"></span>punkt odpływu wody</div>
    ${ndmiLayer ? `<div><label><input type="checkbox" id="chk-ndmi"> NDMI (uwodnienie Sentinel-2)</label></div>` : ''}`;

  const chk = document.getElementById('chk-ndmi');
  if (chk) chk.addEventListener('change', () => chk.checked ? ndmiLayer.addTo(map) : map.removeLayer(ndmiLayer));
}

export function setAnalysisVisible(ctx, on) {
  const { map } = ctx; const lg = document.getElementById('map-legend');
  [analysisLayer, gaugeLayer].forEach(l => { if (!l) return; if (on) l.addTo(map); else map.removeLayer(l); });
  if (!on && ndmiLayer) { map.removeLayer(ndmiLayer); const c = document.getElementById('chk-ndmi'); if (c) c.checked = false; }
  if (lg) lg.hidden = !on || !analysisLayer;
}

export function focusFeature(ctx, kind) {
  if (!analysisLayer) return;
  let target = null;
  analysisLayer.eachLayer(g => g.eachLayer && g.eachLayer(l => { if (!target && l.feature && l.feature.properties.kind === kind) target = l; }));
  if (target) {
    document.querySelector('.mapwrap').scrollIntoView({ behavior: 'smooth' });
    if (target.getBounds) ctx.map.fitBounds(target.getBounds(), { maxZoom: 18 }); else ctx.map.setView(target.getLatLng(), 18);
    target.openPopup();
  }
}
