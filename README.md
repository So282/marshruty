# Иду (маршруты для прогулок)

В репозитории два каталога:

| Каталог | Что это |
| --- | --- |
| **`marshruty-main/`** | **Рабочий продукт**: React + TypeScript фронтенд, FastAPI backend, тесты, Docker-стек. Всё описание и инструкции — в [`marshruty-main/README.md`](marshruty-main/README.md). |
| `src/`, `index.html`, `package.json`, `.figma/` | Исходный макет из Figma Make (дизайн-прототип с демо-данными). Используется как референс внешнего вида; **не** является запускаемым приложением и не подключается к API. |

## Быстрый старт

```powershell
cd marshruty-main
# 1) backend: SQLite + встроенный кэш, без Docker и без внешних сервисов
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.seed --reset --online
python -m uvicorn app.main:app --reload --port 8000
```

```powershell
# 2) frontend (второй терминал, из marshruty-main)
npm install
npm run dev        # http://127.0.0.1:5173
```

Демо-аккаунты: `admin@idu.ru / Admin12345`, `manager@idu.ru / Manager12345`,
`user@idu.ru / User12345`.

Полное описание (возможности, API, продакшен, лицензии данных) —
[`marshruty-main/README.md`](marshruty-main/README.md).

## Что внутри продукта

- Реальная карта (Leaflet + OpenStreetMap) в стилистике проекта: бумажный фон, терракотовый
  маршрут, нумерованные точки, радиус, геолокация и определение города.
- Подбор прогулки по геопозиции, радиусу, времени и настроению — по реальным местам
  из OpenStreetMap, с прокладкой пешеходного пути по улицам.
- Каталог маршрутов с фильтрами и сортировкой, отзывы и рейтинги, лайки, жалобы.
- Конструктор собственных маршрутов, профиль, админка (пользователи, жалобы, статистика).
