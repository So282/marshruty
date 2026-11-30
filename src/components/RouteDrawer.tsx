import { useCallback, useEffect, useState } from "react";
import {
  createComplaint,
  deleteRoute,
  getRoute,
  likeRoute,
  type RouteDetail,
  type User,
} from "../api";
import { formatDate, formatDistance, formatDuration, formatRating, pluralize } from "../lib/format";
import RouteMap from "../map/RouteMap";
import { Icon } from "./Icons";
import { ReviewsPanel } from "./Reviews";
import { Stars } from "./Stars";

export function RouteDrawer({
  routeId,
  user,
  location,
  onClose,
  onToast,
  onRequireAuth,
  onDeleted,
  onEdit,
}: {
  routeId: number;
  user: User;
  location: { lat: number; lng: number } | null;
  onClose: () => void;
  onToast: (message: string) => void;
  onRequireAuth: () => void;
  onDeleted: () => void;
  onEdit?: (route: RouteDetail) => void;
}) {
  const [route, setRoute] = useState<RouteDetail | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await getRoute(routeId, location ?? undefined);
      setRoute(data);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить маршрут");
    }
  }, [routeId, location?.lat, location?.lng]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [onClose]);

  const canModify = route ? route.author.id === user.id || user.role === "admin" : false;

  async function toggleLike() {
    if (!route) return;
    if (!user) {
      onRequireAuth();
      return;
    }
    try {
      const result = await likeRoute(route.id, route.is_liked);
      setRoute({ ...route, is_liked: result.liked, likes_count: result.likes_count });
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Не удалось поставить лайк");
    }
  }

  async function complain() {
    if (!route) return;
    const description = window.prompt(
      "Опишите проблему с маршрутом",
      "Маршрут требует проверки",
    );
    if (!description?.trim()) return;
    try {
      await createComplaint(route.id, description.trim());
      onToast("Жалоба отправлена на модерацию");
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Не удалось отправить жалобу");
    }
  }

  async function remove() {
    if (!route) return;
    if (!window.confirm(`Удалить маршрут «${route.name}»?`)) return;
    setBusy(true);
    try {
      await deleteRoute(route.id);
      onToast("Маршрут удалён");
      onDeleted();
      onClose();
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Не удалось удалить маршрут");
    } finally {
      setBusy(false);
    }
  }

  const line = route?.geometry.coordinates.map(([lng, lat]) => [lat, lng] as [number, number]) ?? [];
  const stops =
    route?.waypoints.map((point, index) => ({
      lat: point.lat,
      lng: point.lng,
      label: String(index + 1).padStart(2, "0"),
      title: `Точка ${index + 1}`,
    })) ?? [];

  return (
    <div className="drawer-backdrop" onMouseDown={onClose} role="presentation">
      <aside
        aria-label={route?.name ?? "Маршрут"}
        aria-modal="true"
        className="route-drawer"
        onMouseDown={(event) => event.stopPropagation()}
        role="dialog"
      >
        <header className="route-drawer__top">
          <span className="section-kicker">№ 02 / Маршрут</span>
          <button aria-label="Закрыть" className="drawer-close" onClick={onClose} type="button">
            <Icon name="close" size={18} />
          </button>
        </header>

        {error && <p className="inline-message">{error}</p>}
        {!route && !error && <p className="table-empty">Загружаем маршрут…</p>}

        {route && (
          <div className="route-drawer__scroll">
            <div className="route-drawer__map">
              <RouteMap
                center={[route.waypoints[0]?.lat ?? 55.75, route.waypoints[0]?.lng ?? 37.61]}
                fitToContent
                interactive={false}
                route={line}
                showZoomControl={false}
                stops={stops}
              />
            </div>

            <div className="route-drawer__headline">
              <span className="route-city"><Icon name="locate" size={11} />{route.city || "Россия"}</span>
              <h2>{route.name}</h2>
              <p>{route.summary || route.description}</p>
              {route.why && (
                <div className="story-block">
                  <span className="detail-caption">Почему советуем</span>
                  <p>{route.why}</p>
                </div>
              )}
              {(route.pros.length > 0 || route.cons.length > 0) && (
                <div className="pros-cons">
                  <div className="pros-cons__col">
                    <span className="detail-caption">Плюсы</span>
                    <ul className="pros-cons__list is-pro">
                      {route.pros.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="pros-cons__col">
                    <span className="detail-caption">Минусы</span>
                    <ul className="pros-cons__list is-con">
                      {route.cons.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
              <div className="route-drawer__facts">
                <span><strong>{formatDistance(route.distance)}</strong><small>длина</small></span>
                <span><strong>{formatDuration(route.duration)}</strong><small>в пути</small></span>
                <span><strong>{route.views_count}</strong><small>просмотров</small></span>
                <span><strong>{route.waypoints.length}</strong><small>{pluralize(route.waypoints.length, ["точка", "точки", "точек"])}</small></span>
              </div>
              {route.rating_avg > 0 && (
                <div className="route-drawer__rating">
                  <Stars value={route.rating_avg} size={16} />
                  <strong>{formatRating(route.rating_avg)}</strong>
                  <span>{pluralize(route.reviews_count, ["отзыв", "отзыва", "отзывов"])}</span>
                </div>
              )}
            </div>

            <div className="route-drawer__actions">
              <button
                className={`like-button ${route.is_liked ? "is-liked" : ""}`}
                onClick={toggleLike}
                type="button"
              >
                <Icon name="heart" size={15} />
                {route.is_liked ? "В избранном" : "Нравится"} · {route.likes_count}
              </button>
              {canModify ? (
                <>
                  {onEdit && (
                    <button onClick={() => onEdit(route)} type="button">
                      <Icon name="edit" size={14} /> Редактировать
                    </button>
                  )}
                  <button className="danger" disabled={busy} onClick={remove} type="button">
                    <Icon name="trash" size={14} /> Удалить
                  </button>
                </>
              ) : (
                <button onClick={complain} type="button">
                  <Icon name="flag" size={13} /> Пожаловаться
                </button>
              )}
            </div>

            <div className="route-drawer__author">
              <span className="review__avatar">{route.author.username.slice(0, 2).toUpperCase()}</span>
              <span>
                <small>Автор маршрута</small>
                <strong>{route.author.username}</strong>
              </span>
              <small>{formatDate(route.created_at)}</small>
            </div>

            {route.tags.length > 0 && (
              <div className="route-drawer__tags">
                {route.tags.map((tag) => (
                  <span key={tag.id} style={{ borderColor: tag.color }}>{tag.name}</span>
                ))}
              </div>
            )}

            <ReviewsPanel
              canModerate={user.role === "admin" || user.role === "manager"}
              onRequireAuth={onRequireAuth}
              onToast={onToast}
              routeId={route.id}
              user={user}
            />
          </div>
        )}
      </aside>
    </div>
  );
}
