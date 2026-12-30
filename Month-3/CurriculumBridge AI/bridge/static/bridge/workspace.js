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

(() => {
  const motion=matchMedia('(prefers-reduced-motion: no-preference)');
  const fine=matchMedia('(hover: hover) and (pointer: fine)');
  let frame=0, art=null, x=0, y=0;
  function reset(){
    if(frame) cancelAnimationFrame(frame);
    frame=0;
    if(art) art.style.removeProperty('transform');
    art=null;
  }
  function draw(){
    frame=0;
    if(!art || document.hidden || !motion.matches || !fine.matches) return;
    art.style.transform='perspective(600px) rotateY('+x+'deg) rotateX('+y+'deg)';
  }
  document.querySelectorAll('.workspace-intro,.library-intro').forEach(panel=>{
    const image=panel.querySelector('.classroom-art');
    if(!image) return;
    panel.addEventListener('pointermove',e=>{
      if(!motion.matches || !fine.matches || document.hidden || e.pointerType==='touch') return;
      const box=panel.getBoundingClientRect();
      art=image;
      x=Math.max(-5,Math.min(5,((e.clientX-box.left)/box.width-.5)*10));
      y=Math.max(-4,Math.min(4,-((e.clientY-box.top)/box.height-.5)*8));
      if(!frame) frame=requestAnimationFrame(draw);
    },{passive:true});
    panel.addEventListener('pointerleave',reset);
  });
  document.addEventListener('visibilitychange',()=>{
    document.documentElement.classList.toggle('motion-paused',document.hidden);
    if(document.hidden) reset();
  });
  motion.addEventListener('change',reset);
  fine.addEventListener('change',reset);
  if(motion.matches && 'IntersectionObserver' in window){
    const observer=new IntersectionObserver(entries=>{
      entries.forEach(entry=>{
        if(!entry.isIntersecting) return;
        observer.unobserve(entry.target);
        if(motion.matches && !document.hidden) entry.target.animate(
          [{opacity:.85,transform:'translateY(3px)'},{opacity:1,transform:'translateY(0)'}],
          {duration:180,easing:'ease-out'});
      });
    },{threshold:.15});
    document.querySelectorAll('.case-card,.journey-step,[data-library-results] .card').forEach(el=>observer.observe(el));
  }
})();

(() => {
  if(!CSS.supports('transform-style','preserve-3d')) return;
  document.documentElement.classList.add('scene-ready');
  const motion=matchMedia('(prefers-reduced-motion: no-preference)');
  const pointer=matchMedia('(hover: hover) and (pointer: fine)');
  document.querySelectorAll('.learning-scene').forEach(scene=>{
    const stack=scene.querySelector('.scene-stack');
    let frame=0,rx=55,rz=-25;
    function reset(){
      if(frame) cancelAnimationFrame(frame);
      frame=0;stack.style.removeProperty('transform');
    }
    scene.addEventListener('pointermove',e=>{
      if(!motion.matches || !pointer.matches || document.hidden || e.pointerType==='touch') return;
      const b=scene.getBoundingClientRect();
      rx=55-Math.max(-12,Math.min(12,(e.clientY-b.top-b.height/2)/4));
      rz=-25+Math.max(-18,Math.min(18,(e.clientX-b.left-b.width/2)/5));
      if(!frame) frame=requestAnimationFrame(()=>{
        frame=0;
        if(motion.matches && !document.hidden) stack.style.transform='rotateX('+rx+'deg) rotateZ('+rz+'deg)';
      });
    },{passive:true});
    scene.addEventListener('pointerleave',reset);
    motion.addEventListener('change',reset);
    pointer.addEventListener('change',reset);
    document.addEventListener('visibilitychange',()=>{if(document.hidden) reset()});
  });
})();
