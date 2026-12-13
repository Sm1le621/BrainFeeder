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

## Тесты

```powershell
.\.venv\Scripts\python.exe -m pytest
```
