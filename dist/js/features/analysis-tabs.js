export function initAnalysisTabs() {
  const buttons = [...document.querySelectorAll('[data-analysis-tab]')];
  const views = [...document.querySelectorAll('[data-analysis-view]')];
  function select(name) {
    for (const view of views) view.hidden = view.dataset.analysisView !== name;
    for (const button of buttons) {
      const active = button.dataset.analysisTab === name;
      button.classList.toggle('active', active);
      button.setAttribute('aria-selected', String(active));
      button.tabIndex = active ? 0 : -1;
    }
    if (name === 'map' || name === 'pressure') requestAnimationFrame(() => window.dispatchEvent(new CustomEvent('analysis:shown', {detail: {view: name}})));
  }
  for (const button of buttons) button.addEventListener('click', () => select(button.dataset.analysisTab));
  document.querySelector('.contours-link')?.addEventListener('click', event => { event.preventDefault(); select('map'); document.getElementById('contornos-vegetacao')?.scrollIntoView({behavior: 'smooth'}); });
  select('summary');
}
