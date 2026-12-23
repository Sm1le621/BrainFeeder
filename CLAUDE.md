# BrainFeeder

Десктопное обучающее приложение: пользователь общается с ИИ-агентами (Anthropic, OpenAI, Google Gemini, OpenRouter) через свои API-ключи. К чату подключаются Skills (инструкции агенту из .md) и Additional Materials (книги и методички в PDF/TXT/MD). Интерфейс в стиле Zen Browser: полупрозрачное белое окно со скруглёнными углами и боковой панелью.

## Правила проекта

- **Коммит после каждого изменения в проекте.** Одно логическое изменение — один коммит с понятным сообщением.
- **Push только по команде пользователя** (или пользователь делает его вручную). Без явной просьбы не пушить.
- **Новые инструменты и библиотеки сначала согласовываются с пользователем.** Это касается всего, чего нет в стеке ниже и в `requirements.txt`.
- **API-ключи хранятся только в keyring.** Никогда не класть их в БД, `.env`, логи или git.
- `.env` не коммитится; шаблон лежит в `.env.example`. Там же `GOOGLE_CLIENT_ID` и `GOOGLE_CLIENT_SECRET` для входа через Google (настройка: `docs/google-oauth.md`; OAuth сделан на стандартной библиотеке, без сторонних пакетов).

## Стек

- **Python 3.13**, виртуальное окружение `.venv`
- **PySide6 + QML**: интерфейс (Qt Quick, Qt Quick Controls)
- **Qt WebEngine** (входит в PySide6): песочница для недоверенного HTML/JS (симуляции) — `bridge/web_sandbox.py` + `SandboxedWebView.qml`. Страницы только со схемы `bfsim://<host>/` из подключённых папок; сеть, файлы и мосты приложения закрыты. `web_sandbox.prepare()` вызывается до `QGuiApplication` (в `main()` и в `tests/conftest.py`). Любой WebEngine в приложении — только через эту песочницу.
- **Симуляции**: пакеты в `simulations/<id>/` (`manifest.json` + `index.html`, разбор — `services/simulations.py`), общий SDK `simulations/_bf/bf-sim.js` отдаётся каждой симуляции по пути `/_bf/`. Страница и приложение общаются без WebChannel: страница пишет `console.log("BF:{json}")`, приложение отвечает через `runJavaScript` (`bridge/sim_host.py`, `SimHost`). Репетитор видит симуляцию через блок `<simulation>` в системном промпте и управляет ею блоками `bf:sim` / `bf:sim-task`. Встроенные симуляции проверяются своими `checks` в тестах (`bridge/sim_checks.py`).
- **three.js 0.188.0** (MIT, `simulations/_bf/three/`): 3D в симуляциях, только локальные файлы, с OrbitControls и CSS2DRenderer. Подключается через `"libs": ["three"]` в манифесте и `/_bf/bf-three.js` (`createStage`: сцена, камера, подписи, восстановление после потери WebGL). Модель считается отдельно от сцены: `checks` должны проходить и без WebGL. Скриншот окна через `grabWindow` может уронить WebGL-контекст.
- **MathJax 4.1.3** (Apache-2.0) и **Mermaid 13.0.0** (MIT), папка `render/` (`config.RENDER_DIR`): формулы и схемы в ответах. `services/rich_text.py` находит `$…$`, `$$…$$` и ` ```mermaid ` в Markdown, `bridge/rich_renderer.py` (`rich` в QML) рисует их в скрытой странице песочницы и отдаёт картинками `image://rich/<ключ>`; в QML — `RichPicture.qml` и текст через `rich.text()`. Состав и лицензии: `render/README.md`.
- **Голос**: Qt TextToSpeech и Qt Multimedia (входят в PySide6). `bridge/voice.py` (`voice` в QML) — чтение ответов голосами системы (движок и голос по языку текста) и диктовка; `bridge/recorder.py` — запись микрофона в WAV. Распознавание — `Provider.transcribe()` у провайдеров с `can_transcribe` (OpenAI, Gemini), по ключу пользователя. Запись живёт только в памяти. В тестах — `FakeSpeaker` / `FakeRecorder` из `tests/test_voice.py`.
- **Ветки чата**: `messages.parent_id` и `chats.active_leaf_id` (NULL — последнее сообщение), пишет их только `services/chat.py`; история для модели — путь от активного листа к корню.
- **Конструктор симуляций** (режим `builder`): `services/sim_builder.py` — промпт и разбор блоков `bf:sim-file` / `bf:sim-edit`; `bridge/sim_draft.py` (`SimDraft`) — черновик чата, ошибки и `checks`; `bridge/sim_library.py` (`SimLibrary`) — «Мои симуляции»; хранение и проверка пакетов — `services/user_sims.py`. Id симуляции в чате: встроенная — `pendulum`, своя — `my-<n>`, черновик — `draft` или `draft-<n>`. Кеш: `%APPDATA%\BrainFeeder\sims\`.
- **keyring**: хранение API-ключей и токена сессии в Windows Credential Manager
- **PostgreSQL 17 в Docker** (`docker-compose.yml`)
- **SQLAlchemy 2 + psycopg 3**: ORM и драйвер; **Alembic**: миграции
- **argon2-cffi**: хеширование паролей
- **anthropic / openai / google-genai**: SDK провайдеров (OpenRouter работает через `openai` с другим `base_url`)
- **pypdf**: извлечение текста из PDF
- **Ollama / LM Studio** (необязательно, ставит пользователь): локальные модели. Ollama — через её API на `127.0.0.1:11434` (`/api/chat` с `num_ctx`, `/api/pull`, `/api/delete`), LM Studio — OpenAI-совместимый сервер на `127.0.0.1:1234`. Адреса можно переопределить через `BRAINFEEDER_OLLAMA_URL` / `BRAINFEEDER_LMSTUDIO_URL`.
- **python-dotenv**: конфигурация из `.env`
- **pytest**: тесты
- **git + GitHub**: публичный репозиторий

## Структура

```
src/brainfeeder/
  main.py, __main__.py   точка входа: QGuiApplication + QQmlApplicationEngine
  config.py              настройки из .env, пути данных
  db/                    модели SQLAlchemy и сессия
  services/              бизнес-логика без Qt (auth, secrets, skills, materials, chat, prompt_builder)
  providers/             адаптеры ИИ-провайдеров с общим интерфейсом Provider
  modes/                 встроенные режимы агента (*.md), в exe — папка modes (config.MODES_DIR)
  bridge/                QObject-мосты и list-модели для QML
  platform/              интеграция с ОС (размытие окна на Windows)
qml/                     интерфейс: Main.qml, components/, pages/
render/                  страница, которая рисует формулы и схемы (MathJax, Mermaid)
simulations/             встроенные симуляции и SDK _bf/ (в exe — папка simulations, config.SIMS_DIR)
i18n/                    переводы Qt (.ts → .qm)
migrations/              миграции Alembic
tests/                   pytest
```

Сервисный слой не импортирует Qt; QML общается только с `bridge/`.

## Команды

```powershell
docker compose up -d                               # поднять Postgres
.\.venv\Scripts\python.exe -m alembic upgrade head # миграции
.\.venv\Scripts\python.exe -m brainfeeder         # запуск приложения
.\.venv\Scripts\python.exe -m pytest               # тесты
.\.venv\Scripts\python.exe tools\update_translations.py  # обновить i18n/*.ts из QML и собрать .qm
.\.venv\Scripts\python.exe tools\build.py                # сборка dist\BrainFeeder\BrainFeeder.exe + zip (на Linux — tar.gz)
```

## Сборка

- `packaging/BrainFeeder.spec` — onedir-сборка PyInstaller (зависимости: `requirements-build.txt`); в неё входят `qml/`, `i18n/`, `migrations/`. Модули, которые импортируют только файлы миграций, перечисляются в `hiddenimports`.
- Пути к ресурсам — только через `config.QML_DIR` / `I18N_DIR` / `MIGRATIONS_DIR` (в exe они лежат в `sys._MEIPASS`).
- Сборка для Windows и Linux из одного spec; CI собирает обе (Linux — на ubuntu-22.04), тег `v*` публикует Release с обоими архивами.
- Qt WebEngine входит в сборку. После сборки `tools/build.py` запускает `BrainFeeder.exe --selftest-web` (проверка песочницы, `checks` встроенных симуляций, формул и схем, модулей голоса); сборка падает, если проверка не прошла (`--no-selftest` — пропустить).
- Собранное приложение — только клиент: ему не нужны `.env` и Docker; миграции применяет сервер при старте (`db/migrate.py`).
- Проект лежит в OneDrive: промежуточные файлы сборки уходят во временную папку, старая `dist\BrainFeeder` удаляется с повторами.

## Сервер (онлайн-режим)

- `src/brainfeeder_server/` — API на FastAPI поверх тех же `services/` и `db/`; запускается в Docker вместе с PostgreSQL (`docker compose up -d --build`, сервис `api`, порт 8000). Описание и эндпоинты: `docs/server.md`.
- Зависимости сервера — `requirements-server.txt` (fastapi, uvicorn, python-multipart); клиент их не использует.
- Запросы к ИИ сервер **не** выполняет: API-ключи остаются на устройстве пользователя.
- База наружу не открывается — клиенты ходят только через API с токеном (`Authorization: Bearer`). Ошибки — `{"error": код, "detail"}`, коды совпадают с `qml/components/Errors.qml`.
- Секрет Google-клиента хранится только на сервере: приложение присылает код авторизации, обмен делает сервер.
- Приложение работает **только через API**: `brainfeeder/api_client.py` (urllib) → мосты в `bridge/`. Прямой доступ к БД из клиента запрещён; `services/` и `db/` напрямую использует только сервер (и тесты).
- Адрес сервера: QSettings `server/url` или `BRAINFEEDER_SERVER_URL`, по умолчанию `http://127.0.0.1:8000`. Клиенту `.env` не нужен.
- Ответ модели генерируется на клиенте; история/контекст загружаются и ответ сохраняется на сервер в рабочем потоке, не в GUI-потоке.
- Тесты мостов идут через настоящий сервер: фикстуры `live_server` / `app_state` в `tests/conftest.py`.
- **Гостевой режим** (без аккаунта, сервера и интернета): `local_backend.py` — `LocalApi` с тем же интерфейсом, что `ApiClient`, поверх локальной SQLite (`%APPDATA%/BrainFeeder/guest.db`, `db/local.py`: `create_all` + автодобавление новых колонок). Мосты ходят через `Backend`, который переключается между сервером и `LocalApi`. Флаг «гость» хранится в QSettings `session/guest`; ключи гостя — в keyring под `user0`. В тестах настройки сессии изолированы фикстурой `isolated_session_settings`.
- План: этап 1 — сервер ✅; этап 2 — приложение через API ✅; этап 3 — выход в интернет (HTTPS, лимиты, срок жизни токенов).

## Диагностика

- Лог приложения: `%APPDATA%\BrainFeeder\logs\brainfeeder.log` (ротация 3×1 МБ). Там время до первого токена, повторы и точный текст ошибок провайдеров.
- Генерация в чате повторяется до 3 раз при `connection` / `rate_limit` / `server`; на последней попытке после перегрузки используется облегчённая модель `<model>-lite`, если она есть в списке.

## Интерфейс и переводы

- Исходные строки в QML пишутся на английском внутри `qsTr()`. Переводы: `i18n/brainfeeder_ru.ts` и `i18n/brainfeeder_uk.ts`; скомпилированные `.qm` тоже коммитятся.
- Цвета только через токены `Theme` (светлая/тёмная тема), никаких захардкоженных `"white"`/`#hex` в QML. Иконки — `Icon { name }`, они перекрашиваются провайдером `image://icon` (`bridge/icon_provider.py`).
- После добавления строк запусти `tools/update_translations.py`, переведи новые записи в `.ts` и запусти скрипт ещё раз.
- Коды ошибок из Python (`ServiceError.code`, `ProviderError.code`) переводятся в текст в `qml/components/Errors.qml`.
