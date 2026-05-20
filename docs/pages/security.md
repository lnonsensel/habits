# Security Hardening

Четыре уровня защиты: безопасное хранение секретов, HTTPS на ingress, глубокоэшелонированный rate limiting и автоматический поиск CVE в зависимостях.

---

## Что было сделано

- **Sealed Secrets** — секреты зашифрованы ключом кластера и безопасно хранятся в git
- **TLS через cert-manager + Let's Encrypt** — автоматическая выдача и обновление сертификатов
- **Rate limiting (два уровня)** — NGINX ingress + FastAPI middleware поверх существующего Redis-лимитера на `/auth/*`
- **Dependency scanner** — Trivy, pip-audit, npm audit в CI и Dependabot для автоматических PR с обновлениями

---

## 1. Sealed Secrets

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

## 2. TLS через cert-manager + Let's Encrypt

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

### Новые файлы

| Файл | Назначение |
|---|---|
| `k8s/base/cert-manager/cluster-issuer-staging.yaml` | ClusterIssuer для Let's Encrypt staging (тест, без rate limit) |
| `k8s/base/cert-manager/cluster-issuer-prod.yaml` | ClusterIssuer для Let's Encrypt production |
| `k8s/base/cert-manager/kustomization.yaml` | Группирует ресурсы cert-manager |

### Изменения в ingress.yaml

```yaml
annotations:
  cert-manager.io/cluster-issuer: letsencrypt-prod   # выпускать prod-сертификат
  nginx.ingress.kubernetes.io/ssl-redirect: "true"    # HTTP → HTTPS 301
  nginx.ingress.kubernetes.io/force-ssl-redirect: "true"

spec:
  tls:
    - hosts:
        - habit-pet.staging.example.com
      secretName: habit-pet-tls   # cert-manager создаст этот Secret
```

### Bootstrap (первый запуск)

```bash
# 1. Установить cert-manager + создать ClusterIssuer (один раз)
make install-cert-manager

# 2. Убедиться, что ClusterIssuer готов
kubectl get clusterissuer
# NAME                    READY   AGE
# letsencrypt-staging     True    30s
# letsencrypt-prod        True    30s

# 3. Применить манифесты (или дождаться ArgoCD)
kubectl apply -k k8s/base/cert-manager/

# 4. После применения Ingress cert-manager запросит сертификат
kubectl get certificate -n habit-pet
# NAME           READY   SECRET          AGE
# habit-pet-tls  True    habit-pet-tls   2m
```

### Смена домена

Перед применением манифестов заменить `habit-pet.staging.example.com` на реальный домен в двух местах:
- `k8s/base/ingress.yaml` — `spec.tls[0].hosts[0]` и `spec.rules[0].host`

### Staging vs Production Issuer

| Issuer | Когда использовать |
|---|---|
| `letsencrypt-staging` | При первоначальной настройке — не тратит лимиты Let's Encrypt |
| `letsencrypt-prod` | Когда всё работает — выдаёт доверенный сертификат |

Переключение через аннотацию ingress: `cert-manager.io/cluster-issuer: letsencrypt-staging`.

---

## 3. Rate Limiting

Три независимых уровня — каждый следующий точнее, но стоит дороже.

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
  200 req/min на IP для всех маршрутов
  Fail-open при недоступности Redis
    │
    ▼
RateLimitService в роутере (уровень 3)
  /auth/login/    — 10 req/min на IP
  /auth/register/ — 5 req/10min на IP
```

### Уровень 1 — NGINX Ingress

Аппаратный лимит на уровне балансировщика нагрузки. Срабатывает до того, как запрос достигает приложения.

```yaml
# k8s/base/ingress.yaml
nginx.ingress.kubernetes.io/limit-rps: "20"              # запросов в секунду на IP
nginx.ingress.kubernetes.io/limit-connections: "10"      # одновременных соединений на IP
nginx.ingress.kubernetes.io/limit-burst-multiplier: "5"  # пиковый множитель перед 503
```

NGINX вернёт `503 Service Unavailable` при превышении лимита.

### Уровень 2 — GlobalRateLimitMiddleware

**Файл:** `backend/app/middleware/rate_limit.py`

Скользящее окно 200 req/min на IP для всех маршрутов. Реализован как Starlette-middleware поверх существующего Redis-клиента.

```python
# Настройка через переменные окружения
GLOBAL_RATE_LIMIT=200   # запросов на окно (default: 200)
GLOBAL_RATE_WINDOW=60   # размер окна в секундах (default: 60)
```

Исключены из лимита: `/api/health`, `/metrics`, `/docs`, `/redoc`, `/openapi.json`.

**Fail-open**: при недоступности Redis запрос проходит — Redis-outage не блокирует API.

Ответ при превышении:
```json
HTTP 429 Too Many Requests
Retry-After: 60

{"detail": "Too many requests", "type": "RateLimitExceeded"}
```

### Уровень 3 — Per-endpoint в роутере

Существующий `RateLimitService` (скользящее окно через Redis sorted sets) применяется в `backend/app/routers/auth.py`:

| Эндпоинт | Лимит |
|---|---|
| `POST /auth/login/` | 10 запросов / 60 с на IP |
| `POST /auth/register/` | 5 запросов / 600 с на IP |

### Алгоритм скользящего окна

В отличие от fixed-window, скользящее окно не допускает burst-атак на границе временного промежутка:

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

## 4. Dependency Scanner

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

### pip-audit

Проверяет Python-зависимости из `requirements.txt` по базе [OSV](https://osv.dev/) и PyPI Advisory Database.

```bash
# Локально
cd backend
pip-audit -r requirements.txt --desc on
```

Добавлен в CI как шаг `test-backend` перед запуском pytest.

### npm audit

Встроенный инструмент npm — проверяет `package-lock.json` по npm Advisory Database.

```bash
# Локально
cd frontend
npm audit --audit-level=high
```

Добавлен в CI как шаг `test-frontend` после `npm install`.

### Trivy (container scan)

Новый CI-джоб `security-scan` запускается после сборки образов. Сканирует каждый образ на CVE в пакетах ОС и зависимостях приложения.

```yaml
# .github/workflows/ci-cd.yml — джоб security-scan
strategy:
  matrix:
    image: [backend, frontend]
```

Результаты публикуются в **GitHub → Security → Code scanning** в формате SARIF. CI падает при `CRITICAL` или `HIGH` без патча (`ignore-unfixed: true` — не блокирует на unfixed CVE).

```bash
# Запустить Trivy локально (требует Docker)
docker run --rm \
  -v /var/run/docker.sock:/var/run/docker.sock \
  aquasec/trivy image \
  --severity HIGH,CRITICAL \
  your-user/habit-pet-backend:latest
```

### Dependabot

**Файл:** `.github/dependabot.yml`

Автоматически открывает Pull Request при обнаружении обновлений:

| Экосистема | Директория | Расписание |
|---|---|---|
| `pip` (Python) | `/backend` | понедельник, еженедельно |
| `npm` (Node.js) | `/frontend` | понедельник, еженедельно |
| `github-actions` | `/` | понедельник, еженедельно |
| `docker` (backend) | `/backend` | понедельник, еженедельно |
| `docker` (frontend) | `/frontend` | понедельник, еженедельно |

Dependabot PR проходит CI (тесты + аудит) автоматически. После прохождения — merge вручную.

---

## Структура файлов

```
habit_pet/
├── .github/
│   ├── dependabot.yml                         # Dependabot конфигурация
│   └── workflows/
│       └── ci-cd.yml                          # + pip-audit, npm audit, security-scan
├── k8s/
│   └── base/
│       ├── cert-manager/
│       │   ├── cluster-issuer-staging.yaml    # Let's Encrypt staging issuer
│       │   ├── cluster-issuer-prod.yaml       # Let's Encrypt production issuer
│       │   └── kustomization.yaml
│       ├── sealed-secret.yaml                 # Зашифрованные секреты (safe to commit)
│       ├── ingress.yaml                       # + TLS + rate limit annotations
│       └── kustomization.yaml                 # sealed-secret + cert-manager/
├── backend/
│   └── app/
│       ├── middleware/
│       │   ├── __init__.py
│       │   └── rate_limit.py                  # GlobalRateLimitMiddleware
│       └── core/
│           └── fastapi.py                     # + app.add_middleware(GlobalRateLimitMiddleware)
├── scripts/
│   └── seal-secrets.sh                        # kubeseal wrapper
└── Makefile                                   # + install-sealed-secrets, seal-secrets,
                                               #   install-cert-manager
```

---

## Дополнительные замечания по безопасности

### `/notifications/publish` — без аутентификации

Эндпоинт `POST /notifications/publish` не требует аутентификации:

```python
# app/routers/sse.py
@router.post("/publish", status_code=204)
async def publish_notification(body: PublishRequest, ...):
    # нет проверки auth
```

**Смягчение:** В Docker Compose и Kubernetes эндпоинт доступен только внутри Docker/K8s сети — прямой доступ извне закрыт Nginx/Ingress. Тем не менее, это следует задокументировать как неаутентифицированный эндпоинт и по необходимости добавить проверку API-ключа или Basic Auth.

### Admin Basic Auth — нет WWW-Authenticate

Намеренная особенность реализации: `auto_error=False` отключает стандартный ответ FastAPI на 401:

```python
security = HTTPBasic(auto_error=False)
```

**Зачем:** Стандартный 401 с заголовком `WWW-Authenticate: Basic` заставляет браузер показывать нативный диалог входа. Отключение позволяет использовать кастомный UI (`AdminLoginPage`).

### Защита от timing attacks

Сравнение admin credentials через `secrets.compare_digest` вместо `==`:

```python
import secrets
if not (
    secrets.compare_digest(username, ADMIN_USERNAME) and
    secrets.compare_digest(password, ADMIN_PASSWORD)
):
    raise HTTPException(status_code=401)
```

`secrets.compare_digest` всегда занимает одинаковое время независимо от того, на каком символе строки не совпали — атакующий не может измерить время и восстановить пароль побайтово.

### Redis: KEYS O(N)

Инвалидация CRUD-кеша использует команду `KEYS`:

```python
# app/services/redis/cache.py
async def invalidate_prefix(self, prefix: str) -> int:
    keys = await self._r.keys(f"{prefix}:*")  # O(N) — сканирует все ключи!
```

На staging с небольшим объёмом данных это незначительно. В production с тысячами ключей `KEYS` может блокировать Redis на время сканирования. Решение: заменить на `SCAN` с курсором.

## Makefile — команды безопасности

```bash
make install-sealed-secrets   # Установить Sealed Secrets контроллер в кластер
make seal-secrets             # Зашифровать .secrets → k8s/base/sealed-secret.yaml
make install-cert-manager     # Установить cert-manager + ClusterIssuer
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
```
