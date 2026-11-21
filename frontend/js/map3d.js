// Lazy-loaded MapLibre GL JS 3D Satellite + DEM Terrain map mode (zero impact on initial 2D load).
const ML_JS = 'https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js';
const ML_CSS = 'https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css';

let mlPromise = null;
function loadMapLibre() {
  if (window.maplibregl) return Promise.resolve(window.maplibregl);
  if (mlPromise) return mlPromise;
  mlPromise = new Promise((resolve, reject) => {
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = ML_CSS;
    document.head.appendChild(link);

    const script = document.createElement('script');
    script.src = ML_JS;
    script.onload = () => resolve(window.maplibregl);
    script.onerror = () => reject(new Error('Nie udało się załadować silnika mapy 3D (MapLibre).'));
    document.head.appendChild(script);
  });
  return mlPromise;
}

function parcelBounds(geom) {
  const ring = geom?.type === 'Polygon' ? geom.coordinates?.[0]
    : geom?.type === 'MultiPolygon' ? geom.coordinates?.[0]?.[0] : null;
  if (!ring || !ring.length) return null;
  let minLon = 180, maxLon = -180, minLat = 90, maxLat = -90;
  for (const [lon, lat] of ring) {
    if (lon < minLon) minLon = lon;
    if (lon > maxLon) maxLon = lon;
    if (lat < minLat) minLat = lat;
    if (lat > maxLat) maxLat = lat;
  }
  return [[minLon, minLat], [maxLon, maxLat]];
}

export function createMap3DController(containerEl, onParcelClick) {
  let map = null;
  let ready = false;
  let pendingParcel = null;

  async function ensureMap(center = [19.3, 52.05], zoom = 6.2) {
    if (map) {
      map.resize();
      return map;
    }
    const maplibregl = await loadMapLibre();
    map = new maplibregl.Map({
      container: containerEl,
      center,
      zoom,
      pitch: 58,
      bearing: -22,
      maxPitch: 75,
      antialias: true,
      style: {
        version: 8,
        sources: {
          'esri-sat': {
            type: 'raster',
            tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
            tileSize: 256,
            attribution: 'Esri World Imagery'
          },
          'aws-dem': {
            type: 'raster-dem',
            tiles: ['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],
            encoding: 'terrarium',
            tileSize: 256,
            maxzoom: 14
          }
        },
        layers: [
          {
            id: 'satellite',
            type: 'raster',
            source: 'esri-sat'
          }
        ],
        terrain: {
          source: 'aws-dem',
          exaggeration: 1.8
        }
      }
    });

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'bottom-right');

    map.on('load', () => {
      ready = true;
      map.addSource('selected-parcel', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] }
      });
      map.addLayer({
        id: 'parcel-fill-3d',
        type: 'fill',
        source: 'selected-parcel',
        paint: {
          'fill-color': '#10b981',
          'fill-opacity': 0.28
        }
      });
      map.addLayer({
        id: 'parcel-outline-3d',
        type: 'line',
        source: 'selected-parcel',
        paint: {
          'line-color': '#34d399',
          'line-width': 3.5
        }
      });
      if (pendingParcel) {
        applyParcel(pendingParcel);
      }
    });

    if (onParcelClick) {
      map.on('click', (e) => {
        onParcelClick(e.lngLat.lat, e.lngLat.lng);
      });
    }

    return map;
  }

  function applyParcel(p) {
    if (!p?.geometry) return;
    if (!map || !ready) {
      pendingParcel = p;
      return;
    }
    const src = map.getSource('selected-parcel');
    if (src) {
      src.setData({ type: 'Feature', geometry: p.geometry, properties: { id: p.id } });
    }
    const bounds = parcelBounds(p.geometry);
    if (bounds) {
      map.fitBounds(bounds, {
        padding: 90,
        pitch: 60,
        bearing: -24,
        duration: 1200,
        maxZoom: 16.5
      });
    }
  }

  return {
    async activate(leafletMap, currentParcel) {
      const c = leafletMap.getCenter();
      const z = Math.max(5.5, leafletMap.getZoom() - 0.5);
      containerEl.classList.remove('hidden');
      await ensureMap([c.lng, c.lat], z);
      if (currentParcel) {
        applyParcel(currentParcel);
      } else if (map && ready) {
        map.easeTo({ center: [c.lng, c.lat], zoom: z, pitch: 56, bearing: -20, duration: 700 });
      }
    },
    deactivate(leafletMap) {
      if (map) {
        const c = map.getCenter();
        leafletMap.setView([c.lat, c.lng], Math.round(map.getZoom() + 0.5), { animate: false });
      }
      containerEl.classList.add('hidden');
    },
    setParcel(p) {
      pendingParcel = p;
      if (map && ready && !containerEl.classList.contains('hidden')) {
        applyParcel(p);
      }
    }
  };
}
