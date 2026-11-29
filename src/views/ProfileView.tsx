import { useEffect, useState } from "react";
import { likeRoute, myRoutes, updateMe, type Route, type User } from "../api";
import { Icon } from "../components/Icons";
import { RouteCard } from "../components/RouteCard";
import { formatDate, initials, pluralize } from "../lib/format";

const ROLE_LABELS: Record<User["role"], string> = {
  user: "Пользователь",
  manager: "Менеджер",
  admin: "Администратор",
};

export function ProfileView({
  user,
  onUserUpdated,
  onOpenRoute,
  onToast,
}: {
  user: User;
  onUserUpdated: (user: User) => void;
  onOpenRoute: (routeId: number) => void;
  onToast: (message: string) => void;
}) {
  const [routes, setRoutes] = useState<Route[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({ username: user.username, phone: user.phone ?? "", bio: user.bio });
  const [fieldError, setFieldError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    myRoutes().then((page) => setRoutes(page.items)).catch(() => setRoutes([])).finally(() => setLoading(false));
  }, []);

  const totalLikes = routes.reduce((sum, route) => sum + route.likes_count, 0);
  const totalViews = routes.reduce((sum, route) => sum + route.views_count, 0);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setFieldError("");
    const username = form.username.trim();
    if (!/^[\w.-]{3,30}$/.test(username)) {
      setFieldError("Имя: 3–30 символов, буквы, цифры, «_», «.», «-»");
      return;
    }
    if (form.phone && !/^\+?\d{7,15}$/.test(form.phone.replace(/[\s\-().]/g, ""))) {
      setFieldError("Телефон в формате +7 900 000-00-00");
      return;
    }
    setSaving(true);
    try {
      const updated = await updateMe({
        username,
        phone: form.phone.trim() || null,
        bio: form.bio.trim(),
      });
      onUserUpdated(updated);
      setEditing(false);
      onToast("Профиль сохранён");
    } catch (err) {
      setFieldError(err instanceof Error ? err.message : "Не удалось сохранить профиль");
    } finally {
      setSaving(false);
    }
  }

  async function toggleLike(route: Route) {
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
    <section className="workspace workspace--narrow">
      <div className="workspace-title">
        <div>
          <span className="section-kicker">№ 03 / Личный кабинет</span>
          <h1>Ваш профиль</h1>
          <p>Контактные данные и информация, которую увидят другие участники.</p>
        </div>
        <button className="secondary-action" onClick={() => setEditing(true)} type="button">
          Редактировать
        </button>
      </div>

      <div className="profile-layout">
        <aside className="profile-summary">
          <div className="profile-photo">
            {initials(user.username)}
            <span>{ROLE_LABELS[user.role]}</span>
          </div>
          <h2>{user.username}</h2>
          <p>@{user.username.toLowerCase()}</p>
          <div className="profile-numbers">
            <div><strong>{routes.length}</strong><span>{pluralize(routes.length, ["маршрут", "маршрута", "маршрутов"])}</span></div>
            <div><strong>{totalLikes}</strong><span>{pluralize(totalLikes, ["лайк", "лайка", "лайков"])}</span></div>
            <div><strong>{totalViews}</strong><span>просмотров</span></div>
          </div>
        </aside>
        <div className="profile-details">
          <div className="detail-section">
            <span className="detail-caption">О себе</span>
            <p>{user.bio || "Информация о себе пока не заполнена."}</p>
          </div>
          <div className="detail-grid">
            <div>
              <span><Icon name="phone" size={14} /> Телефон</span>
              <strong>{user.phone || "Не указан"}</strong>
            </div>
            <div>
              <span><Icon name="mail" size={14} /> Почта</span>
              <strong>{user.email}</strong>
            </div>
            <div>
              <span><Icon name="user" size={14} /> Роль</span>
              <strong>{ROLE_LABELS[user.role]}</strong>
            </div>
            <div>
              <span><Icon name="clock" size={14} /> С нами с</span>
              <strong>{formatDate(user.created_at)}</strong>
            </div>
          </div>
        </div>
      </div>

      <div className="profile-routes">
        <div className="workspace-title workspace-title--compact">
          <div>
            <span className="section-kicker">Мои маршруты</span>
            <h2>{loading ? "Загружаем…" : pluralize(routes.length, ["маршрут", "маршрута", "маршрутов"])}</h2>
          </div>
        </div>
        {!loading && routes.length === 0 && (
          <div className="empty-state">
            <Icon name="route" size={26} />
            <strong>Пока нет своих маршрутов</strong>
            <p>Соберите первую прогулку — точки ставятся прямо на карте.</p>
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
      </div>

      {editing && (
        <div className="modal-backdrop" onMouseDown={() => setEditing(false)}>
          <section
            aria-modal="true"
            className="admin-modal"
            onMouseDown={(event) => event.stopPropagation()}
            role="dialog"
          >
            <div className="modal-heading">
              <div>
                <span className="section-kicker">Личный кабинет</span>
                <h2>Редактировать профиль</h2>
              </div>
              <button aria-label="Закрыть" onClick={() => setEditing(false)} type="button">
                <Icon name="close" size={18} />
              </button>
            </div>
            <form className="auth-form" onSubmit={save}>
              <label>
                <span>Имя пользователя</span>
                <div className="input-wrap">
                  <Icon name="user" />
                  <input
                    maxLength={30}
                    minLength={3}
                    onChange={(event) => setForm({ ...form, username: event.target.value })}
                    required
                    value={form.username}
                  />
                </div>
              </label>
              <label>
                <span>Телефон</span>
                <div className="input-wrap">
                  <Icon name="phone" />
                  <input
                    onChange={(event) => setForm({ ...form, phone: event.target.value })}
                    placeholder="+7 900 000-00-00"
                    value={form.phone}
                  />
                </div>
              </label>
              <label>
                <span>О себе</span>
                <textarea
                  className="profile-bio-input"
                  maxLength={2000}
                  onChange={(event) => setForm({ ...form, bio: event.target.value })}
                  value={form.bio}
                />
                <small className="field-hint">{form.bio.length} / 2000</small>
              </label>
              {fieldError && <p className="auth-error">{fieldError}</p>}
              <button className="primary-button" disabled={saving} type="submit">
                {saving ? "Сохраняем…" : "Сохранить"} <Icon name="arrow" />
              </button>
            </form>
          </section>
        </div>
      )}
    </section>
  );
}
