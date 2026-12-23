from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Request

from common.api import internal


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    monkeypatch.setenv("ORDERS_IDENTITY_KEY", "orders-test-key")
    monkeypatch.setenv(
        "NOTIFICATIONS_IDENTITY_KEY",
        "notifications-test-key",
    )


def request(path, key):
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": path,
            "headers": [(b"x-service", key.encode())],
            "route": SimpleNamespace(path=path),
        }
    )


@pytest.mark.parametrize(
    "path,key",
    [
        ("/internal/member", "orders-test-key"),
        ("/internal/recipients/{company}", "notifications-test-key"),
    ],
)
def test_authorized(path, key):
    internal(request(path, key))


@pytest.mark.parametrize(
    "path,key",
    [
        ("/internal/member", "notifications-test-key"),
        ("/internal/recipients/{company}", "orders-test-key"),
        ("/internal/member", ""),
        ("/internal/member", "invalid"),
        ("/internal/member", "orders-test-key-extra"),
        ("/internal/unknown", "orders-test-key"),
        ("/internal/unknown", ""),
    ],
)
def test_forbidden(path, key):
    with pytest.raises(HTTPException) as exc:
        internal(request(path, key))
    assert exc.value.status_code == 403


def test_missing_secret(monkeypatch):
    monkeypatch.delenv("ORDERS_IDENTITY_KEY")
    with pytest.raises(HTTPException) as exc:
        internal(request("/internal/member", "orders-test-key"))
    assert exc.value.status_code == 403
