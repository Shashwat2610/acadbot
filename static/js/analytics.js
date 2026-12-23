/**
 * analytics.js — entry point for the analytics page.
 * Fetches the analytics figures and renders the report. Refreshes every 30 s without blanking the page.
 */
import { initSite } from './site.js';

initSite();

const content = document.getElementById('content');
const updated = document.getElementById('lastUpdated');
const refreshBtn = document.getElementById('refreshBtn');
let hasRendered = false;

// ── Data ────────────────────────────────────────────────────────────────────

async function load() {
  refreshBtn.disabled = true;
  try {
    const response = await fetch(document.getElementById('analyticsSource').dataset.url);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    content.innerHTML = render(data);
    hasRendered = true;
    updated.textContent = `Updated ${new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}`;
  } catch {
    if (hasRendered) {
      updated.textContent = "Couldn't refresh. Showing the last data received.";
    } else {
      updated.textContent = '';
      content.innerHTML =
        '<p class="state-msg">Couldn\'t load the figures. Check that the server is running, then press Refresh.</p>';
    }
  } finally {
    refreshBtn.disabled = false;
  }
}

refreshBtn.addEventListener('click', load);
setInterval(() => { if (!document.hidden) load(); }, 30_000);
load();

// ── Helpers ─────────────────────────────────────────────────────────────────

function esc(value) {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

const fmt = (n) => Number(n).toLocaleString();

const TOPIC_TOKENS = {
  bscit: 'B.Sc. IT', bcom: 'B.Com', mcom: 'M.Com', baf: 'BAF', bbi: 'BBI', bfm: 'BFM', bms: 'BMS', bba: 'BBA',
  bmm: 'BMM', batm: 'BATM', bca: 'BCA', iot: 'IoT', ai: 'AI', atkt: 'ATKT', ojt: 'OJT', mern: 'MERN', naac: 'NAAC',
};

/** "bscit_sem6" → "B.Sc. IT sem 6" */
function topicLabel(intent) {
  const words = String(intent).split('_').map((w) => {
    if (TOPIC_TOKENS[w]) return TOPIC_TOKENS[w];
    const sem = w.match(/^sem(\d)$/);
    return sem ? `sem ${sem[1]}` : w;
  });
  const text = words.join(' ');
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function pct(part, whole) {
  return whole > 0 ? Math.round((part / whole) * 100) : 0;
}

// ── Sections ────────────────────────────────────────────────────────────────

function render(d) {
  const {
    accuracy = 0, total_messages: total = 0, matched = 0, unmatched = 0,
    top_intents: topIntents = [], daily = [], sessions = 0, unique_users: users = 0,
    most_asked: mostAsked = [], first_use: firstUse = null, kb = {},
    unmatched_questions: missed = [], unmatched_recorded: missedRecorded = 0,
    feedback = { up: 0, down: 0 }, feedback_topics: feedbackTopics = [], feedback_recent_down: recentDown = [],
  } = d;

  if (total === 0) {
    return `
      <p class="state-msg">
        No conversations yet. Figures appear here once the assistant has been used.
        Open the <a href="/">home page</a> and ask a question to get started.
      </p>
      ${renderSystem(kb)}`;
  }

  return [
    renderSummary({ accuracy, total, matched, unmatched, users, sessions, firstUse }),
    `<div class="two-col">${renderDaily(daily)}${renderTopics(topIntents)}</div>`,
    d.unmatched_questions && renderMissed({ missed, recorded: missedRecorded, unmatched }),
    renderFeedback({ feedback, topics: feedbackTopics, recent: recentDown, showText: Boolean(d.feedback_recent_down) }),
    d.most_asked && renderMostAsked(mostAsked),
    renderSystem(kb),
  ].filter(Boolean).join('');
}

function renderSummary({ accuracy, total, matched, unmatched, users, sessions, firstUse }) {
  const cells = [
    ['Match rate', `${accuracy}%`, `${fmt(matched)} of ${fmt(total)} found a topic. This does not check it was the right one.`],
    ['Messages', fmt(total), 'All sessions'],
    ['Not matched', fmt(unmatched), 'Fallback reply sent'],
    ['Unique users', fmt(users), `${fmt(sessions)} sessions${firstUse ? ` since ${esc(firstUse)}` : ''}`],
  ];
  return `
    <section class="summary" aria-label="Summary">
      <dl>
        ${cells.map(([label, value, note]) => `
          <div>
            <dt>${label}</dt>
            <dd>${value}</dd>
            <p>${note}</p>
          </div>`).join('')}
      </dl>
    </section>`;
}

function renderMissed({ missed, recorded, unmatched }) {
  let body;
  if (unmatched === 0) {
    body = '<p class="note">Every question so far found a topic.</p>';
  } else if (!missed.length) {
    body = '<p class="note">No unmatched questions have been recorded yet. They are listed here from now on.</p>';
  } else {
    const partial = recorded < unmatched
      ? `<p class="note note--after">Only questions asked since tracking was added are listed (${fmt(recorded)} of ${fmt(unmatched)}).</p>`
      : '';
    body = `
      <div class="table-wrap" tabindex="0" role="region" aria-label="Unmatched questions">
        <table class="data">
          <thead><tr><th scope="col" class="rank">#</th><th scope="col">Question</th><th scope="col" class="num">Times asked</th></tr></thead>
          <tbody>
            ${missed.map(([question, count], i) => `
              <tr><td class="rank">${i + 1}</td><td>${esc(question)}</td><td class="num">${fmt(count)}</td></tr>`).join('')}
          </tbody>
        </table>
      </div>${partial}`;
  }
  return `
    <section class="block" aria-labelledby="missedTitle">
      <h2 id="missedTitle">Questions the assistant couldn't match</h2>
      <p class="note">These are the best candidates for new content. Add a phrase to an existing topic or create a new topic in the knowledge base.</p>
      ${body}
    </section>`;
}

function renderFeedback({ feedback, topics, recent, showText }) {
  const total = feedback.up + feedback.down;
  if (!total) {
    return `
      <section class="block" aria-labelledby="fbTitle">
        <h2 id="fbTitle">Answer feedback</h2>
        <p class="note">No ratings yet. People can mark each answer as helpful or not helpful in the chat.</p>
      </section>`;
  }

  const topicRows = topics.length
    ? `<div class="table-wrap" tabindex="0" role="region" aria-label="Topics rated not helpful">
        <table class="data">
          <thead><tr><th scope="col">Topic</th><th scope="col" class="num">Helpful</th><th scope="col" class="num">Not helpful</th></tr></thead>
          <tbody>${topics.map((t) => `
            <tr><th scope="row">${esc(topicLabel(t.intent))}</th><td class="num">${fmt(t.up)}</td><td class="num">${fmt(t.down)}</td></tr>`).join('')}
          </tbody>
        </table>
      </div>`
    : '<p class="note">No topic has been rated not helpful.</p>';

  const recentRows = recent.length
    ? `<ul class="recent">${recent.map((r) => `
        <li><span>${esc(r.q || '(question not recorded)')}</span><span class="recent__meta">${esc(topicLabel(r.intent))}, ${esc(r.date)}</span></li>`).join('')}</ul>`
    : '<p class="note">No questions have been marked not helpful.</p>';

  return `
    <section class="block" aria-labelledby="fbTitle">
      <h2 id="fbTitle">Answer feedback</h2>
      <div class="split-bar" role="img" aria-label="${feedback.up} of ${total} ratings were helpful">
        <span class="split-bar__ok" style="--v:${pct(feedback.up, total)}%"></span>
      </div>
      <ul class="legend">
        <li><span class="swatch swatch--ok"></span>Helpful: ${fmt(feedback.up)} of ${fmt(total)} (${pct(feedback.up, total)}%)</li>
        <li><span class="swatch swatch--miss"></span>Not helpful: ${fmt(feedback.down)}</li>
      </ul>
      <div class="two-col two-col--tight">
        <div><h3 class="sub">Topics rated not helpful</h3>${topicRows}</div>
        ${showText ? `<div><h3 class="sub">Recent questions marked not helpful</h3>${recentRows}</div>` : ''}
      </div>
    </section>`;
}

function renderDaily(daily) {
  const max = Math.max(...daily.map((x) => x.count), 1);
  const columns = daily.map((day) => {
    const date = new Date(`${day.date}T00:00:00`);
    const weekday = date.toLocaleDateString([], { weekday: 'short' });
    return `
      <li>
        <span class="chart__plot">
          <span class="chart__value">${day.count}</span>
          <span class="chart__bar" style="--v:${day.count ? Math.max(pct(day.count, max), 2) : 0}%"></span>
        </span>
        <span class="chart__label">${weekday} ${date.getDate()}</span>
      </li>`;
  }).join('');

  return `
    <section class="block" aria-labelledby="dailyTitle">
      <h2 id="dailyTitle">Messages per day</h2>
      <p class="note">Last 7 days.</p>
      <ol class="chart">${columns}</ol>
    </section>`;
}

function renderTopics(topIntents) {
  const max = topIntents.length ? topIntents[0][1] : 1;
  const body = topIntents.length
    ? `<ol class="bars">${topIntents.map(([intent, count]) => `
        <li>
          <span>${esc(topicLabel(intent))}</span>
          <span class="bars__count">${fmt(count)}</span>
          <span class="bars__track"><span class="bars__fill" style="--v:${pct(count, max)}%"></span></span>
        </li>`).join('')}</ol>`
    : '<p class="note">No topics requested yet.</p>';

  return `
    <section class="block" aria-labelledby="topicsTitle">
      <h2 id="topicsTitle">Most requested topics</h2>
      ${body}
    </section>`;
}

function renderMostAsked(mostAsked) {
  if (!mostAsked.length) return '';
  return `
    <section class="block" aria-labelledby="askedTitle">
      <h2 id="askedTitle">Most asked questions</h2>
      <div class="table-wrap" tabindex="0" role="region" aria-label="Most asked questions">
        <table class="data">
          <thead><tr><th scope="col" class="rank">#</th><th scope="col">Question</th><th scope="col" class="num">Times asked</th></tr></thead>
          <tbody>
            ${mostAsked.map(([question, count], i) => `
              <tr><td class="rank">${i + 1}</td><td>${esc(question)}</td><td class="num">${fmt(count)}</td></tr>`).join('')}
          </tbody>
        </table>
      </div>
    </section>`;
}

function renderSystem(kb) {
  const stack = [
    ['Backend', 'Python with Flask'],
    ['Matching', 'Rule-based; no external AI service'],
    ['Storage', 'SQLite database'],
    ['Sessions', 'Cookie with an anonymous session ID'],
    ['Front end', 'HTML, CSS and JavaScript modules, no framework'],
    ['Data endpoint', 'GET /api/analytics'],
  ];
  const model = [
    ['Topics', kb.topics ?? 'n/a'],
    ['Phrase rules', kb.phrases ?? 'n/a'],
    ['Synonym mappings', kb.synonyms ?? 'n/a'],
    ['Typo tolerance', 'Words at least 80% similar'],
    ['Phrase score', 'Exact: 10 points per word. Fuzzy (85% or more of words): up to 8 per word'],
    ['Keyword score', 'Exact: 2 points per word. Fuzzy: up to 1.5'],
  ];
  const list = (rows) => `<dl class="spec">${rows.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl>`;

  const open = document.querySelector('.system[open]') ? ' open' : '';
  return `
    <details class="system"${open}><summary>System and matching details</summary>
    <div class="two-col">
      <section class="block" aria-labelledby="stackTitle"><h2 id="stackTitle">System</h2>${list(stack)}</section>
      <section class="block" aria-labelledby="modelTitle"><h2 id="modelTitle">Matching model</h2>${list(model)}</section>
    </div></details>`;
}
