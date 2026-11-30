import type { Route } from "../api";
import { formatDate, formatDistance, formatDuration, formatRating, pluralize } from "../lib/format";
import { Icon } from "./Icons";
import { RouteThumb } from "./RouteThumb";
import { Stars } from "./Stars";

const ACCENTS = ["green", "blue", "terra", "sand"] as const;

export function RouteCard({
  route,
  index = 0,
  onOpen,
  onLike,
}: {
  route: Route;
  index?: number;
  onOpen: () => void;
  onLike: () => void;
}) {
  const accent = ACCENTS[index % ACCENTS.length];
  return (
    <article className="route-card">
      <button className="route-card__preview" onClick={onOpen} type="button" aria-label={`Открыть ${route.name}`}>
        <RouteThumb accent={accent} geometry={route.geometry} />
        <span className="route-card__distance">{formatDistance(route.distance)}</span>
      </button>
      <div className="route-card__body">
        <div className="route-card__tags">
          {route.tags.slice(0, 4).map((tag) => (
            <span key={tag.id}>{tag.name}</span>
          ))}
        </div>
        <span className="route-city">
          <Icon name="locate" size={11} />
          {route.city || "Россия"}
        </span>
        <h2>
          <button onClick={onOpen} type="button">{route.name}</button>
        </h2>
        <p>{route.summary || route.description || "Маршрут для прогулки по городу."}</p>
        {(route.pros.length > 0 || route.cons.length > 0) && (
          <ul className="card-story">
            {route.pros.slice(0, 2).map((item) => (
              <li className="is-pro" key={item}>{item}</li>
            ))}
            {route.cons.slice(0, 1).map((item) => (
              <li className="is-con" key={item}>{item}</li>
            ))}
          </ul>
        )}
        <div className="route-meta">
          <span><Icon name="walk" size={14} />{formatDistance(route.distance)}</span>
          <span><Icon name="clock" size={14} />{formatDuration(route.duration)}</span>
          <span><Icon name="eye" size={14} />{route.views_count}</span>
        </div>
        {route.rating_avg > 0 ? (
          <div className="route-card__rating">
            <Stars value={route.rating_avg} size={13} />
            <strong>{formatRating(route.rating_avg)}</strong>
            <span>{pluralize(route.reviews_count, ["отзыв", "отзыва", "отзывов"])}</span>
          </div>
        ) : (
          <div className="route-card__rating is-empty">
            <span>Отзывов пока нет — оцените первым</span>
          </div>
        )}
        <div className="route-card__footer">
          <button
            className={`like-button ${route.is_liked ? "is-liked" : ""}`}
            onClick={onLike}
            type="button"
            aria-pressed={route.is_liked}
          >
            <Icon name="heart" size={15} /> {route.likes_count}
          </button>
          <span className="route-card__date">{formatDate(route.created_at)}</span>
          <button className="card-arrow" onClick={onOpen} type="button" aria-label="Подробнее">
            <Icon name="arrow" size={16} />
          </button>
        </div>
      </div>
    </article>
  );
}
