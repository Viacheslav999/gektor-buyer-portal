import os

import pytest


@pytest.mark.parametrize(
    "kind",
    [
        "identity.email_verification_requested",
        "identity.password_reset_requested",
        "identity.password_changed",
        "orders.status_changed",
        "orders.invoice_available",
    ],
)
def test_template(monkeypatch, kind):
    monkeypatch.setenv("PUBLIC_APP_URL", os.getenv("PUBLIC_APP_URL", "https://example.com"))
    from services.notifications.app.mail import template

    message = template(
        {
            "kind": kind + ".v1",
            "status": "<script>",
            "number": "853933",
            "code": "123456",
            "token": "fragment",
        }
    )
    assert message["text"] and "href=" in message["html"]
    assert "<script>" not in message["html"]
