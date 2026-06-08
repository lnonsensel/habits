# Habit Pet

Fullstack-приложение для трекинга привычек и целей с real-time уведомлениями, фоновыми задачами и production-ready инфраструктурой.

**Backend:** FastAPI · PostgreSQL · Redis · Celery  
**Frontend:** React · Tailwind CSS · Chart.js  
**Infra:** Docker Compose · Kubernetes (k3s) · ArgoCD · Prometheus · Grafana · Loki · Jaeger

---

## Содержание

- [Возможности](#возможности)
- [Архитектура](#архитектура)
- [Быстрый старт](#быстрый-старт)
- [Переменные окружения](#переменные-окружения)
- [API Reference](#api-reference)
- [Тестирование](#тестирование)
- [Безопасность](#безопасность)
- [Observability](#observability)
- [Деплой](#деплой)
- [Структура проекта](#структура-проекта)

---

## Возможности

- **Привычки и цели** — создание, редактирование, удаление; запись прогресса (`HabitRecord`, `GoalRecord`); статистика и стриков
- **Уведомления** — четыре типа событий (`goal_completed`, `daily_remainder`, `streak_lost`, `summary_weekly`), три канала (`email`, `push`, `webhook`); доставка через Celery; real-time через SSE
- **Фоновые задачи** — Celery Beat запускает пять периодических задач: проверка стриков, ежедневные напоминания, еженедельный отчёт, повтор неуспешных уведомлений, очистка устаревших сессий
- **API Keys** — токены машинного доступа со scopes и временем жизни
- **Audit Log** — запись всех значимых действий пользователей
- **Admin Panel** — HTTP Basic Auth; статистика, управление пользователями, рассылка уведомлений, просмотр логов, метрики Prometheus
- **96% test coverage** — 186 тестов (integration + Redis unit + Celery unit)

---

## Архитектура

```
HTTP Request
    │
    ▼
┌─────────────────────────────────────────┐
│ Nginx (reverse proxy, rate limit L1)    │
└─────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────┐
│ FastAPI                                 │
│  GlobalRateLimitMiddleware (L2, Redis)  │
│  Per-endpoint rate limit (L3)           │
│  Bearer JWT / httpOnly Cookie auth      │
│  CRUD Router Factory (ownership check)  │
└─────────────────────────────────────────┘
    │                    │
    ▼                    ▼
PostgreSQL           Redis (db/0)
(SQLAlchemy ORM,     ├── CRUD cache (TTL 60/300s)
 Alembic migrations) ├── Sessions (sliding TTL 7d)
                     ├── Rate limit (sorted set)
                     ├── Distributed locks (Lua)
                     └── SSE pub/sub
                              │
                     Redis (db/1,2) ← Celery broker/results
                              │
                         Celery Workers
                         Celery Beat (periodic)
```

### CRUD Router Factory

Фабрика `create_crud_router()` генерирует 5 эндпоинтов для любой сущности. Все требуют Bearer-токен и применяют проверку владельца (`obj.user_id == current_user.id`):

| Метод | Путь | Кеш |
|---|---|---|
| `POST` | `/{resource}/` | инвалидация list |
| `GET` | `/{resource}/` | TTL 60s |
| `GET` | `/{resource}/{id}` | TTL 300s |
| `PUT` | `/{resource}/{id}` | инвалидация item + list |
| `DELETE` | `/{resource}/{id}` | инвалидация item + list |

### Redis — карта баз данных

| База | Назначение | Примеры ключей |
|---|---|---|
| `db/0` | Кеш, сессии, блокировки, rate limit, pub/sub | `habits:list:*`, `session:*`, `lock:*`, `rate:*`, `sse:notifications:*` |
| `db/1` | Celery broker | служебные ключи |
| `db/2` | Celery result backend | результаты задач |

---

## Быстрый старт

### Требования

| Инструмент | Версия |
|---|---|
| Docker | 24+ |
| Docker Compose | v2.x |
| Python | 3.13+ (только для локального запуска без Docker) |
| uv | latest |

### Docker Compose (рекомендуется)

```bash
# 1. Клонировать репозиторий
git clone <repo-url> && cd habit_pet

# 2. Создать env-файлы (см. раздел "Переменные окружения")
cp backend/.db.env.example backend/.db.env
cp backend/.redis.env.example backend/.redis.env
cp backend/.admin.env.example backend/.admin.env
# Заполнить значения

# 3. Запустить
docker compose up --build
```

| Сервис | Адрес |
|---|---|
| Backend API | http://localhost:3000 |
| Swagger UI | http://localhost:3000/docs |
| Frontend | http://localhost:80 |
| Nginx | http://localhost:81 |
| PostgreSQL | localhost:5442 |
| Redis | localhost:6339 |

Первый запуск автоматически применяет миграции (`alembic upgrade head`) перед стартом API.

### Локально без Docker

```bash
cd backend

# Создать venv и установить зависимости
uv venv && uv pip install -r requirements.txt

# Применить миграции
make migrate

# Запустить dev-сервер (порт 3000, auto-reload)
make dev
```

### Makefile — все команды

| Команда | Описание |
|---|---|
| `make venv` | Создать venv через uv |
| `make install` | Установить зависимости |
| `make dev` | Dev-сервер с auto-reload |
| `make prod` | Prod-сервер (4 workers) |
| `make migrate` | Применить миграции |
| `make migrate-create` | Создать новую миграцию |
| `make test` | Все тесты |
| `make test-break` | Стоп на первом падении |
| `make test-cov` | Тесты + HTML-отчёт покрытия |
| `make openapi` | Сгенерировать `openapi.json` |
| `make clean` | Удалить venv, кеши, pyc |

### Проверка

```bash
curl http://localhost:3000/health
# {"status":"ok","timestamp":"2026-..."}

curl http://localhost:3000/health/db
# {"status":"ok","database":"connected"}
```

---

## Переменные окружения

Три env-файла хранятся в `backend/` и не коммитятся в git.

### `backend/.db.env` — PostgreSQL

```dotenv
POSTGRES_USER=habit_user
POSTGRES_PASSWORD=your_password
POSTGRES_DB=habitsdb
POSTGRES_HOST=localhost       # 'db' внутри Docker Compose
POSTGRES_PORT=5432
```

### `backend/.redis.env` — Redis

```dotenv
REDIS_PASSWORD=your_redis_password
REDIS_HOST=localhost           # 'cache' внутри Docker Compose
REDIS_PORT=6379
```

### `backend/.admin.env` — Admin, JWT, Security

```dotenv
ADMIN_USERNAME=admin
ADMIN_PASSWORD=your_admin_password

# Генерация: python3 -c "import secrets; print(secrets.token_hex(32))"
JWT_SECRET_KEY=<64-символьная hex-строка>
JWT_EXPIRE_MINUTES=1440        # 24 часа

COOKIE_SECURE=false            # false для HTTP-разработки, true в production
TRUSTED_PROXY_IPS=             # IP nginx-контейнера (защита от IP-spoofing)
```

> `COOKIE_SECURE=false` обязателен при локальной разработке без TLS — иначе браузер не отправляет cookie по HTTP.

---

## API Reference

**Base URL:** `http://localhost:3000`  
**Документация:** [`/docs`](http://localhost:3000/docs) (Swagger) · [`/redoc`](http://localhost:3000/redoc)

Все эндпоинты, кроме `/auth/*`, `/health`, `/metrics`, требуют:
```
Authorization: Bearer <access_token>
```

### Аутентификация

#### `POST /auth/register/`
Регистрация. Rate limit: 5 req / 10 min на IP.

```bash
curl -X POST http://localhost:3000/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"secret123","auth_provider":"local"}'
# → 201 UserResponse
```

| Поле | Тип | Описание |
|---|---|---|
| `email` | string | Email-адрес |
| `password` | string (8–100) | Пароль (не нужен для OAuth) |
| `auth_provider` | `local` / `google` / `github` | Способ авторизации |
| `timezone` | string | Часовой пояс (default: `UTC`) |

#### `POST /auth/login/`
Вход. Rate limit: 10 req / 1 min на IP. Возвращает JWT и устанавливает httpOnly cookie.

```bash
TOKEN=$(curl -s -X POST http://localhost:3000/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"secret123"}' | jq -r .access_token)
```

#### `POST /auth/logout/`
Отзыв токена. `jti` добавляется в Redis-blacklist, cookie очищается.

```bash
curl -X POST http://localhost:3000/auth/logout/ \
  -H "Authorization: Bearer $TOKEN"
```

---

### CRUD-ресурсы

Все 7 ресурсов используют единый шаблон. Данные автоматически фильтруются по пользователю из токена.

**Общие параметры GET-списка:** `skip` (int, 0), `limit` (int, max 200), `habit_id` (UUID), `goal_id` (UUID)

**Коды ответов:** `200` OK · `201` Created · `401` Unauthorized · `403` Forbidden (чужой ресурс) · `404` Not Found · `409` Conflict · `422` Validation Error · `429` Rate Limit

#### Habits `/habits`

```bash
# Создать привычку
curl -X POST http://localhost:3000/habits/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Morning run","unit":"km","periodicity":"daily","target_value":5}'

# Список своих привычек
curl -H "Authorization: Bearer $TOKEN" http://localhost:3000/habits/
```

`periodicity`: `daily` / `weekly` / `monthly`

#### Habit Records `/habit_records`

```bash
curl -X POST http://localhost:3000/habit_records/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"habit_id":"<uuid>","value":5,"notes":"Felt good"}'

curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:3000/habit_records/?habit_id=<uuid>"
```

#### Goals `/goals`

```bash
curl -X POST http://localhost:3000/goals/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Run 100km","start_date":"2026-01-01T00:00:00Z","end_date":"2026-12-31T00:00:00Z","target_value":100}'
```

#### Goal Records `/goal_records`

```bash
curl -X POST http://localhost:3000/goal_records/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"goal_id":"<uuid>","value":10,"source":"manual"}'
```

`source`: `manual` / `habit_auto` / `api`

#### Notifications `/notifications`

```bash
curl -X POST http://localhost:3000/notifications/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"channel":"email","event":"daily_remainder","scheduled_at":"2026-05-21T08:00:00Z"}'
```

При создании автоматически ставится Celery-задача `send_notification.delay()`.

`channel`: `email` / `push` / `webhook`  
`event`: `goal_completed` / `daily_remainder` / `streak_lost` / `summary_weekly`

#### API Keys `/api_keys`

```bash
curl -X POST http://localhost:3000/api_keys/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"My App Key","scopes":{"read":true},"expires_at":"2027-01-01T00:00:00Z"}'
```

#### Users `/users`

Пользователь управляет только своим аккаунтом. `POST /users/` запрещён — используйте `/auth/register/`.

```bash
# Свой профиль
curl -H "Authorization: Bearer $TOKEN" http://localhost:3000/users/<my-uuid>

# Обновить
curl -X PUT http://localhost:3000/users/<my-uuid> \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"timezone":"Europe/Moscow","locale":"ru"}'
```

---

### Real-Time (SSE)

#### `GET /notifications/stream/{user_id}`

Server-Sent Events стрим. `user_id` в пути должен совпадать с пользователем из токена.

```bash
curl -N -H "Authorization: Bearer $TOKEN" \
  "http://localhost:3000/notifications/stream/<user-uuid>"

# data: {"event":"goal_completed","payload":{"goal_id":"..."}}
# : keepalive   ← каждые 30 секунд
```

---

### Admin Panel

Все эндпоинты требуют HTTP Basic Auth (credentials из `.admin.env`). Rate limit: 5 попыток / 10 мин на IP.

```bash
# Статистика
curl -u admin:password http://localhost:3000/api/admin/stats

# Список пользователей (поиск по email)
curl -u admin:password "http://localhost:3000/api/admin/users?search=user@"

# Удалить пользователя (каскадное удаление всех данных)
curl -u admin:password -X DELETE http://localhost:3000/api/admin/users/<uuid>

# Рассылка уведомления
curl -u admin:password -X POST http://localhost:3000/api/admin/notifications/send \
  -H "Content-Type: application/json" \
  -d '{"recipients":"all","event":"daily_remainder","channel":"email","payload":{}}'

# Retry уведомления
curl -u admin:password -X POST http://localhost:3000/api/admin/notifications/<uuid>/retry

# Просмотр логов
curl -u admin:password "http://localhost:3000/api/admin/logs?filter_event=login"

# Метрики Prometheus
curl -u admin:password http://localhost:3000/api/admin/metrics-summary
```

---

## Тестирование

```bash
cd backend

make test          # все тесты
make test-break    # стоп на первом падении
make test-cov      # тесты + HTML-отчёт → htmlcov/index.html
```

### Структура тестов (186 тестов, 96% coverage)

```
tests/
├── fixtures/          # postgres_container, db_session, test_user, client, fake_redis
├── integration/       # HTTP E2E тесты через реальный PostgreSQL (testcontainers)
│   ├── test_auth.py              (15 тестов)
│   ├── test_sse.py               (11 тестов)
│   ├── test_habits_crud.py       (15 тестов)
│   ├── test_habit_records_crud.py(13 тестов)
│   ├── test_goals_crud.py        (11 тестов)
│   ├── test_goal_records_crud.py (11 тестов)
│   ├── test_notifications_crud.py(13 тестов)
│   ├── test_api_keys_crud.py     (13 тестов)
│   └── test_users_crud.py        (12 тестов)
├── redis/             # Unit-тесты Redis-сервисов (FakeRedis)
│   ├── test_cache.py             (10 тестов)
│   ├── test_sessions.py          (8 тестов)
│   ├── test_locks.py             (5 тестов)
│   ├── test_rate_limit.py        (7 тестов)
│   └── test_connection.py        (4 теста, реальный Redis через testcontainers)
└── tasks/             # Unit-тесты Celery-задач (прямой вызов, без .delay())
    ├── test_send_notification.py (10 тестов)
    └── test_periodic.py          (28 тестов)
```

**Ключевые паттерны:**
- Integration тесты используют реальный PostgreSQL через testcontainers — мок БД не применяется
- Каждый тест получает изолированную транзакцию; после теста — откат (нет утечек данных)
- SSE-тесты используют `httpx.AsyncClient` (sync TestClient зависает на бесконечном генераторе)
- Celery-задачи вызываются напрямую, `SessionLocal` патчится на тестовую сессию

---

## Безопасность

### JWT-аутентификация

- Токен подписывается HS256 с `JWT_SECRET_KEY`, содержит `jti` (UUID)
- Устанавливается как `HttpOnly; Secure; SameSite=Strict` cookie (JS-код не имеет доступа)
- `POST /auth/logout/` добавляет `jti` в Redis-blacklist (самоочищается через TTL)
- `get_current_user` проверяет blacklist при каждом запросе

### IDOR Protection

`create_crud_router()` на каждый `PUT`/`DELETE`/`GET /{id}` проверяет:
```python
if obj.user_id != current_user.id:
    raise HTTPException(403)
```
При `GET /` список фильтруется только по текущему пользователю. При `POST /` `user_id` берётся из токена, даже если клиент передал другое значение.

### Rate Limiting — 4 уровня

```
Nginx ingress       → 20 req/s на IP, max 10 соединений
FastAPI middleware   → 200 req/min на IP (fail-open, Redis sliding window)
Per-endpoint        → /auth/login: 10/min; /auth/register: 5/10min
Admin endpoints     → 5 попыток / 10 мин на IP
```

IP определяется из `X-Real-IP` только если запрос пришёл от доверенного прокси (`TRUSTED_PROXY_IPS`) — защита от IP-spoofing.

### TLS и секреты

- **cert-manager + Let's Encrypt** — автоматическая выдача и обновление TLS-сертификата через ACME HTTP-01
- **Bitnami Sealed Secrets** — секреты зашифрованы публичным ключом кластера и безопасно хранятся в git

### Dependency Scanning

- `pip-audit` и `npm audit` — в каждом CI-запуске; провал при HIGH/CRITICAL CVE
- **Trivy** — сканирование Docker-образов после сборки; SARIF загружается в GitHub Security tab
- **Dependabot** — автоматические PR с обновлением зависимостей каждый понедельник

---

## Observability

### Запуск стека мониторинга

```bash
# Из корня проекта
docker compose -f docker-compose.monitoring.yml up -d
```

| Сервис | Адрес |
|---|---|
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3001 |
| Loki | http://localhost:3100 |
| Jaeger | http://localhost:16686 |

### Компоненты

| Компонент | Роль |
|---|---|
| **Prometheus** | Сбор метрик: backend `/metrics`, postgres-exporter, redis-exporter, kube-state-metrics |
| **Grafana** | Визуализация метрик и логов; два преднастроенных дашборда (API + бизнес-метрики) |
| **Loki** | Агрегация логов (backend stdout → Promtail → Loki) |
| **Promtail** | Шиппер логов из Docker-контейнеров в Loki |
| **Jaeger** | Distributed tracing (OpenTelemetry → OTel Collector → Jaeger) |
| **OTel Collector** | Приём OTLP span'ов (grpc:4317, http:4318) → экспорт в Jaeger |

### Алерты Prometheus

| Алерт | Условие |
|---|---|
| `HighErrorRate` | HTTP 5xx > 5% |
| `HighLatencyP95` | P95 latency > 1s |
| `BackendDown` | backend недоступен |
| `PostgresDown` | PostgreSQL недоступен |
| `RedisDown` | Redis недоступен |

---

## Деплой

### CI/CD Pipeline (GitHub Actions)

```
git push
    │
    ├── test-backend       pip-audit + pytest
    ├── test-frontend      npm audit + vitest
    │
    ├── build-backend      docker build + push (CalVer: YYYY.MM.DD-SHA)
    ├── build-frontend     docker build + push
    │
    ├── security-scan      Trivy (backend + frontend образы)
    │
    └── update-manifests   kustomize edit set image → commit → ArgoCD sync
```

Версионирование образов: `YYYY.MM.DD-<short-sha>` (CalVer).

### Kubernetes (staging)

Манифесты в `k8s/`: базовые ресурсы в `base/`, патчи для staging в `overlays/staging/`.

```bash
# Первичная настройка кластера (k3s)
make install-sealed-secrets   # Bitnami Sealed Secrets controller
make install-cert-manager     # cert-manager + ClusterIssuer

# Запечатать секреты
cp .secrets.example .secrets  # заполнить
make seal-secrets             # → k8s/base/sealed-secret.yaml
git add k8s/base/sealed-secret.yaml && git commit

# ArgoCD подхватит изменения и выполнит sync автоматически
# Или вручную:
kubectl apply -k k8s/overlays/staging
```

#### Соответствие Docker Compose → Kubernetes

| Docker Compose | Kubernetes |
|---|---|
| `backend` | `Deployment/backend` + `Service/backend` |
| `frontend` | `Deployment/frontend` + `Service/frontend` |
| `db` | `StatefulSet/postgres` + `PVC` (5Gi) |
| `cache` | `Deployment/redis` + `PVC` (1Gi) |
| `celery_worker` | `Deployment/celery-worker` |
| `celery_beat` | `Deployment/celery-beat` (strategy: `Recreate` — гарантия одного экземпляра) |
| `reverse-proxy` | `Ingress` (nginx ingress controller + cert-manager TLS) |
| `.env` файлы | `ConfigMap` (нечувствительные) + `SealedSecret` (пароли) |

#### Проверка после деплоя

```bash
# TLS
curl -I https://your-domain.com

# API
TOKEN=$(curl -s -X POST https://your-domain.com/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"secret"}' | jq -r .access_token)
curl -H "Authorization: Bearer $TOKEN" https://your-domain.com/habits/

# Rate limit (ожидаем 503 после 20 req/s)
for i in $(seq 1 25); do
  curl -s -o /dev/null -w "%{http_code}\n" https://your-domain.com/health
done
```

---

## Структура проекта

```
habit_pet/
├── backend/
│   ├── app/
│   │   ├── core/                  # Config, DB, FastAPI init, logger, metrics, tracing
│   │   │   └── exceptions/        # AppError иерархия (CRUD, Service, Redis)
│   │   ├── dependencies/          # auth.py (JWT), admin_auth.py (Basic Auth)
│   │   ├── middleware/            # GlobalRateLimitMiddleware
│   │   ├── models/                # SQLAlchemy ORM: User, Habit, HabitRecord, Goal,
│   │   │                          # GoalRecord, Notification, APIKey, AuditLog
│   │   ├── schemas/               # Pydantic DTO (XxxCreate / XxxUpdate / XxxResponse)
│   │   ├── crud/
│   │   │   ├── base.py            # CRUDBase[Model, Create, Update]
│   │   │   └── router_factory.py  # create_crud_router() с JWT + ownership check
│   │   ├── routers/               # auth, sse, admin, system + crud/ (автогенерация)
│   │   ├── services/
│   │   │   ├── auth/              # AuthService (bcrypt), JWTService (HS256)
│   │   │   └── redis/             # CacheService, SessionService, RateLimitService,
│   │   │                          # LockService, PubSubService
│   │   └── tasks/                 # Celery: celery_app, notifications, periodic
│   ├── alembic/versions/          # Миграции БД
│   ├── tests/                     # 186 тестов (integration, redis, tasks)
│   ├── Dockerfile
│   ├── Makefile
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── api/                   # HTTP-клиент (auth.js, habits.js, ...)
│   │   ├── components/            # HabitCard, Layout, ConfirmModal, Button, Input, ...
│   │   ├── pages/                 # HabitsPage, HabitDetailPage, LoginPage, ...
│   │   └── admin/                 # AdminDashboard, AdminUsersPage, AdminLogsPage, ...
│   ├── index.html
│   └── vite.config.js
│
├── k8s/
│   ├── base/                      # Namespace, ConfigMap, Ingress, Deployments, Services,
│   │   │                          # StatefulSet (postgres), PVCs, cert-manager, monitoring
│   │   └── sealed-secret.yaml     # Зашифрованные секреты (безопасно в git)
│   ├── overlays/staging/          # Kustomize-патчи: реплики, хранилище
│   └── argocd/application.yaml    # ArgoCD Application (habit-pet-staging)
│
├── monitoring/
│   ├── prometheus/                # prometheus.yml + alerts.yml
│   ├── grafana/provisioning/      # datasources + dashboards
│   ├── loki/                      # loki-config.yml
│   ├── promtail/                  # promtail-config.yml
│   └── otel-collector/            # config.yml (OTLP → Jaeger)
│
├── docs/pages/                    # MkDocs-документация
├── docker-compose.yml             # Dev: backend, frontend, db, cache, nginx, celery
├── docker-compose.staging.yml     # Staging
├── docker-compose.monitoring.yml  # Monitoring stack
└── .github/workflows/ci-cd.yml    # CI/CD pipeline
```

---

## Технический стек

| Слой | Технология | Версия |
|---|---|---|
| Language | Python | 3.13 |
| Framework | FastAPI | 0.128 |
| ORM | SQLAlchemy | 2.0 |
| Database | PostgreSQL | 17 |
| Cache/Queue | Redis | 8.4 |
| Task Queue | Celery | — |
| Auth | PyJWT + passlib/bcrypt | — |
| Migrations | Alembic | — |
| Frontend | React + Vite | — |
| Styling | Tailwind CSS | — |
| Charts | Chart.js + react-chartjs-2 | — |
| Testing | pytest + testcontainers + fakeredis | — |
| Containerization | Docker + Docker Compose | — |
| Orchestration | Kubernetes (k3s) | — |
| GitOps | ArgoCD + Kustomize | — |
| CI/CD | GitHub Actions | — |
| Metrics | Prometheus + Grafana | — |
| Logs | Loki + Promtail | — |
| Tracing | Jaeger + OpenTelemetry | — |
| Secrets | Bitnami Sealed Secrets | — |
| TLS | cert-manager + Let's Encrypt | — |
| Security Scan | Trivy + pip-audit + npm audit | — |
