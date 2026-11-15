// Scrollytelling: sticky diagram that follows the active step.
// Off when JavaScript is off, when reduced motion is requested, or on narrow screens: each step then shows its own static figure.
(function () {
  'use strict';
  var root = document.documentElement;
  var fig = document.querySelector('.scrolly-fig'), card = document.querySelector('.scrolly-card');
  var steps = Array.prototype.slice.call(document.querySelectorAll('.step'));
  if (!fig || !steps.length || !('IntersectionObserver' in window)) return;
  var rm = window.matchMedia('(prefers-reduced-motion: reduce)'), wide = window.matchMedia('(min-width: 900px)');
  var io = null;
  function activate(step) {
    steps.forEach(function (s) { s.classList.toggle('is-active', s === step); });
    var n = +step.getAttribute('data-step');
    fig.setAttribute('data-active', n);
    fig.querySelectorAll('.rail-i').forEach(function (r) { var k = +r.getAttribute('data-step'); r.classList.toggle('is-on', k === n); r.classList.toggle('is-done', k < n); });
    var src = step.querySelector('.ex-card');
    card.innerHTML = src ? src.outerHTML : '';
  }
  function setup() {
    var on = !rm.matches && wide.matches;
    root.classList.toggle('scrolly-on', on);
    if (io) { io.disconnect(); io = null; }
    if (!on) { fig.removeAttribute('data-active'); steps.forEach(function (s) { s.classList.remove('is-active'); }); return; }
    io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) activate(e.target); });
    }, { rootMargin: '-45% 0px -45% 0px' });
    steps.forEach(function (s) { io.observe(s); });
    activate(steps[0]);
  }
  [rm, wide].forEach(function (m) { if (m.addEventListener) m.addEventListener('change', setup); });
  setup();
})();
