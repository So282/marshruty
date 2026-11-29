import { useState } from "react";
import { login as apiLogin, register as apiRegister, type User } from "../api";
import { Brand, Icon } from "../components/Icons";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[a-zA-Zа-яА-Я]{2,}$/;
const USERNAME_RE = /^[\w.-]{3,30}$/;

export function validatePassword(value: string): string | null {
  if (value.length < 8) return "Пароль должен быть не короче 8 символов";
  if (value.length > 72) return "Пароль слишком длинный";
  if (!/[a-zA-Zа-яА-Я]/.test(value) || !/\d/.test(value)) {
    return "Пароль должен содержать хотя бы одну букву и одну цифру";
  }
  return null;
}

export default function AuthScreen({
  onAuth,
  city,
  notice,
}: {
  onAuth: (user: User) => void;
  city: string;
  notice?: string;
}) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [showPassword, setShowPassword] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [username, setUsername] = useState("");
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [hint, setHint] = useState("");

  function validate(): boolean {
    const issues: Record<string, string> = {};
    if (!EMAIL_RE.test(email.trim())) issues.email = "Введите корректный адрес почты";
    if (mode === "register") {
      const trimmed = username.trim();
      if (!USERNAME_RE.test(trimmed)) {
        issues.username = "3–30 символов: буквы, цифры, «_», «.», «-»";
      }
    }
    const passwordIssue = validatePassword(password);
    if (passwordIssue) issues.password = passwordIssue;
    setFieldErrors(issues);
    return Object.keys(issues).length === 0;
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setHint("");
    if (!validate()) return;
    setIsSubmitting(true);
    try {
      const user =
        mode === "register"
          ? await apiRegister(email.trim().toLowerCase(), username.trim(), password)
          : await apiLogin(email.trim().toLowerCase(), password);
      onAuth(user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось выполнить вход");
    } finally {
      setIsSubmitting(false);
    }
  }

  function switchMode(next: "login" | "register") {
    setMode(next);
    setError("");
    setFieldErrors({});
  }

  return (
    <main className="auth-shell">
      <section className="auth-story">
        <div className="auth-story__top">
          <Brand light />
          <span className="city-pill"><span /> {city || "Россия"}</span>
        </div>
        <div className="story-route" aria-hidden="true">
          <svg viewBox="0 0 680 640">
            <path
              className="route-shadow"
              d="M92 515C201 480 136 358 248 325c93-27 71-124 168-144 62-13 112 14 158-63"
            />
            <path
              className="route-line"
              d="M92 515C201 480 136 358 248 325c93-27 71-124 168-144 62-13 112 14 158-63"
            />
          </svg>
          <span className="story-pin story-pin--one"><Icon name="coffee" /></span>
          <span className="story-pin story-pin--two"><Icon name="landmark" /></span>
          <span className="story-pin story-pin--three"><Icon name="park" /></span>
          <span className="story-person"><Icon name="walk" size={28} /></span>
        </div>
        <div className="auth-story__copy">
          <span className="eyebrow">№ 01 / Путевые очерки</span>
          <p className="story-title">
            Прогулка, которая<br />подходит <em>именно тебе</em>
          </p>
          <p className="story-text">
            Выбери время и настроение — мы построим удобный маршрут по интересным местам рядом.
          </p>
          <div className="story-stats">
            <div><strong>Россия</strong><span>от Калининграда до Владивостока</span></div>
            <div><strong>OSM</strong><span>реальные места на карте</span></div>
            <div><strong>4.9</strong><span>средняя оценка маршрутов</span></div>
          </div>
        </div>
      </section>
      <section className="auth-panel">
        <div className="auth-panel__mobile-brand"><Brand /></div>
        <div className="auth-card">
          <div className="auth-heading">
            <span className="auth-kicker">
              {mode === "login" ? "С возвращением" : "Приятно познакомиться"}
            </span>
            <p className="auth-title">
              {mode === "login" ? "Продолжим гулять?" : "Начнём с первого маршрута"}
            </p>
            <p className="auth-subtitle">
              {mode === "login"
                ? "Войди, чтобы сохранить историю маршрутов"
                : "Создай профиль — это займёт меньше минуты"}
            </p>
          </div>
          <div className="auth-tabs" role="tablist">
            <button
              aria-selected={mode === "login"}
              className={mode === "login" ? "active" : ""}
              onClick={() => switchMode("login")}
              role="tab"
              type="button"
            >
              Вход
            </button>
            <button
              aria-selected={mode === "register"}
              className={mode === "register" ? "active" : ""}
              onClick={() => switchMode("register")}
              role="tab"
              type="button"
            >
              Регистрация
            </button>
          </div>
          <form className="auth-form" noValidate onSubmit={submit}>
            {mode === "register" && (
              <label>
                <span>Имя</span>
                <div className={`input-wrap ${fieldErrors.username ? "has-error" : ""}`}>
                  <Icon name="user" />
                  <input
                    autoComplete="nickname"
                    onChange={(event) => {
                      setUsername(event.target.value);
                      setFieldErrors({ ...fieldErrors, username: "" });
                    }}
                    placeholder="Как к тебе обращаться?"
                    value={username}
                  />
                </div>
                {fieldErrors.username && <small className="field-error">{fieldErrors.username}</small>}
              </label>
            )}
            <label>
              <span>Электронная почта</span>
              <div className={`input-wrap ${fieldErrors.email ? "has-error" : ""}`}>
                <span className="input-at">@</span>
                <input
                  autoComplete="email"
                  inputMode="email"
                  onChange={(event) => {
                    setEmail(event.target.value);
                    setFieldErrors({ ...fieldErrors, email: "" });
                    setError("");
                  }}
                  placeholder="name@example.ru"
                  type="email"
                  value={email}
                />
              </div>
              {fieldErrors.email && <small className="field-error">{fieldErrors.email}</small>}
            </label>
            <label>
              <span>Пароль</span>
              <div className={`input-wrap ${fieldErrors.password ? "has-error" : ""}`}>
                <span className="password-dot">●</span>
                <input
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  onChange={(event) => {
                    setPassword(event.target.value);
                    setFieldErrors({ ...fieldErrors, password: "" });
                    setError("");
                  }}
                  placeholder="Не меньше 8 символов, буква и цифра"
                  type={showPassword ? "text" : "password"}
                  value={password}
                />
                <button
                  aria-label={showPassword ? "Скрыть пароль" : "Показать пароль"}
                  className="eye-button"
                  onClick={() => setShowPassword(!showPassword)}
                  type="button"
                >
                  <Icon name="eye" />
                </button>
              </div>
              {fieldErrors.password && <small className="field-error">{fieldErrors.password}</small>}
            </label>
            {mode === "login" && (
              <button
                className="forgot"
                onClick={() =>
                  setHint("Восстановление пароля пока выполняется через поддержку: напишите на support@idu.ru")
                }
                type="button"
              >
                Не помню пароль
              </button>
            )}
            {error && <p className="auth-error" role="alert">{error}</p>}
            {hint && <p className="inline-message">{hint}</p>}
            {notice && <p className="inline-message">{notice}</p>}
            <button className="primary-button" disabled={isSubmitting} type="submit">
              {isSubmitting ? "Секунду…" : mode === "login" ? "Войти" : "Создать аккаунт"}
              <Icon name="arrow" />
            </button>
          </form>
          <p className="legal">
            Продолжая, вы соглашаетесь с условиями использования и политикой конфиденциальности
          </p>
        </div>
      </section>
    </main>
  );
}
