import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  isApiError,
  listRoutes,
  suggestRoute,
  type Route,
  type SuggestResponse,
  type User,
} from "../api";
import { Icon } from "../components/Icons";
import { formatDistance, formatDuration, pluralize } from "../lib/format";
import RouteMap from "../map/RouteMap";

export type DraftRoute = {
  name: string;
  description: string;
  points: { lat: number; lng: number; title?: string }[];
};

type Mood = "calm" | "explore" | "food" | "nature";

const MOODS: { id: Mood; label: string; icon: "park" | "landmark" | "coffee" | "compass" }[] = [
  { id: "calm", label: "Спокойно", icon: "park" },
  { id: "explore", label: "Познавательно", icon: "landmark" },
  { id: "food", label: "Вкусно", icon: "coffee" },
  { id: "nature", label: "На природу", icon: "compass" },
];

const DURATIONS = [
  { minutes: 30, label: "30 мин" },
  { minutes: 60, label: "60 мин" },
  { minutes: 90, label: "1,5 часа" },
  { minutes: 120, label: "2+ часа" },
];

export function MapView({
  user,
  location,
  city,
  locating,
  onLocate,
  onToast,
  onCreateDraft,
  onOpenRoute,
  onNavigate,
}: {
  user: User;
  location: { lat: number; lng: number } | null;
  city: string;
  locating: boolean;
  onLocate: () => void;
  onToast: (message: string) => void;
  onCreateDraft: (draft: DraftRoute) => void;
  onOpenRoute: (routeId: number) => void;
  onNavigate: (view: "map" | "routes" | "create" | "profile") => void;
}) {
  const [radiusKm, setRadiusKm] = useState(2);
  const [duration, setDuration] = useState(60);
  const [mood, setMood] = useState<Mood>("calm");
  const [suggestion, setSuggestion] = useState<SuggestResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Route[]>([]);
  const [searching, setSearching] = useState(false);
  const searchTimer = useRef<number | null>(null);

  const center: [number, number] = location ? [location.lat, location.lng] : [55.7558, 37.6173];

  useEffect(() => {
    if (query.trim().length < 2) {
      setResults([]);
      setSearching(false);
      return;
    }
    setSearching(true);
    if (searchTimer.current) window.clearTimeout(searchTimer.current);
    searchTimer.current = window.setTimeout(() => {
      listRoutes({ search: query.trim(), limit: 5 })
        .then((page) => setResults(page.items))
        .catch(() => setResults([]))
        .finally(() => setSearching(false));
    }, 350);
    return () => {
      if (searchTimer.current) window.clearTimeout(searchTimer.current);
    };
  }, [query]);

  const build = useCallback(async () => {
    if (!location) {
      onLocate();
      return;
    }
    setLoading(true);
    setError("");
    try {
      const result = await suggestRoute({
        lat: location.lat,
        lng: location.lng,
        radius: radiusKm * 1000,
        duration_min: duration,
        mood,
      });
      setSuggestion(result);
      if (result.stops.length === 0) {
        onToast(result.message || "Мест рядом не нашлось");
      }
    } catch (err) {
      if (isApiError(err) && err.status === 429) {
        setError("Слишком много запросов. Подождите минуту и попробуйте снова.");
      } else {
        setError(err instanceof Error ? err.message : "Не удалось построить маршрут");
      }
    } finally {
      setLoading(false);
    }
  }, [location, radiusKm, duration, mood, onLocate, onToast]);

  function reset() {
    setSuggestion(null);
    setError("");
  }

  const line = useMemo(
    () =>
      suggestion?.geometry.coordinates.map(([lng, lat]) => [lat, lng] as [number, number]) ?? [],
    [suggestion],
  );
  const stops = useMemo(
    () =>
      suggestion?.stops.map((stop) => ({
        lat: stop.lat,
        lng: stop.lng,
        label: String(stop.order).padStart(2, "0"),
        title: stop.name,
        category: stop.category,
      })) ?? [],
    [suggestion],
  );

  function saveAsRoute() {
    if (!suggestion || suggestion.stops.length === 0) return;
    const first = suggestion.stops[0];
    onCreateDraft({
      name: `Прогулка · ${suggestion.city || city || "рядом"} · ${first.name}`,
      description: `Маршрут на ${formatDuration(suggestion.duration)}: ${suggestion.stops
        .map((stop) => stop.name)
        .join(" → ")}.`,
      points: suggestion.stops.map((stop) => ({
        lat: stop.lat,
        lng: stop.lng,
        title: stop.name,
      })),
    });
  }

  return (
    <div className="journal-body">
      <aside className="journal-chapters">
        {[
          { num: "01", view: "map" as const },
          { num: "02", view: "routes" as const },
          { num: "03", view: "create" as const },
          { num: "04", view: "profile" as const },
        ].map((chapter) => (
          <button
            aria-label={`Раздел ${chapter.num}`}
            className={`chapter ${chapter.view === "map" ? "active" : ""}`}
            key={chapter.num}
            onClick={() => onNavigate(chapter.view)}
            type="button"
          >
            <span className="chapter__num">{chapter.num}</span>
            <span className="chapter__line" />
          </button>
        ))}
      </aside>

      <section className="journal-map">
        <div className="journal-map__top">
          <span>Карта · {city || "ваш город"}</span>
          <span>{location ? `${radiusKm} км радиус` : "включите геолокацию"}</span>
        </div>
        <div className="map-frame">
          <RouteMap
            center={center}
            radiusMeters={location ? radiusKm * 1000 : null}
            route={line}
            stops={stops}
            userLocation={location ? [location.lat, location.lng] : null}
            zoom={14}
          />

          <div className="map-search-float">
            <div className="map-search-float__input">
              <Icon name="search" size={15} />
              <input
                aria-label="Поиск маршрута"
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Найти маршрут по названию"
                value={query}
              />
              {query && (
                <button aria-label="Очистить поиск" onClick={() => setQuery("")} type="button">
                  <Icon name="close" size={14} />
                </button>
              )}
            </div>
            {query.trim().length >= 2 && (
              <div className="route-search__results">
                <div className="search-results__heading">
                  <span>{searching ? "Ищем…" : "Результаты"}</span>
                  <strong>{results.length}</strong>
                </div>
                {results.length > 0 ? (
                  results.map((route) => (
                    <button
                      key={route.id}
                      onClick={() => {
                        onOpenRoute(route.id);
                        setQuery("");
                      }}
                      type="button"
                    >
                      <span className="search-result__map"><Icon name="route" size={15} /></span>
                      <span>
                        <strong>{route.name}</strong>
                        <small>
                          <Icon name="locate" size={11} />
                          {route.city || "Россия"} · {formatDuration(route.duration)}
                        </small>
                      </span>
                      <Icon name="arrow" size={15} />
                    </button>
                  ))
                ) : (
                  <div className="search-empty">
                    <Icon name="search" size={16} />
                    <span>
                      <strong>Не найдено</strong>
                      <small>Попробуйте другое название</small>
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>

          <button
            aria-label="Определить моё местоположение"
            className="map-locate"
            disabled={locating}
            onClick={onLocate}
            type="button"
          >
            <Icon name="locate" size={16} />
            <span>{locating ? "Ищем…" : location ? "Моё место" : "Где я?"}</span>
          </button>

          {suggestion && suggestion.stops.length > 0 && (
            <div className="suggestion-card">
              <div className="suggestion-card__head">
                <span className="section-kicker">Маршрут готов</span>
                <button aria-label="Сбросить" onClick={reset} type="button">
                  <Icon name="close" size={14} />
                </button>
              </div>
              <strong>
                {formatDistance(suggestion.distance)} · {formatDuration(suggestion.duration)}
              </strong>
              <ol className="suggestion-card__list">
                {suggestion.stops.map((stop) => (
                  <li key={`${stop.order}-${stop.name}`}>
                    <span>{String(stop.order).padStart(2, "0")}</span>
                    <div>
                      <strong>{stop.name}</strong>
                      <small>
                        {stop.category_label}
                        {stop.address ? ` · ${stop.address}` : ""}
                      </small>
                    </div>
                  </li>
                ))}
              </ol>
              <button className="primary-small" onClick={saveAsRoute} type="button">
                Сохранить как маршрут <Icon name="arrow" size={14} />
              </button>
            </div>
          )}
        </div>
        <div className="journal-map__foot">
          <span>стр. 04 / карта</span>
          <span>
            {city || "Россия"} · {new Date().getFullYear()}
          </span>
        </div>
      </section>

      <aside className="journal-notes">
        <div>
          <div className="journal-notes__kicker">№ 01 / Новая прогулка</div>
          <h2 className="journal-notes__title">
            {user.username}, куда идём <em>сегодня</em>?
          </h2>
          <p className="journal-notes__lede">
            Настрой маршрут — найдём интересное рядом и соберём всё в удобном порядке.
          </p>
        </div>

        <div className="journal-notes__rule" />

        <div className="notes-block">
          <span className="notes-block__label">Настроение</span>
          <div className="notes-list">
            {MOODS.map((item) => (
              <button
                className={mood === item.id ? "active" : ""}
                key={item.id}
                onClick={() => {
                  setMood(item.id);
                  setSuggestion(null);
                }}
                type="button"
              >
                <Icon name={item.icon} size={16} />
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <div className="notes-block">
          <span className="notes-block__label">Сколько времени</span>
          <div className="notes-list">
            {DURATIONS.map((item) => (
              <button
                className={duration === item.minutes ? "active" : ""}
                key={item.minutes}
                onClick={() => {
                  setDuration(item.minutes);
                  setSuggestion(null);
                }}
                type="button"
              >
                <Icon name="clock" size={14} />
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <div className="notes-block">
          <span className="notes-block__label">Радиус поиска</span>
          <div className="radius-readout">
            <strong>{radiusKm} км</strong>
            <span>от вас</span>
          </div>
          <input
            aria-label="Радиус поиска"
            className="radius-slider"
            max={5}
            min={1}
            onChange={(event) => {
              setRadiusKm(Number(event.target.value));
              setSuggestion(null);
            }}
            step={1}
            type="range"
            value={radiusKm}
          />
          <div className="range-labels"><span>1 км</span><span>5 км</span></div>
        </div>

        <div className="notes-summary">
          <div>
            <Icon name="walk" size={14} />
            <strong>{suggestion ? formatDistance(suggestion.distance) : `≈${(duration * 0.08).toFixed(1)}`}</strong>
            {suggestion ? null : <span>км</span>}
          </div>
          <div>
            <Icon name="clock" size={14} />
            <strong>{suggestion ? formatDuration(suggestion.duration) : `${duration} мин`}</strong>
          </div>
          {suggestion && (
            <div>
              <Icon name="landmark" size={14} />
              <strong>{suggestion.stops.length}</strong>
              <span>{pluralize(suggestion.stops.length, ["место", "места", "мест"])}</span>
            </div>
          )}
        </div>

        {error && <p className="inline-message" role="alert">{error}</p>}

        <button
          className={`build-cta ${suggestion ? "is-done" : ""}`}
          disabled={loading}
          onClick={suggestion ? saveAsRoute : build}
          type="button"
        >
          <span className="build-cta__dot" />
          {loading ? "Ищем места…" : suggestion ? "Сохранить маршрут" : "Построить маршрут"}
          <Icon name={suggestion ? "check" : "arrow"} size={16} />
        </button>
        {!location && (
          <button className="build-cta build-cta--ghost" onClick={onLocate} type="button">
            <Icon name="locate" size={15} /> Разрешить геолокацию
          </button>
        )}
        {suggestion && suggestion.stops.length > 0 && (
          <p className="notes-success">
            {suggestion.city ? `${suggestion.city} · ` : ""}
            {suggestion.stops.length}{" "}
            {pluralize(suggestion.stops.length, ["место", "места", "мест"])} ·{" "}
            {formatDistance(suggestion.distance)}
          </p>
        )}
        {suggestion && suggestion.fallback && (
          <p className="notes-warning">
            Маршрут проложен по прямой: сервис пешеходных дорог недоступен.
          </p>
        )}
      </aside>
    </div>
  );
}
