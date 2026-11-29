export type TokenPair = {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
  expires_in: number;
  refresh_expires_in: number;
};

export type User = {
  id: number;
  email: string;
  phone: string | null;
  username: string;
  avatar_url: string;
  bio: string;
  role: "user" | "manager" | "admin";
  is_active: boolean;
  created_at: string;
  last_login: string | null;
};

export type Route = {
  id: number;
  name: string;
  description: string;
  author: { id: number; username: string; avatar_url: string };
  duration: number;
  distance: number;
  is_public: boolean;
  is_hidden: boolean;
  tags: Tag[];
  views_count: number;
  likes_count: number;
  geometry: { type: "LineString"; coordinates: number[][] };
  created_at: string;
  updated_at: string;
  is_liked: boolean;
};

export type Tag = { id: number; name: string; color: string };

export type Page<T> = { items: T[]; total: number; page: number; limit: number; pages: number };

export type Complaint = {
  id: number;
  route_id: number;
  route_name: string;
  user_id: number;
  username: string;
  description: string;
  status: "pending" | "resolved" | "rejected";
  created_at: string;
};

export type AdminStats = {
  users: { total: number; active: number; blocked: number; by_role: Record<User["role"], number> };
  routes: { total: number; public: number; hidden: number };
  complaints: { pending: number; resolved: number; rejected: number };
  likes_total: number;
  views_total: number;
  generated_at: string;
};

export type SeriesStats = {
  granularity: "day" | "week" | "month";
  date_from: string;
  date_to: string;
  total: number;
  series: { period: string; count: number }[];
  top_routes?: { route_id: number; name: string; views: number }[];
};

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
const ACCESS_KEY = "trailmaps_access_token";
const REFRESH_KEY = "trailmaps_refresh_token";

export function getAccessToken() { return localStorage.getItem(ACCESS_KEY); }
export function clearSession() { localStorage.removeItem(ACCESS_KEY); localStorage.removeItem(REFRESH_KEY); }

function saveTokens(tokens: TokenPair) {
  localStorage.setItem(ACCESS_KEY, tokens.access_token);
  localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
}

async function request<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  const token = getAccessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${API_BASE}/api${path}`, { ...init, headers });
  if (response.status === 401 && retry) {
    const refresh = localStorage.getItem(REFRESH_KEY);
    if (refresh) {
      const refreshed = await fetch(`${API_BASE}/api/auth/refresh`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
      });
      if (refreshed.ok) { saveTokens(await refreshed.json()); return request<T>(path, init, false); }
    }
    clearSession();
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.error?.message || `Запрос завершился с ошибкой (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export async function login(email: string, password: string) {
  const tokens = await request<TokenPair>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }, false);
  saveTokens(tokens);
  return request<User>("/auth/me");
}

export async function register(email: string, username: string, password: string) {
  await registerUser(email, username, password);
  return login(email, password);
}

export function registerUser(email: string, username: string, password: string) {
  return request<User>("/auth/register", { method: "POST", body: JSON.stringify({ email, username, password }) }, false);
}

export function logout() {
  const refresh_token = localStorage.getItem(REFRESH_KEY);
  if (getAccessToken()) void request<void>("/auth/logout", { method: "POST", body: JSON.stringify({ refresh_token }) }, false);
  clearSession();
}

export async function listRoutes(params: { sort?: string; limit?: number } = {}) {
  const query = new URLSearchParams({ sort: params.sort || "popular", limit: String(params.limit || 50) });
  return request<{ items: Route[]; total: number }>(`/routes?${query}`);
}

export function buildRoute(waypoints: { lat: number; lng: number }[]) {
  return request<{ geometry: Route["geometry"]; duration: number; distance: number }>("/routes/build", { method: "POST", body: JSON.stringify({ waypoints }) });
}

export function createRoute(payload: { name: string; description?: string; waypoints: { lat: number; lng: number }[]; tag_ids?: number[]; is_public?: boolean }) {
  return request<Route>("/routes", { method: "POST", body: JSON.stringify(payload) });
}

export function getMe() { return request<User>("/auth/me"); }
export function listTags() { return request<Tag[]>("/tags"); }

export function updateMe(payload: { username?: string; bio?: string; phone?: string | null }) {
  return request<User>("/users/me", { method: "PUT", body: JSON.stringify(payload) });
}

export function listUsers(params: { q?: string; role?: User["role"] | ""; page?: number; limit?: number } = {}) {
  const query = new URLSearchParams({ page: String(params.page || 1), limit: String(params.limit || 100) });
  if (params.q) query.set("q", params.q);
  if (params.role) query.set("role", params.role);
  return request<Page<User>>(`/admin/users?${query}`);
}

export function updateUser(userId: number, payload: { role?: User["role"]; is_active?: boolean }) {
  return request<User>(`/admin/users/${userId}`, { method: "PUT", body: JSON.stringify(payload) });
}

export async function createUserByAdmin(payload: { email: string; username: string; password: string; role: User["role"] }) {
  const user = await registerUser(payload.email, payload.username, payload.password);
  return payload.role === "user" ? user : updateUser(user.id, { role: payload.role });
}

export function likeRoute(routeId: number, liked: boolean) {
  return request<{ liked: boolean; likes_count: number }>(`/routes/${routeId}/like`, { method: liked ? "DELETE" : "POST" });
}

export function createComplaint(routeId: number, description: string) {
  return request<Complaint>("/complaints", { method: "POST", body: JSON.stringify({ route_id: routeId, description }) });
}

export function listComplaints(params: { status?: Complaint["status"] | ""; limit?: number } = {}) {
  const query = new URLSearchParams({ limit: String(params.limit || 100) });
  if (params.status) query.set("status", params.status);
  return request<Page<Complaint>>(`/complaints?${query}`);
}

export function updateComplaint(id: number, status: Complaint["status"], hide_route?: boolean) {
  return request<Complaint>(`/complaints/${id}`, { method: "PUT", body: JSON.stringify({ status, ...(hide_route === undefined ? {} : { hide_route }) }) });
}

export function getAdminStats() { return request<AdminStats>("/admin/stats"); }
export function getUsersStats() { return request<SeriesStats>("/admin/stats/users?granularity=day"); }
export function getViewsStats() { return request<SeriesStats>("/admin/stats/views?granularity=day"); }
