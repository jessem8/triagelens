#!/usr/bin/env node
// Builds index.html, journey.html, poster.html and assets/content.js from the Part 1 doc.
// Usage: node build.js            (then ./build-poster.sh for poster.pdf)
// Source paths can be overridden: TL_DOC=... TL_SOURCES=... node build.js
'use strict';
const fs = require('fs');
const path = require('path');
const { esc, plain, inline, blocks } = require('./build/md');
const C = require('./build/components');
const ui = require('./build/ui.json');

const ROOT = __dirname;
const first = (list) => list.find((p) => p && fs.existsSync(p));
const DOC = first([process.env.TL_DOC, path.join(ROOT, '../repo/docs/01_business_understanding.md'), path.join(ROOT, '01_business_understanding.md'), path.join(ROOT, '../01_business_understanding.md')]);
const SRC = first([process.env.TL_SOURCES, DOC && path.join(path.dirname(DOC), '01_sources.md')]);
if (!DOC) { console.error('Part 1 doc not found. Set TL_DOC=/path/to/01_business_understanding.md'); process.exit(1); }
const docText = fs.readFileSync(DOC, 'utf8');
const srcText = SRC ? fs.readFileSync(SRC, 'utf8') : '';
const warnings = [];

// ---------- sources ----------
const sources = {};
for (const b of blocks(srcText)) if (b.type === 'table') for (const r of b.rows) if (/^S\d+$/.test(r[0])) sources[r[0]] = { id: r[0], source: r[1], used: r[2] };
const srcNotes = blocks(srcText).filter((b) => b.type === 'p').map((b) => b.text);
const ctx = { sources };

// ---------- doc -> sections ----------
const all = blocks(docText);
const docTitle = (all.find((b) => b.type === 'h' && b.level === 1) || { text: 'Part 1' }).text;
const introBlocks = [];
const sections = [];
let cur = null;
for (const b of all) {
  if (b.type === 'h' && b.level === 1) continue;
  if (b.type === 'h' && b.level === 2) {
    const m = ui.sectionMap.find((s) => new RegExp(s.match, 'i').test(b.text));
    const id = m ? m.id : b.text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    if (!m) warnings.push(`Heading "${b.text}" has no mapping in build/ui.json sectionMap; rendered as #${id}.`);
    if (sections.some((s) => s.id === id)) warnings.push(`Two headings map to #${id}.`);
    cur = { id, title: b.text, eyebrow: m ? m.eyebrow : b.text, blocks: [] };
    sections.push(cur); continue;
  }
  (cur ? cur.blocks : introBlocks).push(b);
}
const S = Object.fromEntries(sections.map((s) => [s.id, s]));
for (const need of ['context', 'problem', 'objectives', 'problem-types', 'questions', 'success', 'error-costs', 'flow']) if (!S[need]) warnings.push(`Missing section for #${need}.`);

// ---------- word-for-word guard ----------
const norm = (s) => plain(s).replace(/[“”]/g, '"').replace(/[‘’]/g, "'");
const docPlain = norm(all.map((b) => b.text || (b.items || []).join(' ') || (b.rows ? [b.head, ...b.rows].flat().join(' | ') : '') || b.alt || '').join(' '));
const quoted = [];
function q(s) { if (!docPlain.includes(norm(s))) warnings.push(`Quote not found word for word in the doc: "${s.slice(0, 80)}…"`); quoted.push(norm(s)); return s; }
ui.journey.steps.forEach((st) => { st.quotes.forEach(q); (st.facts || []).forEach((f) => q(f.quote)); });
Object.values(ui.matrix.why).forEach(q);
q('Auto-close only at a threshold fixed on validation data where at most 1% of auto-closed incidents are TP');

const firstSentence = (s) => { const p = plain(s); const m = p.match(/^(.+?[.?!])(\s|$)/); return m ? m[1] : p; };
const problemLead = S.problem ? firstSentence(S.problem.blocks.find((b) => b.type === 'p').text) : '';
const introLead = introBlocks.length ? firstSentence(introBlocks[0].text) : '';

// ---------- render blocks ----------
const mx = (() => { const t = S['error-costs'] && S['error-costs'].blocks.find((b) => b.type === 'table'); return t ? C.parseMatrix(t) : null; })();
const explorer = C.explorerHtml(ui, ctx);
function table(b, cls = '') {
  return `<div class="table-wrap${cls ? ' ' + cls : ''}" tabindex="0" role="region" aria-label="Table"><table><thead><tr>${b.head.map((h) => `<th scope="col">${inline(h, ctx)}</th>`).join('')}</tr></thead><tbody>${b.rows.map((r) => `<tr>${r.map((c, i) => i === 0 ? `<th scope="row">${inline(c, ctx)}</th>` : `<td>${inline(c, ctx)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function renderBlocks(sec) {
  const out = [];
  for (const b of sec.blocks) {
    if (b.type === 'p') out.push(`<p>${inline(b.text, ctx)}</p>`);
    else if (b.type === 'ul' || b.type === 'ol') out.push(`<${b.type}>${b.items.map((i) => `<li>${inline(i, ctx)}</li>`).join('')}</${b.type}>`);
    else if (b.type === 'code') out.push(`<pre><code>${esc(b.text)}</code></pre>`);
    else if (b.type === 'table') {
      if (sec.id === 'error-costs' && mx && /actual grade/i.test(b.head[0])) out.push(C.matrixHtml(ui, mx, ctx) + explorer.html);
      else out.push(table(b));
    } else if (b.type === 'img') {
      const base = path.basename(b.src);
      if (/problem_types/.test(base)) out.push(`<figure class="figure">${C.problemCards(ui)}<figcaption>${esc(b.alt)} · <a href="assets/figures/${esc(base)}">SVG</a></figcaption></figure>`);
      else if (/known_vs_unseen/.test(base)) out.push(`<figure class="figure chart-fig">${C.chartSvg(ui, 'chart-brief', b.alt)}<figcaption>${esc(b.alt)}. Source: <code>${esc(ui.chart.source)}</code> · <a href="assets/figures/${esc(base)}">SVG</a></figcaption></figure>`);
      else if (/error_cost/.test(base)) { /* the interactive matrix replaces this figure */ }
      else if (/flow/.test(base)) out.push(C.flowFigure(ui, 'flow-brief', b.alt, `${esc(b.alt)} · <a href="assets/figures/${esc(base)}">SVG</a>`) + journeyList());
      else out.push(`<figure class="figure"><img src="assets/figures/${esc(base)}" alt="${esc(b.alt)}"><figcaption>${esc(b.alt)}</figcaption></figure>`);
    }
  }
  return out.join('\n');
}
function journeyList() {
  return `<ol class="step-list">${ui.journey.steps.map((s) => `<li><span class="mono-label">Step ${s.n}</span> <a href="journey.html#step-${s.n}">${esc(s.title)}</a></li>`).join('')}</ol><p><a class="btn" href="journey.html">Follow one incident's journey →</a></p>`;
}

// ---------- page shell ----------
const css = (extra = []) => ['assets/tokens.css', 'assets/base.css', ...extra].map((h) => `<link rel="stylesheet" href="${h}">`).join('\n');
const themeInit = `<script>(function(){var d=document.documentElement;d.classList.add('js');try{var t=localStorage.getItem('tl-theme');if(t)d.setAttribute('data-theme',t);}catch(e){}})();</script>`;
function topnav(active) {
  return `<a class="skip" href="#main">Skip to content</a>
<header class="topnav"><div class="topnav-in">
  <a class="brand" href="index.html"><span class="brand-mark" aria-hidden="true"></span>${esc(ui.site.name)}<span class="brand-part">${esc(ui.site.part)}</span></a>
  <nav aria-label="Pages"><ul role="list">${ui.site.pages.map((p) => `<li><a href="${p.href}"${p.id === active ? ' aria-current="page"' : ''}>${esc(p.label)}</a></li>`).join('')}<li><a href="${ui.site.posterPdf}">PDF</a></li></ul></nav>
  <button type="button" class="theme-btn" id="theme-btn" hidden aria-label="Switch colour theme"><span class="theme-ico" aria-hidden="true"></span><span class="theme-txt">${esc(ui.site.themeToggle)}</span></button>
</div></header>`;
}
const page = (o) => `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(o.title)}</title>
<meta name="description" content="${esc(o.desc)}">
<meta name="color-scheme" content="dark light">
${themeInit}
${css(o.css)}
</head>
<body class="page-${o.id}">
${topnav(o.id)}
${o.body}
<script src="assets/content.js"></script>
${(o.js || []).map((j) => `<script src="${j}"></script>`).join('\n')}
</body>
</html>
`;
const sourcesHtml = () => `<section class="doc-section sources" id="sources" aria-labelledby="sources-h"><p class="eyebrow">Sources</p><h2 id="sources-h">Sources</h2>
<ol class="src-list" role="list">${Object.values(sources).map((s) => `<li id="src-${s.id}"><span class="cite-id mono">${s.id}</span><div><p>${inline(s.source, ctx)}</p><p class="muted"><span class="mono-label">Used for</span> ${inline(s.used, ctx)}</p></div></li>`).join('')}</ol>
${srcNotes.map((n) => `<p class="muted">${inline(n, ctx)}</p>`).join('')}</section>`;
const footer = () => `<footer class="site-foot"><p>Text from <code>docs/${esc(path.basename(DOC))}</code> and <code>docs/${esc(SRC ? path.basename(SRC) : '01_sources.md')}</code>, built with <code>node build.js</code>. The tool proposes; the analyst decides.</p></footer>`;

// ---------- index.html ----------
const navItems = sections.map((s) => `<li><a href="#${s.id}"><span class="mono">${esc(s.eyebrow.split(' · ')[0] || '')}</span> ${esc(s.title)}</a></li>`).join('') + `<li><a href="#sources"><span class="mono">··</span> Sources</a></li>`;
const indexBody = `<div class="layout">
<nav class="sidenav" aria-label="Sections"><p class="mono-label">On this page</p><ul role="list">${navItems}</ul></nav>
<main id="main" tabindex="-1">
<header class="hero">
  <p class="eyebrow">${esc(ui.site.name)} · ${esc(docTitle)}</p>
  <h1>${esc(ui.site.name)}</h1>
  ${introBlocks.map((b) => `<p class="lead">${inline(b.text, ctx)}</p>`).join('')}
  <p class="hero-problem"><span class="mono-label">The problem in one sentence</span> <span class="problem-sentence">${esc(problemLead)}</span></p>
  <p class="hero-links"><a class="btn" href="journey.html">One incident's journey →</a> <a class="btn ghost" href="poster.html">Poster</a> <a class="btn ghost" href="poster.pdf">Poster PDF</a></p>
</header>
${sections.map((s) => `<section class="doc-section" id="${s.id}" aria-labelledby="${s.id}-h"><p class="eyebrow">${esc(s.eyebrow)}</p><h2 id="${s.id}-h">${esc(s.title)}</h2>
${renderBlocks(s)}</section>`).join('\n')}
${sourcesHtml()}
${footer()}
</main></div>`;

// Journey and poster link citations to the brief's Sources section.
ctx.sourcesPage = 'index.html';
// ---------- journey.html ----------
const pills = (n) => `<ol class="pills" aria-label="Stages">${ui.journey.steps.map((s) => `<li${s.n === n ? ' aria-current="step"' : ''}><span class="mono">${s.n}</span> ${esc(s.title)}</li>`).join('')}</ol>`;
const journeyBody = `<main id="main" tabindex="-1">
<header class="hero hero-journey">
  <p class="eyebrow">${esc(ui.site.name)} · ${esc(docTitle)}</p>
  <h1>${esc(ui.journey.title)}</h1>
  <p class="lead">${esc(ui.journey.intro)}</p>
  <p class="hero-problem"><span class="mono-label">The problem in one sentence</span> <span class="problem-sentence">${esc(problemLead)}</span></p>
</header>
<div class="scrolly">
  <div class="scrolly-fig" aria-hidden="true">
    <div class="scrolly-fig-in"><ol class="rail">${ui.journey.steps.map((st) => { const n = ui.flow.nodes.find((x) => x.step === st.n && x.kind !== 'safe' && x.id !== 'queue') || {}; return `<li class="rail-i k-${n.kind || 'data'}" data-step="${st.n}"><span class="rail-n mono">0${st.n}</span><span class="rail-t">${esc(st.title)}</span><span class="rail-s">${esc(st.title.toLowerCase().includes((n.title || '').toLowerCase()) ? n.sub : n.title)}</span></li>`; }).join('')}</ol><div class="scrolly-card"></div></div>
  </div>
  <div class="scrolly-steps">
${ui.journey.steps.map((st) => `<article class="step" id="step-${st.n}" data-step="${st.n}" aria-labelledby="step-${st.n}-h">
  <p class="eyebrow">Step ${st.n} of ${ui.journey.steps.length}</p>
  <h2 id="step-${st.n}-h">${esc(st.title)}</h2>
  ${st.quotes.map((x) => `<p>${inline(x, ctx)}</p>`).join('')}
  ${st.facts ? `<dl class="facts">${st.facts.map((f) => `<div><dt><code>${esc(f.label)}</code></dt><dd>${inline(f.quote, ctx)} data rows</dd></div>`).join('')}</dl>` : ''}
  <div class="step-fig">${pills(st.n)}${C.exampleCard(st)}</div>
  <p class="step-link"><a href="index.html#${st.brief}">See in the brief: ${esc(st.briefLabel)} →</a></p>
</article>`).join('\n')}
  </div>
</div>
<section class="outro"><p>${esc(ui.journey.outro)}</p><p><a class="btn" href="index.html">Read the brief</a> <a class="btn ghost" href="poster.html">Poster</a> <a class="btn ghost" href="poster.pdf">Poster PDF</a></p></section>
${footer()}
</main>`;

// ---------- poster.html ----------
const objList = (S.objectives.blocks.find((b) => b.type === 'ol') || { items: [] }).items;
const qBlocks = S.questions.blocks;
const successTable = S.success.blocks.find((b) => b.type === 'table');
const successShort = successTable ? { head: successTable.head.slice(0, 3), rows: successTable.rows.map((r) => r.slice(0, 3)) } : null;
const posterBody = `<main id="main" class="poster" tabindex="-1">
<header class="p-head">
  <div class="p-title"><p class="eyebrow">${esc(docTitle)}</p><h1>${esc(ui.site.name)}</h1><p class="p-intro">${esc(introLead)}</p></div>
  <div class="p-problem"><p class="mono-label">The problem in one sentence</p><p class="problem-sentence">${esc(problemLead)}</p></div>
</header>
<section class="p-flow" aria-labelledby="p-flow-h"><h2 id="p-flow-h" class="p-h"><span class="mono">08</span> ${esc(S.flow.title)}</h2>${C.flowSvg(ui, 'h', 'flow-poster', 'TriageLens flow')}</section>
<div class="p-row3">
  <section aria-labelledby="p-obj-h"><h2 id="p-obj-h" class="p-h"><span class="mono">03</span> ${esc(S.objectives.title)}</h2><ol class="p-obj">${objList.map((i) => `<li>${inline(i, ctx)}</li>`).join('')}</ol></section>
  <section aria-labelledby="p-pt-h"><h2 id="p-pt-h" class="p-h"><span class="mono">04</span> ${esc(S['problem-types'].title)}</h2>${C.problemCards(ui)}</section>
  <section aria-labelledby="p-q-h"><h2 id="p-q-h" class="p-h"><span class="mono">05</span> ${esc(S.questions.title)}</h2><div class="p-q">${qBlocks.map((b) => b.type === 'p' ? `<p class="mono-label">${inline(b.text, ctx)}</p>` : b.type === 'ul' ? `<ul>${b.items.map((i) => `<li>${inline(i, ctx)}</li>`).join('')}</ul>` : '').join('')}</div></section>
</div>
<div class="p-row2">
  <section aria-labelledby="p-ec-h"><h2 id="p-ec-h" class="p-h"><span class="mono">07</span> ${esc(S['error-costs'].title)}</h2>${mx ? C.matrixHtml(ui, mx, ctx, { static: true }) : ''}<p class="p-note">${inline((S['error-costs'].blocks.filter((b) => b.type === 'p')[1] || {}).text || '', ctx)}</p></section>
  <section aria-labelledby="p-sc-h"><h2 id="p-sc-h" class="p-h"><span class="mono">06</span> ${esc(S.success.title)}</h2><div class="p-sc">${C.chartSvg(ui, 'chart-poster', (S.success.blocks.find((b) => b.type === 'img') || {}).alt || ui.chart.title)}</div></section>
</div>
<section class="p-success" aria-label="${esc(S.success.title)}">${successShort ? table(successShort, 'p-table') : ''}</section>
<footer class="p-foot"><p><span class="mono-label">Sources</span> ${Object.values(sources).map((s) => `<span class="p-src"><b>${s.id}</b> ${esc(plain(s.source).split('. http')[0].replace(/https?:\S+/g, '').replace(/^(.{0,64})(\S*).*$/, (m, a, b) => (a + b).length < m.length ? a + b + '…' : m))}</span>`).join(' ')}</p><p class="muted">Brief: index.html · Journey: journey.html · Built from docs/${esc(path.basename(DOC))} with node build.js · Rebuild PDF: ./build-poster.sh</p></footer>
</main>`;

// ---------- write ----------
const w = (f, s) => fs.writeFileSync(path.join(ROOT, f), s);
w('index.html', page({ id: 'brief', title: `${ui.site.name} · ${docTitle}`, desc: problemLead, body: indexBody, js: ['assets/app.js', 'assets/explorer.js'] }));
w('journey.html', page({ id: 'journey', title: `${ui.journey.title} · ${ui.site.name}`, desc: problemLead, body: journeyBody, js: ['assets/app.js', 'assets/journey.js'] }));
w('poster.html', page({ id: 'poster', title: `${ui.site.name} · Poster`, desc: problemLead, body: posterBody, css: ['assets/poster.css'], js: ['assets/app.js'] }));

const content = {
  generated: new Date().toISOString(), doc: path.basename(DOC), sourcesFile: SRC ? path.basename(SRC) : null,
  title: docTitle, intro: introBlocks.map((b) => b.text), problemSentence: problemLead,
  sections: sections.map((s) => ({ id: s.id, title: s.title, eyebrow: s.eyebrow, blocks: s.blocks })),
  sources, journey: ui.journey, matrix: mx, explorer: explorer.data, ui: { site: ui.site, flow: ui.flow, chart: ui.chart, problemGroups: ui.problemGroups },
};
w('assets/content.js', `// Generated by build.js from ${content.doc}. Do not edit by hand.\nwindow.TL_CONTENT = ${JSON.stringify(content, null, 1)};\n`);

// figures referenced by the doc
const figDir = path.join(path.dirname(DOC), 'figures');
if (fs.existsSync(figDir)) { fs.mkdirSync(path.join(ROOT, 'assets/figures'), { recursive: true }); for (const f of fs.readdirSync(figDir)) fs.copyFileSync(path.join(figDir, f), path.join(ROOT, 'assets/figures', f)); }
fs.writeFileSync(path.join(ROOT, '.nojekyll'), '');

// report
const html = ['index.html', 'journey.html', 'poster.html'].map((f) => fs.readFileSync(path.join(ROOT, f), 'utf8')).join('\n');
const todos = (html.match(/\[TODO:[^\]]*\]/g) || []);
const unv = (html.match(/<mark class="unverified">/g) || []).length;
console.log(`doc: ${DOC}\nsources: ${SRC || '(none)'}\nsections: ${sections.map((s) => s.id).join(', ')}\nTODO markers: ${todos.length}${todos.length ? '\n  ' + todos.join('\n  ') : ''}\nunverified labels rendered: ${unv}`);
if (warnings.length) { console.log('WARNINGS:\n  ' + warnings.join('\n  ')); }
