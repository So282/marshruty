import { useCallback, useEffect, useState } from "react";
import {
  createPlaceReview,
  deletePlaceReview,
  getPlace,
  listPlaceReviews,
  updatePlaceReview,
  type PlaceDetail,
  type PlaceReviewPage,
  type User,
} from "../api";
import { formatDate, formatRating, initials, pluralize } from "../lib/format";
import { Icon } from "./Icons";
import { Stars, StarsInput } from "./Stars";

/** Card for a place on the map: details, rating and reviews. */
export function PlacePanel({
  placeId,
  user,
  onClose,
  onToast,
  onRequireAuth,
  onUseAsStart,
}: {
  placeId: number;
  user: User | null;
  onClose: () => void;
  onToast: (message: string) => void;
  onRequireAuth: () => void;
  onUseAsStart: (place: PlaceDetail) => void;
}) {
  const [place, setPlace] = useState<PlaceDetail | null>(null);
  const [reviews, setReviews] = useState<PlaceReviewPage | null>(null);
  const [error, setError] = useState("");
  const [rating, setRating] = useState(5);
  const [text, setText] = useState("");
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [detail, page] = await Promise.all([
        getPlace(placeId),
        listPlaceReviews(placeId, 1, 30),
      ]);
      setPlace(detail);
      setReviews(page);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить место");
    }
  }, [placeId]);

  useEffect(() => {
    setPlace(null);
    setReviews(null);
    setEditing(false);
    setText("");
    setRating(5);
    void load();
  }, [placeId, load]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const myReview = reviews?.my_review ?? null;

  async function submitReview() {
    if (!user) {
      onRequireAuth();
      return;
    }
    if (!rating) {
      onToast("Поставьте оценку от 1 до 5");
      return;
    }
    setBusy(true);
    try {
      if (myReview) {
        await updatePlaceReview(myReview.id, { rating, text });
        onToast("Отзыв обновлён");
        setEditing(false);
      } else {
        await createPlaceReview(placeId, rating, text);
        onToast("Спасибо за отзыв!");
      }
      setText("");
      await load();
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Не удалось сохранить отзыв");
    } finally {
      setBusy(false);
    }
  }

  async function removeReview(id: number) {
    if (!window.confirm("Удалить отзыв?")) return;
    setBusy(true);
    try {
      await deletePlaceReview(id);
      onToast("Отзыв удалён");
      await load();
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Не удалось удалить отзыв");
    } finally {
      setBusy(false);
    }
  }

  const summary = reviews?.summary;

  return (
    <aside aria-label={place?.name ?? "Место"} aria-modal="true" className="place-panel" role="dialog">
      <header className="place-panel__top">
        <span className="section-kicker">Место на карте</span>
        <button aria-label="Закрыть" className="drawer-close" onClick={onClose} type="button">
          <Icon name="close" size={16} />
        </button>
      </header>

      {error && <p className="inline-message">{error}</p>}
      {!place && !error && <p className="place-panel__empty">Загружаем место…</p>}

      {place && (
        <div className="place-panel__scroll">
          <div className="place-panel__headline">
            <span className="place-badge">{place.category_label}</span>
            <h3>{place.name}</h3>
            {place.address && <p className="place-panel__address">{place.address}</p>}
            {place.city && <small className="place-panel__city">{place.city}</small>}
            {place.price_hint && (
              <p className="place-panel__price">
                <Icon name="coffee" size={13} /> Средний чек: <strong>{place.price_hint}</strong>
              </p>
            )}
          </div>

          {place.summary && <p className="place-panel__summary">{place.summary}</p>}
          {place.why && <p className="place-panel__why">{place.why}</p>}
          {(place.pros.length > 0 || place.cons.length > 0) && (
            <div className="pros-cons pros-cons--place">
              <div className="pros-cons__col">
                <span className="detail-caption">Плюсы</span>
                <ul className="pros-cons__list is-pro">
                  {place.pros.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
              <div className="pros-cons__col">
                <span className="detail-caption">Минусы</span>
                <ul className="pros-cons__list is-con">
                  {place.cons.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          {summary && summary.count > 0 ? (
            <div className="place-panel__rating">
              <Stars value={summary.average} size={16} />
              <strong>{formatRating(summary.average)}</strong>
              <span>{pluralize(summary.count, ["оценка", "оценки", "оценок"])}</span>
            </div>
          ) : (
            <p className="place-panel__empty">Пока без оценок — оцените первым.</p>
          )}

          <button className="primary-small place-panel__start" onClick={() => onUseAsStart(place)} type="button">
            <Icon name="locate" size={14} /> Построить маршрут отсюда
          </button>

          <section className="place-reviews">
            <div className="place-reviews__head">
              <span className="notes-block__label">Отзывы</span>
              {reviews && reviews.total > 0 && <small>{reviews.total}</small>}
            </div>

            {reviews && reviews.items.length === 0 && (
              <p className="place-panel__empty">Отзывов пока нет.</p>
            )}

            <div className="place-reviews__list">
              {reviews?.items.map((review) => (
                <article className="place-review" key={review.id}>
                  <span className="review__avatar">{initials(review.user.username)}</span>
                  <div>
                    <div className="place-review__meta">
                      <strong>{review.user.username}</strong>
                      <Stars value={review.rating} size={12} />
                      <span>{formatDate(review.created_at)}</span>
                      {review.is_mine && <em>ваш</em>}
                      {review.is_hidden && <em className="is-hidden">скрыт</em>}
                    </div>
                    {review.text && <p>{review.text}</p>}
                    {(review.is_mine || user?.role === "admin" || user?.role === "manager") && (
                      <div className="review__actions">
                        {review.is_mine && (
                          <button
                            onClick={() => {
                              setRating(review.rating);
                              setText(review.text);
                              setEditing(true);
                            }}
                            type="button"
                          >
                            <Icon name="edit" size={12} /> Изменить
                          </button>
                        )}
                        <button onClick={() => void removeReview(review.id)} type="button">
                          <Icon name="trash" size={12} /> Удалить
                        </button>
                      </div>
                    )}
                  </div>
                </article>
              ))}
            </div>

            {user && (!myReview || editing) && (
              <form
                className="place-review-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  void submitReview();
                }}
              >
                <StarsInput onChange={setRating} value={rating} />
                <textarea
                  className="review-form__text"
                  maxLength={2000}
                  onChange={(event) => setText(event.target.value)}
                  placeholder="Как вам это место?"
                  rows={2}
                  value={text}
                />
                <div className="review-form__foot">
                  <span>{text.length} / 2000</span>
                  <button className="primary-small" disabled={busy} type="submit">
                    {busy ? "Сохраняем…" : myReview ? "Обновить" : "Оставить отзыв"}
                  </button>
                </div>
              </form>
            )}
            {!user && (
              <button className="reviews__login" onClick={onRequireAuth} type="button">
                Войдите, чтобы оставить отзыв <Icon name="arrow" size={13} />
              </button>
            )}
          </section>
        </div>
      )}
    </aside>
  );
}
