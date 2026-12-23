# API-сервер BrainFeeder

Сервер хранит аккаунты, чаты, скилы, материалы и настройки агента. Запросы к ИИ он **не** выполняет: приложение обращается к провайдерам само, а API-ключи остаются на устройстве пользователя.

```
docker compose up -d --build      # PostgreSQL + API-сервер
```

- Адрес: `http://127.0.0.1:8000` (пока только с этого компьютера). Интерактивная документация: <http://127.0.0.1:8000/docs>.
- Проверка: `GET /health` → `{"status": "ok", "db": "ok"}`.
- База данных наружу не открывается; клиенты работают только через API.
- Миграции применяются автоматически при старте контейнера.
- Загруженные материалы хранятся в Docker-томе `apidata` (`/data` в контейнере).

## Переменные окружения (из `.env`)

| Переменная | Назначение |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | доступ сервера к базе |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | вход через Google (секрет есть только на сервере) |
| `BRAINFEEDER_MAX_UPLOAD_MB` | лимит размера загружаемого файла (по умолчанию 50) |
| `API_PORT` | порт на хосте (по умолчанию 8000) |

## Аутентификация

`POST /api/v1/auth/register` или `/auth/login` возвращает `{"token", "user"}`. Дальше каждый запрос идёт с заголовком `Authorization: Bearer <token>`. Вход через Google: приложение получает в браузере код авторизации (loopback + PKCE) и отправляет `{code, code_verifier, redirect_uri}` на `/auth/google`; обмен кода на токен делает сервер.

Ошибки: `{"error": "<код>", "detail": "..."}`. Коды те же, что в приложении (`invalid_credentials`, `nickname_taken`, `not_found`, `too_large`, …).

## Эндпоинты (`/api/v1`)

| | |
|---|---|
| `GET /config` | версия и Google Client ID (публично) |
| `POST /auth/register`, `/auth/login`, `/auth/google`, `/auth/logout` | вход и выход |
| `GET /auth/me`, `POST /auth/delete-account` | профиль и удаление аккаунта со всеми данными |
| `POST /auth/google/link`, `/auth/google/unlink` | привязка Google |
| `GET/PUT /agent`, `PUT /agent/speed` | настройки агента |
| `GET/POST /skills`, `POST /skills/import`, `PUT/DELETE /skills/{id}` | скилы |
| `GET/POST /materials` (multipart), `GET /materials/{id}/text`, `DELETE /materials/{id}` | материалы |
| `GET/POST /simulations`, `PUT/DELETE /simulations/{id}` | свои симуляции; `PUT` сохраняет новую версию (`{"files": {путь: текст}, "checks_passed", "checks_total"}`) |
| `GET /simulations/{id}/package?version=N` | файлы симуляции (без `version` — текущая версия) |
| `GET /simulations/{id}/versions`, `POST /simulations/{id}/versions/{n}/restore` | история версий и откат |
| `GET/POST /chats`, `GET/PATCH/DELETE /chats/{id}` | чаты |
| `GET/POST /chats/{id}/messages`, `PUT /chats/{id}/skills`, `PUT /chats/{id}/materials`, `GET /chats/{id}/context` | сообщения и контекст для модели |
| `PUT /chats/{id}/active-leaf` | показать другую ветку диалога (`{"message_id": 12}`), в ответе — её сообщения. Новая ветка создаётся через `parent_id` в `POST /chats/{id}/messages` (`0` — новое первое сообщение, без `parent_id` — продолжить текущую ветку) |
| `PUT /chats/{id}/mode` | встроенный режим агента в чате (`{"mode": "socratic"}` или `null`) |
| `PUT /chats/{id}/simulation` | симуляция рядом с чатом (`{"simulation": "pendulum"}` или `null`) |
| `GET /usage?since=<ISO-время>` | ответы, токены и стоимость по провайдерам с указанной даты |

У сообщений ассистента есть поля `input_tokens`, `output_tokens` и `cost_usd`. Их считает приложение после ответа модели; `null` — «неизвестно» (старые сообщения, остановленная генерация, модель без цены).
