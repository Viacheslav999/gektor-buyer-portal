import asyncio
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

import aio_pika as mq
from aio_pika.exceptions import AMQPException
from cryptography.fernet import Fernet
from prometheus_client import Counter
from sqlalchemy.exc import SQLAlchemyError

from .api import correlation
from .db import execute, rows

for logger in ("aio_pika", "aiormq"):
    logging.getLogger(logger).setLevel(logging.CRITICAL)

errors = Counter("portal_event_errors", "Event processing errors", ["service"])


expired_events = Counter(
    "portal_outbox_expired",
    "Expired outbox events",
    ["kind"],
)


def key(service):
    return Fernet(os.environ[service.upper() + "_EVENT_KEY"].encode())


async def enqueue(c, kind: str, ttl: int = 3600, **payload):
    eid = uuid.uuid4()
    body = json.dumps(dict(id=str(eid), kind=kind, until=int(time.time()) + ttl, **payload))
    sealed = key(kind.split(".")[0]).encrypt(body.encode()).decode()
    await execute(
        c,
        "insert into outbox_events(id,kind,ciphertext,correlation,expires) values (:id,:kind,:body,:cid,now()+:ttl*interval '1 second')",
        id=eid,
        kind=kind,
        body=sealed,
        cid=correlation.get(),
        ttl=ttl,
    )


async def publish_once(db, exchange):
    async with db.begin() as c:
        expired = await rows(
            c,
            "delete from outbox_events where expires<=now() returning id,kind",
        )
        for event in expired:
            expired_events.labels(event["kind"]).inc()
            logging.getLogger(__name__).error(
                "Outbox event expired: id=%s kind=%s",
                event["id"], event["kind"],
            )
        events = await rows(
            c,
            "select *,extract(epoch from expires-now())::int as ttl from outbox_events order by created limit 10 for update skip locked",
        )
        for event in events:
            msg = mq.Message(
                event["ciphertext"].encode(),
                delivery_mode=mq.DeliveryMode.PERSISTENT,
                correlation_id=str(event["correlation"]),
                message_id=str(event["id"]),
                expiration=max(1, event["ttl"]),
            )
            await exchange.publish(msg, routing_key=event["kind"], mandatory=True, timeout=4)
            await execute(c, "delete from outbox_events where id=:id", id=event["id"])


async def worker(service, db, consume=None):
    while True:
        try:
            async with await mq.connect(
                os.environ[service.upper() + "_AMQP_URL"], timeout=5
            ) as conn:
                channel = await conn.channel(publisher_confirms=True, on_return_raises=True)
                exchange = await channel.declare_exchange(
                    "events", mq.ExchangeType.TOPIC, durable=True
                )
                if consume:
                    await consume(channel, exchange)
                else:
                    while True:
                        await publish_once(db, exchange)
                        await asyncio.sleep(1)
        except (AMQPException, SQLAlchemyError, OSError, RuntimeError, ValueError, KeyError) as exc:
            print(
                json.dumps({"service": service, "level": "warning", "error": type(exc).__name__}),
                flush=True,
            )
            errors.labels(service).inc()
            await asyncio.sleep(5)


async def supervise(service, name, factory):
    while True:
        try:
            await factory()
            raise RuntimeError("Background task exited unexpectedly")
        except asyncio.CancelledError:
            raise
        except Exception:
            errors.labels(service).inc()
            logging.getLogger(__name__).exception(
                "Background task failed: %s/%s", service, name
            )
            await asyncio.sleep(5)


def lifecycle(service, db, consume=None, maintenance=None):
    @asynccontextmanager
    async def run(app):
        tasks = [
            asyncio.create_task(
                supervise(service, "worker", lambda: worker(service, db, consume))
            )
        ]
        if maintenance:
            tasks.append(
                asyncio.create_task(
                    supervise(service, "maintenance", maintenance)
                )
            )
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await db.dispose()

    return run
