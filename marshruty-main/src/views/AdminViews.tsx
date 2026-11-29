import { useEffect, useMemo, useState } from "react";
import {
  createUserByAdmin,
  getAdminStats,
  getUsersStats,
  getViewsStats,
  listComplaints,
  listUsers,
  updateComplaint,
  updateUser,
  type AdminStats,
  type Complaint,
  type SeriesStats,
  type User,
} from "../api";
import { Icon } from "../components/Icons";
import { formatDate, formatShortDate, initials, pluralize } from "../lib/format";

const STATUS_LABELS: Record<Complaint["status"], string> = {
  pending: "Новая",
  resolved: "Решена",
  rejected: "Отклонена",
};

void STATUS_LABELS;

function Chart({ series }: { series: SeriesStats["series"] }) {
  const geometry = useMemo(() => {
    if (series.length === 0) return { line: "", area: "", max: 0 };
    const width = 700;
    const height = 220;
    const max = Math.max(...series.map((point) => point.count), 1);
    const step = series.length > 1 ? width / (series.length - 1) : width;
    const points = series.map((point, index) => {
      const x = index * step;
      const y = height - (point.count / max) * (height - 30) - 14;
      return [x, y] as const;
    });
    const line = points.map(([x, y], index) => `${index === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
    const area = `${line} L${width} ${height} L0 ${height} Z`;
    return { line, area, max };
  }, [series]);

  return (
    <div className="chart-area">
      <div className="chart-y">
        <span>{geometry.max}</span>
        <span>{Math.round(geometry.max * 0.66)}</span>
        <span>{Math.round(geometry.max * 0.33)}</span>
        <span>0</span>
      </div>
      <svg preserveAspectRatio="none" viewBox="0 0 700 220">
        <defs>
          <linearGradient id="chart-fill" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0" stopColor="#C8543A" stopOpacity=".22" />
            <stop offset="1" stopColor="#C8543A" stopOpacity="0" />
          </linearGradient>
        </defs>
        {geometry.area && <path className="chart-fill" d={geometry.area} />}
        {geometry.line && <path className="chart-line" d={geometry.line} />}
      </svg>
      <div className="chart-x">
        {series.map((point, index) =>
          index % Math.max(1, Math.floor(series.length / 5)) === 0 ? (
            <span key={point.period}>{formatShortDate(point.period)}</span>
          ) : null,
        )}
      </div>
    </div>
  );
}

export function StatsView({ role }: { role: User["role"] }) {
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [usersSeries, setUsersSeries] = useState<SeriesStats | null>(null);
  const [viewsSeries, setViewsSeries] = useState<SeriesStats | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const run = async () => {
      try {
        if (role === "admin") {
          const [overview, users, views] = await Promise.all([
            getAdminStats(),
            getUsersStats().catch(() => null),
            getViewsStats().catch(() => null),
          ]);
          setStats(overview);
          setUsersSeries(users);
          setViewsSeries(views);
        } else {
          const [users, views] = await Promise.all([getUsersStats(), getViewsStats()]);
          setUsersSeries(users);
          setViewsSeries(views);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Не удалось загрузить статистику");
      }
    };
    void run();
  }, [role]);

  const viewsSeriesData = viewsSeries?.series ?? [];
  const topRoutes = viewsSeries?.top_routes ?? [];

  return (
    <section className="workspace">
      <div className="workspace-title">
        <div>
          <span className="section-kicker">№ 05 / {role === "admin" ? "Обзор платформы" : "Рабочая панель"}</span>
          <h1>Статистика</h1>
          <p>Данные за последние 30 дней.</p>
        </div>
      </div>

      {error && <p className="inline-message" role="alert">{error}</p>}

      <div className={`stat-cards ${role === "admin" ? "" : "stat-cards--two"}`}>
        <article>
          <span>Пользователи</span>
          <strong>{stats?.users.total ?? usersSeries?.total ?? "—"}</strong>
          <small>{stats ? `${stats.users.active} активных` : "За период"}</small>
        </article>
        <article>
          <span>Просмотры маршрутов</span>
          <strong>{stats?.views_total ?? viewsSeries?.total ?? "—"}</strong>
          <small className="positive">За 30 дней</small>
        </article>
        {role === "admin" && (
          <article>
            <span>Маршруты</span>
            <strong>{stats?.routes.public ?? "—"}</strong>
            <small>{stats ? `${stats.routes.total} всего` : "Загрузка…"}</small>
          </article>
        )}
        {role === "admin" && (
          <article>
            <span>Открытые жалобы</span>
            <strong>{stats?.complaints.pending ?? "—"}</strong>
            <small className="negative">Требуют внимания</small>
          </article>
        )}
      </div>

      <div className="analytics-grid">
        <article className="chart-card">
          <div className="chart-heading">
            <div>
              <h2>Просмотры маршрутов</h2>
              <p>Динамика по дням</p>
            </div>
            <span><i /> Просмотры</span>
          </div>
          {viewsSeriesData.length > 0 ? (
            <Chart series={viewsSeriesData} />
          ) : (
            <p className="table-empty">Пока нет данных о просмотрах</p>
          )}
        </article>
        <article className="popular-card">
          <div className="chart-heading">
            <div>
              <h2>Популярные маршруты</h2>
              <p>По просмотрам</p>
            </div>
          </div>
          {topRoutes.length === 0 && <p className="table-empty">Нет данных</p>}
          {topRoutes.map((route) => {
            const max = Math.max(...topRoutes.map((item) => item.views), 1);
            return (
              <div className="tag-row" key={route.route_id}>
                <span title={route.name}>{route.name.slice(0, 18)}</span>
                <div><i style={{ width: `${Math.round((route.views / max) * 100)}%` }} /></div>
                <strong>{route.views}</strong>
              </div>
            );
          })}
          {usersSeries && (
            <p className="chart-note">
              Новых пользователей за период: <strong>{usersSeries.total}</strong>
            </p>
          )}
        </article>
      </div>
    </section>
  );
}

export function ReportsView({ isAdmin }: { isAdmin: boolean }) {
  const [reports, setReports] = useState<Complaint[]>([]);
  const [statusFilter, setStatusFilter] = useState<Complaint["status"] | "">("");
  const [query, setQuery] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    listComplaints({ status: statusFilter })
      .then((page) => {
        setReports(page.items);
        setMessage("");
      })
      .catch((err) => setMessage(err instanceof Error ? err.message : "Не удалось загрузить жалобы"))
      .finally(() => setLoading(false));
  }, [statusFilter]);

  async function changeStatus(report: Complaint, status: Complaint["status"]) {
    const previous = report.status;
    setReports((current) =>
      current.map((item) => (item.id === report.id ? { ...item, status } : item)),
    );
    try {
      await updateComplaint(report.id, status);
    } catch (err) {
      setReports((current) =>
        current.map((item) => (item.id === report.id ? { ...item, status: previous } : item)),
      );
      setMessage(err instanceof Error ? err.message : "Не удалось сохранить статус");
    }
  }

  async function hideRoute(report: Complaint) {
    if (!window.confirm(`Скрыть маршрут «${report.route_name}»?`)) return;
    try {
      await updateComplaint(report.id, "resolved", true);
      setMessage("Маршрут скрыт");
      setReports((current) =>
        current.map((item) => (item.id === report.id ? { ...item, status: "resolved" } : item)),
      );
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Не удалось скрыть маршрут");
    }
  }

  const filtered = reports.filter((report) =>
    `${report.id} ${report.route_name} ${report.description} ${report.username}`
      .toLowerCase()
      .includes(query.toLowerCase()),
  );

  return (
    <section className="workspace">
      <div className="workspace-title">
        <div>
          <span className="section-kicker">№ 06 / Модерация</span>
          <h1>Жалобы на маршруты</h1>
          <p>Проверяйте обращения и фиксируйте результат обработки.</p>
        </div>
        <div className="result-count">
          <strong>{reports.filter((report) => report.status === "pending").length}</strong>
          <span>ожидают</span>
        </div>
      </div>
      <div className="data-card">
        <div className="table-tools">
          <div className="small-search">
            <Icon name="search" size={15} />
            <input
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Найти по маршруту или автору"
              value={query}
            />
          </div>
          <select
            className="table-filter"
            onChange={(event) => setStatusFilter(event.target.value as Complaint["status"] | "")}
            value={statusFilter}
          >
            <option value="">Все статусы</option>
            <option value="pending">Новая</option>
            <option value="resolved">Решена</option>
            <option value="rejected">Отклонена</option>
          </select>
        </div>
        <div className="data-table reports-table">
          <div className="table-row table-head">
            <span>Жалоба</span><span>Маршрут</span><span>Описание</span><span>Статус</span>
          </div>
          {loading && <p className="table-empty">Загружаем…</p>}
          {message && <p className="table-empty">{message}</p>}
          {!loading && !message && filtered.length === 0 && <p className="table-empty">Жалоб пока нет</p>}
          {filtered.map((report) => (
            <div className="table-row" key={report.id}>
              <strong>RP-{String(report.id).padStart(4, "0")}</strong>
              <span title={report.route_name}>
                {report.route_name || `#${report.route_id}`}
                {isAdmin && report.status === "pending" && (
                  <button className="link-button" onClick={() => void hideRoute(report)} type="button">
                    скрыть маршрут
                  </button>
                )}
              </span>
              <p>{report.description}</p>
              <select
                className="status"
                onChange={(event) => void changeStatus(report, event.target.value as Complaint["status"])}
                value={report.status}
              >
                <option value="pending">Новая</option>
                <option value="resolved">Решена</option>
                <option value="rejected">Отклонена</option>
              </select>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function UsersView({ currentUser }: { currentUser: User }) {
  const [users, setUsers] = useState<User[]>([]);
  const [query, setQuery] = useState("");
  const [roleFilter, setRoleFilter] = useState<User["role"] | "">("");
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState({ email: "", username: "", password: "", role: "user" as User["role"] });
  const [createError, setCreateError] = useState("");

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      setLoading(true);
      listUsers({ q: query.trim(), role: roleFilter })
        .then((page) => {
          if (active) {
            setUsers(page.items);
            setMessage("");
          }
        })
        .catch((err) => {
          if (active) setMessage(err instanceof Error ? err.message : "Не удалось загрузить пользователей");
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 250);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [query, roleFilter]);

  const replace = (updated: User) =>
    setUsers((current) => current.map((user) => (user.id === updated.id ? updated : user)));

  async function changeRole(user: User, role: User["role"]) {
    setSavingId(user.id);
    try {
      replace(await updateUser(user.id, { role }));
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Не удалось изменить роль");
    } finally {
      setSavingId(null);
    }
  }

  async function toggleActive(user: User) {
    setSavingId(user.id);
    try {
      replace(await updateUser(user.id, { is_active: !user.is_active }));
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Не удалось изменить статус");
    } finally {
      setSavingId(null);
    }
  }

  async function submitCreate(event: React.FormEvent) {
    event.preventDefault();
    setCreateError("");
    const username = createForm.username.trim();
    if (!/^[\w.-]{3,30}$/.test(username)) {
      setCreateError("Имя: 3–30 символов, буквы, цифры, «_», «.», «-»");
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(createForm.email.trim())) {
      setCreateError("Введите корректный адрес почты");
      return;
    }
    if (createForm.password.length < 8 || !/[A-Za-zА-Яа-я]/.test(createForm.password) || !/\d/.test(createForm.password)) {
      setCreateError("Пароль: минимум 8 символов, буква и цифра");
      return;
    }
    try {
      const created = await createUserByAdmin({
        email: createForm.email.trim().toLowerCase(),
        username,
        password: createForm.password,
        role: createForm.role,
      });
      setUsers((current) => [created, ...current]);
      setShowCreate(false);
      setCreateForm({ email: "", username: "", password: "", role: "user" });
      setMessage("Пользователь создан");
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : "Не удалось создать пользователя");
    }
  }

  return (
    <section className="workspace">
      <div className="workspace-title">
        <div>
          <span className="section-kicker">№ 07 / Администрирование</span>
          <h1>Пользователи</h1>
          <p>Управление ролями, доступом и блокировками аккаунтов.</p>
        </div>
        <button className="primary-small" onClick={() => setShowCreate(true)} type="button">
          <Icon name="plus" size={16} /> Добавить
        </button>
      </div>
      {message && <p className="inline-message" role="status">{message}</p>}
      <div className="data-card">
        <div className="table-tools">
          <div className="small-search">
            <Icon name="search" size={15} />
            <input
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Имя или почта"
              value={query}
            />
          </div>
          <select
            className="table-filter"
            onChange={(event) => setRoleFilter(event.target.value as User["role"] | "")}
            value={roleFilter}
          >
            <option value="">Все роли</option>
            <option value="user">Пользователь</option>
            <option value="manager">Менеджер</option>
            <option value="admin">Администратор</option>
          </select>
        </div>
        <div className="data-table users-table">
          <div className="table-row table-head">
            <span>Пользователь</span><span>Контакты</span><span>Роль</span><span>Статус</span><span />
          </div>
          {loading && <p className="table-empty">Загрузка пользователей…</p>}
          {!loading && users.length === 0 && <p className="table-empty">Пользователи не найдены</p>}
          {users.map((user) => (
            <div className="table-row" key={user.id}>
              <div className="user-cell">
                <i>{initials(user.username)}</i>
                <span>
                  <strong>{user.username}</strong>
                  <small>ID {user.id} · с {formatDate(user.created_at)}</small>
                </span>
              </div>
              <span>{user.email}</span>
              <select
                disabled={savingId === user.id || user.id === currentUser.id}
                onChange={(event) => void changeRole(user, event.target.value as User["role"])}
                value={user.role}
              >
                <option value="user">Пользователь</option>
                <option value="manager">Менеджер</option>
                <option value="admin">Администратор</option>
              </select>
              <span className={user.is_active ? "user-active" : "user-blocked"}>
                {user.is_active ? "Активен" : "Заблокирован"}
              </span>
              <button
                className="more-button"
                disabled={savingId === user.id || user.id === currentUser.id}
                onClick={() => void toggleActive(user)}
                title={user.is_active ? "Заблокировать" : "Разблокировать"}
                type="button"
              >
                {user.is_active ? "Блок" : "Вернуть"}
              </button>
            </div>
          ))}
        </div>
      </div>

      {showCreate && (
        <div className="modal-backdrop" onMouseDown={() => setShowCreate(false)}>
          <section
            aria-modal="true"
            className="admin-modal"
            onMouseDown={(event) => event.stopPropagation()}
            role="dialog"
          >
            <div className="modal-heading">
              <div>
                <span className="section-kicker">Новый аккаунт</span>
                <h2>Добавить пользователя</h2>
              </div>
              <button aria-label="Закрыть" onClick={() => setShowCreate(false)} type="button">
                <Icon name="close" size={18} />
              </button>
            </div>
            <form className="auth-form" onSubmit={submitCreate}>
              <label>
                <span>Имя пользователя</span>
                <div className="input-wrap">
                  <Icon name="user" />
                  <input
                    maxLength={30}
                    minLength={3}
                    onChange={(event) => setCreateForm({ ...createForm, username: event.target.value })}
                    required
                    value={createForm.username}
                  />
                </div>
              </label>
              <label>
                <span>Электронная почта</span>
                <div className="input-wrap">
                  <span className="input-at">@</span>
                  <input
                    onChange={(event) => setCreateForm({ ...createForm, email: event.target.value })}
                    required
                    type="email"
                    value={createForm.email}
                  />
                </div>
              </label>
              <label>
                <span>Пароль</span>
                <div className="input-wrap">
                  <span className="password-dot">●</span>
                  <input
                    minLength={8}
                    onChange={(event) => setCreateForm({ ...createForm, password: event.target.value })}
                    required
                    type="password"
                    value={createForm.password}
                  />
                </div>
              </label>
              <label>
                <span>Роль</span>
                <select
                  className="modal-select"
                  onChange={(event) => setCreateForm({ ...createForm, role: event.target.value as User["role"] })}
                  value={createForm.role}
                >
                  <option value="user">Пользователь</option>
                  <option value="manager">Менеджер</option>
                  <option value="admin">Администратор</option>
                </select>
              </label>
              {createError && <p className="auth-error">{createError}</p>}
              <button className="primary-button" type="submit">
                Создать <Icon name="arrow" />
              </button>
            </form>
          </section>
        </div>
      )}
      <p className="chart-note">
        Всего записей: {users.length} · активны {pluralize(users.filter((u) => u.is_active).length, ["аккаунт", "аккаунта", "аккаунтов"])}
      </p>
    </section>
  );
}
