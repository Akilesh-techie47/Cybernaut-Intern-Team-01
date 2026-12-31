const book = document.querySelector('[data-pdf-book]');
const spread = book.querySelector('[data-pdf-spread]');
const leaves = [...book.querySelectorAll('[data-pdf-leaf]')];
const status = book.querySelector('[data-pdf-status]');
const previous = book.querySelector('[data-pdf-prev]');
const next = book.querySelector('[data-pdf-next]');
const mode = book.querySelector('[data-pdf-mode]');
const scrubber = book.querySelector('[data-pdf-scrubber]');
const wideScreen = window.matchMedia('(min-width: 760px)');
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
let facing = wideScreen.matches;
let manualMode = false;
let pdf;
let pageNumber = 1;
let renderedCount = 1;
let revision = 0;
const renderTasks = new Set();

function spreadStart(number) {
  return facing && number > 1 ? number - number % 2 : number;
}

function updateControls() {
  previous.setAttribute('aria-disabled', String(!pdf || pageNumber <= 1));
  next.setAttribute('aria-disabled', String(!pdf || pageNumber + renderedCount > pdf.numPages));
  mode.setAttribute('aria-pressed', String(facing));
  scrubber.value = pageNumber;
}

async function paint(number, width, turn) {
  const page = await pdf.getPage(number);
  if (turn !== revision) return null;
  const natural = page.getViewport({ scale: 1 });
  const density = Math.min(devicePixelRatio || 1, 2);
  const scale = Math.min(width * density / natural.width,
                         Math.sqrt(2000000 / (natural.width * natural.height)));
  const viewport = page.getViewport({ scale });
  const canvas = document.createElement('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  canvas.width = Math.ceil(viewport.width);
  canvas.height = Math.ceil(viewport.height);
  canvas.style.width = Math.round(viewport.width / density) + 'px';
  const task = page.render({ canvas, viewport });
  renderTasks.add(task);
  try {
    await task.promise;
  } finally {
    renderTasks.delete(task);
  }
  return { canvas, page, number };
}

async function showPages(requested, direction = 0) {
  if (!pdf || requested < 1 || requested > pdf.numPages) return;
  const turn = ++revision;
  for (const task of renderTasks) task.cancel();
  pageNumber = spreadStart(requested);
  const second = facing && pageNumber > 1 && pageNumber < pdf.numPages;
  const pageNumbers = second ? [pageNumber, pageNumber + 1] : [pageNumber];
  renderedCount = pageNumbers.length;
  updateControls();
  status.textContent = 'Opening page ' + pageNumber + '…';
  try {
    const width = Math.max(180, second ? spread.clientWidth / 2 : Math.min(spread.clientWidth, 576));
    const rendered = await Promise.all(pageNumbers.map(number => paint(number, width, turn)));
    if (turn !== revision) return;
    spread.dataset.facing = String(second);
    for (const [index, leaf] of leaves.entries()) {
      const result = rendered[index];
      leaf.hidden = !result;
      if (!result) continue;
      leaf.querySelector('canvas').replaceWith(result.canvas);
      const details = leaf.querySelector('[data-pdf-text]');
      details.hidden = true;
      details.open = false;
      details.querySelector('summary').textContent = 'Read text from page ' + result.number;
      result.page.getTextContent().then(content => {
        if (turn !== revision) return;
        const text = content.items.map(item => item.str ? item.str + (item.hasEOL ? '\n' : ' ') : '').join('').trim();
        details.querySelector('p').textContent = text;
        details.hidden = !text;
      }).catch(() => { details.hidden = true; });
    }
    if (direction && !reducedMotion.matches) {
      const canvas = rendered[direction > 0 ? rendered.length - 1 : 0].canvas;
      canvas.animate([{ transform: 'rotateY(' + (direction < 0 ? '55' : '-70') + 'deg)' },
                      { transform: 'rotateY(0)' }],
                     { duration: 540, easing: 'cubic-bezier(.22,.68,.23,1)' });
    }
    const label = second ? 'Pages ' + pageNumber + '–' + (pageNumber + 1) : 'Page ' + pageNumber;
    status.textContent = label + ' of ' + pdf.numPages;
    scrubber.setAttribute('aria-valuetext', status.textContent);
    const url = new URL(location.href);
    url.searchParams.set('page', pageNumber);
    history.replaceState(null, '', url);
  } catch (error) {
    if (turn === revision && error.name !== 'RenderingCancelledException') {
      status.textContent = 'This page could not be displayed. Try another page or download the PDF.';
    }
  }
}

previous.addEventListener('click', () => showPages(pageNumber - 1, -1));
next.addEventListener('click', () => showPages(pageNumber + renderedCount, 1));
mode.addEventListener('click', () => {
  manualMode = true;
  facing = !facing;
  showPages(pageNumber);
});
scrubber.addEventListener('change', () => {
  const number = Number(scrubber.value);
  showPages(number, Math.sign(number - pageNumber));
});
wideScreen.addEventListener('change', event => {
  if (manualMode) return;
  facing = event.matches;
  showPages(pageNumber);
});

try {
  const engine = await import(new URL(book.dataset.engine, location.href));
  engine.GlobalWorkerOptions.workerSrc = new URL(book.dataset.worker, location.href).href;
  const asset = path => new URL('../' + path + '/', new URL(book.dataset.engine, location.href)).href;
  pdf = await engine.getDocument({
    url: book.dataset.content,
    disableRange: true,
    enableXfa: false,
    isEvalSupported: false,
    cMapUrl: asset('cmaps'),
    cMapPacked: true,
    standardFontDataUrl: asset('standard_fonts'),
    wasmUrl: asset('wasm'),
  }).promise;
  mode.disabled = pdf.numPages < 2;
  scrubber.max = pdf.numPages;
  scrubber.disabled = pdf.numPages < 2;
  const requested = Number(new URL(location.href).searchParams.get('page'));
  await showPages(Number.isInteger(requested) && requested >= 1 && requested <= pdf.numPages ? requested : 1);
} catch {
  status.textContent = 'The book could not be opened. Try the PDF download or ask the coordinator to check access.';
}
