# Architecture

## Структура папок

```
backend/
├── app/
│   ├── core/                      # Инфраструктурный слой
│   │   ├── config.py              # Параметры FastAPI (docs, tags, swagger)
│   │   ├── database.py            # SQLAlchemy engine, SessionLocal, Base, get_session()
│   │   ├── fastapi.py             # Инициализация app, lifespan, middleware, handlers
│   │   ├── logger.py              # RotatingFileHandler + StreamHandler
│   │   └── exceptions/
│   │       ├── base_exception.py  # AppError — базовый класс всех ошибок
│   │       ├── crud_exceptions.py # ObjectNotFoundError, DuplicateKeyError, DatabaseError
│   │       ├── service_exceptions.py  # Auth-ошибки
│   │       ├── redis_exceptions.py    # RateLimitExceededError, LockNotAcquiredError
│   │       └── exception_handlers.py  # Глобальный handler → JSONResponse
│   │
│   ├── dependencies/              # FastAPI зависимости
│   │   └── auth.py                # get_current_user → декодирует Bearer JWT → User
│   │
│   ├── models/                    # SQLAlchemy ORM (таблицы БД)
│   │   ├── enums.py               # Все Enum-ы проекта
│   │   ├── user.py                # User
│   │   ├── session.py             # Session (DateTime, не Time)
│   │   ├── habit.py               # Habit
│   │   ├── habit_record.py        # HabitRecord
│   │   ├── goal.py                # Goal
│   │   ├── goal_record.py         # GoalRecord
│   │   ├── notification.py        # Notification (DateTime, не Time)
│   │   ├── api_key.py             # APIKey (DateTime, не Time)
│   │   └── audit_log.py           # AuditLog
│   │
│   ├── schemas/                   # Pydantic DTO (валидация запросов/ответов)
│   │   ├── users.py               # UserCreate, UserUpdate, UserResponse,
│   │   │                          # LoginRequest, TokenResponse
│   │   ├── habits.py
│   │   ├── habit_records.py
│   │   ├── goals.py
│   │   ├── goal_records.py
│   │   ├── notifications.py       # scheduled_at/sent_at/created_at → datetime
│   │   └── api_keys.py            # expires_at/created_at/revoked_at → datetime
│   │
│   ├── crud/                      # Операции с БД
│   │   ├── base.py                # CRUDBase[Model, Create, Update] — generic класс
│   │   ├── router_factory.py      # create_crud_router() — с JWT-auth и ownership check
│   │   ├── users.py               # UserCRUD (+ get_by_email, hashing)
│   │   ├── notifications.py       # NotificationCRUD (+ Celery dispatch)
│   │   └── [entity].py            # Остальные — наследуют CRUDBase без изменений
│   │
│   ├── routers/                   # FastAPI роутеры (HTTP-слой)
│   │   ├── __init__.py            # Список всех роутеров
│   │   ├── auth.py                # /auth/register, /auth/login → TokenResponse
│   │   ├── sse.py                 # /notifications/stream (auth + ownership)
│   │   ├── admin.py               # /api/admin/* (HTTP Basic, 503 если env не задан)
│   │   ├── system.py              # /health, /health/db
│   │   └── crud/                  # Автогенерированные CRUD-маршруты
│   │
│   ├── services/
│   │   ├── auth/
│   │   │   ├── auth_service.py    # AuthService: register_user, login_user (bcrypt)
│   │   │   └── jwt_service.py     # create_access_token, decode_access_token (HS256)
│   │   └── redis/
│   │       ├── client.py          # init_redis, close_redis, get_redis
│   │       ├── cache.py           # CacheService: SCAN-based invalidate_prefix
│   │       ├── sessions.py        # SessionService: create/get/delete (sliding TTL)
│   │       ├── rate_limit.py      # RateLimitService: sliding window (sorted set)
│   │       ├── locks.py           # LockService: NX SET + Lua atomic release
│   │       └── pubsub.py          # PubSubService: publish/subscribe (async gen)
│   │
│   └── tasks/                     # Celery
│       ├── celery_app.py          # Celery instance, Beat schedule
│       ├── notifications.py       # send_notification (max 3 retries)
│       └── periodic.py            # check_streaks, send_daily_reminders, ...
│
├── alembic/
│   └── versions/
│       ├── 632ab30163c5_initial_commit.py
│       └── cfc17320ce2d_fix_time_to_datetime_fields.py
├── tests/                         # Тесты (integration, redis, tasks)
├── Dockerfile
├── Makefile
└── requirements.txt
```

## Слои приложения

```
HTTP Request
    │
    ▼
┌──────────────────────────────────────────────┐
│              Middleware                       │
│  GlobalRateLimitMiddleware (X-Real-IP)        │
│  log_requests: METHOD PATH → STATUS (Xms)    │
└──────────────────────────────────────────────┘
    │
    ▼
┌──────────────────────────────────────────────┐
│                   Router                      │
│  Валидация path/query params (Pydantic)       │
│  get_current_user() → декодирует Bearer JWT   │
│  get_session, get_redis                       │
│  Per-endpoint rate limit (/auth/*)            │
└──────────────────────────────────────────────┘
    │
    ├──► CRUD layer (CRUDBase / NotificationCRUD)
    │        │  ownership check: obj.user_id == current_user.id
    │        ├──► PostgreSQL (SQLAlchemy Session)
    │        └──► Redis Cache (CacheService, SCAN-based)
    │
    └──► Service layer (AuthService, JWTService, RateLimitService, ...)
             │
             └──► Redis / bcrypt / JWT (HS256)
```

## CRUD Factory

Фабрика `create_crud_router()` генерирует 5 стандартных эндпоинтов для любой сущности. Все эндпоинты требуют Bearer-токен и применяют проверку владельца.

```python
habits_crud_router = create_crud_router(
    prefix="/habits",
    crud=habits_crud,
    create_schema=HabitCreate,
    response_schema=HabitResponse,
    update_schema=HabitUpdate,
    tags=["Habits"],
)

# Для /users — пользователь управляет только своим аккаунтом
users_crud_router = create_crud_router(
    prefix="/users",
    ...,
    current_user_is_resource=True,
)
```

Что генерируется автоматически:

| Метод | Путь | Auth | Ownership | Кеш |
|---|---|---|---|---|
| `POST` | `/{resource}/` | ✅ Bearer | `user_id` → из токена | инвалидация list |
| `GET` | `/{resource}/` | ✅ Bearer | фильтр по `current_user.id` | TTL 60s |
| `GET` | `/{resource}/{id}` | ✅ Bearer | `obj.user_id == current_user.id` | TTL 300s |
| `PUT` | `/{resource}/{id}` | ✅ Bearer | `obj.user_id == current_user.id` | инвалидация item + list |
| `DELETE` | `/{resource}/{id}` | ✅ Bearer | `obj.user_id == current_user.id` | инвалидация item + list |

Лимит на количество записей: `limit = min(limit, 200)` — защита от выгрузки всей таблицы одним запросом.

## Redis — использование по базам

| База | Назначение | Ключи |
|---|---|---|
| `db/0` | Кеш CRUD-ответов, сессии, distributed locks, rate limit, pub/sub | `habits:list:*`, `session:*`, `lock:*`, `rate:*`, `sse:notifications:*` |
| `db/1` | Celery broker (очередь задач) | служебные Celery ключи |
| `db/2` | Celery result backend | результаты задач |

**Полная карта паттернов ключей в `db/0`:**

| Паттерн | TTL | Сервис | Назначение |
|---|---|---|---|
| `{entity}:list:{filters}` | 60s | CacheService | Кеш списков CRUD |
| `{entity}:item:{id}` | 300s | CacheService | Кеш отдельных объектов |
| `session:{uuid}` | 7 дней (sliding) | SessionService | Данные пользовательской сессии |
| `lock:{resource}` | 10–Ns | LockService | Distributed lock |
| `rate:{type}:{ip}` | Размер окна | RateLimitService | Sliding window rate limit |
| `sse:notifications:{user_id}` | — | PubSubService | SSE pub/sub канал |

!!! info "CacheService.invalidate_prefix — итеративный SCAN"
    `invalidate_prefix` использует `SCAN` с курсором вместо блокирующей команды `KEYS`. Это безопасно в production при любом количестве ключей.

## Kubernetes — схема ресурсов

В staging-окружении Docker Compose заменяется Kubernetes. Соответствие сервисов:

| Docker Compose | Kubernetes |
|---|---|
| `backend` | `Deployment/backend` + `Service/backend` |
| `frontend` | `Deployment/frontend` + `Service/frontend` |
| `db` (postgres) | `StatefulSet/postgres` + `Service/postgres` + `PVC` |
| `cache` (redis) | `Deployment/redis` + `Service/redis` + `PVC` |
| `celery_worker` | `Deployment/celery-worker` |
| `celery_beat` | `Deployment/celery-beat` (strategy: Recreate) |
| `reverse-proxy` (nginx) | `Ingress` (nginx ingress controller) |
| `.env` файлы | `ConfigMap` (нечувствительные) + `Secret` (пароли) |

Управление манифестами — через Kustomize: `base/` содержит общие ресурсы, `overlays/staging/` накладывает патчи. Подробнее: [Kubernetes](kubernetes.md).

## Lifecycle приложения

```
docker compose up
    │
    └──► CMD: alembic upgrade head    ← применить все миграции
              │
              └──► uvicorn app.core.fastapi:app
                       │
                       ├── lifespan startup:
                       │      init_redis()  ← создать Redis connection pool
                       │
                       ├── register routers (system, auth, sse, admin, 7×crud)
                       │      └── все CRUD: Depends(get_current_user)
                       ├── add_exception_handler(AppError, ...)
                       ├── add_middleware(GlobalRateLimitMiddleware)
                       └── add_middleware(log_requests)
```

## Кеширование

Логика в `router_factory.py`:

- **List** (`GET /{resource}/`): ключ `{resource}:list:{user_id}:{habit_id}:{goal_id}:{skip}:{limit}`, TTL 60s.
- **Item** (`GET /{resource}/{id}`): ключ `{resource}:item:{id}`, TTL 300s.
- **Write** (POST/PUT/DELETE): удаляет `{resource}:item:{id}` и инвалидирует все `{resource}:list:*`.

## Обработка ошибок

```
AppError (HTTP 500)
├── CRUDError (500)
│   ├── ObjectNotFoundError    → 404
│   ├── DuplicateKeyError      → 409
│   └── DatabaseError          → 500
├── ServiceError (400)
│   └── AuthenticationError
│       ├── UserAlreadyExistsError    → 400
│       ├── PasswordRequiredError     → 422
│       ├── PasswordNotAllowedError   → 400
│       └── InvalidCredentialsError  → 401
├── RateLimitExceededError     → 429
└── LockNotAcquiredError       → 409
```

Все `AppError` перехватываются `app_error_handler` и возвращаются как `{"detail": "..."}`.  
Необработанные исключения логируются и возвращают `500 Internal server error`.
