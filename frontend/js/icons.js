// Simple line icons (24×24, currentColor) and crop → icon / group colour mapping.
const S = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;

export const ICONS = {
  drop: S('<path d="M12 3c3 4 6 7 6 11a6 6 0 0 1-12 0c0-4 3-7 6-11z"/>'),
  rain: S('<path d="M7 15a4 4 0 0 1 .5-8A5.5 5.5 0 0 1 18 8a3.5 3.5 0 0 1-1 7H7z"/><path d="M9 18l-1 2M13 18l-1 2M17 18l-1 2"/>'),
  temp: S('<path d="M10 4a2 2 0 0 1 4 0v10a4 4 0 1 1-4 0z"/>'),
  wind: S('<path d="M3 9h11a3 3 0 1 0-3-3M3 15h15a3 3 0 1 1-3 3"/>'),
  wheat: S('<path d="M12 22V4"/><path d="M12 9L8.5 6.5M12 9l3.5-2.5M12 14l-3.5-2.5M12 14l3.5-2.5M12 19l-3.5-2.5M12 19l3.5-2.5"/>'),
  corn: S('<path d="M12 3c3 0 4 4 4 8s-1 8-4 8-4-4-4-8 1-8 4-8z"/><path d="M8 13c-2 0-4 2-4 6M16 13c2 0 4 2 4 6"/>'),
  potato: S('<ellipse cx="12" cy="12" rx="8" ry="6" transform="rotate(-20 12 12)"/><path d="M9 11h.01M14 13h.01M12 9h.01"/>'),
  beet: S('<path d="M12 9c3 0 5 2 5 5 0 3-3 7-5 7s-5-4-5-7c0-3 2-5 5-5z"/><path d="M12 9V3M12 6l-3-2M12 6l3-2"/>'),
  flower: S('<circle cx="12" cy="8" r="2"/><path d="M10 8H7M17 8h-3M12 6V3M12 13v8M12 17c-2 0-3-1-4-2"/>'),
  pod: S('<path d="M5 19C5 11 11 5 19 5c0 8-6 14-14 14z"/><path d="M9 14h.01M12 11h.01M15 8h.01"/>'),
  leaf: S('<path d="M5 19c0-8 6-14 14-14 0 8-6 14-14 14z"/><path d="M5 19l9-9"/>'),
  berry: S('<path d="M12 8c4 0 6 2 6 5 0 4-3 8-6 8s-6-4-6-8c0-3 2-5 6-5z"/><path d="M9 4l3 4 3-4"/>'),
  tree: S('<circle cx="12" cy="9" r="6"/><path d="M12 15v6"/>'),
  bush: S('<circle cx="8" cy="12" r="3"/><circle cx="15" cy="10" r="3"/><circle cx="13" cy="16" r="3"/>'),
  hop: S('<path d="M12 3c3 2 4 5 4 9s-2 7-4 9c-2-2-4-5-4-9s1-7 4-9z"/><path d="M8 9h8M8 14h8"/>'),
  sprout: S('<path d="M12 21v-9"/><path d="M12 12c0-4-3-6-7-6 0 4 3 6 7 6zM12 12c0-4 3-6 7-6 0 4-3 6-7 6z"/>'),
  pin: S('<path d="M12 21s-7-6.2-7-12a7 7 0 0 1 14 0c0 5.8-7 12-7 12z"/><circle cx="12" cy="9" r="2.5"/>'),
  sun: S('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
  check: S('<path d="M20 6L9 17l-5-5"/>'),
  clock: S('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
  pause: S('<circle cx="12" cy="12" r="9"/><path d="M10 9v6M14 9v6"/>'),
  chev: S('<path d="M6 9l6 6 6-6"/>'),
  info: S('<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>'),
  warn: S('<path d="M12 3l10 18H2z"/><path d="M12 10v4M12 17h.01"/>'),
  bookmark: S('<path d="M6 3h12v18l-6-4-6 4z"/>'),
  search: S('<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>'),
  doc: S('<path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>'),
  qr: S('<path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4z"/><path d="M14 14h2v2h-2zM18 18h2v2h-2zM14 18h2M18 14h2"/>'),
  map: S('<path d="M9 4L3 6v14l6-2 6 2 6-2V4l-6 2z"/><path d="M9 4v14M15 6v14"/>'),
  arrowRight: S('<path d="M5 12h14M13 6l6 6-6 6"/>'),
  arrowLeft: S('<path d="M19 12H5M11 6l-6 6 6 6"/>'),
  chevR: S('<path d="M9 6l6 6-6 6"/>'),
  retain: S('<path d="M4 4v6h10"/><path d="M11 7l3 3-3 3"/><path d="M18 4v16M15 20h6"/>'),
  sprinkler: S('<path d="M12 21v-8"/><path d="M8 21h8"/><path d="M12 13c-3-1-5-4-5-7M12 13c3-1 5-4 5-7M12 13V4"/><path d="M5 9h.01M19 9h.01M9 3h.01M15 3h.01"/>'),
  cursor: S('<path d="M5 3l14 7-6 2-2 6z"/>'),
  gps: S('<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2.5"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>'),
  north: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l6 17-6-4-6 4z" fill="currentColor"/></svg>',
  code: S('<path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/>'),
  download: S('<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>'),
  expand: S('<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>'),
  layers: S('<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>'),
  stubble: S('<path d="M4 20h16"/><path d="M6 20v-6M10 20v-8M14 20v-6M18 20v-8"/><path d="M8 9l2 3M16 9l2 3"/>'),
  tractor: S('<circle cx="7" cy="17" r="3"/><circle cx="18" cy="18" r="2"/><path d="M10 17h6M4 14V9h6l2 5M12 9V6h4v8"/>'),
  snow: S('<path d="M12 2v20M4.9 7l14.2 10M4.9 17L19.1 7"/>'),
  pond: S('<ellipse cx="12" cy="15" rx="9" ry="4"/><path d="M8 15h8M12 3v6M9 6l3 3 3-3"/>'),
  gate: S('<path d="M4 20V6M20 20V6M4 10h16M4 14h16"/><path d="M9 6V3M15 6V3"/>'),
  ok: S('<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>')
};

ICONS.cloudSun = `<svg viewBox="0 0 120 90" aria-hidden="true"><circle cx="44" cy="36" r="24" fill="#facc15"/><path d="M38 78a18 18 0 0 1 2-36 26 26 0 0 1 49-4 20 20 0 0 1 7 40z" fill="#f1f5f9" stroke="#e2e8f0" stroke-width="2"/></svg>`;
ICONS.cloudRain = `<svg viewBox="0 0 120 100" aria-hidden="true"><circle cx="44" cy="32" r="22" fill="#facc15"/><path d="M34 70a18 18 0 0 1 2-36 26 26 0 0 1 49-4 20 20 0 0 1 7 40z" fill="#f1f5f9" stroke="#e2e8f0" stroke-width="2"/><path d="M46 78l-3 8M62 78l-3 8M78 78l-3 8" stroke="#1d4ed8" stroke-width="4" stroke-linecap="round"/></svg>`;

const CROP_ICON = {
  brak: 'stubble',
  zboza_ozime: 'wheat', zboza_jare: 'wheat', kukurydza_ziarno: 'corn', kukurydza_kiszonka: 'corn',
  ziemniak_wczesny: 'potato', ziemniak: 'potato', burak: 'beet', rzepak: 'flower', straczkowe: 'pod',
  warzywa: 'leaf', truskawki: 'berry', drzewa_owocowe: 'tree', krzewy_owocowe: 'bush', chmiel: 'hop', tyton: 'leaf'
};
const GROUP_CLASS = {
  'Zboża i kukurydza': 'g-zb', 'Okopowe': 'g-ok', 'Oleiste i strączkowe': 'g-ol',
  'Warzywa i truskawki': 'g-wa', 'Sady i krzewy owocowe': 'g-sa', 'Uprawy specjalne': 'g-sp'
};
export const cropIcon = (id) => ICONS[CROP_ICON[id] || 'sprout'];
export const groupClass = (g) => GROUP_CLASS[g] || 'g-wa';
