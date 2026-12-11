/**
 * Centralized API & WebSocket URL resolution for local dev (Vite proxy)
 * and split cloud deployments (Vercel frontend + Render backend via VITE_API_URL).
 */

function getConfiguredApiBase() {
  const raw = (import.meta.env.VITE_API_URL || '').trim();
  if (!raw) return '';
  return raw.replace(/\/+$/, '').replace(/\/api$/, '');
}

export function hasConfiguredApiUrl() {
  return Boolean(getConfiguredApiBase());
}

export function getApiUrl(path) {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const base = getConfiguredApiBase();
  if (base) {
    return `${base}${normalizedPath}`;
  }
  return `${window.location.origin}${normalizedPath}`;
}

export function getWsUrl(wsPath, { directLocalFallback = false } = {}) {
  const normalizedPath = wsPath.startsWith('/') ? wsPath : `/${wsPath}`;
  const base = getConfiguredApiBase();

  if (base) {
    const wsBase = base.replace(/^http:\/\//i, 'ws://').replace(/^https:\/\//i, 'wss://');
    return `${wsBase}${normalizedPath}`;
  }

  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const isLocalHost =
    window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';

  if (directLocalFallback && isLocalHost) {
    return `${protocol}//127.0.0.1:8000${normalizedPath}`;
  }

  return `${protocol}//${window.location.host}${normalizedPath}`;
}

export async function apiFetch(path, options = {}) {
  const primaryUrl = getApiUrl(path);
  const hasExplicitBase = hasConfiguredApiUrl();
  const isLocalHost =
    window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';

  try {
    const res = await fetch(primaryUrl, options);
    if (res.ok) return res;
    if (!hasExplicitBase && isLocalHost) {
      const normalizedPath = path.startsWith('/') ? path : `/${path}`;
      const directRes = await fetch(`http://127.0.0.1:8000${normalizedPath}`, options);
      if (directRes.ok) return directRes;
    }
    return res;
  } catch (err) {
    if (!hasExplicitBase && isLocalHost) {
      const normalizedPath = path.startsWith('/') ? path : `/${path}`;
      return await fetch(`http://127.0.0.1:8000${normalizedPath}`, options);
    }
    throw err;
  }
}
