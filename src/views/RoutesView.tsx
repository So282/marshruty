import { useCallback, useEffect, useMemo, useState } from "react";
import {
  likeRoute,
  listRoutes,
  listTags,
  type Route,
  type Tag,
  type User,
} from "../api";
import { Icon } from "../components/Icons";
import { RouteCard } from "../components/RouteCard";

type SortKey = "popular" | "rating" | "new" | "duration" | "distance";

const DISTANCE_OPTIONS = [
  { value: 0, label: "Любая" },
  { value: 2000, label: "До 2 км" },
  { value: 4000, label: "До 4 км" },
  { value: 8000, label: "До 8 км" },
];

const DURATION_OPTIONS = [
  { value: 0, label: "Любое" },
  { value: 1800, label: "До 30 мин" },
  { value: 3600, label: "До часа" },
  { value: 7200, label: "До двух часов" },
];

const SORTS: { value: SortKey; label: string }[] = [
  { value: "popular", label: "Популярные" },
  { value: "rating", label: "По оценке" },
  { value: "new", label: "Новые" },
  { value: "duration", label: "Короткие" },
  { value: "distance", label: "Ближайшие" },
];

export function RoutesView({
  user,
  location,
  city,
  onOpenRoute,
  onRequireAuth,
  onToast,
}: {
  user: User;
  location: { lat: number; lng: number } | null;
  city: string;
  onOpenRoute: (routeId: number) => void;
  onRequireAuth: () => void;
  onToast: (message: string) => void;
}) {
  const [tags, setTags] = useState<Tag[]>([]);
  const [activeTags, setActiveTags] = useState<string[]>([]);
  const [search, setSearch] = useState("");
  const [debounced, setDebounced] = useState("");
  const [maxDistance, setMaxDistance] = useState(0);
  const [maxDuration, setMaxDuration] = useState(0);
  const [sort, setSort] = useState<SortKey>("popular");
  const [nearby, setNearby] = useState(false);
  const [routes, setRoutes] = useState<Route[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [filtersOpen, setFiltersOpen] = useState(false);

  useEffect(() => {
    listTags().then(setTags).catch(() => setTags([]));
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(search.trim()), 350);
    return () => window.clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    setPage(1);
  }, [debounced, activeTags, maxDistance, maxDuration, sort, nearby]);

  const load = useCallback(
    async (nextPage: number, append: boolean) => {
      setLoading(true);
      setError("");
      try {
        const result = await listRoutes({
          page: nextPage,
          limit: 12,
          search: debounced || undefined,
          tags: activeTags.length > 0 ? activeTags : undefined,
          sort: nearby && location ? "distance" : sort,
          ...(nearby && location ? { lat: location.lat, lng: location.lng } : {}),
          ...(maxDuration ? { duration_max: maxDuration } : {}),
        });
        const filtered = maxDistance
          ? result.items.filter((route) => route.distance <= maxDistance)
          : result.items;
        setRoutes((current) => (append ? [...current, ...filtered] : filtered));
        setTotal(result.total);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Не удалось загрузить маршруты");
      } finally {
        setLoading(false);
      }
    },
    [debounced, activeTags, maxDistance, maxDuration, sort, nearby, location],
  );

  useEffect(() => {
    void load(1, false);
  }, [load]);

  const tagNames = useMemo(() => (Array.isArray(tags) ? tags.map((tag) => tag.name) : []), [tags]);

  async function toggleLike(route: Route) {
    if (!user) {
      onRequireAuth();
      return;
    }
    try {
      const result = await likeRoute(route.id, route.is_liked);
      setRoutes((current) =>
        current.map((item) =>
          item.id === route.id
            ? { ...item, is_liked: result.liked, likes_count: result.likes_count }
            : item,
        ),
      );
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Не удалось поставить лайк");
    }
  }

  return (
    <section className="workspace">
      <div className="workspace-title">
        <div>
          <span className="section-kicker">№ 02 / Каталог</span>
          <h1>Маршруты для прогулки</h1>
          <p>
            {city
              ? `Подборка по всей России, рядом с вами — ${city}.`
              : "Подборка маршрутов по городам России."}
          </p>
        </div>
        <div className="result-count">
          <strong>{total}</strong>
          <span>найдено</span>
        </div>
      </div>

      <button
        className="filters-toggle"
        onClick={() => setFiltersOpen((value) => !value)}
        type="button"
      >
        <Icon name="search" size={14} />
        {filtersOpen ? "Свернуть фильтры" : "Фильтры и сортировка"}
        {activeTags.length + (maxDistance ? 1 : 0) + (maxDuration ? 1 : 0) > 0 && (
          <span className="filters-toggle__badge">
            {activeTags.length + (maxDistance ? 1 : 0) + (maxDuration ? 1 : 0)}
          </span>
        )}
      </button>

      <div className={`filter-panel ${filtersOpen ? "is-open" : ""}`}>
        <div className="filter-field">
          <span>Поиск</span>
          <div className="small-search filter-search">
            <Icon name="search" size={15} />
            <input
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Название или описание"
              value={search}
            />
          </div>
        </div>
        <div className="filter-field">
          <span>Длина маршрута</span>
          <select
            onChange={(event) => setMaxDistance(Number(event.target.value))}
            value={maxDistance}
          >
            {DISTANCE_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </div>
        <div className="filter-field">
          <span>Время</span>
          <select
            onChange={(event) => setMaxDuration(Number(event.target.value))}
            value={maxDuration}
          >
            {DURATION_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </div>
        <div className="filter-field">
          <span>Сортировка</span>
          <select onChange={(event) => setSort(event.target.value as SortKey)} value={sort}>
            {SORTS.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </div>
        <div className="filter-tags">
          <span>Что интересно</span>
          <div>
            {tagNames.map((tag) => (
              <button
                className={activeTags.includes(tag) ? "active" : ""}
                key={tag}
                onClick={() =>
                  setActiveTags((current) =>
                    current.includes(tag) ? current.filter((item) => item !== tag) : [...current, tag],
                  )
                }
                type="button"
              >
                {tag}
              </button>
            ))}
          </div>
        </div>
        <button
          className={`filter-nearby ${nearby ? "active" : ""}`}
          disabled={!location}
          onClick={() => {
            if (!location) {
              onToast("Включите геолокацию, чтобы искать рядом");
              return;
            }
            setNearby((value) => !value);
          }}
          type="button"
        >
          <Icon name="locate" size={15} />
          {nearby ? "Рядом со мной" : "Искать рядом"}
        </button>
      </div>

      {error && <p className="inline-message" role="alert">{error}</p>}

      {loading && routes.length === 0 && <p className="table-empty">Загружаем маршруты…</p>}

      {!loading && routes.length === 0 && !error && (
        <div className="empty-state">
          <Icon name="route" size={28} />
          <strong>Ничего не нашлось</strong>
          <p>Попробуйте убрать фильтры или изменить запрос.</p>
          <button
            className="secondary-action"
            onClick={() => {
              setSearch("");
              setActiveTags([]);
              setMaxDistance(0);
              setMaxDuration(0);
              setNearby(false);
            }}
            type="button"
          >
            Сбросить фильтры
          </button>
        </div>
      )}

      <div className="routes-grid">
        {routes.map((route, index) => (
          <RouteCard
            index={index}
            key={route.id}
            onLike={() => void toggleLike(route)}
            onOpen={() => onOpenRoute(route.id)}
            route={route}
          />
        ))}
      </div>

      {routes.length > 0 && routes.length < total && (
        <div className="load-more">
          <button
            className="secondary-action"
            disabled={loading}
            onClick={() => {
              const next = page + 1;
              setPage(next);
              void load(next, true);
            }}
            type="button"
          >
            {loading ? "Загружаем…" : "Показать ещё"}
          </button>
        </div>
      )}
    </section>
  );
}
