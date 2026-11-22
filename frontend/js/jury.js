// Dedicated Jury Presentation & Verification Mode (loaded ONLY at /jury or ?jury=1).
// Runs live API analyses against real Polish cadastral parcels without altering the default farmer UI.

const SCENARIOS = [
  {
    id: 'kujawy-2019',
    label: 'Kujawy · Susza VI 2019 (Pszenica)',
    parcelId: '040301_2.0010.273/12',
    cropId: 'zboza_ozime',
    date: '2019-06-25',
    compaction: 'none',
  },
  {
    id: 'skoraczew-2022',
    label: 'Skoraczew 16 · Susza VII 2022 + ubita gleba (Ziemniak)',
    parcelId: '302503_2.0017.16',
    cropId: 'ziemniak',
    date: '2022-07-18',
    compaction: 'strong',
  },
  {
    id: 'kadzice-now',
    label: 'Kadzice 4/5 · Dziś na stoku (Rzepak)',
    parcelId: '121405_5.0008.4/5',
    cropId: 'rzepak',
    date: '',
    compaction: 'none',
  },
  {
    id: 'bobrek-now',
    label: 'Kolonia Bobrek · Dziś (Kukurydza)',
    parcelId: '140105_2.0003.148',
    cropId: 'kukurydza_ziarno',
    date: '',
    compaction: 'moderate',
  },
];

export function initJuryMode(bridge) {
  const dock = document.getElementById('jury-dock');
  if (!dock) return;

  document.body.classList.add('jury-active');
  dock.classList.remove('hidden');

  dock.innerHTML = `
    <div class="jd-inner">
      <div class="jd-left">
        <span class="jd-tag">WERSJA TESTÓW JURY KOWR</span>
        <span class="jd-sla" id="jd-sla">Gotowy do testów na żywo (limit KOWR &lt; 30 s)</span>
      </div>
      <div class="jd-scenarios" role="group" aria-label="Gotowe scenariusze testowe">
        ${SCENARIOS.map(s => `<button type="button" class="jd-btn" data-sc="${s.id}">${s.label}</button>`).join('')}
      </div>
      <div class="jd-tools">
        <button type="button" class="jd-tool" id="jd-offline">Symuluj Offline</button>
        <button type="button" class="jd-tool" id="jd-mobile" disabled>Tryb Mobilny</button>
        <button type="button" class="jd-tool" id="jd-details" disabled>Analiza szczegółowa</button>
        <button type="button" class="jd-tool" id="jd-qr" disabled>Kod QR</button>
        <a href="./" class="jd-exit" title="Otwórz czystą wersję dla rolnika bez paska testowego">Wersja Rolnika →</a>
      </div>
    </div>
  `;

  const slaEl = dock.querySelector('#jd-sla');
  const btnOff = dock.querySelector('#jd-offline');
  const btnMob = dock.querySelector('#jd-mobile');
  const btnDet = dock.querySelector('#jd-details');
  const btnQr = dock.querySelector('#jd-qr');

  let simOffline = false;
  btnOff?.addEventListener('click', () => {
    simOffline = !simOffline;
    btnOff.classList.toggle('active', simOffline);
    btnOff.textContent = simOffline ? 'Offline: WŁ.' : 'Symuluj Offline';
    bridge.setSimulatedOffline(simOffline);
  });

  let mobilePreview = false;
  btnMob?.addEventListener('click', () => {
    mobilePreview = !mobilePreview;
    btnMob.classList.toggle('active', mobilePreview);
    btnMob.textContent = mobilePreview ? 'Widok Biurkowy' : 'Tryb Mobilny';
    bridge.openTab(mobilePreview ? 'field' : 'result');
  });

  btnDet?.addEventListener('click', () => {
    mobilePreview = false;
    btnMob?.classList.remove('active');
    if (btnMob) btnMob.textContent = 'Tryb Mobilny';
    bridge.openTab('details');
  });
  btnQr?.addEventListener('click', () => bridge.openQr());

  dock.querySelectorAll('[data-sc]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const sc = SCENARIOS.find(x => x.id === btn.dataset.sc);
      if (!sc) return;
      dock.querySelectorAll('[data-sc]').forEach(b => b.classList.toggle('active', b === btn));
      mobilePreview = false;
      btnMob?.classList.remove('active');
      if (btnMob) btnMob.textContent = 'Tryb Mobilny';
      btn.disabled = true;
      if (slaEl) slaEl.textContent = `Pobieram dane na żywo: ${sc.label}…`;
      try {
        await bridge.runScenario(sc);
      } catch (err) {
        if (slaEl) slaEl.textContent = `Błąd testu: ${err.message}`;
      } finally {
        btn.disabled = false;
      }
    });
  });

  document.addEventListener('hp:report-loaded', (e) => {
    const rep = e.detail?.report;
    const sec = e.detail?.elapsedS ?? rep?.timings_s?.total;
    const sourcesOk = (rep?.data_quality?.sources || []).filter(s => s.status === 'ok').length;
    const sourcesAll = (rep?.data_quality?.sources || []).length;
    if (slaEl && rep) {
      const speedTxt = sec != null ? `${Number(sec).toLocaleString('pl-PL', { maximumFractionDigits: 1 })} s` : '–';
      const slaOk = sec == null || sec < 30 ? 'w limicie <30 s' : 'powyżej 30 s';
      const srcStr = sourcesAll ? ` · ${sourcesOk}/${sourcesAll} źródeł` : '';
      const dStr = rep.analysis_date ? ` · data ${rep.analysis_date}` : '';
      slaEl.innerHTML = `<b>${speedTxt}</b> (${slaOk})${srcStr}${dStr}`;
    }
    [btnMob, btnDet, btnQr].forEach(b => { if (b) b.disabled = false; });
  });
}
