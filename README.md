# BrainFeeder

Обучающее десктоп-приложение с ИИ-агентами. Работает с Anthropic Claude, OpenAI, Google Gemini и OpenRouter через ваши API-ключи.

- **Chat**: диалоги с агентом, ответ приходит стримингом
- **Skills**: инструкции для агента из Markdown (например, socratic-tutor)
- **Additional Materials**: книги и методички (PDF, TXT, MD), которые агент получает в контекст
- **Agent**: провайдер, модель, правила агента и API-ключи (хранятся в системном keyring)
- Интерфейс на русском и английском

## Требования

- Windows 10/11
- Python 3.13
- Docker Desktop

## Запуск

```powershell
copy .env.example .env
docker compose up -d
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m brainfeeder
```

## Локальные модели

Провайдер «Локальные модели» работает без API-ключа через [Ollama](https://ollama.com) или [LM Studio](https://lmstudio.ai). Модели с Hugging Face (GGUF) можно скачать прямо со страницы «Агент», там же есть краткая инструкция.

## Вход через Google

Настройка OAuth-клиента описана в [docs/google-oauth.md](docs/google-oauth.md). Без него работает обычная регистрация по нику, почте и паролю.

## Сборка (.exe)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe tools\build.py
```

Результат: `dist\BrainFeeder\BrainFeeder.exe` и архив `dist\BrainFeeder-<версия>-win64.zip`. В сборке нет секретов: собранное приложение читает настройки из `%APPDATA%\BrainFeeder\.env` (скопируйте туда `.env` по образцу `.env.example`). Docker с PostgreSQL по-прежнему нужен; схема базы обновляется автоматически при запуске.

## Тесты

```powershell
.\.venv\Scripts\python.exe -m pytest
```
