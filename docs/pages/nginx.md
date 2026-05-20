# Nginx — Reverse Proxy

Два отдельных экземпляра Nginx в проекте с разными ролями:

| Экземпляр | Порт | Файл конфига | Роль |
|---|---|---|---|
| **Reverse proxy** | `:81` | `nginx/nginx.conf` | Единая точка входа → backend / frontend |
| **Frontend SPA** | `:80` (внутри контейнера) | `frontend/nginx.conf` | Раздача React-сборки |

---

## Reverse Proxy (`nginx/nginx.conf`)

Слушает порт **81**. Принимает весь внешний трафик и маршрутизирует его по типу запроса.

### Security Headers

Каждый ответ содержит набор защитных HTTP-заголовков:

```nginx
add_header X-Frame-Options "SAMEORIGIN" always;
add_header X-Content-Type-Options "nosniff" always;
add_header X-XSS-Protection "1; mode=block" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
add_header Content-Security-Policy "..." always;
```

| Заголовок | Значение | Защита |
|---|---|---|
| `X-Frame-Options` | `SAMEORIGIN` | Clickjacking — запрещает встраивать в iframe с других доменов |
| `X-Content-Type-Options` | `nosniff` | MIME sniffing — браузер не угадывает Content-Type |
| `X-XSS-Protection` | `1; mode=block` | Устаревшая XSS-защита в старых браузерах |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | Утечка URL в Referer при кросс-доменных запросах |
| `Content-Security-Policy` | см. ниже | Разрешённые источники контента |

**CSP политика:**

```
default-src 'self'
script-src 'self' 'unsafe-inline'
style-src 'self' 'unsafe-inline' https://fonts.googleapis.com
font-src 'self' https://fonts.gstatic.com
img-src 'self' data: blob:
connect-src 'self' wss: https:
```

!!! note "unsafe-inline в script-src"
    `'unsafe-inline'` требуется для некоторых inline-скриптов React. Для продакшна рекомендуется заменить на nonce-based CSP.

### Gzip

```nginx
gzip on;
gzip_types text/plain text/css application/json application/javascript ...;
gzip_min_length 1024;
gzip_proxied any;
```

Сжатие включено для текстовых форматов. Бинарные файлы (изображения) не сжимаются.

### Маршрутизация

```
Входящий запрос
        │
        ├─ /notifications/stream/* ──► backend:3000  (SSE, buffering off)
        ├─ /health*                ──► backend:3000  (health checks)
        ├─ /api/*                  ──► backend:3000  (API)
        ├─ /(auth|habits|goals|...) ──► backend:3000  (backend routes)
        ├─ /ws/*                   ──► backend:3000  (WebSocket)
        └─ /*                      ──► frontend:80   (SPA catch-all)
```

**Полная таблица locations:**

| Location | Backend | Особенности |
|---|---|---|
| `~ ^/notifications/stream/` | backend:3000 | `proxy_buffering off`, timeout 3600s, `Connection: ''` |
| `~ ^/health` | backend:3000 | Стандартный проксинг |
| `~ ^/api/` | backend:3000 | Стандартный проксинг |
| `~ ^/(auth\|habits\|goals\|users\|habit_records\|goal_records\|notifications\|api_keys\|docs\|redoc\|openapi.json)` | backend:3000 | Стандартный проксинг |
| `/ws/` | backend:3000 | WebSocket upgrade headers |
| `/` | frontend:80 | SPA catch-all |

### SSE — специальная конфигурация

Server-Sent Events требует отключения буферизации:

```nginx
location ~ ^/notifications/stream/ {
    proxy_pass http://backend:3000;
    proxy_http_version 1.1;
    proxy_set_header Connection '';    # убирает Connection: close
    proxy_buffering off;               # события сразу идут клиенту
    proxy_cache off;
    proxy_read_timeout 3600s;          # держит соединение 1 час
    chunked_transfer_encoding on;
}
```

Без `proxy_buffering off` Nginx накапливал бы события в буфере и клиент их получал бы пачками, а не в реальном времени.

### WebSocket

```nginx
location /ws/ {
    proxy_pass http://backend:3000;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;    # обязательный заголовок
    proxy_set_header Connection "upgrade";
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

!!! note "WebSocket в проекте"
    Маршрут `/ws/` настроен, но текущий backend не использует WebSocket (только SSE).
    Конфигурация подготовлена для будущего расширения.

---

## Frontend Nginx (`frontend/nginx.conf`)

Внутренний nginx внутри frontend-контейнера. Слушает порт **80** (порт контейнера, снаружи маппится на `:80`).

### SPA Fallback

Ключевая настройка для React Router:

```nginx
location / {
    try_files $uri $uri/ /index.html;
}
```

При обращении к `/habits/123`:
1. Nginx ищет файл `dist/habits/123`
2. Ищет директорию `dist/habits/123/`
3. Не найдено — возвращает `index.html`
4. React Router обрабатывает URL на клиенте

Без этой настройки прямые ссылки (`/habits/123`) возвращали бы 404.

### Кеширование статики

```nginx
location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2)$ {
    expires 1y;
    add_header Cache-Control "public, immutable";
}
```

Статические файлы кешируются на **1 год**. Vite добавляет хеш в имена файлов (`main.abc123.js`), поэтому при деплое новых версий клиент получает новые файлы, а старые остаются в кеше.

### API Proxy (dev-режим)

В production nginx внутри frontend-контейнера не проксирует API — это делает внешний reverse proxy на порту 81. В dev-режиме Vite сам проксирует запросы:

```javascript
// vite.config.js — proxy в dev-режиме
proxy: {
  "/auth": "http://localhost:3000",
  "/habits": "http://localhost:3000",
  "/goals": "http://localhost:3000",
  "/users": "http://localhost:3000",
  "/habit_records": "http://localhost:3000",
  "/goal_records": "http://localhost:3000",
  "/notifications": "http://localhost:3000",
  "/api_keys": "http://localhost:3000",
  "/api": "http://localhost:3000",
}
```

---

## Ingress (Kubernetes)

В Kubernetes роль Nginx Reverse Proxy берёт на себя **Nginx Ingress Controller**. Конфигурация в `k8s/base/ingress.yaml`:

```yaml
# SSE — критичная аннотация для отключения буферизации
nginx.ingress.kubernetes.io/server-snippet: |
  location ~* ^/notifications/stream/ {
    proxy_buffering off;
    proxy_cache off;
    proxy_set_header Connection '';
    proxy_http_version 1.1;
    chunked_transfer_encoding on;
  }
```

Подробнее об Ingress: [Kubernetes](kubernetes.md).

---

## Ngrok (туннель)

В `docker-compose.yml` есть опциональный сервис `ngrok` для экспоуза reverse proxy наружу:

```yaml
ngrok:
  image: ngrok/ngrok:latest
  entrypoint: ["ngrok", "start", "--all", "--config", "/app/ngrok.yml", "--log", "stdout"]
  ports:
    - "4040:4040"   # Web UI с просмотром трафика
```

**Конфиг** (`ngrok.yml`):

```yaml
tunnels:
  habit_pet:
    proto: http
    addr: reverse-proxy:81   # туннелирует порт 81
```

**Запуск:** добавить `NGROK_AUTHTOKEN` в `.ngrok.env`, затем `docker compose up ngrok`.

Web UI с логами и инспекцией запросов: `http://localhost:4040`.

Ngrok используется для:
- Тестирования webhook'ов (локальный backend → внешний сервис)
- Демонстрации работающего стека без деплоя на сервер
- Тестирования с мобильного устройства
