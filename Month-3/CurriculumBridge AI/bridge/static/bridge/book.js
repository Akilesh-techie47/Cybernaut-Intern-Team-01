(() => {
  const book = document.querySelector('[data-book-reader]');
  if (!book) return;

  const pages = Array.from(book.querySelectorAll('[data-book-page]'));
  const previous = book.querySelector('[data-book-prev]');
  const next = book.querySelector('[data-book-next]');
  const status = book.querySelector('[data-book-status]');
  let current = Number(book.dataset.page) - 1;
  if (!pages[current] || !previous || !next || !status) return;

  function updateLink(link, index, backward) {
    if (index < 0 || index >= pages.length) {
      link.removeAttribute('href');
      link.setAttribute('aria-disabled', 'true');
      link.tabIndex = 0;
    } else {
      link.href = '?page=' + (index + 1) + (backward ? '&turn=back' : '');
      link.removeAttribute('aria-disabled');
      link.removeAttribute('tabindex');
    }
  }

  function turn(index) {
    if (index < 0 || index >= pages.length) return;
    pages[current].hidden = true;
    pages[index].classList.toggle('book-leaf-back', index < current);
    pages[index].hidden = false;
    current = index;

    status.textContent = 'Page ' + (current + 1) + ' of ' + pages.length;
    updateLink(previous, current - 1, true);
    updateLink(next, current + 1, false);
    const url = new URL(window.location.href);
    url.searchParams.set('page', current + 1);
    url.searchParams.delete('turn');
    window.history.replaceState(null, '', url);
  }

  function bindTurn(link, offset) {
    link.addEventListener('click', event => {
      if (link.hasAttribute('href') && (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)) return;
      event.preventDefault();
      turn(current + offset);
    });
  }

  bindTurn(previous, -1);
  bindTurn(next, 1);
})();
