# Database Migrations (Alembic)

Управление схемой PostgreSQL через Alembic — инструмент миграций от авторов SQLAlchemy.

---

## Быстрый старт

```bash
cd backend

make migrate          # применить все pending-миграции
make migrate-create   # создать новую миграцию (интерактивно)
```

---

## Как работает Alembic

Alembic хранит историю миграций в таблице `alembic_version` в самой БД. Каждая миграция — Python-файл с функциями `upgrade()` и `downgrade()`.

```
alembic/
├── alembic.ini              # настройки (URL берётся из env)
├── env.py                   # точка входа, загружает модели
├── script.py.mako           # шаблон новых миграций
└── versions/
    ├── 632ab30163c5_initial_commit.py               # начальная схема
    └── cfc17320ce2d_fix_time_to_datetime_fields.py  # Time → DateTime для api_keys, notifications, sessions
```

Цепочка миграций выстраивается через `down_revision`:

```python
revision = '632ab30163c5'
down_revision = None          # первая миграция — нет предшественника
```

---

## Основные команды

### Применить все миграции

```bash
alembic upgrade head

# или через Makefile
make migrate
```

### Применить N миграций вперёд

```bash
alembic upgrade +2
```

### Откатить последнюю миграцию

```bash
alembic downgrade -1
```

### Откатить до конкретной ревизии

```bash
alembic downgrade 632ab30163c5
```

### Откатить всё (сбросить схему)

```bash
alembic downgrade base
```

### Текущее состояние

```bash
alembic current
# → cfc17320ce2d (head)
```

### История миграций

```bash
alembic history
alembic history --verbose   # с датами и описаниями
```

---

## Создание новой миграции

### Автогенерация из моделей (рекомендуется)

Alembic сравнивает текущие SQLAlchemy-модели с текущей схемой БД и генерирует diff:

```bash
alembic revision --autogenerate -m "add tags table"
# → alembic/versions/abc123_add_tags_table.py
```

!!! warning "Автогенерация не видит всё"
    Alembic автоматически не обнаруживает: изменения в CHECK constraints, индексы на expressions,
    `server_default` изменения, PostgreSQL-специфичные типы (JSONB, ENUM).
    После автогенерации **обязательно** просмотрите сгенерированный файл.

### Пустая миграция (вручную)

```bash
alembic revision -m "add index on habits user_id"
```

Затем заполните `upgrade()` и `downgrade()` вручную:

```python
def upgrade() -> None:
    op.create_index("ix_habits_user_id", "habits", ["user_id"])

def downgrade() -> None:
    op.drop_index("ix_habits_user_id", "habits")
```

### Через Makefile

```bash
make migrate-create
# Введите имя миграции: "add tags table"
# → alembic/versions/XXXXXX_add_tags_table.py
```

---

## Добавление новой таблицы — пример

Полный пример добавления таблицы `tags`:

**1. Создать модель** в `app/models/tag.py`:

```python
from sqlalchemy import String, ForeignKey, UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
import uuid

class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
```

**2. Импортировать модель** в `alembic/env.py` (или в общий `__init__.py` моделей).

**3. Сгенерировать миграцию:**

```bash
alembic revision --autogenerate -m "add tags table"
```

**4. Проверить сгенерированный файл** — убедиться, что `upgrade()` создаёт таблицу, `downgrade()` её удаляет.

**5. Применить:**

```bash
make migrate
```

---

## Изменение существующей таблицы

### Добавить колонку

```python
def upgrade() -> None:
    op.add_column("habits", sa.Column("color", sa.String(7), nullable=True))

def downgrade() -> None:
    op.drop_column("habits", "color")
```

### Изменить тип колонки (пример: Time → DateTime)

```python
def upgrade() -> None:
    op.alter_column(
        "notifications",
        "scheduled_at",
        existing_type=sa.Time(timezone=True),
        type_=sa.DateTime(timezone=True),
        existing_nullable=False,
    )

def downgrade() -> None:
    op.alter_column(
        "notifications",
        "scheduled_at",
        existing_type=sa.DateTime(timezone=True),
        type_=sa.Time(timezone=True),
        existing_nullable=False,
    )
```

### Добавить индекс

```python
def upgrade() -> None:
    op.create_index("ix_habit_records_user_habit", "habit_records", ["user_id", "habit_id"])

def downgrade() -> None:
    op.drop_index("ix_habit_records_user_habit", "habit_records")
```

---

## Безопасные миграции в production

!!! danger "Не делайте это сразу"
    `op.drop_column()` и `op.drop_table()` — необратимые операции. В production сначала убедитесь, что колонка не используется кодом.

Рекомендуемый порядок удаления колонки:

1. **Миграция 1**: Добавить новую колонку (если нужна замена).
2. **Деплой**: Обновить код, перестать читать/писать старую колонку.
3. **Миграция 2**: `op.drop_column()` старой колонки.

### Добавление NOT NULL колонки

Нельзя добавить NOT NULL колонку в непустую таблицу без default:

```python
def upgrade() -> None:
    # 1. Добавить как nullable
    op.add_column("habits", sa.Column("version", sa.Integer(), nullable=True))
    # 2. Заполнить данными
    op.execute("UPDATE habits SET version = 1")
    # 3. Сделать NOT NULL
    op.alter_column("habits", "version", nullable=False)
```

---

## Миграции в Docker и Kubernetes

### Docker Compose

Миграции применяются **автоматически** при старте backend-контейнера:

```dockerfile
# Dockerfile CMD
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.core.fastapi:app ..."]
```

### Kubernetes

В K8s миграции запускаются как Init Container перед стартом основного пода:

```yaml
initContainers:
  - name: migrate
    image: your-user/habit-pet-backend:latest
    command: ["alembic", "upgrade", "head"]
    envFrom:
      - configMapRef:
          name: habit-pet-config
      - secretRef:
          name: habit-pet-secret
```

!!! tip "Init Container в staging"
    Текущие манифесты в `k8s/base/backend/deployment.yaml` используют `command: alembic upgrade head && uvicorn ...` в основном контейнере. Для production рекомендуется вынести миграции в отдельный Init Container — это гарантирует, что схема обновлена до старта API.

---

## Troubleshooting

**Миграция застряла / БД в неконсистентном состоянии:**

```bash
# Посмотреть текущее состояние
alembic current

# Если версия неверная — исправить вручную
alembic stamp <revision_id>
```

**Конфликт ревизий (branching):**

```bash
alembic heads   # показать все "головы" цепочки
alembic merge -m "merge branches" <rev1> <rev2>
```

**Посмотреть SQL без применения:**

```bash
alembic upgrade head --sql   # вывести SQL-скрипт в stdout
```
