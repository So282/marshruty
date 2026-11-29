import { useCallback, useEffect, useRef, useState } from "react";
import {
  getMe,
  logout as apiLogout,
  reverseGeocode,
  type Role,
  type RouteDetail,
  type User,
} from "./api";
import AuthScreen from "./components/AuthScreen";
import { Icon, type IconName } from "./components/Icons";
import { RouteDrawer } from "./components/RouteDrawer";
import { getBrowserLocation } from "./lib/format";
import { CreateView } from "./views/CreateView";
import { MapView, type DraftRoute } from "./views/MapView";
import { ProfileView } from "./views/ProfileView";
import { RoutesView } from "./views/RoutesView";
import { ReportsView, StatsView, UsersView } from "./views/AdminViews";

type View = "map" | "routes" | "create" | "profile" | "stats" | "reports" | "users";

const VIEW_META: Record<View, { label: string; icon: IconName; num: string }> = {
  map: { label: "Карта", icon: "compass", num: "01" },
  routes: { label: "Маршруты", icon: "route", num: "02" },
  create: { label: "Создать", icon: "plus", num: "03" },
  profile: { label: "Профиль", icon: "user", num: "04" },
  stats: { label: "Статистика", icon: "chart", num: "05" },
  reports: { label: "Жалобы", icon: "flag", num: "06" },
  users: { label: "Люди", icon: "users", num: "07" },
};

const ROLE_LABELS: Record<Role, string> = {
  user: "Пользователь",
  manager: "Менеджер",
  admin: "Администратор",
};

const LOCATION_KEY = "idu_location";
const CITY_KEY = "idu_city";

function navigationFor(role: Role): View[] {
  const base: View[] = ["map", "routes", "create", "profile"];
  if (role === "manager") return [...base, "stats", "reports"];
  if (role === "admin") return [...base, "stats", "reports", "users"];
  return base;
}

function readCachedLocation(): { lat: number; lng: number } | null {
  try {
    const raw = localStorage.getItem(LOCATION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { lat?: number; lng?: number };
    if (typeof parsed.lat === "number" && typeof parsed.lng === "number") {
      return { lat: parsed.lat, lng: parsed.lng };
    }
  } catch {
    return null;
  }
  return null;
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [view, setView] = useState<View>("map");
  const [location, setLocation] = useState<{ lat: number; lng: number } | null>(readCachedLocation);
  const [city, setCity] = useState(localStorage.getItem(CITY_KEY) ?? "");
  const [locating, setLocating] = useState(false);
  const [toast, setToast] = useState("");
  const [routeId, setRouteId] = useState<number | null>(null);
  const [draft, setDraft] = useState<DraftRoute | null>(null);
  const [editRoute, setEditRoute] = useState<RouteDetail | null>(null);
  const [routesVersion, setRoutesVersion] = useState(0);
  const toastTimer = useRef<number | null>(null);
  const locateRequested = useRef(false);

  const notify = useCallback((message: string) => {
    setToast(message);
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(""), 4000);
  }, []);

  useEffect(() => {
    getMe()
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setBooting(false));
  }, []);

  const locate = useCallback(async () => {
    setLocating(true);
    try {
      const position = await getBrowserLocation();
      setLocation(position);
      localStorage.setItem(LOCATION_KEY, JSON.stringify(position));
      try {
        const place = await reverseGeocode(position.lat, position.lng);
        if (place?.city) {
          setCity(place.city);
          localStorage.setItem(CITY_KEY, place.city);
        }
      } catch {
        /* city is a nice-to-have */
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : "Не удалось определить местоположение");
    } finally {
      setLocating(false);
    }
  }, [notify]);

  // Ask for the location once per session, but never block the UI on it.
  useEffect(() => {
    if (locateRequested.current) return;
    locateRequested.current = true;
    if (localStorage.getItem(LOCATION_KEY)) {
      if (!city) void locate();
      return;
    }
    void locate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
  }, []);

  if (booting) {
    return (
      <div className="boot-screen">
        <div className="boot-screen__mark">Иду</div>
        <p>Собираем карту города…</p>
      </div>
    );
  }

  if (!user) {
    return <AuthScreen city={city} onAuth={(next) => setUser(next)} />;
  }

  const nav = navigationFor(user.role);
  const meta = VIEW_META[view];

  function go(next: View) {
    setView(next);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function logout() {
    apiLogout();
    setUser(null);
    setView("map");
  }

  return (
    <main className={`map-screen ${view === "map" ? "" : "map-screen--workspace"}`}>
      <header className="journal-top">
        <div className="journal-top__brand">Иду</div>
        <div className="journal-top__meta">
          № {meta.num} · {meta.label}
        </div>
        <nav aria-label="Разделы" className="product-nav">
          {nav.map((item) => (
            <button
              aria-current={view === item ? "page" : undefined}
              className={view === item ? "active" : ""}
              key={item}
              onClick={() => {
                setEditRoute(null);
                go(item);
              }}
              type="button"
            >
              <Icon name={VIEW_META[item].icon} size={14} />
              <span>{VIEW_META[item].label}</span>
            </button>
          ))}
        </nav>
        <div className="journal-top__actions">
          <button className="city-button" onClick={() => void locate()} type="button">
            <Icon name="locate" size={13} />
            <span>{city || "Где я?"}</span>
          </button>
          <button
            className="role-button"
            onClick={() => go("profile")}
            title={`${user.username} · ${ROLE_LABELS[user.role]}`}
            type="button"
          >
            {user.username.slice(0, 1).toUpperCase()}
          </button>
          <button aria-label="Выйти" onClick={logout} type="button">
            <Icon name="logout" size={16} />
          </button>
        </div>
      </header>

      {view === "map" && (
        <MapView
          city={city}
          location={location}
          locating={locating}
          onCreateDraft={(nextDraft) => {
            setDraft(nextDraft);
            go("create");
            notify("Маршрут подставлен в конструктор");
          }}
          onLocate={() => void locate()}
          onNavigate={(next) => go(next)}
          onOpenRoute={(id) => setRouteId(id)}
          onToast={notify}
          user={user}
        />
      )}

      {view === "routes" && (
        <RoutesView
          city={city}
          key={routesVersion}
          location={location}
          onOpenRoute={(id) => setRouteId(id)}
          onRequireAuth={() => notify("Войдите, чтобы сохранять маршруты")}
          onToast={notify}
          user={user}
        />
      )}

      {view === "create" && (
        <CreateView
          city={city}
          draft={draft}
          editRoute={editRoute}
          location={location}
          onClearDraft={() => setDraft(null)}
          onClearEdit={() => setEditRoute(null)}
          onPublished={(id) => {
            setRoutesVersion((value) => value + 1);
            setRouteId(id);
            go("routes");
          }}
          onRequireLocation={() => void locate()}
          onToast={notify}
          user={user}
        />
      )}

      {view === "profile" && (
        <ProfileView
          onOpenRoute={(id) => setRouteId(id)}
          onToast={notify}
          onUserUpdated={(next) => setUser(next)}
          user={user}
        />
      )}

      {view === "stats" && <StatsView role={user.role} />}
      {view === "reports" && <ReportsView isAdmin={user.role === "admin"} />}
      {view === "users" && <UsersView currentUser={user} />}

      {routeId !== null && (
        <RouteDrawer
          location={location}
          onClose={() => setRouteId(null)}
          onDeleted={() => setRoutesVersion((value) => value + 1)}
          onEdit={(route) => {
            setEditRoute(route);
            setDraft(null);
            setRouteId(null);
            go("create");
          }}
          onRequireAuth={() => notify("Войдите, чтобы оставить отзыв")}
          onToast={notify}
          routeId={routeId}
          user={user}
        />
      )}

      <nav aria-label="Мобильная навигация" className="tab-bar">
        {nav.map((item) => (
          <button
            aria-current={view === item ? "page" : undefined}
            className={view === item ? "active" : ""}
            key={item}
            onClick={() => go(item)}
            type="button"
          >
            <Icon name={VIEW_META[item].icon} size={18} />
            <span>{VIEW_META[item].label}</span>
          </button>
        ))}
      </nav>

      {toast && (
        <div className="toast" role="status">
          <Icon name="check" size={16} />
          {toast}
        </div>
      )}
    </main>
  );
}
