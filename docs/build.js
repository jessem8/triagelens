#!/usr/bin/env node
// Builds index.html, journey.html, poster.html and assets/content.js from the Part 1 doc.
// Usage: node build.js            (then ./build-poster.sh for poster.pdf)
// The doc path can be overridden: TL_DOC=... node build.js
'use strict';
const fs = require('fs');
const path = require('path');
const { esc, plain, inline, blocks } = require('./build/md');
const C = require('./build/components');
const ui = require('./build/ui.json');

const ROOT = __dirname;
const first = (list) => list.find((p) => p && fs.existsSync(p));
const DOC = first([process.env.TL_DOC, path.join(ROOT, '01_business_understanding.md'), path.join(ROOT, '../repo/docs/01_business_understanding.md'), path.join(ROOT, '../01_business_understanding.md')]);
if (!DOC) { console.error('Part 1 doc not found. Set TL_DOC=/path/to/01_business_understanding.md'); process.exit(1); }
const docText = fs.readFileSync(DOC, 'utf8');
const warnings = [];

const ctx = {};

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
    cur = { id, title: b.text, eyebrow: m ? m.eyebrow : b.text, icon: m && m.icon, blocks: [] };
    sections.push(cur); continue;
  }
  (cur ? cur.blocks : introBlocks).push(b);
}
const S = Object.fromEntries(sections.map((s) => [s.id, s]));
for (const need of ['context', 'problem', 'objectives', 'problem-types', 'questions', 'success', 'error-costs', 'flow']) if (!S[need]) warnings.push(`Missing section for #${need}.`);

// ---------- word-for-word guard ----------
const norm = (s) => plain(s).replace(/[\u201c\u201d]/g, '"').replace(/[\u2018\u2019]/g, "'");
const docPlain = norm(all.map((b) => b.text || (b.items || []).join(' ') || (b.rows ? [b.head, ...b.rows].flat().join(' | ') : '') || b.alt || '').join(' '));
const quoted = [];
// Table cells, kept separately: a cell is a fragment and needs no closing punctuation.
const docCells = new Set(all.filter((b) => b.type === 'table').flatMap((b) => [...b.head, ...b.rows.flat()]).map(norm));
const ENDS = /[.?!:]["'\u201d\u2019)]*$/;
// q(text): a sentence quoted from the doc. It must appear word for word and end in . ? ! or :
// q(text, 'cell'): an exact table cell. It must equal a cell of a doc table.
function q(s, kind) {
  const n = norm(s);
  if (kind === 'cell') { if (!docCells.has(n)) warnings.push(`Not an exact table cell of the doc: "${s.slice(0, 80)}..."`); }
  else {
    if (!docPlain.includes(n)) warnings.push(`Quote not found word for word in the doc: "${s.slice(0, 80)}..."`);
    if (!ENDS.test(n)) warnings.push(`Quoted snippet does not end in . ? ! or : (cut off, or the doc lacks it): "...${n.slice(-70)}"`);
  }
  quoted.push(n); return s;
}
// UI copy that is not from the doc still has to end like a sentence.
function sentenceUi(s, where) { if (!ENDS.test(plain(s))) warnings.push(`${where} does not end in . ? ! or :: "...${plain(s).slice(-60)}"`); return s; }
ui.journey.steps.forEach((st) => { st.quotes.forEach((x) => (typeof x === 'string' ? q(x) : q(x.text, 'cell'))); (st.facts || []).forEach((f) => q(f.quote, 'cell')); });
Object.values(ui.matrix.why).forEach((x) => q(x));
q('Auto-close only at a threshold fixed on validation data where at most 1% of auto-closed incidents are TP', 'cell');
sentenceUi(ui.journey.intro, 'journey.intro'); sentenceUi(ui.journey.outro, 'journey.outro');

// First n sentences of a paragraph, word for word (a sentence ends at . ? ! followed by a space and a capital, or the end).
const sentences = (s, n) => { const p = plain(s); const parts = p.match(/[^.?!]+(?:[.?!]+["'\u201d\u2019)]*)(?=\s+[A-Z0-9"'\u201c(]|\s*$)|[^.?!]+$/g) || [p]; return parts.slice(0, n).join('').trim(); };
const problemLead = S.problem ? sentences(S.problem.blocks.find((b) => b.type === 'p').text, 2) : '';
const introLead = introBlocks.length ? sentences(introBlocks[0].text, 1) : '';
if (problemLead) q(problemLead);
if (introLead) q(introLead);

// ---------- render blocks ----------
const mx = (() => { const t = S['error-costs'] && S['error-costs'].blocks.find((b) => b.type === 'table'); return t ? C.parseMatrix(t) : null; })();
const explorer = C.explorerHtml(ui, ctx);
const ptTable = S['problem-types'] && S['problem-types'].blocks.find((b) => b.type === 'table');
for (const g of C.problemGroupsFromDoc(ui, ptTable)) for (const t of g.missing) warnings.push(`Problem group ${g.name}: task "${t}" is not a row of the doc's problem-types table.`);
if (ptTable) { const grouped = new Set(ui.problemGroups.flatMap((g) => g.rows)); for (const r of ptTable.rows) if (!grouped.has(plain(r[0]))) console.log(`note: problem-types row "${plain(r[0])}" is in the doc table but not on a card (the full table is shown below the cards).`); }
// A column whose every body cell is a plain number (counts, sizes) is right-aligned in tabular mono.
const NUMERIC = /^[\d][\d,.\s]*%?$/;
function table(b, cls = '') {
  const num = b.head.map((_, i) => i > 0 && b.rows.length > 0 && b.rows.every((r) => NUMERIC.test(plain(r[i] || '').trim())));
  const nc = (i) => (num[i] ? ' class="num"' : '');
  return `<div class="table-wrap${cls ? ' ' + cls : ''}" tabindex="0" role="region" aria-label="Table"><table><thead><tr>${b.head.map((h, i) => `<th scope="col"${nc(i)}>${inline(h, ctx)}</th>`).join('')}</tr></thead><tbody>${b.rows.map((r) => `<tr>${r.map((c, i) => i === 0 ? `<th scope="row">${inline(c, ctx)}</th>` : `<td${nc(i)}>${inline(c, ctx)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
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
      if (/problem_types/.test(base)) out.push(`<figure class="figure">${C.problemCards(ui, ptTable)}<figcaption>${esc(b.alt)} - <a href="assets/figures/${esc(base)}">SVG</a></figcaption></figure>`);
      else if (/known_vs_unseen/.test(base)) out.push(`<figure class="figure chart-fig">${C.chartSvg(ui, 'chart-brief', b.alt)}<figcaption>${esc(b.alt)} - <a href="assets/figures/${esc(base)}">SVG</a></figcaption></figure>`);
      else if (/error_cost/.test(base)) { /* the interactive matrix replaces this figure */ }
      else if (/flow/.test(base)) out.push(C.flowFigure(ui, 'flow-brief', b.alt, `${esc(b.alt)} - <a href="assets/figures/${esc(base)}">SVG</a>`) + journeyList());
      else out.push(`<figure class="figure"><img src="assets/figures/${esc(base)}" alt="${esc(b.alt)}"><figcaption>${esc(b.alt)}</figcaption></figure>`);
    }
  }
  return out.join('\n');
}
function journeyList() {
  return `<ol class="step-list">${ui.journey.steps.map((s) => `<li>${s.icon ? C.icon(s.icon) : ''}<span class="mono-label">Step ${s.n}</span> <a href="journey.html#step-${s.n}">${esc(s.title)}</a></li>`).join('')}</ol><p><a class="btn" href="journey.html">Follow one incident's journey ${C.icon('arrow-right')}</a></p>`;
}

// ---------- page shell ----------
const ICON_DIR = path.join(ROOT, 'assets/icons');
const usedIcons = (src) => [...src.matchAll(/C\.icon\('([\w-]+)'/g)].map((m) => m[1]);
const iconNames = [...ui.sectionMap.map((x) => x.icon), ...ui.journey.steps.map((x) => x.icon), ...ui.problemGroups.map((x) => x.icon), ...Object.values(ui.matrix.severity).map((x) => x.icon), 'file', 'flask-conical', 'circle-check', 'circle-x', ...usedIcons(fs.readFileSync(__filename, 'utf8'))].filter(Boolean);
for (const n of iconNames) if (!fs.existsSync(path.join(ICON_DIR, n + '.svg'))) warnings.push(`Icon ${n}.svg missing from assets/icons.`);
const PICTO_DIR = ICON_DIR; // one icon family: pictograms are the same set drawn larger
const pictoNames = ui.journey.steps.map((x) => x.picto).filter(Boolean);
for (const n of pictoNames) if (!fs.existsSync(path.join(PICTO_DIR, n + '.svg'))) warnings.push(`Pictogram ${n}.svg missing from assets/icons.`);
const sprite = `<svg class="sprite" aria-hidden="true" focusable="false" width="0" height="0">${C.iconSprite(ICON_DIR, iconNames.filter((n) => fs.existsSync(path.join(ICON_DIR, n + '.svg'))))}${C.iconSprite(PICTO_DIR, pictoNames.filter((n) => fs.existsSync(path.join(PICTO_DIR, n + '.svg'))), 'p')}</svg>`;
fs.writeFileSync(path.join(ROOT, 'assets/stage.css'), C.stageCss());
const css = (extra = []) => ['assets/tokens.css', 'assets/base.css', 'assets/stage.css', ...extra].map((h) => `<link rel="stylesheet" href="${h}">`).join('\n');
const themeInit = `<script>(function(){var d=document.documentElement;d.classList.add('js');try{var t=localStorage.getItem('tl-theme');if(t)d.setAttribute('data-theme',t);}catch(e){}})();</script>`;
function topnav(active) {
  return `<a class="skip" href="#main">Skip to content</a>
<header class="topnav"><div class="topnav-in">
  <a class="brand" href="index.html"><span class="brand-mark" aria-hidden="true"></span>${esc(ui.site.name)}<span class="brand-part">${esc(ui.site.part)}</span></a>
  <nav aria-label="Pages"><ul role="list">${ui.site.pages.map((p) => `<li><a href="${p.href}"${p.id === active ? ' aria-current="page"' : ''}>${esc(p.label)}</a></li>`).join('')}<li><a href="${ui.site.posterPdf}">PDF</a></li></ul></nav>
  <button type="button" class="theme-btn" id="theme-btn" hidden aria-label="Switch colour theme"><span class="theme-ico">${C.icon('sun', 'i-light')}${C.icon('moon', 'i-dark')}</span><span class="theme-txt">${esc(ui.site.themeToggle)}</span></button>
</div></header>`;
}
const page = (o) => `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(o.title)}</title>
<meta name="description" content="${esc(o.desc)}">
<meta name="color-scheme" content="light dark">
${themeInit}
${css(o.css)}
</head>
<body class="page-${o.id}${o.id === 'poster' ? ' paper' : ''}">
${sprite}
${topnav(o.id)}
${o.body}
${(o.js || []).map((j) => `<script src="${j}"></script>`).join('\n')}
</body>
</html>
`;
// Parts 1-6 of the course project: navigation only (titles from the repository README).
function partsRail(where, page) {
  const P = ui.parts, hid = `parts-${where}-h`;
  return `<nav class="parts parts-${where}" aria-labelledby="${hid}"><p class="parts-h mono-label"><span id="${hid}">${esc(P.title)}</span><a href="${esc(P.all.href)}">${esc(P.all.label)}</a></p><ol role="list">${P.items.map((p) => `<li><a href="${esc(p.href)}"${p.here ? ` class="is-here"${page === 'brief' ? ' aria-current="page"' : ''}` : ''}><span class="part-n">Part ${p.n}</span><span class="part-t">${esc(p.title)}</span><span class="part-k">${esc(p.kind)}</span></a></li>`).join('')}</ol></nav>`;
}
const footer = (page) => `<footer class="site-foot">${partsRail('foot', page)}<p>Text from <code>docs/${esc(path.basename(DOC))}</code>, built with <code>node build.js</code>. The tool proposes; the analyst decides.</p></footer>`;

// ---------- index.html ----------
const navItems = sections.map((s) => `<li><a href="#${s.id}">${s.icon ? C.icon(s.icon, 'nav-ico') : ''}<span class="mono">${esc(s.eyebrow.split(' - ')[0] || '')}</span> ${esc(s.title)}</a></li>`).join('');
const indexBody = `<div class="layout">
<nav class="sidenav" aria-label="Sections"><p class="mono-label">On this page</p><ul role="list">${navItems}</ul></nav>
<main id="main" tabindex="-1">
<header class="hero hero-brief"><div class="hero-text">
  <p class="eyebrow">${esc(ui.site.name)} - ${esc(docTitle)}</p>
  <h1>${esc(ui.site.name)}</h1>
  ${introBlocks.map((b) => `<p class="lead">${inline(b.text, ctx)}</p>`).join('')}
  <p class="hero-problem"><span class="mono-label">${C.icon('triangle-alert')}The problem</span> <span class="problem-sentence">${esc(problemLead)}</span></p>
  <p class="hero-links"><a class="btn" href="journey.html">One incident's journey ${C.icon('arrow-right')}</a> <a class="btn ghost" href="poster.html">Poster</a> <a class="btn ghost" href="poster.pdf">${C.icon('file-down')}Archived poster PDF</a></p>
</div><figure class="hero-art">${C.stageSvg(ui, 6)}<figcaption class="mono-label">${esc(ui.journey.stageNote)}</figcaption></figure></header>
${partsRail('top', 'brief')}
${sections.map((s) => `<section class="doc-section" id="${s.id}" aria-labelledby="${s.id}-h"><p class="eyebrow">${s.icon ? C.icon(s.icon, 'sec-ico') : ''}${esc(s.eyebrow)}</p><h2 id="${s.id}-h">${esc(s.title)}</h2>
${renderBlocks(s)}</section>`).join('\n')}
${footer('brief')}
</main></div>`;

// ---------- journey.html ----------
// Plain articles plus one sticky illustration. JS only toggles .is-active on the step crossing the
// middle of the viewport; every graphic state is CSS (assets/stage.css). Without JS, with reduced
// motion, or under 900px wide, each step shows its own static illustration instead.
const nSteps = ui.journey.steps.length;
const stageCaps = ui.journey.steps.map((st) => `<span class="cap cap-${st.n}">${C.picto(st.picto, 'cap-picto')}<span><span class="cap-n">Step ${st.n} of ${nSteps}</span> ${esc(st.title)}</span></span>`).join('');
const stepDots = `<ol class="step-dots" aria-label="Steps">${ui.journey.steps.map((st) => `<li><a href="#step-${st.n}" data-step="${st.n}"><span class="visually-hidden">Step ${st.n}: ${esc(st.title)}</span></a></li>`).join('')}</ol>`;
const journeyBody = `<div class="progress" aria-hidden="true"></div>
<main id="main" tabindex="-1">
<header class="hero hero-journey">
  <p class="eyebrow">${esc(ui.site.name)} - ${esc(docTitle)}</p>
  <h1>${esc(ui.journey.title)}</h1>
  <p class="lead">${esc(ui.journey.intro)}</p>
  <p class="hero-problem"><span class="mono-label">${C.icon('triangle-alert')}The problem</span> <span class="problem-sentence">${esc(problemLead)}</span></p>
  <ol class="journey-strip" role="list">${ui.journey.steps.map((st) => `<li><a href="#step-${st.n}">${C.picto(st.picto)}<span class="mono-label">0${st.n}</span><span class="js-t">${esc(st.title)}</span></a></li>`).join('')}</ol>
</header>
<section class="scrolly" aria-label="${esc(ui.journey.title)}">
  <figure class="stage-col" aria-hidden="true"><div class="stage-sticky" data-state="1">
    <p class="stage-cap">${stageCaps}</p>
    ${C.stageSvg(ui, 1, 'stage-live')}
    <figcaption class="stage-note mono-label">${esc(ui.journey.stageNote)}</figcaption>
    ${stepDots}
  </div></figure>
  <div class="steps">
${ui.journey.steps.map((st) => `<article class="step" id="step-${st.n}" data-step="${st.n}" aria-labelledby="step-${st.n}-h"><div class="step-card">
  <figure class="step-fig" aria-hidden="true">${C.stageSvg(ui, st.n)}<figcaption class="mono-label">${esc(ui.journey.stageNote)}</figcaption></figure>
  <div class="step-head">${C.picto(st.picto, 'step-picto')}<p class="eyebrow">Step ${st.n} of ${nSteps}</p></div>
  <h2 id="step-${st.n}-h">${esc(st.title)}</h2>
  ${st.quotes.map((x) => typeof x === 'string' ? `<p>${inline(x, ctx)}</p>` : `<dl class="cellq"><dt class="mono-label">${esc(x.cell)} - ${esc(x.col)}</dt><dd>${inline(x.text, ctx)}</dd></dl>`).join('')}
  ${st.facts ? `<dl class="facts">${st.facts.map((f) => `<div>${C.icon(f.icon || 'file')}<dt><code>${esc(f.label)}</code></dt><dd>${inline(f.quote, ctx)} data rows</dd></div>`).join('')}</dl>` : ''}
  <p class="step-link"><a href="index.html#${st.brief}">See in the brief: ${esc(st.briefLabel)} ${C.icon('arrow-right')}</a></p>
</div></article>`).join('\n')}
  </div>
</section>
<section class="outro"><p>${esc(ui.journey.outro)}</p><p><a class="btn" href="index.html">Read the brief</a> <a class="btn ghost" href="poster.html">Poster</a> <a class="btn ghost" href="poster.pdf">${C.icon('file-down')}Archived poster PDF</a></p></section>
${footer('journey')}
</main>`;

// ---------- poster.html ----------
const objList = (S.objectives.blocks.find((b) => b.type === 'ol') || { items: [] }).items;
const qBlocks = S.questions.blocks;
const successTable = S.success.blocks.find((b) => b.type === 'table');
const successShort = successTable ? { head: successTable.head.slice(0, 3), rows: successTable.rows.map((r) => r.slice(0, 3)) } : null;
const posterBody = `<main id="main" class="poster" tabindex="-1">
<header class="p-head">
  <div class="p-title"><p class="eyebrow">${esc(docTitle)}</p><h1>${esc(ui.site.name)}</h1><p class="p-intro">${esc(introLead)}</p></div>
  <div class="p-problem"><p class="mono-label">${C.icon('triangle-alert')}The problem</p><p class="problem-sentence">${esc(problemLead)}</p></div>
</header>
<section class="p-strip" aria-label="${esc(ui.journey.title)}"><ol role="list">${ui.journey.steps.map((st) => `<li>${C.picto(st.picto)}<span class="mono">0${st.n}</span><span>${esc(st.title)}</span></li>`).join('')}</ol></section>
<section class="p-flow" aria-labelledby="p-flow-h"><h2 id="p-flow-h" class="p-h">${C.icon(S.flow.icon)}<span class="mono">08</span> ${esc(S.flow.title)}</h2>${C.flowSvg(ui, 'h', 'flow-poster', 'TriageLens flow')}</section>
<div class="p-row3">
  <section aria-labelledby="p-obj-h"><h2 id="p-obj-h" class="p-h">${C.icon(S.objectives.icon)}<span class="mono">03</span> ${esc(S.objectives.title)}</h2><ol class="p-obj">${objList.map((i) => `<li>${inline(i, ctx)}</li>`).join('')}</ol></section>
  <section aria-labelledby="p-q-h"><h2 id="p-q-h" class="p-h">${C.icon(S.questions.icon)}<span class="mono">05</span> ${esc(S.questions.title)}</h2><div class="p-q">${qBlocks.map((b) => b.type === 'p' ? `<p class="mono-label">${inline(b.text, ctx)}</p>` : b.type === 'ul' ? `<ul>${b.items.map((i) => `<li>${inline(i, ctx)}</li>`).join('')}</ul>` : '').join('')}</div></section>
  <section aria-labelledby="p-sc-h"><h2 id="p-sc-h" class="p-h">${C.icon(S.success.icon)}<span class="mono">06</span> ${esc(S.success.title)}</h2><div class="p-sc">${C.chartSvg(ui, 'chart-poster', (S.success.blocks.find((b) => b.type === 'img') || {}).alt || ui.chart.title)}</div></section>
</div>
  <section class="p-types" aria-labelledby="p-pt-h"><h2 id="p-pt-h" class="p-h">${C.icon(S['problem-types'].icon)}<span class="mono">04</span> ${esc(S['problem-types'].title)}</h2>${C.problemCards(ui, ptTable)}</section>
<div class="p-row2">
  <section aria-labelledby="p-ec-h"><h2 id="p-ec-h" class="p-h">${C.icon(S['error-costs'].icon)}<span class="mono">07</span> ${esc(S['error-costs'].title)}</h2>${mx ? C.matrixHtml(ui, mx, ctx, { static: true }) : ''}<p class="p-note">${inline((S['error-costs'].blocks.find((b) => b.type === 'p' && /qualitative/i.test(b.text)) || {}).text || '', ctx)}</p></section>
  <section class="p-success" aria-label="${esc(S.success.title)} (table)"><p class="mono-label p-sub">06 - ${esc(S.success.title)}</p>${successShort ? table(successShort, 'p-table') : ''}</section>
</div>
<footer class="p-foot"><p class="muted">Brief: index.html - Journey: journey.html - Built from docs/${esc(path.basename(DOC))} with node build.js - Rebuild PDF: ./build-poster.sh</p></footer>
</main>`;

// ---------- write ----------
const w = (file, content) => {
  let ascii;
  if (file.endsWith('.html')) {
    ascii = content.replace(/[^\x00-\x7f]/gu, (character) => `&#${character.codePointAt(0)};`);
  } else {
    ascii = content.replace(/[^\x00-\x7f]/g, (character) => {
      return `\\u${character.charCodeAt(0).toString(16).padStart(4, '0')}`;
    });
  }
  fs.writeFileSync(path.join(ROOT, file), ascii, 'utf8');
};
w('index.html', page({ id: 'brief', title: `${ui.site.name} - ${docTitle}`, desc: problemLead, body: indexBody, js: ['assets/content.js', 'assets/app.js', 'assets/explorer.js'] }));
w('journey.html', page({ id: 'journey', title: `${ui.journey.title} - ${ui.site.name}`, desc: problemLead, body: journeyBody, js: ['assets/app.js', 'assets/journey.js'] }));
w('poster.html', page({ id: 'poster', title: `${ui.site.name} - Poster`, desc: problemLead, body: posterBody, css: ['assets/poster.css'], js: ['assets/app.js'] }));

w('assets/content.js', `// Generated by build.js. Do not edit by hand.\nwindow.TL_CONTENT = ${JSON.stringify({ explorer: explorer.data }, null, 1)};\n`);

// figures referenced by the doc
const figDir = path.join(path.dirname(DOC), 'figures');
if (fs.existsSync(figDir)) { fs.mkdirSync(path.join(ROOT, 'assets/figures'), { recursive: true }); for (const f of fs.readdirSync(figDir)) fs.copyFileSync(path.join(figDir, f), path.join(ROOT, 'assets/figures', f)); }
fs.writeFileSync(path.join(ROOT, '.nojekyll'), '');

// report
const html = ['index.html', 'journey.html', 'poster.html'].map((f) => fs.readFileSync(path.join(ROOT, f), 'utf8')).join('\n');
const todos = (html.match(/\[TODO:[^\]]*\]/g) || []);
const unv = (html.match(/<mark class="unverified">/g) || []).length;
console.log(`doc: ${DOC}\nsections: ${sections.map((s) => s.id).join(', ')}\nTODO markers: ${todos.length}${todos.length ? '\n  ' + todos.join('\n  ') : ''}\nunverified labels rendered: ${unv}`);
if (warnings.length) { console.log('WARNINGS:\n  ' + warnings.join('\n  ')); }
