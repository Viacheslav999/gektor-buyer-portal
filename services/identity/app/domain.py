import asyncio
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Password = Annotated[str, Field(min_length=12, max_length=128)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Address(Strict):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize(cls, email):
        return email.strip().lower()


class Login(Address):
    password: Password


class Verify(Login):
    code: str = Field(pattern="^[0-9]{6}$")


class Reset(Strict):
    token: str = Field(min_length=40, max_length=100)
    password: Password


class Change(Strict):
    current: Password
    password: Password


hasher = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=1, type=Type.ID)
dummy = hasher.hash(secrets.token_urlsafe(32))
workers = asyncio.Semaphore(3)


async def encode(password):
    async with workers:
        return await asyncio.to_thread(hasher.hash, password)


async def matches(encoded, password):
    async with workers:
        try:
            return await asyncio.to_thread(hasher.verify, encoded, password)
        except VerificationError:
            return False


def digest(value: str) -> str:
    return hmac.digest(os.environ["HMAC_KEY"].encode(), value.encode(), "sha256").hex()


def access(uid, sid):
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "iss": "gektor.identity",
            "aud": "gektor.portal",
            "iat": now,
            "exp": now + timedelta(minutes=10),
            "sub": str(uid),
            "sid": str(sid),
        },
        Path("secrets/private.pem").read_bytes(),
        algorithm="RS256",
    )
