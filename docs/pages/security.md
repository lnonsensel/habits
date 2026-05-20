# Security Hardening

Пять уровней защиты: JWT-аутентификация на всех эндпоинтах, безопасное хранение секретов, HTTPS на ingress, глубокоэшелонированный rate limiting и автоматический поиск CVE в зависимостях.

---

## Что было сделано

- **JWT-аутентификация** — все CRUD-эндпоинты требуют `Authorization: Bearer <token>`, проверка владельца ресурса
- **Sealed Secrets** — секреты зашифрованы ключом кластера и безопасно хранятся в git
- **TLS через cert-manager + Let's Encrypt** — автоматическая выдача и обновление сертификатов
- **Rate limiting (три уровня)** — NGINX ingress + FastAPI middleware + per-endpoint лимиты на `/auth/*`, IP берётся из `X-Real-IP`
- **Dependency scanner** — Trivy, pip-audit, npm audit в CI и Dependabot для автоматических PR с обновлениями

---

## 1. JWT-аутентификация

### Схема

```
POST /auth/login/
    │  email + password
    ▼
AuthService.login_user()
    │  bcrypt verify
    ▼
create_access_token({"sub": user_id, "email": email})
    │  HS256 подпись JWT_SECRET_KEY
    ▼
TokenResponse
  { "access_token": "eyJ...", "token_type": "bearer", "user": {...} }
```

Все последующие запросы:

```
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
    │
    ▼
get_current_user() (app/dependencies/auth.py)
  1. Декодирует JWT → payload["sub"] = user_id
  2. db.get(User, user_id)
  3. Возвращает User или 401
```

### Файлы

| Файл | Назначение |
|---|---|
| `backend/app/services/auth/jwt_service.py` | `create_access_token()`, `decode_access_token()` |
| `backend/app/dependencies/auth.py` | `get_current_user` — FastAPI зависимость |
| `backend/app/routers/auth.py` | `/auth/login/` → `TokenResponse` |
| `backend/app/schemas/users.py` | `TokenResponse(access_token, token_type, user)` |

### Конфигурация

| Переменная | Default | Описание |
|---|---|---|
| `JWT_SECRET_KEY` | — | **Обязательна.** 64-символьная hex-строка. Приложение не запустится без неё |
| `JWT_EXPIRE_MINUTES` | `1440` | Время жизни токена (24 часа) |

Генерация нового секрета:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

### Проверка владельца ресурса (IDOR Protection)

`create_crud_router()` для каждого `PUT`/`DELETE`/`GET /{id}` проверяет:

```python
if obj.user_id != current_user.id:
    raise HTTPException(403)
```

Для `GET /` (список) — автоматически фильтрует только записи текущего пользователя, игнорируя клиентский `user_id`.

При создании (`POST /`) — `user_id` берётся из токена, даже если клиент передал другое значение.

### `/users` — специальный ресурс

`current_user_is_resource=True`: пользователь может читать/изменять/удалять только **свою** запись. `POST /users/` запрещён — регистрация только через `/auth/register/`.

### Admin (HTTP Basic)

`/api/admin/*` использует HTTP Basic Auth вместо JWT. Сравнение через `secrets.compare_digest` защищает от timing-атак. Если `ADMIN_USERNAME` или `ADMIN_PASSWORD` не заданы в окружении, все запросы возвращают `503 Service Unavailable` — незащищённой панели управления не существует.

---

## 2. Sealed Secrets

### Проблема

`k8s/base/secret.yaml` хранил пароли как base64, хотя base64 — это кодирование, а не шифрование. Любой с доступом к репозиторию мог получить все пароли.

### Решение: Bitnami Sealed Secrets

[Sealed Secrets](https://github.com/bitnami-labs/sealed-secrets) шифрует K8s Secret публичным ключом контроллера прямо на клиенте. Расшифровать может только контроллер внутри кластера — зашифрованный манифест безопасно хранить в git.

```
Разработчик
    │ .secrets (локально, не в git)
    ▼
kubeseal --format yaml
    │ шифрует публичным ключом контроллера
    ▼
k8s/base/sealed-secret.yaml   ← безопасно коммитить
    │
    │ git push → ArgoCD sync
    ▼
Sealed Secrets Controller (в кластере)
    │ расшифровывает приватным ключом
    ▼
K8s Secret habit-pet-secret  ← создаётся только в кластере
```

### Новые файлы

| Файл | Назначение |
|---|---|
| `k8s/base/sealed-secret.yaml` | SealedSecret манифест (генерируется `make seal-secrets`) |
| `scripts/seal-secrets.sh` | Читает `.secrets`, вызывает kubeseal, пишет sealed-secret.yaml |

### Bootstrap (первый запуск)

```bash
# 1. Установить контроллер в кластер (один раз)
make install-sealed-secrets

# 2. Заполнить .secrets (скопировать из .secrets.example, прописать значения)
cp .secrets.example .secrets
# отредактировать .secrets

# 3. Зашифровать
make seal-secrets
# → k8s/base/sealed-secret.yaml обновлён

# 4. Закоммитить зашифрованный манифест
git add k8s/base/sealed-secret.yaml && git commit -m "secrets: seal credentials"

# 5. ArgoCD подхватит изменение и создаст Secret в кластере
```

### Обновление секретов

При изменении любого пароля достаточно повторить `make seal-secrets` и закоммитить обновлённый sealed-secret.yaml.

```bash
# Отредактировать .secrets
make seal-secrets
git add k8s/base/sealed-secret.yaml
git commit -m "secrets: rotate postgres password"
# ArgoCD: рестарт подов, читающих секрет
```

### Резервная копия ключа контроллера

!!! danger "Критически важно"
    Если кластер пересоздаётся, зашифрованные манифесты нельзя будет расшифровать без приватного ключа. Сохраните его в безопасное место (Vault, зашифрованный S3, 1Password). **Не храните в git.**

```bash
# Экспорт
kubectl get secret -n kube-system \
  -l sealedsecrets.bitnami.com/sealed-secrets-key \
  -o yaml > sealed-secrets-master-key.yaml
# Хранить в Vault / зашифрованном хранилище, НЕ в git

# Восстановление на новом кластере
kubectl apply -f sealed-secrets-master-key.yaml
kubectl rollout restart deploy/sealed-secrets-controller -n kube-system
```

---

## 3. TLS через cert-manager + Let's Encrypt

### Проблема

Ingress принимал трафик только по HTTP — пароли и токены передавались в открытом виде.

### Решение

[cert-manager](https://cert-manager.io/) автоматически получает TLS-сертификат от Let's Encrypt через ACME HTTP-01 challenge и обновляет его до истечения срока.

```
Internet
    │ HTTPS :443
    ▼
NGINX Ingress Controller
    │  читает spec.tls → habit-pet-tls
    ▼
cert-manager следит за Ingress
    │
    ├── cert не существует / скоро истекает
    │       │
    │       ▼
    │   ACME HTTP-01 Challenge
    │   Let's Encrypt → /.well-known/acme-challenge/...
    │       │
    │       ▼
    │   TLS-сертификат → Secret habit-pet-tls
    │
    └── cert актуален → ничего не делать
```

### Bootstrap (первый запуск)

```bash
# 1. Установить cert-manager + создать ClusterIssuer (один раз)
make install-cert-manager

# 2. Применить манифесты (или дождаться ArgoCD)
kubectl apply -k k8s/base/cert-manager/
```

### Staging vs Production Issuer

| Issuer | Когда использовать |
|---|---|
| `letsencrypt-staging` | При первоначальной настройке — не тратит лимиты Let's Encrypt |
| `letsencrypt-prod` | Когда всё работает — выдаёт доверенный сертификат |

Переключение через аннотацию ingress: `cert-manager.io/cluster-issuer: letsencrypt-staging`.

---

## 4. Rate Limiting

Три независимых уровня — каждый следующий точнее.

```
Internet
    │
    ▼
NGINX Ingress (уровень 1)
  limit-rps: 20 req/s на IP
  limit-connections: 10 одновременных соединений
    │
    ▼
FastAPI GlobalRateLimitMiddleware (уровень 2)
  200 req/min на IP (X-Real-IP → X-Forwarded-For → TCP IP)
  Fail-open при недоступности Redis
    │
    ▼
RateLimitService в роутере (уровень 3)
  /auth/login/    — 10 req/min на IP
  /auth/register/ — 5 req/10min на IP
```

### Определение IP клиента

IP берётся из первого доступного источника:

```python
client_ip = (
    request.headers.get("X-Real-IP")
    or request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    or request.client.host   # fallback — прямое TCP соединение
)
```

Это корректно работает за nginx-прокси, который выставляет `X-Real-IP` в реальный IP клиента.

### Уровень 2 — GlobalRateLimitMiddleware

**Файл:** `backend/app/middleware/rate_limit.py`

| Переменная | Default | Описание |
|---|---|---|
| `GLOBAL_RATE_LIMIT` | `200` | Запросов на IP за окно |
| `GLOBAL_RATE_WINDOW` | `60` | Размер окна в секундах |

Исключены из лимита: `/api/health`, `/metrics`, `/docs`, `/redoc`, `/openapi.json`.

**Fail-open**: при недоступности Redis запрос проходит — Redis-outage не блокирует API.

```json
HTTP 429 Too Many Requests
Retry-After: 60

{"detail": "Too many requests", "type": "RateLimitExceeded"}
```

### Алгоритм скользящего окна

```
sorted set ключ: rate:global:1.2.3.4
  score = timestamp запроса
  value = timestamp запроса (уникальный)

Pipeline (атомарно):
  1. ZREMRANGEBYSCORE — удалить записи старше (now - window)
  2. ZADD — добавить текущий запрос
  3. ZCARD — посчитать запросы в окне
  4. EXPIRE — продлить TTL ключа
```

---

## 5. Dependency Scanner

### Схема проверок

```
git push
    │
    ├── test-backend
    │     pip-audit -r requirements.txt
    │     → провал при HIGH/CRITICAL CVE в Python зависимостях
    │
    ├── test-frontend
    │     npm audit --audit-level=high
    │     → провал при HIGH/CRITICAL CVE в npm зависимостях
    │
    └── (после build-backend + build-frontend)
          security-scan (matrix: backend, frontend)
              Trivy scan Docker image
              → провал при HIGH/CRITICAL CVE в образе
              → SARIF загружается в GitHub Security tab
```

### Dependabot

**Файл:** `.github/dependabot.yml`

| Экосистема | Директория | Расписание |
|---|---|---|
| `pip` (Python) | `/backend` | понедельник, еженедельно |
| `npm` (Node.js) | `/frontend` | понедельник, еженедельно |
| `github-actions` | `/` | понедельник, еженедельно |
| `docker` (backend) | `/backend` | понедельник, еженедельно |
| `docker` (frontend) | `/frontend` | понедельник, еженедельно |

---

## Структура файлов

```
habit_pet/
├── backend/
│   └── app/
│       ├── dependencies/
│       │   └── auth.py                    # get_current_user — FastAPI зависимость
│       ├── services/
│       │   └── auth/
│       │       ├── auth_service.py        # register_user, login_user (bcrypt)
│       │       └── jwt_service.py         # create/decode JWT (HS256)
│       ├── middleware/
│       │   └── rate_limit.py              # GlobalRateLimitMiddleware (X-Real-IP)
│       ├── crud/
│       │   └── router_factory.py          # + get_current_user + ownership check
│       └── routers/
│           ├── auth.py                    # /login/ → TokenResponse
│           └── sse.py                     # + auth + user_id ownership check
├── k8s/
│   └── base/
│       ├── cert-manager/
│       ├── sealed-secret.yaml             # Зашифрованные секреты (safe to commit)
│       └── ingress.yaml                   # TLS + rate limit annotations
└── .github/
    ├── dependabot.yml
    └── workflows/ci-cd.yml                # pip-audit, npm audit, security-scan (Trivy)
```

---

## Порядок установки в новый кластер

```bash
# 1. Sealed Secrets (до применения любых манифестов)
make install-sealed-secrets
make seal-secrets
git add k8s/base/sealed-secret.yaml && git commit

# 2. cert-manager (до применения Ingress)
make install-cert-manager

# 3. ArgoCD sync (или kubectl apply)
kubectl apply -k k8s/overlays/staging

# 4. Проверить TLS
curl -I https://your-domain.com
# HTTP/2 200

# 5. Проверить rate limiting
for i in $(seq 1 25); do curl -s -o /dev/null -w "%{http_code}\n" https://your-domain.com/api/health; done
# 200 200 ... 503 (после 20 req/s)

# 6. Проверить JWT
TOKEN=$(curl -s -X POST https://your-domain.com/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"secret"}' | jq -r .access_token)
curl -H "Authorization: Bearer $TOKEN" https://your-domain.com/habits/
# 200
```
