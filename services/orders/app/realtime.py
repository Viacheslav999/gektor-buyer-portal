import hashlib
import logging
import os

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

redis = Redis.from_url(
    os.environ["REDIS_URL"],
    decode_responses=True,
    socket_connect_timeout=2,
    socket_timeout=8,
    health_check_interval=30,
    max_connections=100,
)


def channel(company: str, number: str) -> str:
    scope = hashlib.sha256(f"{company}:{number}".encode()).hexdigest()
    return f"gektor:orders:events:{scope}"


async def publish(company: str, number: str, version: int):
    try:
        await redis.publish(
            channel(company, number),
            str(version),
        )
    except RedisError:
        logger.warning("Order event publication failed")
