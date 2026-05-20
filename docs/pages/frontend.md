# Frontend

React-приложение для трекинга привычек. Взаимодействует с FastAPI backend через REST API и SSE-стрим уведомлений.

---

## Стек

| Слой | Технология |
|---|---|
| Фреймворк | React 18 + Vite |
| Роутинг | React Router v6 (data router) |
| Стили | Tailwind CSS v3 |
| Графики | Chart.js 4 + react-chartjs-2 |
| Тесты | Vitest + React Testing Library |
| Линтинг | ESLint 9 с flat config |
| Сборка | Vite → dist/ |
| Раздача | Nginx (Docker) |

---

## Структура

```
frontend/
├── src/
│   ├── api/                     # HTTP-клиенты
│   │   ├── auth.js              # register, login
│   │   ├── habits.js            # CRUD привычек + habit_records
│   │   ├── admin.js             # все /admin/* эндпоинты
│   │   └── notifications.js     # publish
│   ├── components/              # Переиспользуемые UI-компоненты
│   │   ├── Layout.jsx           # Sticky navbar, уведомления, logout
│   │   ├── PrivateRoute.jsx     # Проверяет AuthContext.user
│   │   ├── AdminRoute.jsx       # Проверяет AdminAuthContext.isAdmin
│   │   ├── HabitCard.jsx        # Карточка привычки с progress bar
│   │   ├── NotificationBell.jsx # Иконка с unread-счётчиком
│   │   ├── NotificationToast.jsx # Floating toast с auto-dismiss
│   │   ├── ConfirmModal.jsx     # Диалог подтверждения
│   │   ├── Button.jsx, Input.jsx # UI-примитивы
│   │   └── ...
│   ├── context/
│   │   ├── AuthContext.jsx       # Аутентификация пользователя
│   │   ├── AdminAuthContext.jsx  # Basic Auth для /admin
│   │   └── NotificationContext.jsx  # SSE-соединение + toast-стек
│   ├── pages/
│   │   ├── LoginPage.jsx         # Авторизация
│   │   ├── RegisterPage.jsx      # Регистрация
│   │   ├── HabitsPage.jsx        # Главная: список привычек
│   │   ├── HabitDetailPage.jsx   # Детальный вид + Chart.js
│   │   ├── CreateHabitPage.jsx   # Форма создания
│   │   ├── NotFoundPage.jsx
│   │   ├── ForbiddenPage.jsx
│   │   ├── ServerErrorPage.jsx
│   │   └── admin/               # Панель администратора
│   │       ├── AdminLoginPage.jsx
│   │       ├── AdminDashboard.jsx
│   │       ├── AdminUsersPage.jsx
│   │       ├── AdminHabitsPage.jsx
│   │       ├── AdminNotifsPage.jsx
│   │       └── AdminLogsPage.jsx
│   ├── router.jsx               # createBrowserRouter
│   ├── App.jsx                  # Провайдеры контекстов
│   └── main.jsx                 # Точка входа
├── public/
├── Dockerfile                   # Multi-stage: node → nginx
├── nginx.conf                   # SPA fallback + asset cache
├── vite.config.js
├── tailwind.config.js
└── package.json
```

---

## Роутинг

Все маршруты определены в `src/router.jsx` через `createBrowserRouter`.

### Публичные маршруты

| Путь | Компонент | Описание |
|---|---|---|
| `/login` | LoginPage | Форма входа |
| `/register` | RegisterPage | Форма регистрации |
| `/forbidden` | ForbiddenPage | 403 |
| `/server-error` | ServerErrorPage | 500 |
| `*` | NotFoundPage | 404 (catch-all) |

### Защищённые маршруты (PrivateRoute)

Требуют активного пользователя в `AuthContext`. При отсутствии — редирект на `/login`.

| Путь | Компонент | Описание |
|---|---|---|
| `/` | HabitsPage | Список привычек (главная страница) |
| `/habits/new` | CreateHabitPage | Создание привычки |
| `/habits/:habitId` | HabitDetailPage | Детали привычки + записи + график |

### Admin маршруты (AdminRoute)

Требуют успешной Basic Auth через `AdminAuthContext`. При отсутствии — редирект на `/admin/login`.

| Путь | Компонент | Описание |
|---|---|---|
| `/admin/login` | AdminLoginPage | Вход в панель |
| `/admin` | AdminDashboard | Статистика системы |
| `/admin/users` | AdminUsersPage | Управление пользователями |
| `/admin/habits` | AdminHabitsPage | Просмотр привычек |
| `/admin/notifications` | AdminNotifsPage | Мониторинг уведомлений + retry |
| `/admin/logs` | AdminLogsPage | Audit log |

---

## Аутентификация

### Пользовательская сессия (AuthContext)

**Хранилище:** `localStorage` → ключ `habit_pet_user`, значение — JSON объект пользователя.

```
POST /auth/login/ → UserResponse
    ↓
localStorage.setItem("habit_pet_user", JSON.stringify(user))
AuthContext.setUser(user)
    ↓
PrivateRoute: user !== null → рендерит контент
             user === null → redirect /login
```

**Восстановление сессии при перезагрузке:**

```jsx
// AuthContext.jsx — инициализация
const [user, setUser] = useState(() => {
    const stored = localStorage.getItem("habit_pet_user");
    return stored ? JSON.parse(stored) : null;
});
```

При перезагрузке страницы пользователь восстанавливается из localStorage без повторного логина.

**Logout:**

```jsx
const logout = () => {
    localStorage.removeItem("habit_pet_user");
    setUser(null);
    // → редирект на /login
};
```

### Admin аутентификация (AdminAuthContext)

**Хранилище:** `sessionStorage` → ключ `habit_pet_admin` (очищается при закрытии вкладки).

**Механизм:** HTTP Basic Auth — `Authorization: Basic base64(username:password)`.

```
AdminLoginPage → ввод username + password
    ↓
GET /api/admin/stats (с Basic auth header)
    ↓
200 OK → sessionStorage.setItem("habit_pet_admin", JSON.stringify({username, password}))
401    → "Неверные учётные данные"
```

Credentials не хранятся в plain text — `btoa()` кодирует пару для заголовка, но сам объект `{username, password}` хранится в sessionStorage. При каждом admin-запросе заголовок генерируется заново.

---

## SSE-уведомления

### Класс NotificationStream

`NotificationContext` создаёт экземпляр `NotificationStream` при авторизации пользователя.

**Подключение:**

```
user logged in
    ↓
new NotificationStream(userId)
    ↓
new EventSource("/notifications/stream/{userId}")
    ↓
keepalive каждые 30s ← ": keepalive\n\n" от backend
```

### Экспоненциальный backoff при переподключении

При потере соединения `NotificationStream` переподключается автоматически с нарастающей задержкой:

| Попытка | Задержка |
|---|---|
| 1 | 1 сек |
| 2 | 2 сек |
| 3 | 4 сек |
| ... | × 2 каждый раз |
| Max | 30 сек |

```javascript
const delay = Math.min(1000 * 2 ** retryCount, 30000);
```

### Типы событий (EVENT_META)

| Событие | Иконка | Текст уведомления |
|---|---|---|
| `goal_completed` | 🎯 | "Цель выполнена" |
| `daily_remainder` | 🌱 | "Не забудь отметить привычки" |
| `streak_lost` | 🔥 | "Серия прервалась" |
| `summary_weekly` | 📊 | "Еженедельный отчёт готов" |

### Toast-система

Уведомления показываются как плавающие toast'ы:

| Параметр | Значение | Описание |
|---|---|---|
| `TOAST_TTL` | 4000 ms | Автоматическое скрытие |
| `MAX_HISTORY` | 50 | Максимум уведомлений в памяти |

**Состояние `NotificationContext`:**

```javascript
{
  notifications: [],   // история (до 50 последних)
  toasts: [],          // активные toast'ы
  unreadCount: 0       // счётчик на колокольчике
}
```

`NotificationBell` в navbar отображает `unreadCount`. При клике — показывает историю и сбрасывает счётчик.

---

## API-клиенты

### auth.js

```javascript
POST /auth/register/   // { email, password, auth_provider }
POST /auth/login/      // { email, password }
```

### habits.js

```javascript
GET    /habits/?user_id={id}                         // список привычек
GET    /habits/{id}                                  // одна привычка
POST   /habits/                                      // создать
PUT    /habits/{id}                                  // обновить
DELETE /habits/{id}                                  // удалить
POST   /habit_records/                               // добавить запись
DELETE /habit_records/{id}                           // удалить запись
GET    /habit_records/?user_id={id}                  // все записи
GET    /habit_records/?user_id={id}&habit_id={id}    // записи привычки
```

### admin.js

```javascript
GET    /api/admin/stats
GET    /api/admin/users?limit=N&search=Q
DELETE /api/admin/users/{id}
GET    /api/admin/notifications?filter_status=X
POST   /api/admin/notifications/{id}/retry
POST   /api/admin/notifications/send             // broadcast
GET    /api/admin/habits?search=Q
GET    /api/admin/logs?limit=200&filter_event=X
GET    /api/admin/metrics-summary
```

Все admin-запросы передают `Authorization: Basic ...` из `AdminAuthContext`.

---

## Страницы

### HabitsPage (главная)

- **StatsBar**: 3 карточки — всего привычек / выполнено сегодня / только ежедневных
- **FilterTabs**: All / Daily / Weekly / Monthly
- **GardenChart**: Doughnut-диаграмма по периодичности (Chart.js)
- **HabitCard**: прогресс-бар, кнопка "выполнено", undo
- **EmptyGarden**: стейт при отсутствии привычек

### HabitDetailPage

- График выполнения за последние 30 дней (Chart.js Line)
- Таблица записей с возможностью удаления
- Метаданные привычки (unit, periodicity, target_value)

### AdminDashboard

Использует `/admin/stats` и `/admin/metrics-summary`:
- Карточки: users_total, habits_total, records_today
- HTTP-метрики: всего запросов, распределение по статус-кодам, средняя задержка
- Топ-8 эндпоинтов по количеству запросов
- Таблица CRUD-операций по таблицам

---

## Вит прокси (dev-режим)

В dev-режиме Vite проксирует запросы к backend:

```javascript
// vite.config.js
proxy: {
  "/auth":          "http://localhost:3000",
  "/habits":        "http://localhost:3000",
  "/goals":         "http://localhost:3000",
  "/users":         "http://localhost:3000",
  "/habit_records": "http://localhost:3000",
  "/goal_records":  "http://localhost:3000",
  "/notifications": "http://localhost:3000",
  "/api_keys":      "http://localhost:3000",
  "/api":           "http://localhost:3000",
}
```

В production эту роль выполняет Nginx reverse proxy (порт 81). Подробнее: [Nginx](nginx.md).

---

## Установка и запуск

```bash
cd frontend

npm install       # установить зависимости
npm run dev       # → http://localhost:5173 (с HMR)
npm run build     # → dist/
npm run preview   # просмотр production-сборки
npm run lint      # ESLint
npm test -- --run # тесты (однократно)
npm test -- --run --coverage  # + отчёт покрытия
```

Через Makefile из корня:

```bash
make frontend-dev    # запустить только frontend
make frontend-test   # запустить только тесты
```

---

## Сборка и Docker

Multi-stage Dockerfile:

```dockerfile
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json .
RUN npm ci
COPY . .
RUN npm run build           # → dist/

FROM nginx:stable-alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/nginx.conf
```

Nginx внутри контейнера слушает порт **80**. SPA fallback и год кеша для статики — см. [Nginx](nginx.md).
