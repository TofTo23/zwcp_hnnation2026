// Leaflet map: orthophoto (Geoportal), OSM, cadastral parcels (KIEG), IUNG soil categories, analysis layers.
/* global L */
export function createMap(el, onClick) {
  const map = L.map(el, { zoomControl: true, minZoom: 6, maxZoom: 19 }).setView([52.1, 19.4], 6);
  const osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19, attribution: '© OpenStreetMap contributors' });
  const orto = L.tileLayer.wms('https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMS/StandardResolution', {
    layers: 'Raster', format: 'image/jpeg', maxZoom: 19, attribution: 'Ortofotomapa © GUGiK (geoportal.gov.pl)' });
  const parcels = L.tileLayer.wms('https://integracja.gugik.gov.pl/cgi-bin/KrajowaIntegracjaEwidencjiGruntow', {
    layers: 'dzialki,numery_dzialek', format: 'image/png', transparent: true, minZoom: 15, maxZoom: 19,
    attribution: 'Działki ewidencyjne © GUGiK (KIEG)' });
  const soils = L.tileLayer.wms('https://sgeo.iung.pl/geoserver/Susza/wms', {
    layers: 'Susza:katgl_landuse2024', format: 'image/png', transparent: true, opacity: 0.55,
    attribution: 'Kategorie podatności gleb na suszę © IUNG-PIB' });
  orto.addTo(map); parcels.addTo(map);
  const overlays = { 'Granice działek (KIEG)': parcels, 'Kategorie gleb – podatność na suszę (IUNG)': soils };
  L.control.layers({ 'Ortofotomapa': orto, 'Mapa OSM': osm }, overlays, { collapsed: true }).addTo(map);
  L.control.scale({ imperial: false }).addTo(map);
  map.on('click', (e) => onClick && onClick(e.latlng));
  const hint = L.control({ position: 'topright' });
  hint.onAdd = () => { const d = L.DomUtil.create('div', 'legend'); d.style.position = 'static'; d.textContent = 'Przybliż i kliknij działkę'; return d; };
  hint.addTo(map);
  map.on('zoomend', () => { const c = hint.getContainer(); if (c) c.style.display = map.getZoom() >= 15 ? 'none' : ''; });
  return { map, layers: { soils } };
}

let parcelLayer = null, analysisLayer = null, ndmiLayer = null, gaugeLayer = null;

export function showParcel(ctx, parcel) {
  const { map } = ctx;
  if (parcelLayer) map.removeLayer(parcelLayer);
  parcelLayer = L.geoJSON(parcel.geometry, { style: { color: '#ffd400', weight: 3, fillOpacity: 0.08 } }).addTo(map);
  map.fitBounds(parcelLayer.getBounds(), { maxZoom: 17, padding: [30, 30] });
}

const STY = {
  depression: { color: '#0b5ed7', weight: 2, fillColor: '#3d8bfd', fillOpacity: 0.45 },
  wet_zone: { color: '#2aa7c9', weight: 1, fillColor: '#7fd3ea', fillOpacity: 0.35, dashArray: '3' },
  flow_path: { color: '#0d47a1', weight: 1, fillColor: '#1565c0', fillOpacity: 0.6 },
};

function ndmiColor(v) {
  // red (dry) -> yellow -> green -> blue (wet)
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
      pointToLayer: (f, ll) => L.circleMarker(ll, { radius: 7, color: '#fff', weight: 2, fillColor: '#d32f2f', fillOpacity: 1 }),
      onEachFeature: (f, layer) => {
        const p = f.properties;
        const txt = p.kind === 'depression' ? `<b>Zagłębienie terenu</b><br>pow. ok. ${p.area_m2} m², głęb. do ${p.max_depth_m} m<br>pojemność ok. ${p.volume_m3} m³ – miejsce na retencję`
          : p.kind === 'outlet' ? `<b>Punkt odpływu wody z działki</b><br>zlewnia ok. ${(p.contributing_area_m2 / 10000).toFixed(1)} ha – miejsce na pas buforowy / zatrzymanie spływu`
          : p.kind === 'wet_zone' ? '<b>Strefa najwilgotniejsza</b> (wysoki wskaźnik TWI)' : '<b>Linia spływu wody</b>';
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
  lg.innerHTML = `<div><span class="sw" style="background:#ffd400"></span>granica działki</div>
    <div><span class="sw" style="background:#3d8bfd"></span>zagłębienie – retencja</div>
    <div><span class="sw" style="background:#7fd3ea"></span>strefa najwilgotniejsza</div>
    <div><span class="sw" style="background:#1565c0"></span>linia spływu</div>
    <div><span class="sw" style="background:#d32f2f;border-radius:50%"></span>punkt odpływu wody</div>
    ${ndmiLayer ? `<div><label><input type="checkbox" id="chk-ndmi"> NDMI (Sentinel-2): <span class="sw" style="background:#b2182b"></span>sucho … <span class="sw" style="background:#3182bd"></span>wilgotno</label></div>` : ''}`;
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
