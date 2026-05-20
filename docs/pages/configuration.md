# Configuration

Все настройки передаются через переменные окружения. В локальной разработке — через env-файлы в папке `backend/`. В Docker Compose — через секцию `env_file`.

!!! tip "Шаблоны"
    Для каждого env-файла есть шаблон `.example`. Скопируйте нужный и заполните значения:
    ```bash
    cp backend/.db.env.example backend/.db.env
    cp backend/.redis.env.example backend/.redis.env
    cp backend/.admin.env.example backend/.admin.env
    ```

## `.db.env` — PostgreSQL

| Переменная | Обязательна | По умолчанию | Описание |
|---|---|---|---|
| `POSTGRES_USER` | ✅ | — | Имя пользователя БД |
| `POSTGRES_PASSWORD` | ✅ | — | Пароль пользователя БД |
| `POSTGRES_DB` | ✅ | — | Имя базы данных |
| `POSTGRES_HOST` | ✅ | — | Хост PostgreSQL (`localhost` / `db` в Docker) |
| `POSTGRES_PORT` | ✅ | — | Порт PostgreSQL (обычно `5432`) |

Пример для локальной разработки:

```dotenv
POSTGRES_USER=habit_user
POSTGRES_PASSWORD=dev_password
POSTGRES_DB=habitsdb
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
```

## `.redis.env` — Redis

| Переменная | Обязательна | По умолчанию | Описание |
|---|---|---|---|
| `REDIS_PASSWORD` | ✅ | — | Пароль Redis (`requirepass`) |
| `REDIS_HOST` | ✅ | — | Хост Redis (`localhost` / `cache` в Docker) |
| `REDIS_PORT` | ✅ | — | Порт Redis (обычно `6379`) |

```dotenv
REDIS_PASSWORD=dev_redis_password
REDIS_HOST=localhost
REDIS_PORT=6379
```

## `.admin.env` — Admin Panel & JWT

| Переменная | Обязательна | По умолчанию | Описание |
|---|---|---|---|
| `ADMIN_USERNAME` | ✅ | — | Логин для `/api/admin/*` (HTTP Basic Auth) |
| `ADMIN_PASSWORD` | ✅ | — | Пароль для `/api/admin/*` |
| `JWT_SECRET_KEY` | ✅ | — | 64-символьный hex-ключ для подписи JWT токенов |
| `JWT_EXPIRE_MINUTES` | — | `1440` | Время жизни access-токена (по умолчанию 24 часа) |

```dotenv
ADMIN_USERNAME=admin
ADMIN_PASSWORD=strong_secret_password
JWT_SECRET_KEY=3ae5d0ff7f80c7e6204f529641b94dbab61edccf9d0b3e9647666dbf582dc905
JWT_EXPIRE_MINUTES=1440
```

Генерация нового `JWT_SECRET_KEY`:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

!!! danger "Отсутствующие переменные = отказ"
    Если `ADMIN_USERNAME`, `ADMIN_PASSWORD` или `JWT_SECRET_KEY` не заданы, приложение вернёт ошибку при первом обращении. Для JWT — `RuntimeError` при старте; для admin — `503 Service Unavailable` на все `/api/admin/*` запросы.

## Внутренние переменные приложения

Эти переменные опциональны — приложение работает без них.

| Переменная | По умолчанию | Описание |
|---|---|---|
| `CORS_ORIGINS` | `""` | Разрешённые origins через запятую. Пример: `https://app.example.com,http://localhost:81` |
| `SQL_ECHO` | `"false"` | Логировать все SQL-запросы (`"true"` для отладки) |
| `LOG_DIR` | `/app/logs` | Директория для файлов логов |
| `GLOBAL_RATE_LIMIT` | `200` | Макс. запросов на IP за окно (GlobalRateLimitMiddleware) |
| `GLOBAL_RATE_WINDOW` | `60` | Размер скользящего окна в секундах |
| `OTEL_ENABLED` | `"false"` | Включить OpenTelemetry трейсинг |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `otel-collector:4317` | OTLP gRPC endpoint |

!!! warning "CORS_ORIGINS в production"
    Если `CORS_ORIGINS` пуст, браузерные cross-origin запросы будут заблокированы CORS-политикой. Задайте явный список origins для staging и prod.

Примеры:

```bash
# Включить SQL-логирование
SQL_ECHO=true make dev

# Снять rate limit для нагрузочного тестирования
GLOBAL_RATE_LIMIT=10000 GLOBAL_RATE_WINDOW=1 make dev

# Включить трейсинг
OTEL_ENABLED=true OTEL_EXPORTER_OTLP_ENDPOINT=localhost:4317 make dev
```

## Логирование

**Файл:** `backend/app/core/logger.py`

| Параметр | Значение | Описание |
|---|---|---|
| `maxBytes` | 10 MB | Максимальный размер лог-файла |
| `backupCount` | 5 | Количество архивных файлов |
| `LOG_DIR` | `/app/logs` | Директория (переопределяется env) |

При превышении 10 MB текущий файл переименовывается в `habitpet.log.1`, и создаётся новый `habitpet.log`. После 5 ротаций самый старый файл (`habitpet.log.5`) удаляется.

**Graceful degradation:** если директория `LOG_DIR` недоступна (нет прав или не существует), лог идёт только в stdout — приложение не падает.

## Swagger UI

FastAPI Swagger UI настроен с дополнительными параметрами:

| Параметр | Значение | Описание |
|---|---|---|
| `persistAuthorization` | `true` | Сохраняет auth-заголовки после перезагрузки страницы |
| `deepLinking` | `true` | Прямые URL на конкретные операции (`/docs#/Auth/post_auth_login`) |
| `displayRequestDuration` | `true` | Показывает время выполнения каждого запроса |
| `docExpansion` | `"none"` | Все операции свёрнуты по умолчанию |

Пример включения SQL-логирования:

```bash
SQL_ECHO=true make dev
```

## Конфигурация в Docker Compose

В `docker-compose.yml` каждый сервис получает переменные через `env_file`:

```yaml
backend:
  env_file:
    - backend/.db.env
    - backend/.redis.env
    - backend/.admin.env
  environment:
    POSTGRES_HOST: db     # переопределяет значение из .db.env
    REDIS_HOST: cache     # переопределяет значение из .redis.env
```

`environment` имеет приоритет над `env_file` — так хосты переключаются на имена Docker-сервисов.

## `.monitoring.env` — Grafana

Используется сервисами мониторинга в `docker-compose.monitoring.yml`.

| Переменная | По умолчанию | Описание |
|---|---|---|
| `GF_SECURITY_ADMIN_PASSWORD` | `admin` | Пароль Grafana UI |
| `GF_SECURITY_ADMIN_USER` | `admin` | Логин Grafana UI |

```dotenv
GF_SECURITY_ADMIN_USER=admin
GF_SECURITY_ADMIN_PASSWORD=your_grafana_password
```

!!! warning "Смените пароль Grafana"
    Стандартный `admin/admin` не подходит даже для staging. Задайте переменные перед запуском `make monitoring-up`.

## `.ngrok.env` — Ngrok туннель

Опциональный сервис для экспоуза локального стека в интернет (для тестов с webhook'ами или мобильным клиентом).

| Переменная | Описание |
|---|---|
| `NGROK_AUTHTOKEN` | Auth токен из [dashboard.ngrok.com](https://dashboard.ngrok.com) |

```dotenv
NGROK_AUTHTOKEN=your_ngrok_token
```

Ngrok-сервис запускается вместе с docker-compose и создаёт публичный HTTPS-туннель согласно `ngrok.yml`. Web UI доступен на `http://localhost:4040`.

## Celery — Redis URLs

Celery-приложение строит URL из тех же переменных Redis, добавляя индексы баз:

```python
broker  = f"redis://:{REDIS_PASSWORD}@{REDIS_HOST}:{REDIS_PORT}/1"
backend = f"redis://:{REDIS_PASSWORD}@{REDIS_HOST}:{REDIS_PORT}/2"
```

`db/0` остаётся для приложения (кеш, pub/sub, rate limit).
