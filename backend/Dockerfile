# Backend image for the deploy server (deploy/docker-compose.yml builds this).
# Works on both x86 (my laptop) and Arm (EC2 t4g) because python:3.12-slim has both.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install packages first so code changes do not reinstall them
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Run as a normal user, not root. /data/uploads is where uploaded files go (a docker volume)
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /data/uploads \
    && chown -R app:app /app /data
USER app

EXPOSE 8000

# 1) bring the DB schema up to date, 2) start the server.
# Keep ONE worker: the deadline judgment loop runs inside the server process,
# so more workers would run it several times at once.
# --proxy-headers: trust Caddy's X-Forwarded-* so the app sees https and the real client IP.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
