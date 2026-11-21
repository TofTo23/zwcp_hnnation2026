// Sample-parcel chips and the two views (external file: the CSP forbids inline scripts).
// "Moje pole" = edit parcel and crop (left panel visible); "Zalecenie" / "Raport" = result only.
function hpView(view) {
  const hasResult = !document.getElementById('result')?.classList.contains('hidden');
  if (view !== 'field' && !hasResult) view = 'field';
  document.body.classList.toggle('view-result', view !== 'field');
  document.body.classList.toggle('view-report', view === 'report');
  document.dispatchEvent(new CustomEvent('hp:view', { detail: view }));
  const ids = { field: 'tab-filters', result: 'tab-result', report: 'tab-report' };
  document.querySelectorAll('.head-tab').forEach(t => t.classList.toggle('active', t.id === ids[view]));
  if (view === 'report') {
    const col = document.getElementById('rightcol');
    if (col) col.scrollTop = 0;
  } else if (view === 'result') {
    const col = document.getElementById('rightcol');
    if (col) col.scrollTop = 0;
    if (window.innerWidth <= 900) document.getElementById('parcel-card')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  } else if (window.innerWidth <= 900) {
    document.getElementById('wizard')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}
window.hpView = hpView;

document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.chip-sample').forEach(btn => {
    btn.addEventListener('click', () => {
      const qInput = document.getElementById('q');
      if (qInput) {
        qInput.value = btn.dataset.q;
        document.getElementById('search-form')?.requestSubmit();
      }
    });
  });
  document.getElementById('tab-filters')?.addEventListener('click', () => hpView('field'));
  document.getElementById('tab-result')?.addEventListener('click', () => hpView('result'));
  document.getElementById('tab-report')?.addEventListener('click', () => hpView('report'));
  // "Zmień" on the parcel tile goes back to editing
  document.getElementById('parcel-card')?.addEventListener('click', (e) => {
    if (e.target.closest('[data-edit-parcel]')) hpView('field');
  });
});
