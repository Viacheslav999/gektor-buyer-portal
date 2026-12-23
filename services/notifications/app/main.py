import asyncio
import json
import os
import secrets
import time
import uuid

import httpx
from cryptography.fernet import InvalidToken
from prometheus_client import Counter
from sqlalchemy.exc import SQLAlchemyError

from common.api import application, correlation, environment
from common.db import database, execute, one
from common.events import errors, key, lifecycle

from .mail import send

db = database("notifications")
stats = Counter("portal_mail", "Mail outcomes", ["result"])
connected = False


async def recipients(event):
    if event["kind"].startswith("identity."):
        return [event["email"]]
    async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
        r = await client.get(
            os.environ["IDENTITY_URL"] + "/internal/recipients/" + event["company"],
            headers={
                "X-Service": os.environ["NOTIFICATIONS_IDENTITY_KEY"],
                "X-Correlation-ID": str(correlation.get()),
            },
        )
        r.raise_for_status()
        return r.json()


async def deliver(event, address):
    identifier = uuid.uuid5(uuid.UUID(event["id"]), address)
    async with db.begin() as c:
        await execute(
            c,
            "insert into deliveries(id,kind,status) values(:id,:kind,'queued') on conflict do nothing",
            id=identifier,
            kind=event["kind"],
        )
        status = await one(
            c, "select status from deliveries where id=:id for update", id=identifier
        )
        if status == "accepted":
            return
        provider = None
        issue = None
        try:
            provider = await send(event, address, str(identifier))
            status = "accepted"
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            status = "failed"
            issue = exc
        await execute(
            c,
            "update deliveries set status=:s,provider_id=:p,updated=now(),attempts=attempts+1 where id=:id",
            s=status,
            p=provider,
            id=identifier,
        )
    stats.labels(status).inc()
    if issue:
        raise issue


async def process(message):
    service = message.routing_key.split(".")[0]
    event = json.loads(key(service).decrypt(message.body, ttl=3600))
    if message.routing_key != event["kind"] or message.message_id != event["id"]:
        raise ValueError("invalid envelope")
    correlation.set(uuid.UUID(message.correlation_id))
    for attempt in range(5):
        if event["until"] <= time.time():
            raise ValueError("expired")
        try:
            for email in await recipients(event):
                if event["until"] <= time.time():
                    raise ValueError("expired")
                await deliver(event, email)
            return
        except (httpx.HTTPError, KeyError):
            if attempt == 4:
                raise
            stats.labels("retry").inc()
            await asyncio.sleep(2**attempt + secrets.randbelow(1000) / 1000)


async def consume(channel, exchange):
    global connected
    await channel.set_qos(prefetch_count=5)
    await channel.declare_queue(
        "mail.dead", durable=True, arguments={"x-message-ttl": 300000, "x-max-length": 1000}
    )
    queue = await channel.declare_queue(
        "mail",
        durable=True,
        arguments={"x-dead-letter-exchange": "", "x-dead-letter-routing-key": "mail.dead"},
    )
    for prefix in ("identity", "orders"):
        await queue.bind(exchange, routing_key=prefix + ".*.v1")
    if environment != "test" and not (
        os.getenv("RESEND_API_KEY") and os.getenv("RESEND_FROM_EMAIL")
    ):
        print(
            json.dumps({"service": "notifications", "level": "warning", "mail": "not_configured"}),
            flush=True,
        )
        await asyncio.Event().wait()

    connected = True
    try:
        async with queue.iterator() as stream:
            async for message in stream:
                try:
                    await process(message)
                except (
                    InvalidToken,
                    httpx.HTTPError,
                    SQLAlchemyError,
                    ValueError,
                    KeyError,
                    TypeError,
                ) as exc:
                    print(
                        json.dumps(
                            {
                                "service": "notifications",
                                "level": "error",
                                "error": type(exc).__name__,
                            }
                        ),
                        flush=True,
                    )
                    errors.labels("notifications").inc()
                    await message.reject(requeue=False)
                else:
                    await message.ack()
    finally:
        connected = False


app = application("notifications", db, lifecycle("notifications", db, consume))


async def check():
    if not connected or (
        environment != "test"
        and not (os.getenv("RESEND_API_KEY") and os.getenv("RESEND_FROM_EMAIL"))
    ):
        from fastapi import HTTPException

        raise HTTPException(503, "Транспорт почты не настроен")


app.state.check = check
