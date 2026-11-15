// Theme toggle and section highlighting. Everything still reads without this file.
(function () {
  'use strict';
  var root = document.documentElement;
  var btn = document.getElementById('theme-btn');
  var mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  function current() { return root.getAttribute('data-theme') || (mq && mq.matches ? 'dark' : 'light'); }
  function label() {
    if (!btn) return;
    var next = current() === 'dark' ? 'light' : 'dark';
    btn.setAttribute('aria-label', 'Switch to ' + next + ' theme');
    btn.querySelector('.theme-txt').textContent = next === 'light' ? 'Light' : 'Dark';
    btn.setAttribute('data-next', next);
  }
  if (btn) {
    btn.hidden = false; label();
    btn.addEventListener('click', function () {
      var next = current() === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('tl-theme', next); } catch (e) {}
      label();
    });
    if (mq && mq.addEventListener) mq.addEventListener('change', label);
  }
  // Side-nav scrollspy
  var links = document.querySelectorAll('.sidenav a[href^="#"]');
  if (links.length && 'IntersectionObserver' in window) {
    var byId = {};
    links.forEach(function (a) { byId[a.getAttribute('href').slice(1)] = a; });
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting && byId[e.target.id]) {
          links.forEach(function (a) { a.removeAttribute('aria-current'); });
          byId[e.target.id].setAttribute('aria-current', 'true');
        }
      });
    }, { rootMargin: '-20% 0px -70% 0px' });
    Object.keys(byId).forEach(function (id) { var el = document.getElementById(id); if (el) io.observe(el); });
  }
})();
