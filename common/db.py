import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine


def database(service: str):
    return create_async_engine(
        os.environ[service.upper() + "_DATABASE_URL"],
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=5,
        hide_parameters=True,
    )


async def rows(c: AsyncConnection, sql: str, **params):
    return [dict(row) for row in (await c.execute(text(sql), params)).mappings()]


async def one(c: AsyncConnection, sql: str, **params):
    return (await c.execute(text(sql), params)).scalar_one_or_none()


async def execute(c: AsyncConnection, sql: str, **params):
    return await c.execute(text(sql), params)
