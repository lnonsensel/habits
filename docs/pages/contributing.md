# Contributing Guide

Соглашения и рабочий процесс для разработки Habit Pet.

---

## Быстрый старт

```bash
# 1. Клонировать репозиторий
git clone https://github.com/YOUR_ORG/habit-pet.git
cd habit-pet

# 2. Установить зависимости
make setup          # backend (uv venv + install) + frontend (npm install)

# 3. Настроить env-файлы
cp backend/.db.env.example backend/.db.env
cp backend/.redis.env.example backend/.redis.env
cp backend/.admin.env.example backend/.admin.env
# → заполнить значения в каждом файле

# 4. Поднять сервисы
make docker-up

# 5. Применить миграции (если запускаете без Docker)
make migrate

# 6. Запустить тесты и убедиться, что всё зелёное
make test
```

---

## Рабочий процесс

### Ветки

| Паттерн | Когда использовать |
|---|---|
| `feat/short-description` | Новая функциональность |
| `fix/short-description` | Исправление бага |
| `refactor/short-description` | Рефакторинг без изменений поведения |
| `docs/short-description` | Только документация |
| `chore/short-description` | Зависимости, конфиг, CI |

### Создание PR

1. Создайте ветку от `main`:
   ```bash
   git checkout -b feat/add-habit-streaks
   ```

2. Внесите изменения, напишите тесты.

3. Убедитесь, что тесты проходят:
   ```bash
   make test          # backend + frontend
   make backend-test  # только backend
   make frontend-test # только frontend
   ```

4. Запушьте ветку и откройте PR на GitHub.

5. CI автоматически запустит тесты + аудит зависимостей. PR нельзя смёрджить, пока тесты красные.

!!! tip "Локальная симуляция CI"
    Перед пушем можно запустить `act pull_request` — полная симуляция GitHub Actions без реального пуша. Требует установленного [act](https://github.com/nektos/act).

---

## Соглашения по коду

### Commit messages

Проект использует [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <description>

feat(api): add habit archiving endpoint
fix(celery): retry logic for webhook notifications
docs(api): document goal_records filter params
chore(deps): upgrade pydantic to 2.12
```

| Тип | Описание |
|---|---|
| `feat` | Новая функциональность |
| `fix` | Исправление бага |
| `docs` | Документация |
| `refactor` | Рефакторинг |
| `test` | Добавление/изменение тестов |
| `chore` | Зависимости, конфиг, CI |
| `ci` | CI/CD изменения |

### Python (backend)

- Форматирование: стандартные PEP 8 соглашения
- Типизация: type hints везде — в параметрах функций, возвращаемых значениях, полях моделей
- Pydantic схемы: `XxxCreate`, `XxxUpdate`, `XxxResponse` для каждой сущности
- Новые сущности: добавить модель → схему → CRUD-класс → зарегистрировать роутер в `crud/routers.py`

### JavaScript/React (frontend)

- Компоненты: функциональные, в `.jsx`
- Стили: Tailwind utility classes, не кастомный CSS
- Контекст: для глобального состояния (auth, notifications)
- Тесты: React Testing Library, тестируем поведение а не реализацию

---

## Тестирование

### Backend

```bash
cd backend

# Все тесты
make test

# С покрытием (HTML-отчёт в htmlcov/)
make test-cov

# Только один тип
.venv/bin/python -m pytest tests/integration/ -v
.venv/bin/python -m pytest tests/redis/ -v
.venv/bin/python -m pytest tests/tasks/ -v
```

Тесты используют реальный PostgreSQL через TestContainers. Нужен запущенный Docker daemon.

### Frontend

```bash
cd frontend

npm test -- --run           # однократный прогон
npm test -- --run --coverage # с покрытием
```

---

## Добавление новой сущности

Полный пример добавления новой модели в API (на примере `Tag`):

### 1. Модель SQLAlchemy

```python
# backend/app/models/tag.py
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
```

### 2. Pydantic схемы

```python
# backend/app/schemas/tags.py
class TagCreate(BaseModel):
    name: str
    user_id: UUID

class TagUpdate(BaseModel):
    name: str | None = None

class TagResponse(TagCreate):
    id: UUID
    model_config = ConfigDict(from_attributes=True)
```

### 3. CRUD-класс

```python
# backend/app/crud/tags.py
from app.crud.base import CRUDBase
from app.models.tag import Tag
from app.schemas.tags import TagCreate, TagUpdate

tags_crud = CRUDBase(Tag, TagCreate, TagUpdate)
```

### 4. Регистрация роутера

```python
# backend/app/crud/routers.py
from app.crud.tags import tags_crud
from app.schemas.tags import TagCreate, TagResponse, TagUpdate

tags_crud_router = create_crud_router(
    prefix="/tags",
    crud=tags_crud,
    create_schema=TagCreate,
    response_schema=TagResponse,
    update_schema=TagUpdate,
    tags=["Tags"],
)
```

### 5. Alembic-миграция

```bash
cd backend
make migrate-create  # ввести имя: "add_tags_table"
make migrate
```

---

## Структура репозитория

```
habit_pet/
├── backend/          # FastAPI приложение
├── frontend/         # React SPA
├── k8s/              # Kubernetes манифесты
├── monitoring/       # Конфиги Prometheus, Grafana, Loki, OTel
├── nginx/            # Конфиг reverse proxy
├── scripts/          # Утилиты (seal-secrets.sh, smoke-test.sh)
├── docs/             # Эта документация
├── .github/          # GitHub Actions workflows + Dependabot
├── docker-compose.yml
├── docker-compose.monitoring.yml
└── Makefile          # Точка входа для всех команд
```

---

## Зависимости

### Обновление Python-зависимостей

```bash
cd backend
uv pip list --outdated
uv pip install <package>==<new-version>
# Обновить requirements.txt
uv pip freeze > requirements.txt
```

### Обновление npm-зависимостей

```bash
cd frontend
npm outdated
npm update
```

Dependabot автоматически открывает PR при обнаружении новых версий (каждый понедельник). После прохождения CI эти PR нужно мёрджить вручную.

---

## Секреты и безопасность

!!! danger "Никогда не коммитить секреты"
    - `backend/.db.env`, `.redis.env`, `.admin.env` — в `.gitignore`
    - `.secrets` — в `.gitignore`
    - `k8s/base/secret.yaml` — в `.gitignore`
    
    Для Kubernetes используйте Sealed Secrets: `make seal-secrets`.

!!! warning "CI secrets"
    Для работы `act push` нужен файл `.secrets` с `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`, `GITHUB_TOKEN`.
    Этот файл **не коммитится в git**.
