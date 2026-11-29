# TrailMaps / Маршруты

Единый проект: React/Vite-интерфейс, FastAPI backend, PostgreSQL/PostGIS, Redis, OSRM и Nginx.

## Что нужно установить

- Docker Desktop для Windows (запущен и находится в режиме Linux containers)
- Node.js 22+ и npm (нужны только для локального запуска frontend без Docker)

Проверка:

```powershell
docker --version
docker compose version
node --version
npm --version
```

## Полный запуск через Docker (рекомендуется)

Все команды выполняются из корневой папки проекта:

```powershell
Set-Location "C:\Users\user\Downloads\marshruty-main\marshruty-main"
```

1. Создайте локальный файл настроек:

```powershell
Copy-Item .env.example .env
```

2. Подготовьте настройки для локального запуска (порт 8080 не требует прав администратора):

> Выполняйте каждую команду отдельной строкой. Не вставляйте следующую команду сразу после `WriteAllText(...)` без переноса строки. Если `.env` уже настроен и база запущена, не копируйте `.env.example` поверх него: это изменит пароль PostgreSQL и остановит миграции.

```powershell
$envText = Get-Content .env -Raw
$envText = $envText -replace '(?m)^ENVIRONMENT=.*$', 'ENVIRONMENT=dev'
$envText = $envText -replace '(?m)^HTTP_PORT=.*$', 'HTTP_PORT=8080'
$envText = $envText -replace '(?m)^HTTPS_PORT=.*$', 'HTTPS_PORT=8443'
$envText = $envText -replace '(?m)^JWT_SECRET=.*$', 'JWT_SECRET=dev-local-secret-change-me-012345678901234567890123'
$envText = $envText -replace '(?m)^POSTGRES_PASSWORD=.*$', 'POSTGRES_PASSWORD=trailmaps-local-postgres'
$envText = $envText -replace '(?m)^REDIS_PASSWORD=.*$', 'REDIS_PASSWORD=trailmaps-local-redis'
$envText = $envText -replace '(?m)^BOOTSTRAP_ADMIN_PASSWORD=.*$', 'BOOTSTRAP_ADMIN_PASSWORD=AdminPassword123'
$envText = $envText -replace '(?m)^CORS_ORIGINS=.*$', 'CORS_ORIGINS=http://localhost:8080,http://127.0.0.1:8080,http://localhost:8443,http://127.0.0.1:8443'
Set-Content .env -Value $envText -Encoding utf8
```

3. Проверьте, что Compose видит конфигурацию:

```powershell
docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml config --quiet
```

Если команда завершилась без `error`, запускайте весь стек:

```powershell
docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Первый запуск может занять много времени: Docker скачивает образы, PostgreSQL применяет миграции, а OSRM скачивает карту и строит пешеходный граф.

После успешного запуска:

- приложение: <http://localhost:8080>
- Swagger API: <http://localhost:8080/api/docs>
- проверка API: <http://localhost:8080/api/health/ready>
- backend напрямую: <http://localhost:8000/api/health/live>

Данные администратора из созданного `.env`:

```text
email: admin@example.com
password: AdminPassword123
```

Логи:

```powershell
docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml ps
docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml logs -f backend
docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml logs -f nginx
```

Остановка без удаления данных:

```powershell
docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml down
```

Полный перезапуск контейнеров с пересборкой:

```powershell
docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml down
docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml up --build
```

## Если Docker не запускается

Сначала проверьте ошибки:

```powershell
docker info
docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml config
docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml ps -a
```

Частые причины:

- `JWT_SECRET is required` — файл `.env` отсутствует или команда запущена не из корня проекта.
- `port is already allocated` — порт 8080, 8443 или 8000 занят. Измените `HTTP_PORT` в `.env` или остановите занявший порт процесс.
- `Docker daemon is not running` — запустите Docker Desktop и дождитесь статуса `Engine running`.
- `service ... failed` — посмотрите логи конкретного сервиса: `docker compose ... logs <service>`.
- `route_not_found` при построении маршрута — подождите завершения подготовки OSRM; для локальной проверки используется карта Monaco.

Проверка занятых портов в PowerShell:

```powershell
Get-NetTCPConnection -LocalPort 8080,8000,8443 -ErrorAction SilentlyContinue |
  Select-Object LocalPort,State,OwningProcess
```

## Запуск frontend отдельно, backend в Docker

Этот режим удобен для разработки интерфейса. В одном окне PowerShell:

```powershell
Set-Location "C:\Users\user\Downloads\marshruty-main\marshruty-main"
docker compose --env-file .env -f docker-compose.yml -f docker-compose.dev.yml up postgres redis migrate backend osrm-download osrm-prepare osrm
```

Во втором окне:

```powershell
Set-Location "C:\Users\user\Downloads\marshruty-main\marshruty-main"
npm install --registry=https://registry.npmmirror.com --no-audit --no-fund
npm rebuild --registry=https://registry.npmmirror.com
npm run dev
```

Frontend откроется на <http://localhost:8443>, а `/api` будет проксироваться на backend `localhost:8000`.

## Полезные команды разработки

```powershell
npm run build                 # production-сборка frontend
docker compose ... logs -f    # логи (вместо ... подставьте полный compose-вызов выше)
docker compose ... down       # остановить стек
```

Не коммитьте `.env`: в нём находятся пароли и секрет JWT.
