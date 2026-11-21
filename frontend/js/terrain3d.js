// Lightweight interactive 3D terrain relief & retention preview (HTML5 Canvas, zero external dependencies).
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const n1 = (v) => (v === null || v === undefined) ? '–' : Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 1 });
const n0 = (v) => (v === null || v === undefined) ? '–' : Number(v).toLocaleString('pl-PL', { maximumFractionDigits: 0 });

const DIR_PL = { N: 'północ', NE: 'północny wschód', E: 'wschód', SE: 'południowy wschód', S: 'południe',
  SW: 'południowy zachód', W: 'zachód', NW: 'północny zachód' };

// Real elevation of the parcel (backend: terrain.relief_grid = DEM cropped to the parcel, block-averaged, north up).
// Heights are normalised to 0–1 and exaggerated for readability; horizontal proportions are kept.
function buildElevationGrid(t) {
  const g = t.relief_grid;
  if (!g || !Array.isArray(g.elev) || g.rows < 2 || g.cols < 2) return null;
  const vals = g.elev.flat().filter(v => v !== null && v !== undefined);
  if (vals.length < 4) return null;
  const emin = Math.min(...vals);
  const emax = Math.max(...vals);
  const span = Math.max(emax - emin, 0.01);
  const wM = g.cols * g.cell_x_m;
  const hM = g.rows * g.cell_y_m;
  const sx = wM >= hM ? 1 : wM / hM;
  const sy = hM >= wM ? 1 : hM / wM;
  const grid = g.elev.map((row, i) => row.map((v, k) => (v === null || v === undefined) ? null
    : { h: (v - emin) / span, elev: v, isBasin: g.depression?.[i]?.[k] === 1 }));
  const az = t.downslope_azimuth_deg;
  const hasDir = az !== null && az !== undefined;
  return { grid, rows: g.rows, cols: g.cols, sx, sy, emin, emax, span,
    dx: hasDir ? Math.sin(az * Math.PI / 180) : null, dy: hasDir ? -Math.cos(az * Math.PI / 180) : null,
    cell: Math.round((g.cell_x_m + g.cell_y_m) / 2) };
}

function elevColor(h, isBasin, shade) {
  let r, g, b;
  if (isBasin) {
    // Translucent water-retention blue
    r = 14; g = 145; b = 215;
  } else if (h < 0.35) {
    // Low moist valley emerald
    const t = h / 0.35;
    r = 22 + t * 34; g = 118 + t * 44; b = 74 + t * 20;
  } else if (h < 0.72) {
    // Mid-slope agricultural sage green
    const t = (h - 0.35) / 0.37;
    r = 56 + t * 92; g = 162 + t * 24; b = 94 - t * 14;
  } else {
    // Higher sunlit ridge warm ochre-green
    const t = (h - 0.72) / 0.28;
    r = 148 + t * 62; g = 186 - t * 14; b = 80 - t * 24;
  }
  const s = 0.76 + shade * 0.32;
  return `rgb(${Math.min(255, Math.round(r * s))},${Math.min(255, Math.round(g * s))},${Math.min(255, Math.round(b * s))})`;
}

export function renderTerrain3D(container, rep) {
  const t = rep.step1_assessment?.terrain;
  if (!t) return;

  const has = (v) => v !== null && v !== undefined && !Number.isNaN(Number(v));
  const span = has(t.elevation_max) && has(t.elevation_min) ? t.elevation_max - t.elevation_min : null;
  const slopeMean = has(t.slope_mean_pct) ? Number(t.slope_mean_pct) : null;
  const slopeRisk = slopeMean === null ? null : slopeMean >= 5 ? { txt: 'Wysokie ryzyko spływu', cls: 't3d-badge-red' }
    : slopeMean >= 2 ? { txt: 'Umiarkowany spływ', cls: 't3d-badge-amber' }
      : { txt: 'Teren płaski', cls: 't3d-badge-green' };
  const depVol = has(t.depression_volume_m3) ? Number(t.depression_volume_m3) : null;
  const depPct = has(t.depression_share) ? Number(t.depression_share) * 100 : null;
  const model = buildElevationGrid(t);
  const dirTxt = DIR_PL[t.downslope_direction] || '–';

  const section = document.createElement('section');
  section.className = 'hp-terrain3d-card';
  section.innerHTML = `
    <div class="t3d-head">
      <div>
        <span class="hp-card-title">Model 3D terenu działki i retencji</span>
        <span class="hp-card-sub">${esc(t.source || 'model terenu')}${model ? ` · siatka ok. ${model.cell} m, wysokości przewyższone dla czytelności` : ''} · Przeciągnij, aby obrócić</span>
      </div>
      <div class="t3d-controls">
        <button type="button" class="t3d-btn active" data-view="iso">Izometria</button>
        <button type="button" class="t3d-btn" data-view="top">Z góry</button>
        <button type="button" class="t3d-btn" data-view="side">Profil</button>
      </div>
    </div>

    <div class="t3d-body">
      <div class="t3d-canvas-wrap">
        ${model ? '<canvas class="t3d-canvas" width="560" height="310" aria-label="Interaktywny podgląd 3D terenu działki"></canvas>'
    : '<p class="small-note">Brak siatki wysokości dla tej działki – podgląd 3D niedostępny.</p>'}
        <div class="t3d-legend">
          <span><i style="background:#0e91d7"></i>Strefa gromadzenia wody (retencja)</span>
          <span><i style="background:#38a25e"></i>Stok uprawny</span>
          <span><i style="background:#c4a846"></i>Wzniesienie</span>
        </div>
      </div>

      <div class="t3d-stats">
        <div class="t3d-stat">
          <span class="t3d-sl">Różnica wysokości (deniwelacja)</span>
          <strong class="t3d-sv">${n1(span)} m</strong>
          <span class="t3d-ss">${n1(t.elevation_min)} – ${n1(t.elevation_max)} m n.p.m.</span>
        </div>
        <div class="t3d-stat">
          <span class="t3d-sl">Średni spadek / 90. percentyl</span>
          <strong class="t3d-sv">${n1(t.slope_mean_pct)}% <small>/ ${n1(t.slope_p90_pct)}%</small></strong>
          ${slopeRisk ? `<span class="t3d-badge ${slopeRisk.cls}">${slopeRisk.txt}</span>` : ''}
        </div>
        <div class="t3d-stat">
          <span class="t3d-sl">Główny kierunek spływu wód</span>
          <strong class="t3d-sv">${esc(dirTxt)}</strong>
          <span class="t3d-ss">Kierunek odpływu powierzchniowego</span>
        </div>
        <div class="t3d-stat">
          <span class="t3d-sl">Pojemność naturalnych zagłębień</span>
          <strong class="t3d-sv">${n0(depVol)} m³</strong>
          <span class="t3d-ss">${depPct === null ? '–' : n1(depPct) + '% powierzchni pola'} w zagłębieniach terenu</span>
        </div>
      </div>
    </div>
  `;
  container.append(section);

  const canvas = section.querySelector('canvas');
  if (!model || !canvas) return;
  const ctx = canvas.getContext('2d');

  let yaw = 0.68;
  let pitch = 0.56;
  let exag = 1.15;

  function project(nx, ny, nz, w, h) {
    const cy = Math.cos(yaw), sy = Math.sin(yaw);
    const cp = Math.cos(pitch), sp = Math.sin(pitch);
    const rx = nx * cy - ny * sy;
    const ry = nx * sy + ny * cy;
    const pz = ry * cp - nz * sp;
    const py = ry * sp + nz * cp;
    const scale = Math.min(w, h) * 0.42;
    return {
      x: w * 0.5 + rx * scale,
      y: h * 0.56 - py * scale * 0.85,
      depth: pz
    };
  }

  function draw() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(300, Math.round(rect.width || 560));
    const h = Math.max(240, Math.round(rect.height || 310));
    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    // Subtle soft background gradient
    const bg = ctx.createLinearGradient(0, 0, 0, h);
    bg.addColorStop(0, '#f8faf8');
    bg.addColorStop(1, '#eef3ef');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    const { grid, rows, cols, sx, sy, dx, dy } = model;
    const quads = [];
    const baseZ = -0.18;

    for (let iy = 0; iy < rows - 1; iy++) {
      for (let ix = 0; ix < cols - 1; ix++) {
        const c00 = grid[iy][ix];
        const c10 = grid[iy][ix + 1];
        const c11 = grid[iy + 1][ix + 1];
        const c01 = grid[iy + 1][ix];
        if (!c00 || !c10 || !c11 || !c01) continue; // outside the parcel

        const x0 = ((ix / (cols - 1)) * 2 - 1) * sx;
        const x1 = (((ix + 1) / (cols - 1)) * 2 - 1) * sx;
        const y0 = ((iy / (rows - 1)) * 2 - 1) * sy;
        const y1 = (((iy + 1) / (rows - 1)) * 2 - 1) * sy;

        const p00 = project(x0, y0, baseZ + c00.h * 0.45 * exag, w, h);
        const p10 = project(x1, y0, baseZ + c10.h * 0.45 * exag, w, h);
        const p11 = project(x1, y1, baseZ + c11.h * 0.45 * exag, w, h);
        const p01 = project(x0, y1, baseZ + c01.h * 0.45 * exag, w, h);

        const avgH = (c00.h + c10.h + c11.h + c01.h) * 0.25;
        const isBasin = c00.isBasin || c10.isBasin || c11.isBasin || c01.isBasin;
        const slopeShade = Math.max(0, Math.min(1, 0.55 + (c10.h - c00.h) * 2.2 - (c01.h - c00.h) * 1.4));
        const depth = (p00.depth + p10.depth + p11.depth + p01.depth) * 0.25;

        quads.push({ pts: [p00, p10, p11, p01], avgH, isBasin, shade: slopeShade, depth });
      }
    }

    // Sort back-to-front (painter's algorithm)
    quads.sort((a, b) => a.depth - b.depth);

    // Draw side soil cross-section skirt for solid 3D block feel
    ctx.strokeStyle = 'rgba(20, 33, 26, 0.12)';
    ctx.lineWidth = 0.6;
    for (const q of quads) {
      ctx.beginPath();
      ctx.moveTo(q.pts[0].x, q.pts[0].y);
      ctx.lineTo(q.pts[1].x, q.pts[1].y);
      ctx.lineTo(q.pts[2].x, q.pts[2].y);
      ctx.lineTo(q.pts[3].x, q.pts[3].y);
      ctx.closePath();
      ctx.fillStyle = elevColor(q.avgH, q.isBasin, q.shade);
      ctx.fill();
      ctx.stroke();
    }

    // Runoff arrow along the measured mean downslope direction
    if (dx === null) return;
    const aStart = project(-dx * 0.55, -dy * 0.55, baseZ + 0.48 * exag, w, h);
    const aEnd = project(dx * 0.55, dy * 0.55, baseZ + 0.14 * exag, w, h);
    ctx.save();
    ctx.strokeStyle = '#0284c7';
    ctx.fillStyle = '#0284c7';
    ctx.lineWidth = 2.6;
    ctx.setLineDash([6, 4]);
    ctx.beginPath();
    ctx.moveTo(aStart.x, aStart.y);
    ctx.lineTo(aEnd.x, aEnd.y);
    ctx.stroke();
    ctx.setLineDash([]);
    const ang = Math.atan2(aEnd.y - aStart.y, aEnd.x - aStart.x);
    ctx.beginPath();
    ctx.moveTo(aEnd.x, aEnd.y);
    ctx.lineTo(aEnd.x - 10 * Math.cos(ang - 0.45), aEnd.y - 10 * Math.sin(ang - 0.45));
    ctx.lineTo(aEnd.x - 10 * Math.cos(ang + 0.45), aEnd.y - 10 * Math.sin(ang + 0.45));
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }

  // Drag to rotate
  let dragging = false, lastX = 0, lastY = 0;
  canvas.addEventListener('pointerdown', (e) => {
    dragging = true; lastX = e.clientX; lastY = e.clientY;
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    yaw += (e.clientX - lastX) * 0.01;
    pitch = Math.max(0.18, Math.min(1.35, pitch + (e.clientY - lastY) * 0.008));
    lastX = e.clientX; lastY = e.clientY;
    draw();
  });
  canvas.addEventListener('pointerup', () => { dragging = false; });

  // Preset view buttons
  section.querySelectorAll('.t3d-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      section.querySelectorAll('.t3d-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      if (btn.dataset.view === 'iso') { yaw = 0.68; pitch = 0.56; exag = 1.15; }
      else if (btn.dataset.view === 'top') { yaw = 0.0; pitch = 1.32; exag = 0.8; }
      else if (btn.dataset.view === 'side') { yaw = 0.25; pitch = 0.22; exag = 1.45; }
      draw();
    });
  });

  requestAnimationFrame(draw);
  window.addEventListener('resize', draw);
}
