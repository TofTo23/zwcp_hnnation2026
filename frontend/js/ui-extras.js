// Sample-parcel chips and topbar tabs (external file: the CSP forbids inline scripts)
// Wire quick sample parcel chips
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.chip-sample').forEach(btn => {
    btn.addEventListener('click', () => {
      const qInput = document.getElementById('q');
      if (qInput) {
        qInput.value = btn.dataset.q;
        document.getElementById('search-form')?.dispatchEvent(new Event('submit'));
      }
    });
  });

  // Topbar tabs smooth scroll
  document.getElementById('tab-filters')?.addEventListener('click', () => {
    document.getElementById('wizard')?.scrollIntoView({ behavior: 'smooth' });
  });
  document.getElementById('tab-result')?.addEventListener('click', () => {
    document.getElementById('result')?.scrollIntoView({ behavior: 'smooth' });
  });
  document.getElementById('tab-report')?.addEventListener('click', () => {
    const adv = document.getElementById('advanced');
    if (adv) {
      adv.open = true;
      adv.scrollIntoView({ behavior: 'smooth' });
    }
  });
});
