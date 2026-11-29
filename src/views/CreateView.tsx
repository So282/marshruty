import { useCallback, useEffect, useMemo, useState } from "react";
import {
  buildRoute,
  createRoute,
  listTags,
  updateRoute,
  type LineString,
  type RouteDetail,
  type Tag,
  type User,
} from "../api";
import { Icon } from "../components/Icons";
import { formatDistance, formatDuration, pluralize } from "../lib/format";
import RouteMap from "../map/RouteMap";
import type { DraftRoute } from "./MapView";

type Point = { lat: number; lng: number; title?: string };

export function CreateView({
  user,
  location,
  city,
  draft,
  editRoute,
  onPublished,
  onClearDraft,
  onClearEdit,
  onToast,
  onRequireLocation,
}: {
  user: User;
  location: { lat: number; lng: number } | null;
  city: string;
  draft: DraftRoute | null;
  editRoute: RouteDetail | null;
  onPublished: (routeId: number) => void;
  onClearDraft: () => void;
  onClearEdit: () => void;
  onToast: (message: string) => void;
  onRequireLocation: () => void;
}) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [points, setPoints] = useState<Point[]>([]);
  const [tags, setTags] = useState<Tag[]>([]);
  const [selectedTags, setSelectedTags] = useState<number[]>([]);
  const [preview, setPreview] = useState<{ geometry: LineString; distance: number; duration: number } | null>(null);
  const [building, setBuilding] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState("");
  const [previewError, setPreviewError] = useState("");

  useEffect(() => {
    listTags().then(setTags).catch(() => setTags([]));
  }, []);

  useEffect(() => {
    if (!draft) return;
    setName(draft.name.slice(0, 120));
    setDescription(draft.description.slice(0, 5000));
    setPoints(draft.points);
    setSelectedTags([]);
    onClearDraft();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft]);

  useEffect(() => {
    if (!editRoute) return;
    setName(editRoute.name.slice(0, 120));
    setDescription(editRoute.description.slice(0, 5000));
    setPoints(
      editRoute.waypoints.map((point, index) => ({
        lat: point.lat,
        lng: point.lng,
        title: `Точка ${index + 1}`,
      })),
    );
    setSelectedTags(editRoute.tags.map((tag) => tag.id));
    setError("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editRoute]);

  const center: [number, number] = points.length > 0
    ? [points[0].lat, points[0].lng]
    : location
      ? [location.lat, location.lng]
      : [55.7558, 37.6173];

  const buildPreview = useCallback(async (list: Point[]) => {
    if (list.length < 2) {
      setPreview(null);
      setPreviewError("");
      return;
    }
    setBuilding(true);
    try {
      const result = await buildRoute(list.map(({ lat, lng }) => ({ lat, lng })));
      setPreview(result);
      setPreviewError("");
    } catch (err) {
      setPreview(null);
      setPreviewError(err instanceof Error ? err.message : "Не удалось построить маршрут");
    } finally {
      setBuilding(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void buildPreview(points), 500);
    return () => window.clearTimeout(timer);
  }, [points, buildPreview]);

  function addPoint(point: Point) {
    if (points.length >= 25) {
      onToast("Максимум 25 точек в маршруте");
      return;
    }
    setPoints((current) => [...current, point]);
  }

  function move(index: number, direction: -1 | 1) {
    setPoints((current) => {
      const next = [...current];
      const target = index + direction;
      if (target < 0 || target >= next.length) return current;
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }

  const line = useMemo(
    () => preview?.geometry.coordinates.map(([lng, lat]) => [lat, lng] as [number, number]) ?? [],
    [preview],
  );
  const stops = useMemo(
    () =>
      points.map((point, index) => ({
        lat: point.lat,
        lng: point.lng,
        label: String(index + 1).padStart(2, "0"),
        title: point.title || `Точка ${index + 1}`,
      })),
    [points],
  );

  async function publish() {
    setError("");
    const trimmedName = name.trim();
    if (trimmedName.length < 3) {
      setError("Название маршрута должно быть не короче 3 символов");
      return;
    }
    if (points.length < 2) {
      setError("Добавьте минимум две точки на карте");
      return;
    }
    setPublishing(true);
    try {
      const payload = {
        name: trimmedName,
        description: description.trim(),
        waypoints: points.map(({ lat, lng }) => ({ lat, lng })),
        tag_ids: selectedTags,
      };
      const saved = editRoute
        ? await updateRoute(editRoute.id, payload)
        : await createRoute(payload);
      onToast(editRoute ? "Маршрут обновлён" : "Маршрут опубликован");
      setName("");
      setDescription("");
      setPoints([]);
      setPreview(null);
      setSelectedTags([]);
      onClearEdit();
      onPublished(saved.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось опубликовать маршрут");
    } finally {
      setPublishing(false);
    }
  }

  return (
    <section className="workspace">
      <div className="workspace-title">
        <div>
          <span className="section-kicker">
            № 04 / {editRoute ? "Редактирование" : "Новый маршрут"}
          </span>
          <h1>{editRoute ? "Измените маршрут" : "Соберите свою прогулку"}</h1>
          <p>Нажимайте на карту, чтобы добавить точки. Порядок точек — порядок прогулки.</p>
        </div>
        <button className="primary-small" disabled={publishing} onClick={publish} type="button">
          {publishing ? "Сохраняем…" : editRoute ? "Сохранить изменения" : "Опубликовать"}
        </button>
      </div>

      {error && <p className="inline-message" role="alert">{error}</p>}

      <div className="create-layout">
        <form
          className="route-form"
          onSubmit={(event) => {
            event.preventDefault();
            void publish();
          }}
        >
          <label>
            <span>Название</span>
            <input
              maxLength={120}
              onChange={(event) => setName(event.target.value)}
              placeholder="Например: Дворы и сады Литейной части"
              value={name}
            />
          </label>
          <label>
            <span>Описание</span>
            <textarea
              maxLength={5000}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="Почему этот путь стоит пройти? Что встретится по дороге?"
              rows={4}
              value={description}
            />
            <small className="field-hint">{description.length} / 5000</small>
          </label>
          <fieldset>
            <legend>Теги</legend>
            <div className="select-tags">
              {tags.map((tag) => (
                <button
                  className={selectedTags.includes(tag.id) ? "active" : ""}
                  key={tag.id}
                  onClick={() =>
                    setSelectedTags((current) =>
                      current.includes(tag.id)
                        ? current.filter((id) => id !== tag.id)
                        : [...current, tag.id],
                    )
                  }
                  type="button"
                >
                  {tag.name}
                </button>
              ))}
              {tags.length === 0 && <small className="field-hint">Теги загрузятся с сервера</small>}
            </div>
          </fieldset>

          <div className="points-heading">
            <span>Точки маршрута</span>
            <small>{points.length} / 25</small>
          </div>
          <div className="route-points">
            {points.length === 0 && (
              <p className="field-hint">
                {location
                  ? "Нажмите на карту, чтобы поставить первую точку."
                  : "Включите геолокацию или нажмите на карту вручную."}
              </p>
            )}
            {points.map((point, index) => (
              <div key={`${point.lat}-${point.lng}-${index}`}>
                <span>{String(index + 1).padStart(2, "0")}</span>
                <div className="route-point__body">
                  <input
                    aria-label={`Название точки ${index + 1}`}
                    onChange={(event) =>
                      setPoints((current) =>
                        current.map((item, i) =>
                          i === index ? { ...item, title: event.target.value } : item,
                        ),
                      )
                    }
                    placeholder="Название места"
                    value={point.title ?? ""}
                  />
                  <small>
                    {point.lat.toFixed(5)}, {point.lng.toFixed(5)}
                  </small>
                </div>
                <div className="route-point__actions">
                  <button
                    aria-label="Выше"
                    disabled={index === 0}
                    onClick={() => move(index, -1)}
                    type="button"
                  >
                    ↑
                  </button>
                  <button
                    aria-label="Ниже"
                    disabled={index === points.length - 1}
                    onClick={() => move(index, 1)}
                    type="button"
                  >
                    ↓
                  </button>
                  <button
                    aria-label="Удалить точку"
                    onClick={() => setPoints(points.filter((_, i) => i !== index))}
                    type="button"
                  >
                    ×
                  </button>
                </div>
              </div>
            ))}
          </div>

          <button
            className="add-point"
            onClick={() => {
              if (location) addPoint({ lat: location.lat, lng: location.lng, title: "Старт" });
              else onRequireLocation();
            }}
            type="button"
          >
            <Icon name="locate" size={16} /> Добавить моё местоположение
          </button>

          {previewError && <p className="inline-message">{previewError}</p>}
          {preview && (
            <div className="route-preview">
              <div>
                <span>Длина</span>
                <strong>{formatDistance(preview.distance)}</strong>
              </div>
              <div>
                <span>В пути</span>
                <strong>{formatDuration(preview.duration)}</strong>
              </div>
              <div>
                <span>Точек</span>
                <strong>{points.length}</strong>
              </div>
            </div>
          )}
          {building && <p className="field-hint">Прокладываем маршрут…</p>}
        </form>

        <div className="create-map">
          <RouteMap
            center={center}
            onMapClick={(lat, lng) => addPoint({ lat, lng })}
            radiusMeters={null}
            route={line}
            stops={stops}
            userLocation={location ? [location.lat, location.lng] : null}
          />
          <div className="create-map__note">
            <Icon name="locate" size={18} />
            <span>
              <strong>{pluralize(points.length, ["точка", "точки", "точек"])}</strong>
              Нажимайте на карту — точки добавятся по порядку
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
