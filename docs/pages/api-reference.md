# API Reference

**Base URL:** `http://localhost:3000`  
**Документация:** `GET /docs` (Swagger UI) · `GET /redoc` (ReDoc)  
**Content-Type:** `application/json`

---

## Аутентификация

Все эндпоинты, кроме `/auth/*`, `/health` и `/metrics`, требуют заголовок:

```
Authorization: Bearer <access_token>
```

Токен получается через `POST /auth/login/`. При отсутствии заголовка или невалидном токене — `401 Unauthorized`.

---

## System

### `GET /health`

Проверка работоспособности сервиса.

**Ответ `200`:**
```json
{ "status": "ok", "timestamp": "2026-05-21T12:00:00.000Z" }
```

### `GET /health/db`

Проверка соединения с PostgreSQL.

**Ответ `200`:**
```json
{ "status": "ok", "database": "connected" }
```

---

## Authentication

### `POST /auth/register/`

Регистрация нового пользователя. Возвращает данные пользователя (без токена — используйте `/auth/login/` для получения токена).

**Rate limit:** 5 запросов за 10 минут с одного IP.

**Тело запроса:**

| Поле | Тип | Обязательно | Описание |
|---|---|---|---|
| `email` | string (email) | ✅ | Email-адрес |
| `password` | string (8–100 символов) | Для local | Пароль (не нужен для OAuth) |
| `auth_provider` | `local` \| `google` \| `github` | ✅ | Способ авторизации |
| `timezone` | string | — | Часовой пояс (default: `UTC`) |
| `locale` | string | — | Язык (default: `en`) |

**Ответ `201`:** `UserResponse`

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "email": "user@example.com",
  "auth_provider": "local",
  "timezone": "Europe/Moscow",
  "locale": "ru",
  "created_at": "2026-05-21T12:00:00Z",
  "updated_at": "2026-05-21T12:00:00Z",
  "last_login_at": null
}
```

**Коды ошибок:** `400` дубликат email, `422` ошибка валидации, `429` rate limit.

```bash
curl -X POST http://localhost:3000/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"secret123","auth_provider":"local"}'
```

---

### `POST /auth/login/`

Вход в систему. Возвращает JWT-токен.

**Rate limit:** 10 запросов за 1 минуту с одного IP.

**Тело запроса:**

| Поле | Тип | Описание |
|---|---|---|
| `email` | string (email) | Email-адрес |
| `password` | string | Пароль |

**Ответ `200`:** `TokenResponse`

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "user": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "email": "user@example.com",
    "auth_provider": "local",
    "timezone": "UTC",
    "locale": "en",
    "created_at": "2026-05-21T12:00:00Z",
    "updated_at": "2026-05-21T12:00:00Z",
    "last_login_at": "2026-05-21T14:30:00Z"
  }
}
```

**Коды ошибок:** `401` неверные данные, `429` rate limit.

```bash
TOKEN=$(curl -s -X POST http://localhost:3000/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"secret123"}' | jq -r .access_token)
```

---

## CRUD Resources

Все 7 ресурсов используют единый шаблон, сгенерированный `create_crud_router()`.

!!! note "Аутентификация обязательна"
    Все CRUD-эндпоинты требуют `Authorization: Bearer <token>`. Данные автоматически фильтруются по текущему пользователю — клиент видит только свои ресурсы.

### Общие параметры GET-списка

| Параметр | Тип | Default | Описание |
|---|---|---|---|
| `skip` | int | 0 | Смещение (pagination) |
| `limit` | int | 100 | Максимум записей (max: 200) |
| `habit_id` | UUID | — | Фильтр по привычке (для habit_records) |
| `goal_id` | UUID | — | Фильтр по цели (для goal_records) |

!!! info "user_id не нужен"
    Параметр `user_id` игнорируется — фильтрация автоматически применяется по пользователю из токена.

### Коды ответов

| Код | Описание |
|---|---|
| `200` | Успех |
| `201` | Создано |
| `401` | Нет токена или токен невалиден |
| `403` | Ресурс принадлежит другому пользователю |
| `404` | Не найдено |
| `409` | Конфликт (дубликат) |
| `422` | Ошибка валидации |
| `429` | Rate limit |

---

### Users `/users`

Пользователь может читать, изменять и удалять **только свой аккаунт**. `POST /users/` запрещён — используйте `/auth/register/`.

```bash
# Получить свой профиль
curl -H "Authorization: Bearer $TOKEN" \
  http://localhost:3000/users/<my-uuid>

# Обновить профиль
curl -X PUT http://localhost:3000/users/<my-uuid> \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"timezone":"Europe/Moscow","locale":"ru"}'

# Удалить аккаунт
curl -X DELETE http://localhost:3000/users/<my-uuid> \
  -H "Authorization: Bearer $TOKEN"
```

**UserUpdate:** `email` (opt), `password` (opt, 8–100 символов), `timezone` (opt), `locale` (opt)

---

### Habits `/habits`

`user_id` в теле запроса игнорируется — берётся из токена автоматически.

```bash
# Создать привычку
curl -X POST http://localhost:3000/habits/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Morning run","unit":"km","periodicity":"daily","target_value":5}'

# Список своих привычек
curl -H "Authorization: Bearer $TOKEN" http://localhost:3000/habits/
```

**HabitCreate:**

| Поле | Тип | Обязательно | Описание |
|---|---|---|---|
| `name` | string | ✅ | Название (max 255) |
| `unit` | string | ✅ | Единица измерения |
| `periodicity` | enum | — | `daily`/`weekly`/`monthly` (default: `daily`) |
| `description` | string | — | Описание |
| `target_value` | int | — | Целевое значение |

**HabitResponse** добавляет: `id`, `user_id`, `created_at`, `archived_at`.

---

### Habit Records `/habit_records`

```bash
curl -X POST http://localhost:3000/habit_records/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"habit_id":"<uuid>","value":5,"notes":"Felt good"}'

curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:3000/habit_records/?habit_id=<uuid>"
```

**HabitRecordCreate:** `habit_id`, `value` (int), `notes` (opt)  
**HabitRecordUpdate:** `value` (opt), `notes` (opt)  
**HabitRecordResponse** добавляет: `id`, `user_id`, `timestamp`

---

### Goals `/goals`

```bash
curl -X POST http://localhost:3000/goals/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Run 100km","start_date":"2026-01-01T00:00:00Z","end_date":"2026-12-31T00:00:00Z","target_value":100}'
```

**GoalCreate:** `name`, `start_date`, `end_date`, `description` (opt), `habit_id` (opt), `target_value` (opt)

---

### Goal Records `/goal_records`

```bash
curl -X POST http://localhost:3000/goal_records/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"goal_id":"<uuid>","value":10,"source":"manual"}'

curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:3000/goal_records/?goal_id=<uuid>"
```

**GoalRecordCreate:** `goal_id`, `value`, `source` (`manual`/`habit_auto`/`api`)

---

### Notifications `/notifications`

```bash
curl -X POST http://localhost:3000/notifications/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"channel":"email","event":"daily_remainder","scheduled_at":"2026-05-21T08:00:00Z"}'

curl -H "Authorization: Bearer $TOKEN" http://localhost:3000/notifications/
```

При создании уведомления автоматически ставится Celery-задача `send_notification.delay()`.

**NotificationCreate:**

| Поле | Тип | Описание |
|---|---|---|
| `channel` | enum | `email` / `push` / `webhook` |
| `event` | enum | `goal_completed` / `daily_remainder` / `streak_lost` / `summary_weekly` |
| `scheduled_at` | datetime (ISO 8601) | Дата и время отправки (timezone-aware) |
| `payload` | object | Произвольные данные (default: `{}`) |

**NotificationUpdate:** `status`, `sent_at`, `retry_count`

---

### API Keys `/api_keys`

```bash
curl -X POST http://localhost:3000/api_keys/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"My App Key","scopes":{"read":true}}'
```

**APIKeyCreate:** `name`, `scopes` (dict, opt), `expires_at` (datetime, opt)

---

## Real-Time (SSE)

### `GET /notifications/stream/{user_id}`

Открывает Server-Sent Events стрим для пользователя. Требует Bearer-токен; `user_id` в пути должен совпадать с пользователем из токена — иначе `403 Forbidden`.

**Content-Type:** `text/event-stream`

**Формат событий:**

```
data: {"event":"goal_completed","payload":{"goal_id":"..."}}\n\n

: keepalive\n\n   ← каждые 30 секунд
```

**Типы событий:**

| Событие | Описание |
|---|---|
| `goal_completed` | Цель выполнена |
| `daily_remainder` | Ежедневное напоминание |
| `streak_lost` | Серия прервалась |
| `summary_weekly` | Еженедельный отчёт |

```bash
curl -N -H "Authorization: Bearer $TOKEN" \
  "http://localhost:3000/notifications/stream/<user-uuid>"
```

---

## Admin Panel

Все эндпоинты требуют **HTTP Basic Auth** (credentials из `.admin.env`).

```bash
curl -u admin:password http://localhost:3000/api/admin/stats
```

### `GET /api/admin/stats`

**Ответ `200`:**
```json
{
  "users_total": 150,
  "users_active_today": 23,
  "habits_total": 380,
  "records_today": 156,
  "notifications_pending": 12,
  "notifications_failed": 3
}
```

---

### `GET /api/admin/users`

| Параметр | Тип | Описание |
|---|---|---|
| `skip` | int | Смещение |
| `limit` | int | Максимум (default 50) |
| `search` | string | Поиск по email (ILIKE) |

---

### `DELETE /api/admin/users/{user_id}`

Удаляет пользователя и все связанные данные (каскадное удаление).

**Ответ:** `204 No Content`

---

### `GET /api/admin/notifications`

| Параметр | Значения | Описание |
|---|---|---|
| `filter_status` | `all`, `pending`, `sent`, `failed` | Фильтр по статусу |
| `skip`, `limit` | — | Пагинация |

---

### `POST /api/admin/notifications/send`

Рассылка уведомления всем пользователям или выбранным.

**Тело:**
```json
{
  "recipients": "all",
  "event": "daily_remainder",
  "channel": "email",
  "payload": {}
}
```

`recipients` — `"all"` или массив UUID.

---

### `POST /api/admin/notifications/{notification_id}/retry`

Переводит уведомление в статус PENDING (retry_count = 0) и ставит в Celery-очередь.

**Ответ:** `204 No Content`

---

### `GET /api/admin/habits`

| Параметр | Описание |
|---|---|
| `search` | Поиск по email пользователя |
| `skip`, `limit` | Пагинация |

---

### `GET /api/admin/logs`

| Параметр | Значения | Описание |
|---|---|---|
| `filter_event` | `all`, `habit_created`, `record_added`, `login`, `api_call` | Фильтр |
| `skip`, `limit` | — | Пагинация |

---

### `GET /api/admin/metrics-summary`

Текущие значения Prometheus-метрик из registry Python-процесса.

```bash
curl -u admin:password http://localhost:3000/api/admin/metrics-summary
```
