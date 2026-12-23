/**
 * format.js — turns the knowledge base's plain-text answers into structured DOM.
 *
 * Answers follow a small set of conventions:
 *   - first line, no final punctuation  → title
 *   - "SOME HEADING:" / "Contact:"      → section heading
 *   - "• text" / "• Label : value"      → list item / label-value row
 *   - "Label : value"                   → label-value row
 *   - "1. text"                         → ordered list item
 * Everything is built with DOM APIs (textContent), never innerHTML, so text can't inject markup.
 */

// Words that stay upper-case when an ALL-CAPS heading is converted to sentence case.
const KEEP_UPPER = new Set([
  'I', 'II', 'III', 'IV', 'V', 'VI', 'IT', 'AI', 'ATKT', 'BATM', 'BBA', 'BMM', 'BMS', 'BCA', 'BAF', 'BBI',
  'BFM', 'POSH', 'MERN', 'OJT', 'UG', 'PG', 'HSC', 'NEP', 'IQAC', 'NAAC', 'ISO', 'IOT', 'MBA', 'PGDM',
]);
const SPECIAL_CASE = { 'M.COM': 'M.Com', 'B.COM': 'B.Com', 'B.SC.': 'B.Sc.', 'B.SC': 'B.Sc', SEM: 'Sem' };

const KV_RE = /^([^:•]{2,32}?)\s*:\s+(\S.*)$/;
const BULLET_RE = /^•\s*(.*)$/;
const ORDERED_RE = /^\d+[.)]\s+(.*)$/;
const LINK_RE = new RegExp(
  [
    '(https?:\\/\\/[^\\s)]+)',                                              // 1: full URL
    '([A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\\.[A-Za-z0-9-]+)+)',              // 2: email
    '((?:[a-z0-9-]+\\.)+(?:in|com|org|net)\\b(?:\\/[^\\s)]*)?)',           // 3: bare domain (lower-case only, so "B.Com" is safe)
    '(\\b0\\d{2}-\\d{8}\\b)',                                              // 4: landline number
  ].join('|'),
  'g'
);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

/** "CORE SUBJECTS:" → "Core subjects"; keeps known acronyms and mixed-case text intact. */
function headingCase(raw) {
  const text = raw.replace(/:\s*$/, '');
  const converted = text
    .split(/(\s+)/)
    .map((word) => {
      const core = word.replace(/^\(+|[),.:]+$/g, '');
      if (!core || !/[A-Z]/.test(core) || core !== core.toUpperCase() || /\d/.test(core)) return word;
      if (SPECIAL_CASE[core]) return word.replace(core, SPECIAL_CASE[core]);
      if (KEEP_UPPER.has(core)) return word;
      const lower = word.replace(core, core.toLowerCase());
      return lower.startsWith('(') ? '(' + lower.charAt(1).toUpperCase() + lower.slice(2) : lower;
    })
    .join('');
  return converted.charAt(0).toUpperCase() + converted.slice(1);
}

/** Append text to a node, turning URLs, emails and phone numbers into links. */
function appendInline(parent, text) {
  let cursor = 0;
  for (const match of text.matchAll(LINK_RE)) {
    let [value] = match;
    let trailing = '';
    const stripped = value.match(/[.,;:]+$/);
    if (stripped) {
      trailing = stripped[0];
      value = value.slice(0, -trailing.length);
    }
    if (match.index > cursor) parent.append(text.slice(cursor, match.index));

    const link = el('a', null, value);
    if (match[1]) link.href = value;
    else if (match[2]) link.href = `mailto:${value}`;
    else if (match[4]) link.href = `tel:${value.replace(/-/g, '')}`;
    else link.href = `https://${value}`;
    if (!match[2] && !match[4]) { link.target = '_blank'; link.rel = 'noopener noreferrer'; }

    parent.append(link);
    cursor = match.index + match[0].length - trailing.length;
  }
  if (cursor < text.length) parent.append(text.slice(cursor));
}

function kvRow(tag, key, value) {
  const row = el(tag, 'kv');
  const k = el(tag === 'li' ? 'span' : 'dt', 'kv__k', key);
  const v = el(tag === 'li' ? 'span' : 'dd', 'kv__v');
  // "FY 53,510 | SY 49,390 | TY 51,495": keep each part together so wrapping happens at the separators
  const parts = value.split(' | ');
  if (parts.length > 1) {
    parts.forEach((part, i) => {
      if (i) v.append(' | ');
      const seg = el('span', 'kv__seg');
      appendInline(seg, part);
      v.append(seg);
    });
  } else {
    appendInline(v, value);
  }
  row.append(k, v);
  return { row, valueNode: v };
}

/**
 * @param {string} text  plain-text answer from the server
 * @returns {HTMLElement}
 */
export function renderReply(text) {
  const root = el('div', 'reply');
  const lines = String(text).replace(/\r/g, '').split('\n');

  let list = null;      // current <ul>/<ol>
  let dl = null;        // current <dl>
  let target = null;    // node that indented continuation lines append to
  let sawContent = false;
  let table = null;     // current <table>

  const endGroups = () => { list = null; dl = null; target = null; };

  lines.forEach((raw, i) => {
    const line = raw.trimEnd();
    const s = line.trim();

    if (!s) { endGroups(); table = null; return; }

    // Table rows: "| a | b |"; the first row is the header
    if (s.startsWith('|') && s.endsWith('|')) {
      const cells = s.slice(1, -1).split('|').map((c) => c.trim());
      const isHead = !table;
      if (isHead) {
        endGroups();
        table = el('table', 'reply__table');
        root.append(table);
      }
      const tr = el('tr');
      cells.forEach((cell, n) => {
        const td = el(isHead || n === 0 ? 'th' : 'td', null, cell);
        if (isHead) td.scope = 'col';
        else if (n === 0) td.scope = 'row';
        tr.append(td);
      });
      table.append(tr);
      return;
    }
    table = null;

    // Follow-up question: "» Label | question"
    if (s.startsWith('»')) {
      endGroups();
      const [label, question] = s.slice(1).split('|').map((c) => c.trim());
      const button = el('button', 'link-btn reply__more', label);
      button.type = 'button';
      button.dataset.ask = question || label;
      root.append(button);
      return;
    }

    // Deeply indented line continues the previous item (e.g. a second e-mail address)
    if (/^\s{6,}\S/.test(line) && target && !BULLET_RE.test(s)) {
      target.append(document.createElement('br'));
      appendInline(target, s);
      return;
    }

    // Title: first line, not a sentence, followed by a blank line
    if (!sawContent) {
      sawContent = true;
      const next = (lines[i + 1] || '').trim();
      if (!/[.?!]$/.test(s) && !next && s.length <= 90) {
        root.append(el('p', 'reply__title', s));
        return;
      }
    }

    // Section heading
    if (!BULLET_RE.test(s) && s.endsWith(':') && s.length <= 64) {
      endGroups();
      root.append(el('h4', 'reply__heading', headingCase(s)));
      return;
    }

    // Bullet
    const bullet = s.match(BULLET_RE);
    if (bullet) {
      dl = null;
      if (!list || list.tagName !== 'UL') { list = el('ul'); root.append(list); }
      const body = bullet[1];
      const kv = body.match(KV_RE);
      if (kv && kv[1].trim().split(/\s+/).length <= 5) {
        const { row, valueNode } = kvRow('li', kv[1].trim(), kv[2].trim());
        list.append(row);
        target = valueNode;
      } else {
        const item = el('li');
        appendInline(item, body);
        list.append(item);
        target = item;
      }
      return;
    }

    // Numbered item
    const ordered = s.match(ORDERED_RE);
    if (ordered) {
      dl = null;
      if (!list || list.tagName !== 'OL') { list = el('ol'); root.append(list); }
      const item = el('li');
      appendInline(item, ordered[1]);
      list.append(item);
      target = item;
      return;
    }

    // Label : value
    const kv = s.match(KV_RE);
    if (kv && kv[1].trim().split(/\s+/).length <= 5) {
      list = null;
      if (!dl) { dl = el('dl'); root.append(dl); }
      const { row, valueNode } = kvRow('div', kv[1].trim(), kv[2].trim());
      dl.append(row);
      target = valueNode;
      return;
    }

    // Plain paragraph
    endGroups();
    const p = el('p');
    appendInline(p, s);
    root.append(p);
    target = p;
  });

  return root;
}
