import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  isApiError,
  listRoutes,
  reverseGeocode,
  searchCities,
  suggestRoute,
  type GeoPlace,
  type PlaceDetail,
  type Route,
  type SuggestResponse,
  type User,
} from "../api";
import { Icon } from "../components/Icons";
import { PlacePanel } from "../components/PlacePanel";
import { Stars } from "../components/Stars";
import { formatDistance, formatDuration, formatRating, pluralize } from "../lib/format";
import RouteMap from "../map/RouteMap";

export type DraftRoute = {
  name: string;
  description: string;
  points: { lat: number; lng: number; title?: string }[];
};

type Mood = "calm" | "explore" | "food" | "nature";
type StartPoint = { lat: number; lng: number; label: string };

const MOODS: {
  id: Mood;
  label: string;
  icon: "park" | "landmark" | "coffee" | "compass";
  hint: string;
}[] = [
  { id: "calm", label: "Спокойно", icon: "park", hint: "парки и тихие места + кафе" },
  { id: "explore", label: "Познавательно", icon: "landmark", hint: "музеи и история + кафе" },
  { id: "food", label: "Вкусно", icon: "coffee", hint: "кафе и красивая прогулка между ними" },
  { id: "nature", label: "На природу", icon: "compass", hint: "зелень и виды + перекус" },
];

const DURATIONS = [
  { minutes: 30, label: "30 мин" },
  { minutes: 60, label: "60 мин" },
  { minutes: 90, label: "1,5 часа" },
  { minutes: 120, label: "2+ часа" },
];

const DEFAULT_CENTER: [number, number] = [55.7558, 37.6173];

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
  const [picked, setPicked] = useState<StartPoint | null>(null);
  const [focus, setFocus] = useState<[number, number] | null>(null);
  const [placeId, setPlaceId] = useState<number | null>(null);

  const [query, setQuery] = useState("");
  const [geoResults, setGeoResults] = useState<GeoPlace[]>([]);
  const [routeResults, setRouteResults] = useState<Route[]>([]);
  const [searching, setSearching] = useState(false);
  const searchTimer = useRef<number | null>(null);

  const start = picked ?? location;
  const center: [number, number] = start ? [start.lat, start.lng] : DEFAULT_CENTER;

  // --- search: places (geocoder) + routes --------------------------------
  useEffect(() => {
    const term = query.trim();
    if (term.length < 2) {
      setGeoResults([]);
      setRouteResults([]);
      setSearching(false);
      return;
    }
    setSearching(true);
    if (searchTimer.current) window.clearTimeout(searchTimer.current);
    searchTimer.current = window.setTimeout(() => {
      Promise.all([
        searchCities(term).catch(() => ({ items: [] as GeoPlace[] })),
        listRoutes({ search: term, limit: 4 }).catch(() => ({ items: [] as Route[] })),
      ])
        .then(([places, routes]) => {
          setGeoResults(places.items);
          setRouteResults(routes.items);
        })
        .finally(() => setSearching(false));
    }, 400);
    return () => {
      if (searchTimer.current) window.clearTimeout(searchTimer.current);
    };
  }, [query]);

  const pickFromMap = useCallback(
    async (lat: number, lng: number) => {
      setPicked({ lat, lng, label: "Точка на карте" });
      setSuggestion(null);
      setError("");
      try {
        const place = await reverseGeocode(lat, lng);
        if (place && place.display_name) {
          setPicked((current) =>
            current && Math.abs(current.lat - lat) < 1e-9 && Math.abs(current.lng - lng) < 1e-9
              ? { ...current, label: place.display_name }
              : current,
          );
        }
      } catch {
        /* label is a nice-to-have */
      }
    },
    [],
  );

  function chooseGeoPlace(place: GeoPlace) {
    setPicked({ lat: place.lat, lng: place.lng, label: place.display_name || place.city });
    setFocus([place.lat, place.lng]);
    setSuggestion(null);
    setQuery("");
    setGeoResults([]);
    setRouteResults([]);
  }

  function useMyLocation() {
    setPicked(null);
    setSuggestion(null);
    if (location) setFocus([location.lat, location.lng]);
    onLocate();
  }

  const build = useCallback(async () => {
    if (!start) {
      onLocate();
      return;
    }
    setLoading(true);
    setError("");
    try {
      const result = await suggestRoute({
        lat: start.lat,
        lng: start.lng,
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
  }, [start, radiusKm, duration, mood, onLocate, onToast]);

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

  function openStop(index: number) {
    const stop = suggestion?.stops[index];
    if (!stop) return;
    setFocus([stop.lat, stop.lng]);
    if (stop.place_id) setPlaceId(stop.place_id);
  }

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

  function usePlaceAsStart(place: PlaceDetail) {
    setPicked({ lat: place.lat, lng: place.lng, label: place.name });
    setFocus([place.lat, place.lng]);
    setPlaceId(null);
    setSuggestion(null);
    onToast(`Старт маршрута: ${place.name}`);
  }

  const hasSearch = query.trim().length >= 2;
  const searchEmpty = hasSearch && !searching && geoResults.length === 0 && routeResults.length === 0;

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
          <span>{start ? `${radiusKm} км радиус` : "выберите точку на карте"}</span>
        </div>
        <div className="map-frame">
          <RouteMap
            center={center}
            focus={focus}
            onMapClick={(lat, lng) => void pickFromMap(lat, lng)}
            onStopClick={(stop) => {
              setFocus([stop.lat, stop.lng]);
              const index = stops.findIndex((item) => item.label === stop.label);
              if (index >= 0) openStop(index);
            }}
            radiusMeters={start ? radiusKm * 1000 : null}
            route={line}
            selectedPoint={picked ? [picked.lat, picked.lng] : null}
            stops={stops}
            userLocation={location ? [location.lat, location.lng] : null}
            zoom={14}
          />

          <div className="map-search-float">
            <div className="map-search-float__input">
              <Icon name="search" size={15} />
              <input
                aria-label="Найти место или маршрут"
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Найти место, адрес или маршрут"
                value={query}
              />
              {query && (
                <button aria-label="Очистить поиск" onClick={() => setQuery("")} type="button">
                  <Icon name="close" size={14} />
                </button>
              )}
            </div>
            {hasSearch && (
              <div className="route-search__results">
                <div className="search-results__heading">
                  <span>{searching ? "Ищем…" : "Откуда начать маршрут"}</span>
                  <strong>{geoResults.length + routeResults.length}</strong>
                </div>
                {geoResults.map((place) => (
                  <button key={`${place.lat}-${place.lng}`} onClick={() => chooseGeoPlace(place)} type="button">
                    <span className="search-result__map search-result__map--place">
                      <Icon name="locate" size={15} />
                    </span>
                    <span>
                      <strong>{place.display_name || place.city}</strong>
                      <small>
                        <Icon name="locate" size={11} />
                        {[place.city, place.region].filter(Boolean).join(", ") || "место"}
                      </small>
                    </span>
                    <Icon name="arrow" size={15} />
                  </button>
                ))}
                {routeResults.map((route) => (
                  <button
                    key={`route-${route.id}`}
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
                ))}
                {searchEmpty && (
                  <div className="search-empty">
                    <Icon name="search" size={16} />
                    <span>
                      <strong>Не найдено</strong>
                      <small>Попробуйте адрес, район или название</small>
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
            onClick={useMyLocation}
            type="button"
          >
            <Icon name="locate" size={16} />
            <span>{locating ? "Ищем…" : location ? "Моё место" : "Где я?"}</span>
          </button>

          {picked && (
            <div className="map-start-chip">
              <span>
                Старт: <strong>{picked.label}</strong>
              </span>
              <button aria-label="Вернуться к моему местоположению" onClick={useMyLocation} type="button">
                <Icon name="close" size={13} />
              </button>
            </div>
          )}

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
              {suggestion.summary && (
                <p className="suggestion-card__summary">{suggestion.summary}</p>
              )}
              {suggestion.why && <p className="suggestion-card__why">{suggestion.why}</p>}
              {(suggestion.pros.length > 0 || suggestion.cons.length > 0) && (
                <ul className="card-story">
                  {suggestion.pros.slice(0, 3).map((item) => (
                    <li className="is-pro" key={item}>{item}</li>
                  ))}
                  {suggestion.cons.slice(0, 2).map((item) => (
                    <li className="is-con" key={item}>{item}</li>
                  ))}
                </ul>
              )}
              <ol className="suggestion-card__list">
                {suggestion.stops.map((stop, index) => (
                  <li key={`${stop.order}-${stop.name}`}>
                    <button
                      className="suggestion-stop"
                      onClick={() => openStop(index)}
                      title="Показать на карте и открыть отзывы"
                      type="button"
                    >
                      <span>{String(stop.order).padStart(2, "0")}</span>
                      <div>
                        <strong>{stop.name}</strong>
                        <small>
                          {stop.category_label}
                          {stop.address ? ` · ${stop.address}` : ""}
                        </small>
                        {stop.reviews_count > 0 && (
                          <small className="suggestion-stop__rating">
                            <Stars value={stop.rating_avg} size={11} />
                            {formatRating(stop.rating_avg)} ·{" "}
                            {pluralize(stop.reviews_count, ["отзыв", "отзыва", "отзывов"])}
                          </small>
                        )}
                      </div>
                      <Icon name="eye" size={14} />
                    </button>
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
          <span className="notes-block__label">Откуда начнём</span>
          <div className="start-point">
            <strong>{picked ? picked.label : location ? "Моё местоположение" : "Точка не выбрана"}</strong>
            <small>
              {picked
                ? "выбранная точка на карте"
                : location
                  ? "геолокация включена"
                  : "нажмите на карту или найдите место"}
            </small>
          </div>
          <div className="start-point__actions">
            <button onClick={useMyLocation} type="button">
              <Icon name="locate" size={13} /> Моё место
            </button>
            <button onClick={() => onToast("Нажмите на карту или найдите место в поиске")} type="button">
              <Icon name="map" size={13} /> Точка на карте
            </button>
          </div>
        </div>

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
          <p className="notes-hint">{MOODS.find((item) => item.id === mood)?.hint}</p>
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
            <span>от старта</span>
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
        {!start && (
          <button className="build-cta build-cta--ghost" onClick={useMyLocation} type="button">
            <Icon name="locate" size={15} /> Определить местоположение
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
        {suggestion && suggestion.message && (
          <p className="notes-warning">{suggestion.message}</p>
        )}
        {suggestion && suggestion.fallback && (
          <p className="notes-warning">
            Маршрут проложен по прямой: сервис пешеходных дорог недоступен.
          </p>
        )}
      </aside>

      {placeId !== null && (
        <PlacePanel
          onClose={() => setPlaceId(null)}
          onRequireAuth={() => onToast("Войдите, чтобы оставить отзыв")}
          onToast={onToast}
          onUseAsStart={usePlaceAsStart}
          placeId={placeId}
          user={user}
        />
      )}
    </div>
  );
}
