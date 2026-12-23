/**
 * theme.js — light / dark theme.
 * The initial theme is applied by an inline script in base.html (before first paint);
 * this module keeps the toggle button in sync and persists an explicit choice.
 */

const STORAGE_KEY = 'acadbot-theme';

function currentTheme() {
  return document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
}

function syncToggle() {
  const next = currentTheme() === 'dark' ? 'light' : 'dark';
  document.querySelectorAll('#themeToggle').forEach((btn) => {
    btn.setAttribute('aria-label', `Switch to ${next} theme`);
  });
}

export function toggleTheme() {
  const next = currentTheme() === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  try {
    localStorage.setItem(STORAGE_KEY, next);
  } catch {
    /* storage unavailable — theme still applies for this visit */
  }
  syncToggle();
}

export function initTheme() {
  syncToggle();
  document.getElementById('themeToggle')?.addEventListener('click', toggleTheme);
}
