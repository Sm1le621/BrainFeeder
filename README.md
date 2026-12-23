# BrainFeeder

Обучающее десктоп-приложение с ИИ-агентами. Работает с Anthropic Claude, OpenAI, Google Gemini, OpenRouter и локальными моделями (Ollama / LM Studio).

- **Chat**: диалоги с агентом, ответ приходит стримингом; формулы и схемы, правка вопросов с ветками, чтение ответов вслух и диктовка
- **Skills**: инструкции для агента из Markdown (например, socratic-tutor)
- **Additional Materials**: книги и методички (PDF, TXT, MD), которые агент получает в контекст
- **Agent**: провайдер, модель, правила агента и API-ключи (хранятся в системном keyring)
- Интерфейс на русском, украинском и английском; светлая и тёмная тема

## Как устроено

```
Сервер (Docker на одном компьютере)          Пользователи (BrainFeeder.exe)
  API-сервер :8000  ◄──── HTTPS + токен ────►  интерфейс, чат, API-ключи в keyring,
  PostgreSQL (наружу закрыт)                   локальные модели
```

Сервер хранит аккаунты, чаты, скилы, материалы и настройки. Запросы к ИИ приложение делает само — API-ключи никогда не покидают устройство. Подробнее о сервере: [docs/server.md](docs/server.md).

## Запуск сервера

Нужен Docker Desktop.

```powershell
copy .env.example .env        # поменяйте пароль; при желании добавьте Google Client ID/secret
docker compose up -d --build  # PostgreSQL + API-сервер на http://127.0.0.1:8000
```

## Запуск приложения

Из исходников (Python 3.13):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m brainfeeder
```

Или скачайте готовую сборку со страницы Releases / Actions: `BrainFeeder-…-win64.zip` для Windows или `BrainFeeder-…-linux-x86_64.tar.gz` для Linux (распакуйте и запустите `BrainFeeder/BrainFeeder`). Приложению не нужны Docker и `.env`: адрес сервера указывается в окне входа («Сервер: … · Изменить»), по умолчанию `http://127.0.0.1:8000`.

## Гостевой режим

Кнопка «Продолжить как гость» в окне входа (и на экране «Нет связи с сервером») открывает локальный профиль без аккаунта: сервер и интернет не нужны, чаты, скилы и материалы хранятся только на этом компьютере (`%APPDATA%\BrainFeeder\guest.db`). Вместе с локальными моделями приложение работает полностью офлайн.

## Локальные модели

Провайдер «Локальные модели» работает без API-ключа через [Ollama](https://ollama.com) или [LM Studio](https://lmstudio.ai). Модели с Hugging Face (GGUF) можно скачать прямо со страницы «Агент», там же есть краткая инструкция.

## Вход через Google

Настройка OAuth-клиента описана в [docs/google-oauth.md](docs/google-oauth.md). Client ID и secret указываются в `.env` **сервера**; приложение получает Client ID с сервера, а обмен кода на токен делает сервер.

## Сборка (Windows и Linux)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe tools\build.py
```

Результат: `dist\BrainFeeder\BrainFeeder.exe` и архив `dist\BrainFeeder-<версия>-win64.zip`. На Linux та же команда (`.venv/bin/python tools/build.py`) даёт `dist/BrainFeeder/BrainFeeder` и `BrainFeeder-<версия>-linux-x86_64.tar.gz`. На GitHub обе сборки выполняются автоматически при каждом push (вкладка Actions), а тег `v*` публикует Release с обоими архивами.

Linux-сборка собирается на Ubuntu 22.04 и запускается на дистрибутивах с glibc 2.35+. Ключи API хранятся в системном хранилище (GNOME Keyring / KWallet через Secret Service). Чтобы ответы читались вслух, на Linux нужен speech-dispatcher с установленным голосом (например, `speech-dispatcher-espeak-ng`).

## Тесты

```powershell
docker compose up -d db
.\.venv\Scripts\python.exe -m pip install -r requirements-server.txt
.\.venv\Scripts\python.exe -m pytest
```

Тесты поднимают настоящий API-сервер на тестовой базе и проверяют приложение через него.
