// Diagrams and interactive blocks, rendered to static HTML/SVG at build time.
'use strict';
const { esc, inline, plain } = require('./md');

// ---------- Flow diagram ----------
function node(n, x, y, w, h, eyebrow) {
  const cx = 18;
  return `<g class="fl-node k-${n.kind}" data-step="${n.step}" data-node="${n.id}">
  <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="12"/>
  <text class="fl-eyebrow" x="${x + cx}" y="${y + 26}">${esc(eyebrow)}</text>
  <text class="fl-title" x="${x + cx}" y="${y + 54}">${esc(n.title)}</text>
  <text class="fl-sub" x="${x + cx}" y="${y + 78}">${esc(n.sub)}</text>
</g>`;
}
const arrowDefs = (id) => `<defs>
  <marker id="${id}-m" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" class="fl-head"/></marker>
  <marker id="${id}-a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" class="fl-head an"/></marker>
  <marker id="${id}-s" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M1 1 L9 5 L1 9" class="fl-head sf"/></marker>
</defs>`;

function flowSvg(ui, orient, id, title) {
  const N = Object.fromEntries(ui.flow.nodes.map((n) => [n.id, n]));
  const L = ui.flow.edgeLabels, G = ui.flow.groups;
  const eb = (n) => n.kind === 'safe' ? 'Proposal' : n.id === 'queue' ? 'To the analyst' : n.id === 'analyst' ? 'Human in the loop' : String(n.step).padStart(2, '0');
  const t = esc(title);
  if (orient === 'h') {
    const w = 220, h = 96, gap = 26, y = 60;
    const xs = [0, 1, 2, 3, 4].map((i) => i * (w + gap));
    const top = ['download', 'aggregate', 'grade', 'rank', 'gate'];
    let s = `<svg class="flow flow-h" id="${id}" viewBox="-2 0 1208 424" role="img" aria-labelledby="${id}-t"><title id="${id}-t">${t}</title>${arrowDefs(id)}`;
    s += `<g class="fl-group"><path d="M${xs[0]} 34 V28 H${xs[1] + w} V34"/><text x="${xs[0]}" y="18">${esc(G.data)}</text></g>`;
    s += `<g class="fl-group tool"><path d="M${xs[2]} 34 V28 H${xs[4] + w} V34"/><text x="${xs[2]}" y="18">${esc(G.tool)}</text></g>`;
    top.forEach((k, i) => { s += node(N[k], xs[i], y, w, h, eb(N[k])); if (i < 4) s += `<path class="fl-edge" d="M${xs[i] + w + 6} ${y + h / 2} H${xs[i + 1] - 6}" marker-end="url(#${id}-m)"/>`; });
    const gx = xs[4] + w / 2, jy = 200, y2 = 254, h2 = 96;
    const prop = { x: 964, w: 240 }, queue = { x: 440, w: 320 }, an = { x: 0, w: 360 };
    s += `<path class="fl-edge sf" d="M${gx} ${y + h + 6} V${y2 - 6}" marker-end="url(#${id}-s)"/>`;
    s += `<circle class="fl-dot" cx="${gx}" cy="${jy}" r="4"/>`;
    s += `<path class="fl-edge an" d="M${gx} ${jy} H${queue.x + queue.w / 2} V${y2 - 6}" marker-end="url(#${id}-a)"/>`;
    s += `<text class="fl-label sf" x="${gx + 10}" y="${jy + 30}">${esc(L.pass)}</text>`;
    s += `<text class="fl-label an" x="${queue.x + queue.w / 2 + 12}" y="${jy - 10}">${esc(L.rest)}</text>`;
    s += node(N.proposed, prop.x, y2, prop.w, h2, eb(N.proposed));
    s += node(N.queue, queue.x, y2, queue.w, h2, eb(N.queue));
    s += node(N.analyst, an.x, y2, an.w, h2, eb(N.analyst));
    s += `<path class="fl-edge an" d="M${queue.x - 6} ${y2 + h2 / 2} H${an.x + an.w + 6}" marker-end="url(#${id}-a)"/>`;
    s += `<path class="fl-edge sf dash" d="M${prop.x + prop.w / 2} ${y2 + h2 + 6} V396 H${an.w / 2} V${y2 + h2 + 8}" marker-end="url(#${id}-s)"/>`;
    s += `<text class="fl-label sf" text-anchor="middle" x="${(prop.x + an.w) / 2 + 120}" y="416">${esc(L.review)}</text>`;
    return s + '</svg>';
  }
  // vertical
  const W = 400, w = 380, h = 88, gap = 30, x = 10;
  const top = ['download', 'aggregate', 'grade', 'rank', 'gate'];
  let s = `<svg class="flow flow-v" id="${id}" viewBox="0 0 ${W} 1000" role="img" aria-labelledby="${id}-t"><title id="${id}-t">${t}</title>${arrowDefs(id)}`;
  let y = 10;
  top.forEach((k, i) => { s += node(N[k], x, y, w, h, eb(N[k])); if (i < 4) s += `<path class="fl-edge" d="M${W / 2} ${y + h + 4} V${y + h + gap - 4}" marker-end="url(#${id}-m)"/>`; y += h + gap; });
  const gy = y - gap; // bottom of gate
  const y2 = gy + 70, hw = 185;
  s += `<path class="fl-edge sf" d="M${W / 2} ${gy + 4} V${gy + 30} H${x + w - hw / 2} V${y2 - 4}" marker-end="url(#${id}-s)"/>`;
  s += `<path class="fl-edge an" d="M${W / 2} ${gy + 30} H${x + hw / 2} V${y2 - 4}" marker-end="url(#${id}-a)"/>`;
  s += `<text class="fl-label sf" text-anchor="end" x="${x + w}" y="${gy + 22}">${esc(L.pass)}</text>`;
  s += `<text class="fl-label an" x="${x}" y="${gy + 22}">${esc(L.rest)}</text>`;
  const small = (n, xx, eyebrow) => `<g class="fl-node k-${n.kind}" data-step="${n.step}" data-node="${n.id}"><rect x="${xx}" y="${y2}" width="${hw}" height="104" rx="12"/><text class="fl-eyebrow" x="${xx + 14}" y="${y2 + 24}">${esc(eyebrow)}</text><text class="fl-title sm" x="${xx + 14}" y="${y2 + 50}">${esc(n.title)}</text><text class="fl-sub" x="${xx + 14}" y="${y2 + 72}">${esc(n.sub.length > 22 ? n.sub.split(' ').slice(0, 3).join(' ') : n.sub)}</text>${n.sub.length > 22 ? `<text class="fl-sub" x="${xx + 14}" y="${y2 + 90}">${esc(n.sub.split(' ').slice(3).join(' '))}</text>` : ''}</g>`;
  s += small(N.queue, x, eb(N.queue));
  s += small(N.proposed, x + w - hw, eb(N.proposed));
  const y3 = y2 + 104 + 50;
  s += `<path class="fl-edge an" d="M${x + hw / 2} ${y2 + 108} V${y3 - 4}" marker-end="url(#${id}-a)"/>`;
  s += `<path class="fl-edge sf dash" d="M${x + w - hw / 2} ${y2 + 108} V${y3 - 4}" marker-end="url(#${id}-s)"/>`;
  s += node(N.analyst, x, y3, w, h, eb(N.analyst));
  return s.replace('viewBox="0 0 400 1000"', `viewBox="0 0 400 ${y3 + h + 10}"`) + '</svg>';
}

function flowFigure(ui, id, title, caption) {
  return `<figure class="figure flow-fig">${flowSvg(ui, 'h', id + '-h', title)}${flowSvg(ui, 'v', id + '-v', title)}${caption ? `<figcaption>${caption}</figcaption>` : ''}</figure>`;
}

// ---------- Baseline chart ----------
function chartSvg(ui, id, title) {
  const c = ui.chart, W = 640, H = 380, l = 64, r = 20, t = 30, b = 70, ph = H - t - b, pw = W - l - r;
  const y = (v) => t + ph * (1 - v);
  let s = `<svg class="chart" id="${id}" viewBox="0 0 ${W} ${H}" role="img" aria-labelledby="${id}-t ${id}-d"><title id="${id}-t">${esc(title)}</title><desc id="${id}-d">${esc(c.bars.map((x) => `${x.label}: ${c.metric} ${x.value.toFixed(2)}`).join('; ') + `; ${c.targetLabel}`)}</desc>`;
  for (let v = 0; v <= 1.0001; v += 0.2) s += `<line class="ch-grid" x1="${l}" x2="${W - r}" y1="${y(v)}" y2="${y(v)}"/><text class="ch-tick" x="${l - 12}" y="${y(v) + 5}" text-anchor="end">${v.toFixed(1)}</text>`;
  s += `<text class="ch-axis" transform="translate(16 ${t + ph / 2}) rotate(-90)" text-anchor="middle">${esc(c.metric)}</text>`;
  const bw = 150, cx = [l + pw * 0.28, l + pw * 0.68];
  c.bars.forEach((bar, i) => {
    const x = cx[i] - bw / 2, top = y(bar.value);
    s += `<rect class="ch-bar b${i}" x="${x}" y="${top}" width="${bw}" height="${y(0) - top}" rx="4"/>`;
    s += `<text class="ch-val" x="${cx[i]}" y="${top - 12}" text-anchor="middle">${bar.value.toFixed(2)}</text>`;
    s += `<text class="ch-lab" x="${cx[i]}" y="${y(0) + 28}" text-anchor="middle">${esc(bar.label)}</text>`;
    s += `<text class="ch-sub" x="${cx[i]}" y="${y(0) + 48}" text-anchor="middle">(${esc(bar.sub)})</text>`;
  });
  s += `<line class="ch-target" x1="${l}" x2="${W - r}" y1="${y(c.target)}" y2="${y(c.target)}"/>`;
  s += `<text class="ch-tlab" x="${W - r}" y="${y(c.target) - 8}" text-anchor="end">${esc(c.targetLabel)}</text>`;
  s += `<line class="ch-base" x1="${l}" x2="${W - r}" y1="${y(0)}" y2="${y(0)}"/>`;
  return s + '</svg>';
}

// ---------- Problem types ----------
// Cards are built from the doc's problem-types table, word for word. ui.json only says which task rows
// belong to which card (Grade / Rank / Patterns, the names in the doc's figure caption).
function splitTop(s, sep) { const out = []; let depth = 0, cur = ''; for (let i = 0; i < s.length; i++) { const c = s[i]; if (c === '(') depth++; if (c === ')') depth--; if (depth === 0 && s.startsWith(sep, i)) { out.push(cur); cur = ''; i += sep.length - 1; } else cur += c; } out.push(cur); return out.map((x) => x.trim()).filter(Boolean); }
function problemGroupsFromDoc(ui, table) {
  if (!table) return [];
  const H = table.head.map((h) => plain(h).toLowerCase());
  const col = (re) => H.findIndex((h) => re.test(h));
  const cT = col(/task/), cP = col(/predict/), cM = col(/ml type/), cA = col(/algorithm/);
  return ui.problemGroups.map((g) => {
    const rows = table.rows.filter((r) => g.rows.includes(plain(r[cT])));
    const types = [...new Set(rows.map((r) => plain(r[cM])))];
    const algos = [...new Set(rows.flatMap((r) => splitTop(plain(r[cA]), ';').flatMap((x) => splitTop(x, ','))).filter((x) => !/^same four$/i.test(x)))];
    return { ...g, types, algos, tasks: rows.map((r) => ({ task: plain(r[cT]), predicted: plain(r[cP]) })), missing: g.rows.filter((t) => !rows.some((r) => plain(r[cT]) === t)) };
  });
}
function problemCards(ui, table, opts = {}) {
  const groups = problemGroupsFromDoc(ui, table);
  return `<ul class="ptype-grid" role="list">${groups.map((g, i) => `<li class="card ptype ptype-${g.id}">
  <p class="eyebrow">${g.icon ? icon(g.icon, 'ptype-ico') : ''}0${i + 1}</p>
  <h3>${esc(g.name)}</h3>
  <p class="ptype-types">${g.types.map(esc).join(' - ')}</p>
  <ul class="chips" role="list">${g.algos.map((a) => `<li>${esc(a)}</li>`).join('')}</ul>
  <dl class="ptype-tasks">${g.tasks.map((t) => `<div><dt>${esc(t.task)}</dt><dd>${esc(t.predicted)}</dd></div>`).join('')}</dl>
</li>`).join('')}</ul>`;
}

// ---------- Error-cost matrix ----------
function parseMatrix(table) {
  const cols = table.head.slice(1).map(plain);
  const rows = table.rows.map((r) => {
    const head = plain(r[0]);
    const m = head.match(/^(.*?)\s*\((.*)\)$/);
    return { name: m ? m[1] : head, note: m ? m[2] : '', cells: Object.fromEntries(r.slice(1).map((c, i) => [cols[i], c])) };
  });
  return { corner: plain(table.head[0]), cols, rows };
}
function cellParts(md) {
  const p = plain(md); const m = p.match(/^([A-Za-z]+)\.\s*(.*)$/);
  return { sev: m ? m[1] : p, rest: m ? m[2] : '' };
}
function matrixHtml(ui, mx, ctx, opts = {}) {
  const M = ui.matrix, order = mx.cols; // column order and labels exactly as in the doc table
  const head = `<thead><tr><th scope="col" class="mx-corner"><span class="mono-label">${esc(mx.corner)}</span></th>${order.map((c) => `<th scope="col"><span class="mx-short">${esc(c)}</span></th>`).join('')}</tr></thead>`;
  const why = [];
  const body = mx.rows.map((r, ri) => `<tr><th scope="row"><span class="mx-grade">${esc(r.name)}</span><span class="mx-note">(${esc(r.note)})</span></th>${order.map((c, ci) => {
    const { sev, rest } = cellParts(r.cells[c] || '');
    const sv = M.severity[sev] || { cls: 'low', icon: '' };
    const key = `${r.name}|${c}`; const wid = `why-${ri}-${ci}`;
    const w = M.why[key];
    why.push({ id: wid, label: `${r.name} - ${c}`, sev, sv, rest, why: w });
    const inner = `<span class="mx-col mono-label">${esc(c)}</span><span class="sev"><span class="sev-icon" aria-hidden="true">${esc(sv.icon)}</span>${esc(sev)}</span>${rest ? `<span class="mx-text">${esc(rest)}</span>` : ''}`;
    return `<td class="mx-cell sev-${sv.cls}">${opts.static ? `<div class="mx-btn">${inner}</div>` : `<button type="button" class="mx-btn" data-why="${wid}" aria-pressed="false" aria-controls="mx-detail"><span class="visually-hidden">${esc(r.name)}, ${esc(c)}: </span>${inner}</button>`}</td>`;
  }).join('')}</tr>`).join('');
  let html = `<div class="mx-wrap"><table class="matrix"><caption class="visually-hidden">Error-cost table: actual grade against tool action</caption>${head}<tbody>${body}</tbody></table></div>`;
  if (!opts.static) {
    html += `<div id="mx-detail" class="mx-detail js-show" aria-live="polite"><p class="muted">${esc(M.hint)}</p></div>`;
    html += `<ol class="mx-why js-hide">${why.map((w) => `<li id="${w.id}" class="sev-${w.sv.cls}"><p class="mx-why-h"><span class="sev"><span class="sev-icon" aria-hidden="true">${esc(w.sv.icon)}</span>${esc(w.sev)}</span> <span class="mono-label">${esc(w.label)}</span></p>${w.rest ? `<p>${esc(w.rest)}</p>` : ''}${w.why ? `<blockquote><p>"${inline(w.why, ctx)}"</p><footer class="muted">Quoted from the Part 1 doc.</footer></blockquote>` : ''}</li>`).join('')}</ol>`;
  }
  return html;
}

// ---------- Explorer ----------
function mulberry32(a) { return function () { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
function exampleSet(E) {
  const rnd = mulberry32(E.seed); const out = [];
  const push = (g, k) => { for (let i = 0; i < k; i++) out.push({ g, s: 0 }); };
  push('BP', E.mix.BP); push('FP', E.mix.FP); push('TP', E.mix.TP);
  for (const o of out) {
    const r = rnd();
    o.s = o.g === 'TP' ? 0.08 + 0.85 * Math.pow(r, 2.2) : 0.995 - 0.5 * Math.pow(r, 1.1);
    o.s = Math.round(o.s * 1000) / 1000;
  }
  // stable shuffle so the grades are interleaved
  for (let i = out.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [out[i], out[j]] = [out[j], out[i]]; }
  return out;
}
function stats(set, t, limit) {
  const closed = set.filter((d) => d.s >= t), queue = set.filter((d) => d.s < t);
  const tpC = closed.filter((d) => d.g === 'TP').length, tpQ = queue.filter((d) => d.g === 'TP').length;
  const share = closed.length ? tpC / closed.length : 0;
  return { t, closed: closed.length, tpC, share, queue: queue.length, tpQ, pass: share <= limit + 1e-12 };
}
function lowestPassing(set, E) {
  for (let k = Math.round(E.min * 100); k <= Math.round(E.max * 100); k++) { const st = stats(set, k / 100, E.limit); if (st.pass && st.closed > 0) return k / 100; }
  return null;
}
function summaryHtml(st, E) {
  const pct = (st.share * 100).toFixed(1);
  return `<p class="ex-line"><span class="mono-label">Threshold</span> <strong class="mono">${st.t.toFixed(2)}</strong></p>
<p class="ex-line"><span class="ex-num mono">${st.closed}</span> proposed for auto-close, of which <span class="ex-num mono">${st.tpC}</span> TP <span class="mono">(${pct}%)</span></p>
<p class="ex-line"><span class="ex-num mono">${st.queue}</span> sent to the analyst's queue, of which <span class="ex-num mono">${st.tpQ}</span> TP</p>
<p class="ex-verdict ${st.pass ? 'pass' : 'fail'}"><span aria-hidden="true">${st.pass ? '\u2713' : '\u2715'}</span> ${st.pass ? 'Meets' : 'Breaks'} the rule: TP share ${pct}% ${st.pass ? '&lt;=' : '>'} ${(E.limit * 100).toFixed(0)}%</p>`;
}
function dotPlot(set, E, t) {
  const W = 660, H = 250, l = 20, r = 20, base = 196, pitch = 12, bins = 50, pw = W - l - r;
  const counts = new Array(bins).fill(0);
  const order = { BP: 0, FP: 1, TP: 2 };
  const sorted = set.map((d, i) => ({ ...d, i })).sort((a, b) => a.s - b.s || order[a.g] - order[b.g]);
  let dots = '';
  for (const d of sorted) {
    const b = Math.min(bins - 1, Math.floor(d.s * bins)); const k = counts[b]++;
    const cx = l + (b + 0.5) * (pw / bins), cy = base - 6 - k * pitch;
    const cls = `dot g-${d.g}${d.s >= t ? ' closed' : ''}`;
    dots += d.g === 'TP'
      ? `<path class="${cls}" data-s="${d.s}" d="M${cx.toFixed(1)} ${(cy - 5.5).toFixed(1)} L${(cx + 5.5).toFixed(1)} ${(cy + 4.5).toFixed(1)} L${(cx - 5.5).toFixed(1)} ${(cy + 4.5).toFixed(1)} Z"/>`
      : `<circle class="${cls}" data-s="${d.s}" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="4.6"/>`;
  }
  const x = (v) => l + v * pw;
  let ticks = '';
  for (let v = 0; v <= 1.0001; v += 0.1) ticks += `<line class="ex-tick" x1="${x(v)}" x2="${x(v)}" y1="${base}" y2="${base + 6}"/><text class="ex-ticklab" x="${x(v)}" y="${base + 22}" text-anchor="middle">${v.toFixed(1)}</text>`;
  return `<svg class="ex-plot" viewBox="0 0 ${W} ${H}" role="img" aria-labelledby="ex-plot-t"><title id="ex-plot-t">Example incidents by score. Triangles are TP, filled circles BP, hollow circles FP. Incidents at or above the threshold are proposed for auto-close.</title>
<rect class="ex-zone" x="${x(t)}" y="26" width="${x(1) - x(t)}" height="${base - 26}" data-x0="${l}" data-pw="${pw}"/>
<text class="ex-zonelab" x="${x(1) - 6}" y="16" text-anchor="end">Proposed for auto-close -></text>
<text class="ex-qlab" x="${l + 4}" y="16">&lt;- Analyst's queue</text>
<line class="ex-base" x1="${l}" x2="${W - r}" y1="${base}" y2="${base}"/>${ticks}
<text class="ex-axis" x="${W / 2}" y="${H - 4}" text-anchor="middle">Example score: how safe the model thinks closing is</text>
${dots}
<line class="ex-thr" x1="${x(t)}" x2="${x(t)}" y1="26" y2="${base}"/>
</svg>`;
}
function explorerHtml(ui, ctx) {
  const E = ui.explorer, set = exampleSet(E), st = stats(set, E.default, E.limit), lp = lowestPassing(set, E);
  return {
    data: { set: set.map((d) => [d.g, d.s]), cfg: { min: E.min, max: E.max, step: E.step, def: E.default, limit: E.limit }, lowest: lp },
    html: `<section class="explorer card" id="explorer" aria-labelledby="explorer-h">
  <div class="ex-badge" role="note"><span aria-hidden="true">\u25c6</span> ${esc(ui.site.exampleBadge)}</div>
  <h3 id="explorer-h">${esc(E.title)}</h3>
  <p>${esc(E.intro)}</p>
  <div class="ex-control js-show">
    <label for="ex-slider">${esc(E.sliderLabel)}</label>
    <div class="ex-row"><input id="ex-slider" type="range" min="${E.min}" max="${E.max}" step="${E.step}" value="${E.default}" aria-describedby="ex-out"><output id="ex-val" for="ex-slider" class="mono">${E.default.toFixed(2)}</output></div>
  </div>
  <p class="muted js-hide">${esc(E.noJs)}</p>
  <div class="ex-grid">
    <div class="ex-fig">${dotPlot(set, E, E.default)}
      <ul class="legend" role="list"><li><span class="lg lg-TP" aria-hidden="true">\u25b2</span> TP (true positive)</li><li><span class="lg lg-BP" aria-hidden="true">\u25cf</span> BP (benign positive)</li><li><span class="lg lg-FP" aria-hidden="true">\u25cb</span> FP (false positive)</li><li><span class="lg lg-zone" aria-hidden="true"></span> proposed for auto-close</li></ul>
    </div>
    <div id="ex-out" class="ex-out" aria-live="polite" aria-atomic="true">${summaryHtml(st, E)}</div>
  </div>
  <p class="ex-foot muted">${esc(E.mixNote)}${lp != null ? ` On this example set, the lowest threshold that meets the rule is <span class="mono">${lp.toFixed(2)}</span>.` : ''} In the project the threshold is not picked by eye: "${inline('Auto-close only at a threshold fixed on validation data where at most 1% of auto-closed incidents are TP', ctx)}".</p>
</section>`,
  };
}

// ---------- Journey example cards ----------
function exampleCard(step) {
  const e = step.example; let body = '';
  if (e.kind === 'rows') body = `<table class="ex-rows"><thead><tr>${e.cols.map((c) => `<th scope="col">${esc(c)}</th>`).join('')}</tr></thead><tbody>${e.rows.map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
  if (e.kind === 'incident') body = `<div class="ex-incident"><div class="stack" aria-hidden="true"><span></span><span></span><span></span><span></span></div><span class="arrow" aria-hidden="true">-></span><div class="one"><span class="mono-label">${esc(e.label)}</span><strong>OrgId - IncidentId</strong><span class="muted">${esc(e.detail)}</span></div></div>`;
  if (e.kind === 'grade') body = `<dl class="ex-bars">${e.bars.map(([g, v]) => `<div class="${g === e.verdict ? 'top' : ''}"><dt class="mono">${g}</dt><dd><span class="bar g-${g}" style="--v:${v}"></span></dd></div>`).join('')}</dl><p class="ex-verdict-line"><span class="mono-label">Grade</span> <strong>${esc(e.verdict)}</strong> <span class="muted">with a confidence</span></p>`;
  if (e.kind === 'queue') body = `<ol class="ex-queue">${e.rows.map(([n, g, me]) => `<li class="${me ? 'me' : ''}"><span class="mono">${n}</span><span class="bar"></span><span class="mono">${g}</span>${me ? `<span class="mono-label me-lab">${esc(me)}</span>` : ''}</li>`).join('')}</ol>`;
  if (e.kind === 'gate') body = `<div class="ex-gate"><div class="lane pass"><span aria-hidden="true">\u2713</span> ${esc(e.pass)}</div><div class="lane fail"><span aria-hidden="true">-></span> ${esc(e.fail)}</div></div>`;
  if (e.kind === 'analyst') body = `<div class="ex-analyst"><span class="who mono-label">Analyst</span><div class="acts">${e.actions.map((a) => `<span class="act">${esc(a)}</span>`).join('')}</div></div>`;
  return `<div class="ex-card"><p class="ex-card-h"><span class="mono-label">Example</span> ${esc(e.caption)}</p>${body}</div>`;
}

module.exports = { flowSvg, flowFigure, chartSvg, problemCards, parseMatrix, matrixHtml, explorerHtml, exampleSet, stats, exampleCard, summaryHtml };

// ---------- Icons (IBM Carbon, Apache-2.0; vendored in assets/icons) ----------
const fsI = require('fs'); const pathI = require('path');
function iconSprite(dir, names, prefix = 'i') {
  const syms = [...new Set(names)].map((n) => {
    const src = fsI.readFileSync(pathI.join(dir, n + '.svg'), 'utf8');
    const vb = (src.match(/viewBox="([^"]+)"/) || [, '0 0 32 32'])[1];
    const inner = src.replace(/^[\s\S]*?<svg[^>]*>/, '').replace(/<\/svg>\s*$/, '').replace(/<title>[\s\S]*?<\/title>/g, '');
    return `<symbol id="${prefix}-${n}" viewBox="${vb}">${inner}</symbol>`;
  });
  return syms.join('');
}
const picto = (n, cls = '') => `<svg class="picto${cls ? ' ' + cls : ''}" viewBox="0 0 32 32" aria-hidden="true" focusable="false"><use href="#p-${n}"/></svg>`;
const icon = (n, cls = '') => `<svg class="icon${cls ? ' ' + cls : ''}" aria-hidden="true" focusable="false"><use href="#i-${n}"/></svg>`;

// ---------- Stage illustration: one incident from evidence rows to the analyst's desk ----------
// Six states (st-1 ... st-6). Every moving part is a <g> whose opacity/transform is set by assets/stage.css.
function stageSvg(ui, state, extraCls = '') {
  const G = ui.stage; let s = '';
  // Geometry (viewBox 560 x 340): the incident column is x 12-332, notes and the analyst x 350-550.
  const rowY = (i) => 12 + i * 40;
  G.rows.map((r, i) => [r, i]).reverse().forEach(([r, i]) => {   // drawn back to front, so the state-2 deck stacks the right way
    s += `<g class="sg ev ev-${i}"><rect class="sv-row" x="12" y="${rowY(i)}" width="320" height="30" rx="7"/><text class="sv-mono" x="28" y="${rowY(i) + 20}">${esc(r)}</text><rect class="sv-bar" x="150" y="${rowY(i) + 13}" width="${70 + ((i * 37) % 100)}" height="5" rx="2.5"/></g>`;
  });
  G.queue.forEach(([n, g], i) => {
    const y = 12 + i * 66;
    s += `<g class="sg q q-${i}"><rect class="sv-row" x="12" y="${y}" width="320" height="56" rx="9"/><text class="sv-mono" x="30" y="${y + 34}">${n}</text><rect class="sv-bar strong" x="70" y="${y + 26}" width="${180 - i * 30}" height="6" rx="3"/><text class="sv-mono b" x="314" y="${y + 34}" text-anchor="end">${g}</text></g>`;
  });
  s += `<g class="sg gate"><line class="sv-gate" x1="12" x2="332" y1="226" y2="226"/><text class="sv-mono gate-t" x="12" y="218">${esc(G.gate)}</text></g>`;
  s += `<g class="sg lane"><text class="sv-mono lane-t" x="12" y="334">${esc(G.lane)}</text></g>`;
  s += `<g class="sg card"><rect class="sv-card" x="12" y="112" width="320" height="76" rx="11"/>
<text class="sv-mono k" x="30" y="140">${esc(G.card.label)}</text><text class="sv-t" x="30" y="168">${esc(G.card.id)}</text>
<g class="sg rank"><text class="sv-mono" x="248" y="156" text-anchor="end">${esc(G.card.rank)}</text></g>
<g class="sg grade"><rect class="sv-badge" x="260" y="132" width="58" height="36" rx="7"/><text class="sv-mono b big" x="289" y="156" text-anchor="middle">${esc(G.card.grade)}</text></g></g>`;
  const NX = 356;
  Object.entries(G.notes).forEach(([k, [a, b]]) => {
    let extra = '', ty = 144;
    if (k === '1') { extra = `<path class="sv-brace" d="M338 36 Q346 36 346 48 V139 Q346 151 352 151 Q346 151 346 163 V254 Q346 266 338 266"/>`; ty = 146; }
    if (k === '2') { ty = 64; extra = `<path class="sv-arrow" d="M336 70 H350"/>`; }
    if (k === '3') { ty = 64; extra = [['TP', 0.12], ['BP', 0.78], ['FP', 0.18]].map(([g, v], i) => `<text class="sv-mono b" x="12" y="${163 + i * 58}">${g}</text><rect class="sv-track" x="52" y="${142 + i * 58}" width="280" height="30" rx="6"/><rect class="sv-bar${g === 'BP' ? ' strong' : ''}" x="52" y="${142 + i * 58}" width="${Math.round(280 * v)}" height="30" rx="6"/>`).join('') + `<path class="sv-arrow" d="M336 70 H350"/>`; }
    if (k === '4') { ty = 236; extra = `<path class="sv-arrow" d="M${NX - 4} 284 V204 M${NX - 12} 212 L${NX - 4} 204 L${NX + 4} 212"/>`; }
    const tx = k === '4' ? NX + 12 : NX;
    const subs = b.length > 24 ? b.split(' - ') : [b];   // long notes wrap one item per line
    s += `<g class="sg note note-${k}"><text class="sv-h" x="${tx}" y="${ty}">${esc(a)}</text><text class="sv-mono sm" x="${tx}" y="${ty + 21}">${subs.map((x, j) => `<tspan x="${tx}" dy="${j ? 17 : 0}">${esc(x)}</tspan>`).join('')}</text>${extra}</g>`;
  });
  s += `<g class="sg desk"><text class="sv-mono an-t" x="446" y="24" text-anchor="middle">${esc(G.deskLabel)}</text>
<use class="sv-picto" href="#p-person--working" x="361" y="34" width="170" height="170"/>
<rect class="sv-chip ok" x="361" y="214" width="170" height="30" rx="7"/><text class="sv-mono" x="446" y="234" text-anchor="middle">${esc(G.desk[0])}</text>
<rect class="sv-chip" x="361" y="252" width="170" height="30" rx="7"/><text class="sv-mono" x="446" y="272" text-anchor="middle">${esc(G.desk[1])}</text></g>`;
  s += `<g class="sg handoff"><path class="sv-handoff" d="M332 278 C348 278 346 229 361 229"/></g>`;
  return `<svg class="stage st-${state}${extraCls ? ' ' + extraCls : ''}" viewBox="0 0 560 340" aria-hidden="true" focusable="false">${s}</svg>`;
}

// CSS for the six states, generated so every state sets every part (no cumulative logic).
function stageCss() {
  const parts = {
    ev: (st, i) => st === 1 ? [1, '0,24'] : st === 2 ? [+(0.9 - i * 0.13).toFixed(2), `0,${84 + (i + 1) * 32 - (12 + i * 40)}`] : [0, `0,${135 - (12 + i * 40)}`],
    q: (st, i) => st < 4 ? [0, '-14,0'] : [st === 6 ? 0.45 : 1, '0,0'],
    gate: (st) => st < 5 ? [0, '0,-8'] : [st === 6 ? 0.55 : 1, '0,0'],
    lane: (st) => st < 5 ? [0, '0,0'] : [1, '0,0'],
    card: (st) => st === 1 ? [0, '0,-70'] : st < 4 ? [1, '0,-80'] : st === 4 ? [1, '0,98'] : [1, '0,128'],
    rank: (st) => [st === 4 ? 1 : 0, '0,0'],
    grade: (st) => [st >= 3 ? 1 : 0, st >= 3 ? '0,0' : '8,0'],
    desk: (st) => st === 6 ? [1, '0,0'] : [0, '18,0'],
    handoff: (st) => [st === 6 ? 1 : 0, '0,0'],
  };
  const sel = (n, x) => `.stage.st-${n} ${x}`;
  let css = '/* Generated by build.js (stageCss). States of the journey illustration. */\n';
  css += '.stage .sg { transition: opacity var(--stage-fade) var(--ease), transform var(--stage-move) var(--ease); }\n@media (prefers-reduced-motion: reduce) { .stage .sg { transition: none; } }\n';
  for (let n = 1; n <= 6; n++) {
    for (let i = 0; i < 6; i++) { const [o, t] = parts.ev(n, i); css += `${sel(n, `.ev-${i}`)} { opacity: ${o}; transform: translate(${t.replace(',', 'px,')}px); }\n`; }
    for (let i = 0; i < 3; i++) { const [o, t] = parts.q(n, i); css += `${sel(n, `.q-${i}`)} { opacity: ${o}; transform: translate(${t.replace(',', 'px,')}px); }\n`; }
    for (const k of ['gate', 'lane', 'card', 'rank', 'grade', 'desk', 'handoff']) { const [o, t] = parts[k](n); css += `${sel(n, `.${k}`)} { opacity: ${o}; transform: translate(${t.replace(',', 'px,')}px); }\n`; }
    for (let k = 1; k <= 4; k++) css += `${sel(n, `.note-${k}`)} { opacity: ${k === n ? 1 : 0}; transform: translate(${k === n ? 0 : 10}px,0px); }\n`;
    css += `${sel(n, '.sv-card')} { stroke: var(${n >= 5 ? '--correct' : '--tool'}); fill: var(${n >= 5 ? '--correct-tint' : '--surface'}); }\n`;
    css += `${sel(n, '.sv-badge')} { stroke: var(${n >= 5 ? '--correct' : '--tool'}); }\n`;
  }
  return css;
}
module.exports.problemGroupsFromDoc = problemGroupsFromDoc; module.exports.iconSprite = iconSprite; module.exports.icon = icon; module.exports.picto = picto; module.exports.stageSvg = stageSvg; module.exports.stageCss = stageCss;
