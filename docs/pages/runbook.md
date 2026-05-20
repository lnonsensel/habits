# Operations Runbook

Что делать при инцидентах. Каждый сценарий: симптомы → диагностика → устранение.

---

## Prometheus Alerts

### BackendDown

**Алерт:** `up{job="habitpet-backend"} == 0` в течение 1 минуты.

**Симптомы:** API недоступен, пользователи получают 502/504.

**Диагностика:**

=== "Docker Compose"

    ```bash
    docker logs habits_backend --tail=50
    docker inspect habits_backend | grep -A5 '"State"'
    make status
    ```

=== "Kubernetes"

    ```bash
    kubectl get pods -n habit-pet-staging
    kubectl logs -n habit-pet-staging deploy/backend --tail=50
    kubectl describe pod -n habit-pet-staging -l app=backend
    ```

**Устранение:**

=== "Docker Compose"

    ```bash
    docker compose restart backend
    # или полный перезапуск
    docker compose down && docker compose up -d
    ```

=== "Kubernetes"

    ```bash
    kubectl rollout restart deployment/backend -n habit-pet-staging
    # отследить rollout
    kubectl rollout status deployment/backend -n habit-pet-staging
    ```

---

### HighErrorRate

**Алерт:** доля 5xx > 5% в течение 2 минут.

**Симптомы:** часть запросов возвращает 500/502/503.

**Диагностика:**

```bash
# 1. Найти ошибочные запросы в Grafana
# Grafana → HabitPet API → 5xx Error Rate panel → клик на spike → Explore

# 2. LogQL для поиска ошибок
{service="backend"} |= "ERROR"
{service="backend"} |~ " → 5[0-9]{2} "

# 3. Посмотреть трейсы в Jaeger (если OTEL_ENABLED=true)
# Jaeger UI → сервис habitpet-backend → Tags: error=true

# 4. Прямые логи
docker logs habits_backend --tail=100 | grep ERROR
```

**Типичные причины:**

| Ошибка в логах | Причина | Решение |
|---|---|---|
| `IntegrityError` | Нарушение уникальности | Проверить дублирование данных |
| `OperationalError: connection refused` | PostgreSQL недоступен | См. PostgresDown |
| `TimeoutError` | Redis недоступен | См. RedisDown |
| `500 Internal server error` | Непойманное исключение | Изучить traceback в логах |

---

### HighLatencyP95

**Алерт:** P95 задержки > 1 секунды в течение 5 минут.

**Диагностика:**

```bash
# PromQL — топ медленных эндпоинтов
histogram_quantile(0.95,
  sum(rate(http_request_duration_highr_seconds_bucket[5m])) by (le, handler)
)

# Проверить медленные SQL-запросы (если SQL_ECHO=true)
docker logs habits_backend | grep "SELECT\|INSERT\|UPDATE" | sort -t'(' -k2 -rn | head -20

# Redis cache hit rate — низкий = больше нагрузки на БД
rate(redis_keyspace_hits_total[5m])
  / (rate(redis_keyspace_hits_total[5m]) + rate(redis_keyspace_misses_total[5m]))
```

**Устранение:**
- Если медленный SQL: добавить индексы через Alembic-миграцию
- Если Redis miss rate высокий: увеличить TTL кеша в `router_factory.py`
- Если CPU backend > 80%: увеличить реплики (`kubectl scale deployment/backend --replicas=3`)

---

### PostgresDown

**Алерт:** `up{job="postgres"} == 0` в течение 1 минуты.

**Диагностика:**

=== "Docker Compose"

    ```bash
    docker logs habits_postgres --tail=50
    docker exec habits_postgres pg_isready -U habit_user -d habitsdb
    ```

=== "Kubernetes"

    ```bash
    kubectl get pods -n habit-pet-staging -l app=postgres
    kubectl logs -n habit-pet-staging statefulset/postgres --tail=50
    kubectl get pvc -n habit-pet-staging   # проверить диск
    ```

**Устранение:**

=== "Docker Compose"

    ```bash
    docker compose restart db
    # Если данные потеряны (volume удалён):
    docker compose down && docker compose up -d
    make migrate   # пересоздать схему
    ```

=== "Kubernetes"

    ```bash
    kubectl rollout restart statefulset/postgres -n habit-pet-staging
    ```

!!! danger "Потеря данных"
    Если PVC (Persistent Volume Claim) удалён или corrupted — данные потеряны.
    При staging это допустимо. В production необходимы pg_dump-бекапы по расписанию.

---

### RedisDown

**Алерт:** `up{job="redis"} == 0` в течение 1 минуты.

**Поведение приложения при недоступном Redis:**

| Функция | Поведение |
|---|---|
| CRUD кеш | Cache miss → запросы идут в БД (медленнее, но работает) |
| GlobalRateLimitMiddleware | Fail-open: все запросы пропускаются |
| SSE-стрим | Новые подключения не работают |
| Celery | Задачи не ставятся и не выполняются |
| SessionService | Сессии недоступны |

**Устранение:**

=== "Docker Compose"

    ```bash
    docker compose restart cache
    ```

=== "Kubernetes"

    ```bash
    kubectl rollout restart deployment/redis -n habit-pet-staging
    ```

!!! warning "Redis — критическая зависимость"
    Backend при старте вызывает `redis.ping()` в lifespan. Если Redis недоступен **при запуске** — backend не стартует. Убедитесь, что Redis поднят до backend.

---

## Деплой и откат

### Откат к предыдущей версии

Правильный откат — через `git revert`, а не через `kubectl set image`:

```bash
# 1. Найти коммит с обновлением манифестов
git log --oneline k8s/overlays/staging/kustomization.yaml
# → abc1234 ci: update staging images to 2026.05.19-abc1234 [skip ci]
# → def5678 ci: update staging images to 2026.05.18-def5678 [skip ci]

# 2. Откатить последний коммит
git revert abc1234
git push origin main

# 3. ArgoCD обнаружит изменение и раскатит предыдущий образ (~3 мин)
```

!!! warning "Не используйте kubectl set image"
    `kubectl set image deployment/backend backend=...` обойдёт ArgoCD, и через selfHeal
    ArgoCD восстановит текущий тег из kustomization.yaml. Всегда откатывайте через git.

### Принудительный деплой без изменений в коде

```bash
# GitHub UI или CLI
gh workflow run ci-cd.yml --ref main -f reason="force redeploy"
gh run watch
```

---

## Ротация секретов

При смене пароля БД, Redis или других секретов:

```bash
# 1. Обновить .secrets
nano .secrets

# 2. Перешифровать
make seal-secrets

# 3. Закоммитить зашифрованный манифест
git add k8s/base/sealed-secret.yaml
git commit -m "secrets: rotate db password"
git push origin main

# 4. ArgoCD применит новый Secret в кластере
# 5. Перезапустить поды для подхвата новых переменных окружения
kubectl rollout restart deployment/backend -n habit-pet-staging
kubectl rollout restart deployment/celery-worker -n habit-pet-staging
```

!!! tip "Ротация паролей без downtime"
    Сначала добавьте новый пароль в БД/Redis, не удаляя старый.
    Затем обновите Secret, перезапустите поды. Только после этого удалите старый пароль.

---

## ArgoCD

### Приложение OutOfSync

```bash
# Принудительная синхронизация
argocd app sync habit-pet-staging

# или через kubectl (без argocd CLI)
kubectl patch application habit-pet-staging -n argocd \
  --type merge -p '{"operation":{"sync":{}}}'

# Статус после синхронизации
kubectl get application habit-pet-staging -n argocd
```

### Приложение Degraded / Not Healthy

```bash
# Посмотреть что не здорово
argocd app get habit-pet-staging

# Посмотреть события
kubectl get events -n habit-pet-staging --sort-by=.lastTimestamp | tail -20
```

---

## Мониторинг

### Быстрая проверка системы

```bash
# Healthcheck endpoints
curl http://localhost:3000/health
curl http://localhost:3000/health/db

# Smoke test (после деплоя)
STAGING_URL=http://your-server:81 bash scripts/smoke-test.sh
```

### Grafana — быстрая навигация

| Что смотреть | Дашборд → Панель |
|---|---|
| Скорость запросов | HabitPet API → Request Rate |
| Доля ошибок | HabitPet API → 5xx Error Rate |
| Задержки | HabitPet API → Latency p50/p95/p99 |
| Активные привычки | HabitPet Business → Active Habits |
| Рост пользователей | HabitPet Business → Total Users |

### Port-forward (Kubernetes без Ingress)

```bash
kubectl port-forward svc/grafana 3001:3000 -n habitpet
kubectl port-forward svc/prometheus 9090:9090 -n habitpet
kubectl port-forward svc/jaeger 16686:16686 -n habitpet
```

---

## Celery

### Задачи зависли / не выполняются

```bash
# Посмотреть активные задачи
celery -A app.tasks.celery_app:celery_app inspect active

# Статистика воркеров
celery -A app.tasks.celery_app:celery_app inspect stats

# Принудительный запуск задачи вручную
celery -A app.tasks.celery_app:celery_app call app.tasks.periodic.check_streaks
celery -A app.tasks.celery_app:celery_app call app.tasks.periodic.dispatch_pending_notifications
```

### Уведомления не отправляются

```bash
# Проверить PENDING уведомления в БД
docker exec habits_postgres psql -U habit_user -d habitsdb \
  -c "SELECT id, channel, event, status, retry_count FROM notifications WHERE status='PENDING';"

# Retry через admin API
curl -u admin:password -X POST \
  http://localhost:3000/admin/notifications/{notification_id}/retry
```

---

## Логи

```bash
# Docker Compose
make logs-backend     # backend + celery логи
make logs-frontend    # frontend
make logs-all         # все сервисы

# Kubernetes
kubectl logs -n habit-pet-staging deploy/backend -f
kubectl logs -n habit-pet-staging deploy/celery-worker -f
kubectl logs -n habit-pet-staging statefulset/postgres -f

# Grafana / Loki LogQL
{service="backend"} |= "ERROR"
{service="celery_worker"} |= "failed"
{service="backend"} | logfmt | duration > 1000ms
```
