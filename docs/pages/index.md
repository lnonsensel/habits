# Habit Pet

<div class="hero">
<p class="hero-title">Habit Pet — Трекер привычек</p>
<p class="hero-subtitle">
Сервис трекинга привычек и микро-целей с real-time уведомлениями, Celery-фоном и REST API.
</p>
</div>

---

## Обзор стека

| Слой | Технология |
|---|---|
| Web-фреймворк | FastAPI 0.128 + Uvicorn |
| База данных | PostgreSQL 17 + SQLAlchemy 2.0 + Alembic |
| Кеш / Pub-Sub | Redis 8.4 |
| Фоновые задачи | Celery 5.5 + Celery Beat |
| Валидация | Pydantic 2.12 |
| Frontend | React 18 + Vite + Tailwind CSS |
| Контейнеризация | Docker + Docker Compose |
| Оркестрация (staging) | Kubernetes + Kustomize |
| CI/CD + GitOps | GitHub Actions + Docker Hub + ArgoCD |
| Метрики | Prometheus + Grafana |
| Логи | Loki + Promtail |
| Трейсинг | OpenTelemetry + Jaeger |

---

## Ключевые возможности

<div class="feature-grid">

<div class="feature-card">
<h3>🔄 CRUD Factory</h3>
<p>Автогенерация 5 стандартных эндпоинтов из одного вызова create_crud_router(). Redis-кеш с инвалидацией включён по умолчанию.</p>
</div>

<div class="feature-card">
<h3>📡 Real-time SSE</h3>
<p>Server-Sent Events для push-уведомлений. Redis Pub/Sub под капотом — масштабируется на несколько подов в K8s.</p>
</div>

<div class="feature-card">
<h3>⚙️ Celery + Beat</h3>
<p>Персистентная очередь задач с retry. Beat-планировщик для стриков, дейли-напоминалок и еженедельных отчётов.</p>
</div>

<div class="feature-card">
<h3>📊 Observability</h3>
<p>Prometheus метрики, Loki логи, Jaeger трейсинг. Два Grafana-дашборда из коробки, 5 алертов.</p>
</div>

<div class="feature-card">
<h3>🔒 Security-first</h3>
<p>Sealed Secrets, TLS через cert-manager + Let's Encrypt, три уровня rate limiting, Trivy + pip-audit + npm audit в CI.</p>
</div>

<div class="feature-card">
<h3>🚀 GitOps CI/CD</h3>
<p>GitHub Actions → Docker Hub → ArgoCD. CalVer-версионирование, immutable образы, авто-деплой без SSH-доступа к кластеру.</p>
</div>

</div>

---

## Архитектурная схема

```
                        ┌─────────────────────────────────────────┐
                        │              Docker Compose              │
                        │                                          │
  Browser/Client        │  ┌──────────┐    ┌──────────────────┐  │
    ──REST──────────────┼─►│  Nginx   │───►│   FastAPI 3000   │  │
    ──SSE───────────────┼─►│ :81/:80  │    │                  │  │
                        │  └──────────┘    │  auth/  crud/    │  │
                        │                  │  sse/   admin/   │  │
                        │                  └──────┬───────────┘  │
                        │                         │               │
                        │          ┌──────────────┼──────────┐   │
                        │          ▼              ▼          ▼   │
                        │  ┌────────────┐ ┌──────────┐ ┌──────┐ │
                        │  │ PostgreSQL │ │  Redis   │ │Redis │ │
                        │  │  :5432     │ │ db/0     │ │db/1  │ │
                        │  │ (ORM/SQL)  │ │(cache,   │ │(Celer│ │
                        │  └────────────┘ │ pub/sub) │ │broker│ │
                        │                 └──────────┘ └──┬───┘ │
                        │                                  │      │
                        │                 ┌────────────────┘      │
                        │                 ▼                        │
                        │  ┌──────────────────┐                   │
                        │  │  Celery Worker   │ (×4 concurrency)  │
                        │  │  Celery Beat     │ (scheduler)       │
                        │  └──────────────────┘                   │
                        └─────────────────────────────────────────┘
```

---

## Быстрый старт

=== "Docker Compose (рекомендуется)"

    ```bash
    git clone https://github.com/YOUR_ORG/habit-pet.git
    cd habit-pet

    # Заполнить env-файлы
    cp backend/.db.env.example backend/.db.env
    cp backend/.redis.env.example backend/.redis.env
    cp backend/.admin.env.example backend/.admin.env

    # Поднять весь стек
    docker compose up --build
    ```

    | Сервис | URL |
    |---|---|
    | Backend API + Swagger | http://localhost:3000/docs |
    | Frontend | http://localhost:80 |
    | Nginx reverse proxy | http://localhost:81 |

=== "Локально (без Docker)"

    ```bash
    cd backend
    uv venv && uv pip install -r requirements.txt
    # Настроить .db.env и .redis.env
    make migrate && make dev
    # → http://localhost:3000/docs
    ```

=== "С мониторингом"

    ```bash
    make docker-up       # основной стек
    make monitoring-up   # Prometheus + Grafana + Loki + Jaeger
    ```

    | Сервис | URL |
    |---|---|
    | Grafana | http://localhost:3001 |
    | Prometheus | http://localhost:9090 |
    | Jaeger UI | http://localhost:16686 |

---

## Навигация по документации

| Раздел | Описание |
|---|---|
| [Установка](getting-started.md) | Prerequisites, env-файлы, первый запуск, Makefile |
| [Конфигурация](configuration.md) | Переменные окружения — все env-файлы |
| [Архитектура](architecture.md) | Структура кода, слои, CRUD factory, кеширование, ошибки |
| [Модели данных](data-models.md) | ER-диаграмма, все таблицы, поля, связи, enum-ы |
| [Технологии](tech-stack.md) | Обоснование выбора каждой технологии |
| [API Reference](api-reference.md) | Все эндпоинты с примерами запросов |
| [Тестирование](testing.md) | Запуск тестов, фикстуры, стратегии, 168 тестов |
| [Frontend](frontend.md) | React стек, роутинг, аутентификация, SSE, сборка |
| [Contributing](contributing.md) | Ветки, коммиты, добавление сущностей, секреты |
| [Фоновые задачи](background-tasks.md) | Celery задачи, расписание Beat, delivery-flow |
| [Kubernetes](kubernetes.md) | K8s манифесты, Kustomize, деплой, minikube |
| [CI/CD](ci-cd.md) | GitHub Actions, CalVer, Docker Hub, ArgoCD GitOps |
| [Безопасность](security.md) | Sealed Secrets, TLS, Rate Limiting, CVE-сканеры |
| [Observability](observability.md) | Метрики, логи, трейсинг, Grafana-дашборды |
