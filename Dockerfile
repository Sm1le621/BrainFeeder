# BrainFeeder API server. Built and started by docker-compose (service "api").
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    BRAINFEEDER_DATA_DIR=/data

WORKDIR /app
COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt

# Only what the server needs: shared services/models, the server package and the migrations
COPY src/brainfeeder ./src/brainfeeder
COPY src/brainfeeder_server ./src/brainfeeder_server
COPY migrations ./migrations

RUN useradd --create-home --uid 10001 brainfeeder \
    && mkdir -p /data && chown brainfeeder:brainfeeder /data
USER brainfeeder

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"

CMD ["uvicorn", "brainfeeder_server.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
