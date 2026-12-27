import { writable, get } from 'svelte/store';
import { apiLogin, apiLogin2fa } from '../providers/api';
import { websocket } from '../providers/websocket';
import { default as currentUserStore } from './current-user';

export const isAuthenticated = writable(false);
export const loginModal = writable(null);
export const credentials = writable(null);

export const showLogin = () => {
  // Show modal
  get(loginModal).show();
};

let timer;
let generation = 0;
let lastTouch = 0;

function clearSession() {
  generation++;
  clearTimeout(timer);
  credentials.set(null);
  currentUserStore.set(null);
  isAuthenticated.set(false);
  websocket.set({ type: 'client_init', auth: '' });
}

// Only deliberate input extends the session. Timer and wake-up checks are passive.
async function checkSession(touch) {
  const id = ++generation;
  if (touch) lastTouch = Date.now();
  try {
    const response = await fetch('/api/auth/verify', { method: touch ? 'POST' : 'GET', cache: 'no-store' });
    if (id !== generation) return;
    if (response.status === 401) return clearSession();
    if (!response.ok) throw new Error('Session check failed');
    const session = await response.json();
    if (id !== generation) return;
    if (!session.authenticated) return clearSession();
    currentUserStore.set(session.username);
    isAuthenticated.set(true);
    clearTimeout(timer);
    timer = setTimeout(() => checkSession(false), session.remaining * 1000 + 100);
  } catch {
    if (id !== generation) return;
    clearTimeout(timer);
    timer = setTimeout(() => checkSession(false), 15000);
  }
}

export function startSession(settings) {
  if (settings.logged_in) {
    currentUserStore.set(settings.username);
    isAuthenticated.set(true);
    if (settings.session_login) checkSession(true);
  }
  const activity = (event) => {
    if (event.isTrusted && get(isAuthenticated) && lastTouch && Date.now() - lastTouch >= 15000) {
      checkSession(true);
    }
  };
  const wake = () => {
    if (!document.hidden && lastTouch && get(isAuthenticated)) checkSession(false);
  };
  const events = ['pointerdown', 'keydown', 'wheel'];
  events.forEach((name) => window.addEventListener(name, activity, { passive: true }));
  document.addEventListener('visibilitychange', wake);
  return () => {
    generation++;
    clearTimeout(timer);
    events.forEach((name) => window.removeEventListener(name, activity));
    document.removeEventListener('visibilitychange', wake);
  };
}

const finalizeLogin = (username) => {
  currentUserStore.set(username);
  credentials.set(null);
  isAuthenticated.set(true);
  checkSession(true);
};

export const doLogin = async (username, password) => {
  const login = await apiLogin(username, password);

  if (!login || !login.success) {
    return login;
  }

  if (login.requires_2fa) {
    return login;
  }

  finalizeLogin(username);
  return login;
};

export const doLogin2fa = async (username, totp_code, preauth_token) => {
  const result = await apiLogin2fa(username, totp_code, preauth_token);

  if (result && result.success) {
    finalizeLogin(username);
  }

  return result;
};

export const doLogout = async () => {
  try {
    const response = await fetch('/api/logout', { method: 'POST' });
    if (!response.ok) throw new Error('Logout failed');
    clearSession();
  } catch {
    window.alert('Could not sign out. Check your connection and try again.');
  }
};
