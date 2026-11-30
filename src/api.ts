/* Typed client for the Иду API. */

export type Role = "user" | "manager" | "admin";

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
  role: Role;
  is_active: boolean;
  created_at: string;
  last_login: string | null;
};

export type Tag = { id: number; name: string; color: string };

export type LineString = { type: "LineString"; coordinates: [number, number][] };

export type Waypoint = { lat: number; lng: number };

export type Route = {
  id: number;
  name: string;
  description: string;
  city: string;
  author: { id: number; username: string; avatar_url: string };
  duration: number;
  distance: number;
  is_public: boolean;
  is_hidden: boolean;
  tags: Tag[];
  views_count: number;
  likes_count: number;
  rating_avg: number;
  reviews_count: number;
  geometry: LineString;
  created_at: string;
  updated_at: string;
  is_liked: boolean;
  distance_from_user: number | null;
  summary: string;
  why: string;
  pros: string[];
  cons: string[];
};

export type RouteDetail = Route & { waypoints: Waypoint[] };

export type Page<T> = { items: T[]; total: number; page: number; limit: number; pages: number };

export type ReviewAuthor = { id: number; username: string; avatar_url: string };

export type Review = {
  id: number;
  route_id: number;
  rating: number;
  text: string;
  user: ReviewAuthor;
  is_mine: boolean;
  created_at: string;
  updated_at: string;
};

export type RatingSummary = {
  average: number;
  count: number;
  distribution: Record<string, number>;
};

export type ReviewPage = Page<Review> & {
  summary: RatingSummary;
  my_review: Review | null;
};

export type SuggestStop = {
  name: string;
  category: string;
  category_label: string;
  lat: number;
  lng: number;
  address: string;
  order: number;
  place_id: number | null;
  rating_avg: number;
  reviews_count: number;
};

export type SuggestResponse = {
  geometry: LineString;
  distance: number;
  duration: number;
  stops: SuggestStop[];
  city: string;
  fallback: boolean;
  message: string;
  summary: string;
  why: string;
  pros: string[];
  cons: string[];
};

export type GeoPlace = {
  display_name: string;
  city: string;
  region: string;
  lat: number;
  lng: number;
};

export type Place = {
  id: number;
  name: string;
  category: string;
  category_label: string;
  lat: number;
  lng: number;
  address: string;
  city: string;
  rating_avg: number;
  reviews_count: number;
  summary: string;
  why: string;
  pros: string[];
  cons: string[];
  price_level: number | null;
  price_hint: string;
};

export type PlaceDetail = Place & { external_id: string; source: string };

export type PlaceReview = {
  id: number;
  place_id: number;
  rating: number;
  text: string;
  user: { id: number; username: string; avatar_url: string };
  is_mine: boolean;
  is_hidden: boolean;
  created_at: string;
  updated_at: string;
};

export type PlaceReviewPage = Page<PlaceReview> & {
  summary: RatingSummary;
  my_review: PlaceReview | null;
};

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
  users: { total: number; active: number; blocked: number; by_role: Record<Role, number> };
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
const ACCESS_KEY = "idu_access_token";
const REFRESH_KEY = "idu_refresh_token";

const ERROR_MESSAGES: Record<string, string> = {
  invalid_credentials: "Неверная почта или пароль",
  email_taken: "Эта почта уже зарегистрирована",
  username_taken: "Такое имя уже занято",
  account_disabled: "Аккаунт заблокирован",
  token_expired: "Сессия истекла, войдите снова",
  token_revoked: "Сессия завершена, войдите снова",
  not_authenticated: "Нужно войти в аккаунт",
  insufficient_role: "Недостаточно прав",
  not_route_owner: "Это не ваш маршрут",
  route_not_found: "Маршрут не найден",
  review_not_found: "Отзыв не найден",
  place_not_found: "Место не найдено",
  review_exists: "Вы уже оставили отзыв на этот маршрут",
  unknown_tag: "Неизвестный тег",
  not_review_owner: "Можно редактировать только свой отзыв",
  own_route: "Нельзя пожаловаться на свой маршрут",
  complaint_already_pending: "Жалоба уже отправлена",
  route_too_long: "Маршрут слишком длинный",
  route_too_short: "Точки слишком близко друг к другу",
  routing_unavailable: "Сервис маршрутов недоступен, попробуйте позже",
  too_many_requests: "Слишком много запросов, подождите минуту",
  too_many_attempts: "Слишком много попыток входа, попробуйте позже",
  validation_error: "Проверьте заполненные поля",
  invalid_period: "Некорректный период",
  user_not_found: "Пользователь не найден",
  self_modification: "Нельзя изменить собственную роль",
  tag_exists: "Такой тег уже есть",
  internal_error: "Внутренняя ошибка сервера",
};

export class ApiError extends Error {
  code: string;
  status: number;
  details: unknown;
  constructor(message: string, code: string, status: number, details?: unknown) {
    super(message);
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

export function getAccessToken() {
  return localStorage.getItem(ACCESS_KEY);
}

export function clearSession() {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

function saveTokens(tokens: TokenPair) {
  localStorage.setItem(ACCESS_KEY, tokens.access_token);
  localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
}

type ErrorBody = {
  error?: { code?: string; message?: string; details?: unknown };
  request_id?: string;
};

function toError(status: number, body: ErrorBody | null): ApiError {
  const code = body?.error?.code || `http_${status}`;
  const known = ERROR_MESSAGES[code];
  const details = body?.error?.details;
  let message = known || body?.error?.message || `Запрос завершился с ошибкой (${status})`;
  if (!known && code === "validation_error" && Array.isArray(details)) {
    const first = details[0] as { loc?: (string | number)[]; message?: string } | undefined;
    const field = Array.isArray(first?.loc) ? first.loc.slice(-1)[0] : undefined;
    message = field
      ? `Проверьте поле «${String(field)}»: ${first?.message ?? "некорректное значение"}`
      : "Проверьте заполненные поля";
  }
  return new ApiError(message, code, status, details);
}

async function request<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const token = getAccessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api${path}`, { ...init, headers });
  } catch {
    throw new ApiError(
      "Нет связи с сервером. Проверьте интернет и попробуйте снова.",
      "network_error",
      0,
    );
  }
  if (response.status === 401 && retry) {
    const refresh = localStorage.getItem(REFRESH_KEY);
    if (refresh) {
      try {
        const refreshed = await fetch(`${API_BASE}/api/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: refresh }),
        });
        if (refreshed.ok) {
          saveTokens((await refreshed.json()) as TokenPair);
          return request<T>(path, init, false);
        }
      } catch {
        /* fall through to clearing the session */
      }
    }
    clearSession();
  }
  if (response.status === 204) return undefined as T;
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ErrorBody | null;
    throw toError(response.status, body);
  }
  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiError("Сервер вернул некорректный ответ", "bad_response", response.status);
  }
}

// --------------------------------------------------------------------------- auth

export async function login(email: string, password: string) {
  const tokens = await request<TokenPair>(
    "/auth/login",
    { method: "POST", body: JSON.stringify({ email, password }) },
    false,
  );
  saveTokens(tokens);
  return request<User>("/auth/me");
}

export async function register(email: string, username: string, password: string) {
  await registerUser(email, username, password);
  return login(email, password);
}

export function registerUser(email: string, username: string, password: string) {
  return request<User>(
    "/auth/register",
    { method: "POST", body: JSON.stringify({ email, username, password }) },
    false,
  );
}

export function logout() {
  const refresh_token = localStorage.getItem(REFRESH_KEY);
  if (getAccessToken()) {
    void request<void>(
      "/auth/logout",
      { method: "POST", body: JSON.stringify({ refresh_token }) },
      false,
    ).catch(() => undefined);
  }
  clearSession();
}

export function getMe() {
  // no token -> the caller is simply not signed in yet, don't probe the API
  if (!getAccessToken()) return Promise.reject(new ApiError("Не выполнен вход", "not_authenticated", 401));
  return request<User>("/auth/me");
}

export function updateMe(payload: { username?: string; bio?: string; phone?: string | null }) {
  return request<User>("/users/me", { method: "PUT", body: JSON.stringify(payload) });
}

export function myRoutes(page = 1, limit = 20) {
  return request<Page<Route>>(`/users/me/routes?page=${page}&limit=${limit}`);
}

// --------------------------------------------------------------------------- routes

export type RouteQuery = {
  lat?: number;
  lng?: number;
  radius?: number;
  duration_min?: number;
  duration_max?: number;
  city?: string;
  search?: string;
  tags?: string[];
  tags_match?: "any" | "all";
  sort?: "popular" | "rating" | "likes" | "views" | "new" | "duration" | "distance";
  page?: number;
  limit?: number;
};

export function listRoutes(params: RouteQuery = {}) {
  const query = new URLSearchParams();
  if (params.lat !== undefined) query.set("lat", String(params.lat));
  if (params.lng !== undefined) query.set("lng", String(params.lng));
  if (params.radius) query.set("radius", String(params.radius));
  if (params.duration_min !== undefined) query.set("duration_min", String(params.duration_min));
  if (params.duration_max !== undefined) query.set("duration_max", String(params.duration_max));
  if (params.city) query.set("city", params.city);
  if (params.search) query.set("search", params.search);
  (params.tags || []).forEach((tag) => query.append("tags", tag));
  if (params.tags_match) query.set("tags_match", params.tags_match);
  query.set("sort", params.sort || "popular");
  query.set("page", String(params.page || 1));
  query.set("limit", String(params.limit || 24));
  return request<Page<Route>>(`/routes?${query}`);
}

export function getRoute(routeId: number, origin?: { lat: number; lng: number }) {
  const query = new URLSearchParams();
  if (origin) {
    query.set("lat", String(origin.lat));
    query.set("lng", String(origin.lng));
  }
  const suffix = query.toString() ? `?${query}` : "";
  return request<RouteDetail>(`/routes/${routeId}${suffix}`);
}

export function buildRoute(waypoints: Waypoint[]) {
  return request<{ geometry: LineString; duration: number; distance: number }>("/routes/build", {
    method: "POST",
    body: JSON.stringify({ waypoints }),
  });
}

export function createRoute(payload: {
  name: string;
  description?: string;
  waypoints: Waypoint[];
  tag_ids?: number[];
  is_public?: boolean;
}) {
  return request<RouteDetail>("/routes", { method: "POST", body: JSON.stringify(payload) });
}

export function updateRoute(
  routeId: number,
  payload: {
    name?: string;
    description?: string;
    waypoints?: Waypoint[];
    tag_ids?: number[];
    is_public?: boolean;
  },
) {
  return request<RouteDetail>(`/routes/${routeId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function deleteRoute(routeId: number) {
  return request<void>(`/routes/${routeId}`, { method: "DELETE" });
}

export function likeRoute(routeId: number, liked: boolean) {
  return request<{ liked: boolean; likes_count: number }>(`/routes/${routeId}/like`, {
    method: liked ? "DELETE" : "POST",
  });
}

export function suggestRoute(payload: {
  lat: number;
  lng: number;
  radius: number;
  duration_min: number;
  mood: "calm" | "explore" | "food" | "nature";
  categories?: string[];
}) {
  return request<SuggestResponse>("/routes/suggest", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// --------------------------------------------------------------------------- reviews

export function listReviews(routeId: number, page = 1, limit = 20, sort: "new" | "rating" = "new") {
  return request<ReviewPage>(
    `/routes/${routeId}/reviews?page=${page}&limit=${limit}&sort=${sort}`,
  );
}
export function createReview(routeId: number, rating: number, text: string) {
  return request<Review>(`/routes/${routeId}/reviews`, {
    method: "POST",
    body: JSON.stringify({ rating, text }),
  });
}

export function updateReview(reviewId: number, payload: { rating?: number; text?: string }) {
  return request<Review>(`/reviews/${reviewId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function deleteReview(reviewId: number) {
  return request<void>(`/reviews/${reviewId}`, { method: "DELETE" });
}

// --------------------------------------------------------------------------- geo

export function searchCities(query: string) {
  return request<{ items: GeoPlace[] }>(`/geo/search?q=${encodeURIComponent(query)}`);
}

export function reverseGeocode(lat: number, lng: number) {
  return request<GeoPlace | null>(`/geo/reverse?lat=${lat}&lng=${lng}`);
}

export function nearbyPlaces(params: {
  lat: number;
  lng: number;
  radius?: number;
  categories?: string[];
}) {
  const query = new URLSearchParams({ lat: String(params.lat), lng: String(params.lng) });
  if (params.radius) query.set("radius", String(params.radius));
  (params.categories || []).forEach((c) => query.append("categories", c));
  return request<{ items: Place[]; total: number; city: string }>(`/places?${query}`);
}

export function getPlace(placeId: number) {
  return request<PlaceDetail>(`/places/${placeId}`);
}

export function listPlaceReviews(
  placeId: number,
  page = 1,
  limit = 20,
  sort: "new" | "rating" = "new",
) {
  return request<PlaceReviewPage>(
    `/places/${placeId}/reviews?page=${page}&limit=${limit}&sort=${sort}`,
  );
}

export function createPlaceReview(placeId: number, rating: number, text: string) {
  return request<PlaceReview>(`/places/${placeId}/reviews`, {
    method: "POST",
    body: JSON.stringify({ rating, text }),
  });
}

export function updatePlaceReview(
  reviewId: number,
  payload: { rating?: number; text?: string; is_hidden?: boolean },
) {
  return request<PlaceReview>(`/place-reviews/${reviewId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function deletePlaceReview(reviewId: number) {
  return request<void>(`/place-reviews/${reviewId}`, { method: "DELETE" });
}

// --------------------------------------------------------------------------- tags & complaints

export function listTags() {
  return request<Tag[]>("/tags");
}

export function createComplaint(routeId: number, description: string) {
  return request<Complaint>("/complaints", {
    method: "POST",
    body: JSON.stringify({ route_id: routeId, description }),
  });
}

export function listComplaints(params: { status?: Complaint["status"] | ""; limit?: number } = {}) {
  const query = new URLSearchParams({ limit: String(params.limit || 100) });
  if (params.status) query.set("status", params.status);
  return request<Page<Complaint>>(`/complaints?${query}`);
}

export function updateComplaint(id: number, status: Complaint["status"], hide_route?: boolean) {
  return request<Complaint>(`/complaints/${id}`, {
    method: "PUT",
    body: JSON.stringify({ status, ...(hide_route === undefined ? {} : { hide_route }) }),
  });
}

// --------------------------------------------------------------------------- admin

export function listUsers(
  params: { q?: string; role?: Role | ""; page?: number; limit?: number } = {},
) {
  const query = new URLSearchParams({
    page: String(params.page || 1),
    limit: String(params.limit || 100),
  });
  if (params.q) query.set("q", params.q);
  if (params.role) query.set("role", params.role);
  return request<Page<User>>(`/admin/users?${query}`);
}

export function updateUser(userId: number, payload: { role?: Role; is_active?: boolean }) {
  return request<User>(`/admin/users/${userId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function createUserByAdmin(payload: {
  email: string;
  username: string;
  password: string;
  role: Role;
}) {
  const user = await registerUser(payload.email, payload.username, payload.password);
  return payload.role === "user" ? user : updateUser(user.id, { role: payload.role });
}

export function getAdminStats() {
  return request<AdminStats>("/admin/stats");
}

export function getUsersStats(granularity: "day" | "week" | "month" = "day") {
  return request<SeriesStats>(`/admin/stats/users?granularity=${granularity}`);
}

export function getViewsStats(granularity: "day" | "week" | "month" = "day") {
  return request<SeriesStats>(`/admin/stats/views?granularity=${granularity}`);
}
