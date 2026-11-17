const TOKEN_KEY = "replayd_token";

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Storage unavailable (private mode); the session just won't persist.
  }
}

function errorMessage(data, fallback) {
  const detail = data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg;
  return fallback;
}

async function request(path, { method = "GET", body } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(`/api${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(errorMessage(data, response.statusText || "Request failed"));
    error.status = response.status;
    throw error;
  }
  return data;
}

const enc = encodeURIComponent;

export const api = {
  register: (username, password) => request("/auth/register", { method: "POST", body: { username, password } }),
  login: (username, password) => request("/auth/login", { method: "POST", body: { username, password } }),
  me: () => request("/auth/me"),

  search: (term, type = "all") => request(`/catalog/search?term=${enc(term)}&type=${enc(type)}`),
  getItem: (itemId) => request(`/catalog/items/${enc(itemId)}`),
  featured: (limit = 12) => request(`/catalog/featured?limit=${limit}`),
  home: (type = "all") => request(`/catalog/home?type=${enc(type)}`),
  genres: () => request("/catalog/genres"),
  genre: (slug) => request(`/catalog/genres/${enc(slug)}`),
  tracks: (itemId) => request(`/catalog/items/${enc(itemId)}/tracks`),

  submitReview: (review) => request("/reviews", { method: "POST", body: review }),
  recentReviews: () => request("/reviews/recent"),
  itemReviews: (itemId) => request(`/reviews/item/${enc(itemId)}`),
  userReviews: (username) => request(`/reviews/user/${enc(username)}`),

  feed: () => request("/feed"),

  listProfiles: (q = "") => request(`/profiles?q=${enc(q)}`),
  getProfile: (username) => request(`/profiles/${enc(username)}`),
  updateProfile: (update) => request("/profiles/me", { method: "PUT", body: update }),
  uploadAvatar: (image) => request("/profiles/me/avatar", { method: "PUT", body: { image } }),
  deleteAvatar: () => request("/profiles/me/avatar", { method: "DELETE" }),
  follow: (username) => request(`/profiles/${enc(username)}/follow`, { method: "POST" }),
  unfollow: (username) => request(`/profiles/${enc(username)}/follow`, { method: "DELETE" }),

  events: (limit = 40) => request(`/events?limit=${limit}`),
  eventSubscriptions: () => request("/events/subscriptions"),
  eventStats: () => request("/events/stats"),
};

export const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export function formatDate(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}
