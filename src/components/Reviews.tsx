import { useCallback, useEffect, useState } from "react";
import {
  createReview,
  deleteReview,
  isApiError,
  listReviews,
  updateReview,
  type Review,
  type ReviewPage,
  type User,
} from "../api";
import { formatDate, formatRating, initials, pluralize } from "../lib/format";
import { Icon } from "./Icons";
import { Stars, StarsInput } from "./Stars";

type Props = {
  routeId: number;
  user: User | null;
  canModerate: boolean;
  onRequireAuth: () => void;
  onToast: (message: string) => void;
};

export function ReviewsPanel({ routeId, user, canModerate, onRequireAuth, onToast }: Props) {
  const [data, setData] = useState<ReviewPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [sort, setSort] = useState<"new" | "rating">("new");
  const [rating, setRating] = useState(5);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const page = await listReviews(routeId, 1, 50, sort);
      setData(page);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить отзывы");
    } finally {
      setLoading(false);
    }
  }, [routeId, sort]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    setEditing(false);
    setRating(5);
    setText("");
  }, [routeId]);

  const summary = data?.summary;
  const myReview = data?.my_review ?? null;

  async function submit() {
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
        await updateReview(myReview.id, { rating, text });
        onToast("Отзыв обновлён");
        setEditing(false);
      } else {
        await createReview(routeId, rating, text);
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

  async function remove(review: Review) {
    if (!window.confirm("Удалить отзыв?")) return;
    setBusy(true);
    try {
      await deleteReview(review.id);
      onToast("Отзыв удалён");
      await load();
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Не удалось удалить отзыв");
    } finally {
      setBusy(false);
    }
  }

  function startEditing(review: Review) {
    setRating(review.rating);
    setText(review.text);
    setEditing(true);
  }

  const showForm = user && (!myReview || editing);

  return (
    <section className="reviews">
      <header className="reviews__head">
        <div>
          <span className="section-kicker">Отзывы</span>
          <h3 className="reviews__title">
            {summary && summary.count > 0 ? (
              <>
                {formatRating(summary.average)}
                <span className="reviews__of">из 5</span>
                <span className="reviews__count">
                  · {pluralize(summary.count, ["оценка", "оценки", "оценок"])}
                </span>
              </>
            ) : (
              "Пока нет отзывов"
            )}
          </h3>
        </div>
        <div className="reviews__sort">
          <button className={sort === "new" ? "active" : ""} onClick={() => setSort("new")} type="button">
            Новые
          </button>
          <button className={sort === "rating" ? "active" : ""} onClick={() => setSort("rating")} type="button">
            По оценке
          </button>
        </div>
      </header>

      {summary && summary.count > 0 && (
        <div className="reviews__summary">
          <Stars value={summary.average} size={18} />
          <div className="reviews__distribution">
            {[5, 4, 3, 2, 1].map((star) => {
              const count = summary.distribution?.[String(star)] ?? 0;
              const percent = summary.count ? Math.round((count / summary.count) * 100) : 0;
              return (
                <div className="reviews__bar" key={star}>
                  <span>{star}</span>
                  <div><i style={{ width: `${percent}%` }} /></div>
                  <strong>{count}</strong>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {loading && <p className="reviews__empty">Загружаем отзывы…</p>}
      {!loading && error && <p className="reviews__empty">{error}</p>}
      {!loading && !error && data && data.items.length === 0 && (
        <p className="reviews__empty">Этот маршрут ещё никто не оценил. Будьте первым.</p>
      )}

      <div className="reviews__list">
        {data?.items.map((review) => (
          <article className="review" key={review.id}>
            <div className="review__avatar">{initials(review.user.username)}</div>
            <div className="review__body">
              <div className="review__meta">
                <strong>{review.user.username}</strong>
                <Stars value={review.rating} size={13} />
                <span>{formatDate(review.created_at)}</span>
                {review.is_mine && <em>ваш отзыв</em>}
              </div>
              {review.text && <p className="review__text">{review.text}</p>}
              {(review.is_mine || canModerate) && (
                <div className="review__actions">
                  {review.is_mine && (
                    <button onClick={() => startEditing(review)} type="button">
                      <Icon name="edit" size={13} /> Изменить
                    </button>
                  )}
                  <button onClick={() => void remove(review)} type="button">
                    <Icon name="trash" size={13} /> Удалить
                  </button>
                </div>
              )}
            </div>
          </article>
        ))}
      </div>

      {showForm && (
        <form
          className="review-form"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <div className="review-form__head">
            <span className="notes-block__label">{myReview ? "Ваш отзыв" : "Оставить отзыв"}</span>
            {editing && (
              <button
                className="review-form__cancel"
                onClick={() => {
                  setEditing(false);
                  setRating(myReview?.rating ?? 5);
                  setText(myReview?.text ?? "");
                }}
                type="button"
              >
                Отмена
              </button>
            )}
          </div>
          <StarsInput onChange={setRating} value={rating} />
          <textarea
            className="review-form__text"
            maxLength={2000}
            onChange={(event) => setText(event.target.value)}
            placeholder="Как прошла прогулка? Что стоит знать другим?"
            rows={3}
            value={text}
          />
          <div className="review-form__foot">
            <span>{text.length} / 2000</span>
            <button className="primary-small" disabled={busy} type="submit">
              {busy ? "Сохраняем…" : myReview ? "Обновить отзыв" : "Опубликовать отзыв"}
            </button>
          </div>
        </form>
      )}
      {!user && (
        <button className="reviews__login" onClick={onRequireAuth} type="button">
          Войдите, чтобы оставить отзыв <Icon name="arrow" size={14} />
        </button>
      )}
    </section>
  );
}
