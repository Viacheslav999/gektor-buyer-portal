FROM python:3.13.18-alpine AS build
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --no-dev --frozen --no-install-project --no-cache
FROM python:3.13.18-alpine
RUN apk upgrade --no-cache && python -m pip uninstall -y pip
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=build /app/.venv .venv
COPY common/ common/
COPY services/orders/ services/orders/
COPY materials/ materials/
COPY contracts/source.sha256 contracts/source.sha256
USER 10001
EXPOSE 8000
CMD ["sh","-ec","python -m common.migrate orders && python -m services.orders.app.seed && exec uvicorn services.orders.app.main:app --host 0.0.0.0 --port 8000 --no-access-log --forwarded-allow-ips=172.29.85.254"]
