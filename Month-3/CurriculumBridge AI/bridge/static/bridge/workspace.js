/* Progressive enhancement. Server forms and links remain usable without JS. */
(() => {
  const nav = document.querySelector('.mobile-nav');
  if (nav) {
    const narrow = window.matchMedia('(max-width: 850px)');
    const syncNav = () => { nav.open = !narrow.matches; };
    syncNav();
    narrow.addEventListener('change', syncNav);
  }
  const search = document.querySelector('[data-case-search]');
  const cards = [...document.querySelectorAll('[data-case-card]')];
  const count = document.querySelector('[data-visible-count]');
  const empty = document.querySelector('[data-filter-empty]');
  if (!search || !cards.length) return;
  const state = document.querySelector('[data-case-state]');
  function filter() {
    const q = search.value.trim().toLocaleLowerCase();
    let visible = 0;
    cards.forEach(card => {
      const show = (!q || card.textContent.toLocaleLowerCase().includes(q)) &&
        (!state.value || card.dataset.status === state.value);
      card.hidden = !show;
      if (show) visible++;
    });
    count.textContent = visible;
    if (empty) empty.hidden = visible !== 0;
  }
  search.addEventListener('input', filter);
  state.addEventListener('change', filter);
  filter();
})();

(() => {
  const form = document.querySelector('[data-library-filter]');
  const results = document.querySelector('[data-library-results]');
  const status = document.querySelector('[data-library-status]');
  if (!form || !results || !status || !window.fetch || !window.DOMParser || !window.AbortController) return;
  let pending;
  async function load(url) {
    if (pending) pending.abort();
    const controller = new AbortController();
    pending = controller;
    status.textContent = status.dataset.loading;
    results.setAttribute('aria-busy', 'true');
    try {
      const response = await fetch(url, {signal: controller.signal, credentials:'same-origin'});
      if (!response.ok) throw new Error('Request failed');
      const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
      const next = doc.querySelector('[data-library-results]');
      if (!next) throw new Error('Results unavailable');
      if (pending !== controller) return;
      results.replaceChildren(...[...next.childNodes].map(node => document.importNode(node, true)));
      history.pushState({}, '', url);
      status.textContent = '';
    } catch (error) {
      if (error.name !== 'AbortError' && pending === controller) {
        status.textContent = status.dataset.error;
      }
    } finally {
      if (pending === controller) {
        results.removeAttribute('aria-busy');
        pending = null;
      }
    }
  }
  form.addEventListener('submit', event => {
    event.preventDefault();
    const url = new URL(location.pathname, location.origin);
    url.search = new URLSearchParams(new FormData(form)).toString();
    load(url);
  });
  results.addEventListener('click', event => {
    const link = event.target.closest('[data-library-pages] a');
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    load(new URL(link.href));
  });
  window.addEventListener('popstate', () => location.reload());
})();
