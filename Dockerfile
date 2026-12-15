# syntax=docker/dockerfile:1

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System deps (minimal) and non-root user
RUN addgroup --system --gid 1000 schoolcore \
    && adduser --system --uid 1000 --gid 1000 --home /app --no-create-home schoolcore \
    && mkdir -p /app/database /app/config \
    && chown -R schoolcore:schoolcore /app

COPY service/requirements.txt /app/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/requirements.txt

COPY service/ /app/
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh \
    && chown -R schoolcore:schoolcore /app

EXPOSE 8080

# Default runtime config (can be overridden via env/.env)
ENV HOST=0.0.0.0 \
    PORT=8080 \
    APP_ENV=production \
    COOKIE_SECURE=true

USER schoolcore
ENTRYPOINT ["entrypoint.sh"]


FROM base AS production
# In production we rely on the mounted config/.env (APP_ORIGIN, COOKIE_SECURE, etc.)
CMD ["python", "launch.py", "serve"]


FROM base AS development
# Dev target: install nothing extra by default; source is expected to be bind-mounted.
# Run with uvicorn reload for fast iteration.
ENV APP_ENV=development \
    COOKIE_SECURE=false
CMD ["python", "-m", "uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8080", "--reload"]
