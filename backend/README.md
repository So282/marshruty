# Иду — backend

FastAPI + SQLAlchemy 2 (async) + Alembic. Один код работает на SQLite (разработка, тесты,
демо) и на PostgreSQL (продакшен), без PostGIS.

## Запуск

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# SQLite + встроенный кэш — по умолчанию, ничего поднимать не нужно
python -m app.seed --reset --online
python -m uvicorn app.main:app --reload --port 8000
```

Swagger: <http://127.0.0.1:8000/api/docs> (только `ENVIRONMENT=dev|test`).

## Переменные окружения

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/marshruty.db` | `postgresql+asyncpg://user:pass@host/db` для продакшена |
| `REDIS_URL` | `memory://` | `redis://:pass@host:6379/0` для продакшена |
| `ROUTING_URL` | `https://routing.openstreetmap.de/routed-foot` | OSRM-совместимый пешеходный роутер |
| `GEOCODER_URL` | `https://nominatim.openstreetmap.org` | Геокодер |
| `POI_URL` | `https://overpass-api.de/api/interpreter` | Точки интереса |
| `JWT_SECRET` | dev-значение | ≥ 32 случайных символа в продакшене |
| `CORS_ORIGINS` | пусто | Список доменов через запятую |

Полный список — в `app/core/config.py`.

## Миграции

```powershell
python -m alembic upgrade head        # применить
python -m alembic revision --autogenerate -m "change"   # новая миграция
```

Для SQLite схема создаётся автоматически при старте (`ensure_schema`), Alembic используется
для PostgreSQL.

## Тесты

```powershell
pip install -r requirements-dev.txt
python -m pytest -q
```

Тесты поднимают временную SQLite-базу, используют встроенный кэш, подменяют роутер и
внешние гео-сервисы — сеть и Docker не нужны.

## Структура

```
app/
├── api/          роутеры и зависимости (аутентификация, лимиты, роли)
├── core/         конфигурация, безопасность, ошибки, геометрия, кэш
├── db/           модели, сессии, схема
├── schemas/      Pydantic-схемы запросов и ответов
├── services/     маршруты, отзывы, места, внешние API, статистика
├── seed.py       демо-данные
└── main.py       приложение и lifespan
```

## Ошибки

Единый конверт для всех ошибок:

```json
{"error": {"code": "route_not_found", "message": "Route not found", "details": null},
 "request_id": "..."}
```

Коды используются фронтендом для локализованных сообщений (см. `src/api.ts`).
