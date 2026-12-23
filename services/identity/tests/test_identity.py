import secrets

import pytest
from pydantic import ValidationError

from services.identity.app.domain import Address, Login, encode, matches


async def test_password():
    value = secrets.token_urlsafe(24)
    encoded = await encode(value)
    assert encoded.startswith("$argon2id$")
    assert await matches(encoded, value)
    assert not await matches(encoded, value + "x")


def test_address():
    assert Address(email="Buyer+2@EXAMPLE.COM").email == "buyer+2@example.com"
    with pytest.raises(ValidationError):
        Login.model_validate(
            {"email": "a@example.com", "role": "admin", "password": secrets.token_urlsafe(22)}
        )
