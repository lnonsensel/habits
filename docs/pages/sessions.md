# Sessions & Distributed Locks

Два Redis-сервиса для управления состоянием: `SessionService` (пользовательские сессии) и `LockService` (распределённые блокировки).

---

## SessionService

**Файл:** `backend/app/services/redis/sessions.py`

### Назначение

Хранит данные пользовательской сессии в Redis. Сессия создаётся при логине и используется для восстановления контекста без повторной аутентификации в БД.

### Параметры

| Параметр | Значение | Описание |
|---|---|---|
| `SESSION_TTL` | 604800 (7 дней) | Время жизни сессии в секундах |
| Ключ Redis | `session:{uuid4}` | Формат хранения в Redis db/0 |
| Хранимое значение | JSON-строка | Произвольный словарь данных сессии |

### Sliding Expiry

При каждом вызове `get()` TTL автоматически продлевается на `SESSION_TTL`:

```python
async def get(self, session_id: str) -> dict | None:
    raw = await self._r.get(self._key(session_id))
    if raw is None:
        return None
    await self._r.expire(self._key(session_id), SESSION_TTL)  # продление
    return json.loads(raw)
```

Это означает, что активный пользователь **никогда не вылетит** из сессии — TTL обновляется при каждом обращении. Сессия истекает только при 7 днях полного бездействия.

### API

```python
session_service = SessionService(redis_client)

# Создать сессию — возвращает session_id
session_id = await session_service.create({"user_id": "...", "email": "..."})
# → "f47ac10b-58cc-4372-a567-0e02b2c3d479"

# Получить данные (+ продлить TTL)
data = await session_service.get(session_id)
# → {"user_id": "...", "email": "..."}

# Удалить сессию (logout)
await session_service.delete(session_id)
```

### Ключи в Redis

```
session:f47ac10b-58cc-4372-a567-0e02b2c3d479  →  {"user_id": "...", "email": "..."}
session:a1b2c3d4-...                           →  {...}
```

!!! note "База Redis"
    Сессии хранятся в `db/0` — вместе с кешем CRUD и rate limiting.
    Celery использует `db/1` (broker) и `db/2` (result backend).

---

## LockService

**Файл:** `backend/app/services/redis/locks.py`

### Назначение

Распределённая блокировка на основе Redis SET NX EX. Гарантирует, что критическая секция выполняется **не более чем одним процессом одновременно** — важно при горизонтальном масштабировании (несколько реплик backend или Celery worker'ов).

### Механизм

```
Процесс A                Redis                 Процесс B
    │                      │                       │
    ├─ SET lock:X token_A  │                       │
    │   NX (only if empty) │                       │
    │   EX 10 (TTL 10s) ───►  lock:X = token_A    │
    │                      │                       │
    │  (критическая        │  ├─ SET lock:X token_B
    │   секция)            │  │   NX → nil (заблокировано!)
    │                      │  │                    │
    ├─ GET lock:X ─────────►  "token_A"            │
    ├─ (token_A == token_A)│                       │
    ├─ DEL lock:X ─────────►  (удалено)            │
    │                      │  ├─ SET lock:X token_B│
    │                      │  │   NX → OK ─────────►  (получила блокировку)
```

### Атомарный release (защита от TOCTOU)

При release лок освобождается **атомарным Lua-скриптом**: сравнение токена и удаление выполняются за одну операцию Redis. Это исключает race condition — между `GET` и `DEL` другой процесс не может перехватить ключ:

```lua
-- Lua-скрипт (app/services/redis/locks.py)
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
```

```python
finally:
    await self._r.eval(_RELEASE_SCRIPT, 1, key, token)
```

Если TTL истёк и другой процесс уже занял lock (с другим token), скрипт вернёт `0` и не тронет чужой ключ.

### API

Используется только как async context manager:

```python
lock_service = LockService(redis_client)

try:
    async with lock_service.acquire("send_weekly_summary", ttl=30):
        # эта секция выполняется строго одним процессом
        await run_weekly_summary()
except LockNotAcquiredError:
    # другой процесс уже выполняет эту задачу
    logger.warning("Weekly summary already running, skipping")
```

### Параметры

| Параметр | Default | Описание |
|---|---|---|
| `resource` | — | Имя ресурса (часть ключа Redis) |
| `ttl` | `10` секунд | Автоматическое освобождение при зависании |

### Ключи в Redis

```
lock:send_weekly_summary  →  "f47ac10b-..."  (token, TTL 10–30s)
lock:check_streaks        →  "a1b2c3d4-..."
```

!!! warning "TTL должен быть достаточным"
    TTL должен превышать максимальное время выполнения операции. Если задача занимает 25 секунд, а TTL=10 — lock автоматически освободится, и другой процесс войдёт в критическую секцию.

!!! tip "LockNotAcquiredError"
    Исключение `LockNotAcquiredError` возвращает HTTP 409 через глобальный `app_error_handler`. В Celery-задачах его нужно перехватывать явно.

---

## Redis ключи — полная карта

Все паттерны ключей в `db/0`:

| Паттерн | Сервис | TTL | Описание |
|---|---|---|---|
| `session:{uuid}` | SessionService | 7 дней (sliding) | Данные пользовательской сессии |
| `lock:{resource}` | LockService | 10–N сек | Distributed lock |
| `{entity}:list:{filters}` | CacheService | 60 сек | Кеш списков CRUD |
| `{entity}:item:{id}` | CacheService | 300 сек | Кеш отдельных объектов |
| `rate:{type}:{ip}` | RateLimitService | Размер окна | Счётчики rate limiting |
| `sse:notifications:{user_id}` | PubSubService | — | SSE pub/sub канал |
