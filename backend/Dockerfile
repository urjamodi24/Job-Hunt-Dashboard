# Stage 1: install dependencies. Build tools stay in this stage and never reach the final image.
FROM python:3.12-slim AS builder
WORKDIR /build
COPY requirements.txt .
# --prefix puts every package under /install, so stage 2 can copy them in one step.
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# Stage 2: the small image that actually runs.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000
WORKDIR /app
COPY --from=builder /install /usr/local
COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app

# Run as a normal user: if the app is ever exploited, the attacker isn't root in the container.
RUN useradd --create-home --uid 1000 appuser
USER appuser

EXPOSE 8000
# Bring the schema up to date, then start the API. Hosts like Render/Railway/Fly set $PORT.
# --no-access-log: the app logs each request itself as JSON, with request_id and duration.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --no-access-log"]
