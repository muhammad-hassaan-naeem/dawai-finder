// All API calls go through /api — Vite proxies to :8765 in dev,
// FastAPI serves directly in production.
const BASE = "/api";

async function request(path) {
  const res = await fetch(BASE + path);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export const api = {
  health:       ()      => request("/health"),
  stats:        ()      => request("/stats"),
  categories:   ()      => request("/categories"),
  search:       (q)     => request(`/search?q=${encodeURIComponent(q)}`),
  autocomplete: (q)     => request(`/autocomplete?q=${encodeURIComponent(q)}`),
  generics:     (cat)   => request(`/generics${cat ? `?category=${encodeURIComponent(cat)}` : ""}`),
};
