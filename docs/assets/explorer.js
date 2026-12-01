// Error-cost matrix details and the auto-close threshold explorer (example data only).
(function () {
  'use strict';
  // Matrix: show the matching explanation, which is already in the page as a list.
  var detail = document.getElementById('mx-detail');
  var btns = document.querySelectorAll('button.mx-btn');
  btns.forEach(function (b) {
    b.addEventListener('click', function () {
      btns.forEach(function (o) { o.setAttribute('aria-pressed', 'false'); });
      b.setAttribute('aria-pressed', 'true');
      var src = document.getElementById(b.getAttribute('data-why'));
      if (detail && src) { detail.innerHTML = src.innerHTML; detail.className = 'mx-detail js-show ' + src.className; }
    });
  });

  // Explorer
  var C = window.TL_CONTENT && window.TL_CONTENT.explorer;
  var slider = document.getElementById('ex-slider');
  if (!C || !slider) return;
  var val = document.getElementById('ex-val'), out = document.getElementById('ex-out');
  var dots = document.querySelectorAll('.ex-plot .dot');
  var zone = document.querySelector('.ex-plot .ex-zone'), thr = document.querySelector('.ex-plot .ex-thr');
  var x0 = +zone.getAttribute('data-x0'), pw = +zone.getAttribute('data-pw');
  var limit = C.cfg.limit, set = C.set;
  function render(t) {
    var closed = 0, tpC = 0, queue = 0, tpQ = 0;
    set.forEach(function (d) { if (d[1] >= t) { closed++; if (d[0] === 'TP') tpC++; } else { queue++; if (d[0] === 'TP') tpQ++; } });
    var share = closed ? tpC / closed : 0, pass = share <= limit + 1e-12, pct = (share * 100).toFixed(1);
    dots.forEach(function (el) { el.classList.toggle('closed', +el.getAttribute('data-s') >= t); });
    var x = x0 + t * pw;
    zone.setAttribute('x', x); zone.setAttribute('width', x0 + pw - x);
    thr.setAttribute('x1', x); thr.setAttribute('x2', x);
    val.textContent = t.toFixed(2);
    out.innerHTML =
      '<p class="ex-line"><span class="mono-label">Threshold</span> <strong class="mono">' + t.toFixed(2) + '</strong></p>' +
      '<p class="ex-line"><span class="ex-num mono">' + closed + '</span> proposed for auto-close, of which <span class="ex-num mono">' + tpC + '</span> TP <span class="mono">(' + pct + '%)</span></p>' +
      '<p class="ex-line"><span class="ex-num mono">' + queue + '</span> sent to the analyst\'s queue, of which <span class="ex-num mono">' + tpQ + '</span> TP</p>' +
      '<p class="ex-verdict ' + (pass ? 'pass' : 'fail') + '"><svg class="icon" aria-hidden="true" focusable="false"><use href="#i-' + (pass ? 'circle-check' : 'circle-x') + '"/></svg> ' + (pass ? 'Meets' : 'Breaks') + ' the rule: TP share ' + pct + '% ' + (pass ? '&lt;=' : '>') + ' ' + (limit * 100).toFixed(0) + '%</p>';
  }
  var raf = 0;
  slider.addEventListener('input', function () { cancelAnimationFrame(raf); raf = requestAnimationFrame(function () { render(+slider.value); }); });
  render(+slider.value);
})();
