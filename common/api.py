import json
import os
import secrets
import time
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path

import jwt
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from opentelemetry import trace
from prometheus_client import CONTENT_TYPE_LATEST, Gauge, Histogram, generate_latest
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as HTTPError

from .db import one

environment = os.getenv("ENVIRONMENT", "local")
origin = os.environ["PUBLIC_APP_URL"].rstrip("/")
EMPTY_ID = uuid.UUID(int=0)
correlation = ContextVar("correlation", default=EMPTY_ID)
duration = Histogram("portal_request_seconds", "Request duration", ["service", "route", "status"])
active = Gauge("portal_inflight", "Active HTTP", ["service"])
pool = Gauge("portal_db_checked_out", "Pool in use", ["service"])


def problem(status: int, detail: str):
    return JSONResponse(
        {
            "type": "about:blank",
            "title": HTTPStatus(status).phrase,
            "status": status,
            "detail": detail,
            "instance": "urn:uuid:" + str(correlation.get()),
        },
        status_code=status,
        media_type="application/problem+json",
    )


def claims(request: Request):
    try:
        data = jwt.decode(
            request.cookies.get("access", ""),
            Path("secrets/public.pem").read_bytes(),
            algorithms=["RS256"],
            issuer="gektor.identity",
            audience="gektor.portal",
            options={"require": ["sub", "sid", "exp", "iat", "aud", "iss"]},
        )
        uuid.UUID(data["sub"])
        uuid.UUID(data["sid"])
        return data
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(401, "Войдите в кабинет") from None


def application(name, db, lifespan=None):
    if environment == "production" and not origin.startswith("https://"):
        raise RuntimeError("HTTPS required")
    app = FastAPI(
        title="GEKTOR / " + name,
        version="1.0",
        docs_url=None if environment == "production" else "/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider = TracerProvider(resource=Resource.create({"service.name": name}))
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(provider)

    @app.exception_handler(HTTPError)
    async def error(request, exc):
        return problem(exc.status_code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation(request, exc):
        return problem(422, "Проверьте заполнение полей")

    @app.middleware("http")
    async def protect(req, call_next):
        start = time.monotonic()
        rid = uuid.uuid4()
        try:
            cid = uuid.UUID(req.headers.get("x-correlation-id", ""))
        except ValueError:
            cid = rid
        correlation.set(cid)
        with (
            active.labels(name).track_inprogress(),
            trace.get_tracer(name).start_as_current_span(req.method) as span,
        ):
            try:
                mutation = req.method not in ("GET", "HEAD", "OPTIONS")
                invalid_origin = (
                    req.headers.get("origin") != origin or req.headers.get("x-gektor-csrf") != "1"
                )
                if mutation and invalid_origin:
                    res = problem(403, "Запрос отклонён")
                else:
                    res = await call_next(req)
            except (
                SQLAlchemyError,
                RedisError,
                OSError,
                RuntimeError,
                ValueError,
                KeyError,
                TypeError,
            ) as exc:
                span.set_attribute("error.type", type(exc).__name__)
                res = problem(500, "Не удалось обработать запрос")
            path = getattr(req.scope.get("route"), "path", "unknown")
            span.update_name(req.method + " " + path)
            span.set_attribute("http.response.status_code", res.status_code)
            span.set_attribute("correlation.id", str(cid))
            elapsed = time.monotonic() - start
            duration.labels(name, path, str(res.status_code)).observe(elapsed)
            if path.startswith("/api"):
                print(
                    json.dumps(
                        {
                            "timestamp": datetime.now(UTC).isoformat(),
                            "service": name,
                            "environment": environment,
                            "level": "error" if res.status_code >= 500 else "info",
                            "request_id": str(rid),
                            "correlation": str(cid),
                            "route": path,
                            "status": res.status_code,
                            "duration": round(elapsed, 4),
                        }
                    ),
                    flush=True,
                )
            res.headers.update(
                {
                    "Cache-Control": "private, no-store",
                    "X-Correlation-ID": str(cid),
                    "X-Content-Type-Options": "nosniff",
                }
            )
            return res

    @app.get("/health/live", include_in_schema=False)
    async def live():
        return {"live": True}

    @app.get("/health/ready", include_in_schema=False)
    async def ready():
        async with db.connect() as c:
            await one(c, "select version_num from alembic_version")
        if getattr(app.state, "check", None):
            await app.state.check()
        return {"ready": True}

    @app.get("/metrics", include_in_schema=False)
    async def metrics():
        pool.labels(name).set(db.pool.checkedout())
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


def internal(req: Request):
    permissions = {
        "/internal/member": "ORDERS_IDENTITY_KEY",
        "/internal/recipients/{company}": "NOTIFICATIONS_IDENTITY_KEY",
    }
    route = getattr(req.scope.get("route"), "path", "")
    variable = permissions.get(route)
    expected = os.getenv(variable, "") if variable else ""
    supplied = req.headers.get("x-service", "")
    if (
        not expected
        or not supplied
        or not secrets.compare_digest(supplied.encode(), expected.encode())
    ):
        raise HTTPException(403, "Отказано")
