// Scrollytelling: the step crossing the trigger line becomes active, and render(n) draws the WHOLE
// graphic state for that step (class st-n on the sticky stage; every part's look is defined per
// state in stage.css). Nothing is applied as a diff, so fast scrolling, jumping via a link or
// resizing can never leave the graphic half-way. Layout is CSS only.
// Off when JS is off or reduced motion is requested: each step then shows its own static picture.
(function () {
  'use strict';
  var root = document.documentElement;
  var steps = Array.prototype.slice.call(document.querySelectorAll('.step'));
  var sticky = document.querySelector('.stage-sticky'), live = document.querySelector('.stage-live');
  var dots = Array.prototype.slice.call(document.querySelectorAll('.step-dots a'));
  if (!steps.length || !sticky || !live || !('IntersectionObserver' in window)) return;
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  var narrow = window.matchMedia('(max-width: 899px)');
  var io = null, current = 0;

  function render(n) {
    current = n;
    live.setAttribute('class', 'stage stage-live st-' + n);
    sticky.setAttribute('data-state', n);
    steps.forEach(function (s) { s.classList.toggle('is-active', +s.getAttribute('data-step') === n); });
    dots.forEach(function (d) { if (+d.getAttribute('data-step') === n) d.setAttribute('aria-current', 'step'); else d.removeAttribute('aria-current'); });
  }
  function setup() {
    if (io) { io.disconnect(); io = null; }
    var nav = document.querySelector('.topnav'); if (nav) root.style.setProperty('--nav-h', nav.offsetHeight + 'px');
    var on = !reduce.matches;
    root.classList.toggle('scrolly-js', on);
    if (!on) { steps.forEach(function (s) { s.classList.remove('is-active'); }); return; }
    // Trigger line. Desktop: the sticky graphic's vertical centre, so the active card sits beside it.
    // Mobile: just under the stuck band, so the active card sits right below it. px, not %, so the
    // mobile URL bar does not move it. The cards (not the tall step boxes) cross the line.
    var navH = nav ? nav.offsetHeight : 0, col = document.querySelector('.stage-col');
    // Desktop: the centre of the graphic itself (below its caption), measured inside the sticky column.
    var lr = live && live.getBoundingClientRect(), cr = col && col.getBoundingClientRect();
    var gc = lr && cr && lr.height ? lr.top - cr.top + lr.height / 2 : (window.innerHeight - navH) / 2;
    var line = narrow.matches ? navH + (col ? col.offsetHeight : 0) + 16 : Math.round(navH + gc);
    var vh = window.innerHeight;
    if (!(vh > 2) || !isFinite(line)) return;   // zero-height viewport (e.g. mid-resize): wait for the next resize
    line = Math.round(Math.max(1, Math.min(vh - 2, line)));
    document.querySelector('.scrolly').setAttribute('data-line', line);
    io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) render(+e.target.closest('.step').getAttribute('data-step')); });
    }, { rootMargin: '-' + line + 'px 0px -' + Math.max(0, vh - line - 1) + 'px 0px', threshold: 0 });
    steps.forEach(function (s) { io.observe(s.querySelector('.step-card') || s); });
    if (!current) render(1);
  }
  [reduce, narrow].forEach(function (m) { if (m.addEventListener) m.addEventListener('change', setup); });
  var t = 0; window.addEventListener('resize', function () { clearTimeout(t); t = setTimeout(setup, 150); });
  setup();

  // Reading progress bar: CSS scroll-timeline where supported, otherwise this small fallback.
  var bar = document.querySelector('.progress');
  if (bar && !(window.CSS && CSS.supports && CSS.supports('animation-timeline: scroll()'))) {
    var raf = 0;
    window.addEventListener('scroll', function () {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(function () { var h = root.scrollHeight - window.innerHeight; bar.style.setProperty('--p', h > 0 ? root.scrollTop / h : 0); });
    }, { passive: true });
  }
})();
