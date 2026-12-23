/**
 * chat.js — assistant drawer: open/close, send/receive, history, export, copy, read aloud.
 * Any element with [data-ask="question"] sends that question; [data-open-chat] just opens the drawer.
 */
import { renderReply } from './format.js';

const $ = (id) => document.getElementById(id);

const ICON_COPY =
  '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/></svg>';
const ICON_SPEAK =
  '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9H4ZM17 9a4 4 0 0 1 0 6"/></svg>';
const ICON_UP =
  '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 11v9H4v-9h3ZM7 11l4-7a2 2 0 0 1 3 2v4h5a2 2 0 0 1 2 2.3l-1.2 6A2 2 0 0 1 17.8 20H7"/></svg>';
const ICON_DOWN =
  '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 13V4H4v9h3ZM7 13l4 7a2 2 0 0 0 3-2v-4h5a2 2 0 0 0 2-2.3l-1.2-6A2 2 0 0 0 17.8 4H7"/></svg>';
const ICON_STOP =
  '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>';

const state = {
  open: false,
  lastFocus: null,
  queue: Promise.resolve(),
  speakingButton: null,
  speechKeepAlive: null,
  noteTimer: null,
  emptyTemplate: null,
};

let el = {};

// ── Helpers ────────────────────────────────────────────────────────────────

function node(tag, className, text) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text != null) n.textContent = text;
  return n;
}

function nowTime() {
  return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

/** Short status line under the tabs (e.g. "Conversation cleared."). */
function setNote(message) {
  clearTimeout(state.noteTimer);
  el.note.textContent = message;
  if (message) state.noteTimer = setTimeout(() => { el.note.textContent = ''; }, 3500);
}

async function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const area = node('textarea');
  area.value = text;
  area.setAttribute('readonly', '');
  area.style.cssText = 'position:fixed;top:-9999px;opacity:0';
  document.body.append(area);
  area.select();
  const ok = document.execCommand('copy');
  area.remove();
  if (!ok) throw new Error('copy failed');
}

// ── Read aloud ─────────────────────────────────────────────────────────────

function stopSpeaking() {
  if (!('speechSynthesis' in window)) return;
  window.speechSynthesis.cancel();
  clearInterval(state.speechKeepAlive);
  if (state.speakingButton) setActionLabel(state.speakingButton, ICON_SPEAK, 'Listen', false);
  state.speakingButton = null;
}

function toggleSpeaking(text, button) {
  if (state.speakingButton === button) { stopSpeaking(); return; }
  stopSpeaking();

  const utterance = new SpeechSynthesisUtterance(text.replace(/•/g, '').replace(/\s+/g, ' '));
  utterance.rate = 0.95;
  // Chrome silently pauses long utterances; nudging it keeps playback going.
  utterance.onstart = () => {
    state.speechKeepAlive = setInterval(() => {
      if (window.speechSynthesis.speaking) window.speechSynthesis.resume();
    }, 10_000);
  };
  utterance.onend = utterance.onerror = () => { if (state.speakingButton === button) stopSpeaking(); };

  state.speakingButton = button;
  setActionLabel(button, ICON_STOP, 'Stop', true);
  window.speechSynthesis.speak(utterance);
}

// ── Message DOM ────────────────────────────────────────────────────────────

function setActionLabel(button, icon, label, active) {
  button.innerHTML = icon;
  button.append(node('span', null, label));
  button.classList.toggle('is-active', active);
}

function actionButton(icon, label) {
  const button = node('button', 'msg-action');
  button.type = 'button';
  setActionLabel(button, icon, label, false);
  return button;
}

/** Helpful / not helpful buttons. One vote per answer; replaced by a short thank-you once sent. */
function buildFeedback(wrap, { intent, question }) {
  const group = node('div', 'msg__feedback');
  const up = actionButton(ICON_UP, 'Helpful');
  const down = actionButton(ICON_DOWN, 'Not helpful');

  const send = async (vote, button) => {
    up.disabled = down.disabled = true;
    try {
      const response = await fetch('/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ vote, intent, question }),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      group.replaceChildren(node('span', 'msg-action msg-action--done', 'Thanks for the feedback'));
    } catch {
      up.disabled = down.disabled = false;
      setNote("Couldn't send feedback. Try again.");
    }
  };

  up.addEventListener('click', () => send('up', up));
  down.addEventListener('click', () => send('down', down));
  group.append(up, down);
  wrap.append(node('span', 'msg__divider'), group);
}

/** Answer text without table syntax or follow-up lines, for copying and reading aloud. */
function plainText(text) {
  return text
    .replace(/^».*$/gm, '')
    .replace(/^\| (.*) \|$/gm, (_, row) => row.split(' | ').join(', '))
    .trim();
}

function buildActions(text, feedbackContext) {
  const wrap = node('div', 'msg__actions');

  const copy = actionButton(ICON_COPY, 'Copy');
  copy.addEventListener('click', async () => {
    try {
      await copyText(plainText(text));
      setActionLabel(copy, ICON_COPY, 'Copied', true);
    } catch {
      setActionLabel(copy, ICON_COPY, 'Copy failed', false);
    }
    setTimeout(() => setActionLabel(copy, ICON_COPY, 'Copy', false), 2000);
  });
  wrap.append(copy);

  if ('speechSynthesis' in window) {
    const listen = actionButton(ICON_SPEAK, 'Listen');
    listen.addEventListener('click', () => toggleSpeaking(plainText(text), listen));
    wrap.append(listen);
  }
  if (feedbackContext) buildFeedback(wrap, feedbackContext);
  return wrap;
}

function removeEmptyState() {
  $('emptyState')?.remove();
}

function scrollToMessage(row, role) {
  const box = el.msgs;
  if (role === 'bot') {
    // Show the start of a reply rather than its end, so long answers are read from the top.
    box.scrollTop += row.getBoundingClientRect().top - box.getBoundingClientRect().top - 16;
  } else {
    box.scrollTop = box.scrollHeight;
  }
}

function addMessage(role, text, { time, error = false, intent = null, question = '' } = {}) {
  const row = node('div', `msg msg--${role}`);
  const bubble = node('div', `bubble bubble--${role}${error ? ' bubble--error' : ''}`);

  if (role === 'user' || error) bubble.textContent = text;
  else bubble.append(renderReply(text));
  row.append(bubble, node('div', 'msg__meta', time || nowTime()));
  if (role === 'bot' && !error) {
    // Rating a "couldn't understand" reply is pointless; those are tracked as unmatched questions instead.
    const rateable = intent && intent !== 'invalid';
    row.append(buildActions(text, rateable ? { intent, question } : null));
  }

  el.msgs.append(row);
  scrollToMessage(row, role);
}

function showTyping() {
  const row = node('div', 'msg msg--bot');
  const dots = node('div', 'typing');
  dots.append(node('span', 'sr-only', 'AcadBot is typing'), node('span'), node('span'), node('span'));
  row.append(dots);
  el.msgs.append(row);
  el.msgs.scrollTop = el.msgs.scrollHeight;
  return row;
}

// ── Sending ────────────────────────────────────────────────────────────────

async function deliver(text) {
  removeEmptyState();
  addMessage('user', text);
  const typing = showTyping();

  let serverError = false;
  let limited = false;
  try {
    const response = await fetch('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text }),
    });
    limited = response.status === 429;
    if (!response.ok) { serverError = true; throw new Error(`HTTP ${response.status}`); }
    const data = await response.json();
    typing.remove();
    addMessage('bot', data.reply, { time: data.time, intent: data.intent, question: text });
  } catch {
    typing.remove();
    let message = "Couldn't reach the server. Check your connection and try again.";
    if (serverError) message = 'Something went wrong on our side. Try again in a moment.';
    else if (navigator.onLine === false) message = "You're offline. Reconnect and try again.";
    if (limited) message = 'Too many messages. Please wait a minute and try again.';
    addMessage('bot', message, { error: true });
  }
}

/** Send a question. Calls are queued so replies always arrive in order. */
export function sendQuery(text) {
  state.queue = state.queue.then(() => deliver(text));
  return state.queue;
}

/** Open the drawer (if needed) and send a question. */
export function askTopic(text) {
  const question = String(text || '').trim();
  if (!question) return;
  openChat();
  switchTab('chat');
  sendQuery(question);
}

// ── Open / close ───────────────────────────────────────────────────────────

export function openChat() {
  if (state.open) return;
  state.open = true;
  state.lastFocus = document.activeElement;

  el.chat.inert = false;
  el.page.inert = true;                       // keeps focus and screen-reader reading inside the drawer
  el.chat.classList.add('is-open');
  el.scrim.classList.add('is-visible');
  document.body.classList.add('chat-open');

  requestAnimationFrame(() => el.input.focus({ preventScroll: true }));
}

export function closeChat() {
  if (!state.open) return;
  state.open = false;
  stopSpeaking();

  el.chat.classList.remove('is-open');
  el.scrim.classList.remove('is-visible');
  document.body.classList.remove('chat-open');
  el.page.inert = false;
  el.chat.inert = true;

  if (state.lastFocus && document.contains(state.lastFocus)) state.lastFocus.focus({ preventScroll: true });
}

// ── Tabs ───────────────────────────────────────────────────────────────────

export function switchTab(name) {
  const showChat = name === 'chat';
  el.tabChat.setAttribute('aria-selected', String(showChat));
  el.tabChat.tabIndex = showChat ? 0 : -1;
  el.tabHist.setAttribute('aria-selected', String(!showChat));
  el.tabHist.tabIndex = showChat ? -1 : 0;
  el.paneChat.hidden = !showChat;
  el.paneHist.hidden = showChat;

  if (!showChat) loadHistory();
}

async function loadHistory() {
  el.hist.replaceChildren(node('p', 'history__empty', 'Loading…'));
  try {
    const response = await fetch('/history');
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const { history = [] } = await response.json();

    if (!history.length) {
      el.hist.replaceChildren(node('p', 'history__empty', 'No messages yet. Questions you ask appear here.'));
      return;
    }

    const items = history.map((entry) => {
      const isUser = entry.role === 'user';
      const item = node('article', `hist-item hist-item--${isUser ? 'user' : 'bot'}`);
      const head = node('div', 'hist-item__head');
      head.append(node('span', 'hist-item__who', isUser ? 'You' : 'AcadBot'), node('span', null, entry.time || ''));

      const body = isUser ? node('p', null, entry.message) : renderReply(entry.message);
      item.append(head, body);
      return item;
    });
    el.hist.replaceChildren(...items);
    el.hist.scrollTop = el.hist.scrollHeight;
  } catch {
    el.hist.replaceChildren(node('p', 'history__empty', "Couldn't load history. Try again in a moment."));
  }
}

// ── Toolbar actions ────────────────────────────────────────────────────────

async function clearChat() {
  if (!window.confirm('Clear this conversation? Your saved history will be deleted.')) return;
  try {
    const response = await fetch('/clear', { method: 'POST' });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    stopSpeaking();
    el.msgs.replaceChildren(state.emptyTemplate.cloneNode(true));
    if (!el.paneHist.hidden) loadHistory();
    setNote('Conversation cleared.');
  } catch {
    setNote("Couldn't clear the conversation. Try again.");
  }
}

async function exportChat() {
  try {
    const response = await fetch('/history');
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const { history = [] } = await response.json();
    if (!history.length) { setNote('Nothing to download yet.'); return; }

    const text = history
      .map((e) => `[${e.time}] ${e.role === 'user' ? 'You' : 'AcadBot'}:\n${e.role === 'user' ? e.message : plainText(e.message)}`)
      .join('\n\n');
    const link = node('a');
    link.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
    link.download = 'acadbot-conversation.txt';
    link.click();
    URL.revokeObjectURL(link.href);
    setNote('Conversation downloaded.');
  } catch {
    setNote("Couldn't download the conversation. Try again.");
  }
}

// ── Init ───────────────────────────────────────────────────────────────────

export function initChat() {
  el = {
    page: $('page'), chat: $('chat'), scrim: $('scrim'),
    msgs: $('msgs'), input: $('chatInput'), form: $('chatForm'), note: $('chatNote'),
    tabChat: $('tabChat'), tabHist: $('tabHist'), paneChat: $('paneChat'), paneHist: $('paneHist'),
    hist: $('histList'),
  };
  if (!el.chat) return;
  state.emptyTemplate = $('emptyState').cloneNode(true);

  // Delegated: any [data-ask] / [data-open-chat] on the page, including ones added later
  document.addEventListener('click', (e) => {
    const ask = e.target.closest('[data-ask]');
    if (ask) { askTopic(ask.dataset.ask); return; }
    if (e.target.closest('[data-open-chat]')) openChat();
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && state.open) closeChat(); });

  el.scrim.addEventListener('click', closeChat);
  $('chatClose').addEventListener('click', closeChat);
  $('chatClear').addEventListener('click', clearChat);
  $('chatExport').addEventListener('click', exportChat);

  el.form.addEventListener('submit', (e) => {
    e.preventDefault();
    const text = el.input.value.trim();
    if (!text) { setNote('Type a question first.'); el.input.focus(); return; }
    setNote('');
    el.input.value = '';
    sendQuery(text);
  });

  // Hero search form
  $('askForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const input = $('askInput');
    const note = $('askNote');
    const text = input.value.trim();
    if (!text) { note.textContent = 'Type a question first, or pick one of the common questions below.'; input.focus(); return; }
    note.textContent = '';
    input.value = '';
    askTopic(text);
  });
  $('askInput')?.addEventListener('input', () => { $('askNote').textContent = ''; });

  // Tabs: click, plus arrow keys per the ARIA tabs pattern
  el.tabChat.addEventListener('click', () => switchTab('chat'));
  el.tabHist.addEventListener('click', () => switchTab('hist'));
  [el.tabChat, el.tabHist].forEach((tab) => {
    tab.addEventListener('keydown', (e) => {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      const next = tab === el.tabChat ? el.tabHist : el.tabChat;
      switchTab(next === el.tabChat ? 'chat' : 'hist');
      next.focus();
    });
  });
}
