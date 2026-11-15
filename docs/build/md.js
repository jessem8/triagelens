// Small Markdown reader for the Part 1 doc. Handles what the doc uses:
// headings, paragraphs, lists, tables, images, code fences and inline marks.
'use strict';

const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

// Plain text of an inline Markdown string (used to compare sentences across pages).
function plain(s) {
  return String(s)
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*]+)\*/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\s+/g, ' ')
    .trim();
}

// Inline Markdown -> HTML.
function inline(s, ctx = {}) {
  const tokens = [];
  const keep = (html) => `\u0000${tokens.push(html) - 1}\u0000`;
  let t = String(s);
  const URL = '((?:[^()\\s]|\\([^()\\s]*\\))+)';
  t = t.replace(new RegExp('\\[([^\\]]+)\\]\\(' + URL + '\\)', 'g'), (_, txt, url) => {
    return keep(`<a href="${esc(url)}">${inline(txt, ctx)}</a>`);
  });
  t = t.replace(/`([^`]+)`/g, (_, c) => keep(`<code>${esc(c)}</code>`));
  t = t.replace(/https?:\/\/[^\s<>"]*[^\s<>".,;:)]/g, (u) => keep(`<a class="url" href="${esc(u)}">${esc(u)}</a>`));
  t = t.replace(/\[TODO:([^\]]*)\]/g, (_, x) => keep(`<mark class="todo">[TODO:${esc(x)}]</mark>`));
  t = esc(t);
  t = t.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  t = t.replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?=[^*\w]|$)/g, '$1<em>$2</em>');
  // Keep every "unverified" label verbatim, and make it visible.
  t = t.replace(/\bunverified\b/gi, (m) => `<mark class="unverified">${m}</mark>`);
  t = t.replace(/\u0000(\d+)\u0000/g, (_, i) => tokens[+i]);
  return t;
}

// Block parse: returns [{type, ...}]
function blocks(src) {
  const lines = src.replace(/\r/g, '').split('\n');
  const out = [];
  let i = 0;
  const isTable = (l) => /^\s*\|.*\|\s*$/.test(l);
  while (i < lines.length) {
    let l = lines[i];
    if (!l.trim()) { i++; continue; }
    if (/^<!--/.test(l.trim())) { while (i < lines.length && !/-->/.test(lines[i])) i++; i++; continue; }
    let m;
    if ((m = l.match(/^(#{1,6})\s+(.*)$/))) { out.push({ type: 'h', level: m[1].length, text: m[2].trim() }); i++; continue; }
    if (/^```/.test(l)) {
      const lang = l.slice(3).trim(); const body = []; i++;
      while (i < lines.length && !/^```/.test(lines[i])) body.push(lines[i++]);
      i++; out.push({ type: 'code', lang, text: body.join('\n') }); continue;
    }
    if ((m = l.match(/^!\[([^\]]*)\]\(([^)]+)\)\s*$/))) { out.push({ type: 'img', alt: m[1], src: m[2] }); i++; continue; }
    if (isTable(l)) {
      const rows = [];
      while (i < lines.length && isTable(lines[i])) rows.push(lines[i++]);
      const cells = (r) => r.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
      const head = cells(rows[0]);
      const body = rows.slice(2).map(cells);
      out.push({ type: 'table', head, rows: body }); continue;
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
      const ordered = /^\s*\d+\./.test(l); const items = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
        let item = lines[i].replace(/^\s*([-*]|\d+\.)\s+/, ''); i++;
        while (i < lines.length && lines[i].trim() && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i])) item += ' ' + lines[i++].trim();
        items.push(item);
      }
      out.push({ type: ordered ? 'ol' : 'ul', items }); continue;
    }
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|```|\s*\||\s*([-*]|\d+\.)\s+|!\[)/.test(lines[i])) para.push(lines[i++].trim());
    out.push({ type: 'p', text: para.join(' ') });
  }
  return out;
}

module.exports = { esc, plain, inline, blocks };
