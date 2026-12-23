import hashlib
import json
import os
import re
import secrets
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import jwt
import psycopg
import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("ENVIRONMENT") != "test", reason="requires disposable test environment"
)


def sql(service, statement, params=()):
    url = os.environ[service.upper() + "_DATABASE_URL"].replace("+psycopg", "")
    with psycopg.connect(url) as conn:
        cur = conn.execute(statement, params)
        return cur.fetchall() if cur.description else []


def call(endpoint, body=None, cookies=None, method=None, extra=None):
    service = 8111 if endpoint.startswith(("users", "auth")) else 8112
    headers = {"Origin": os.environ["PUBLIC_APP_URL"], "X-Gektor-CSRF": "1", **(extra or {})}
    return httpx.request(
        method or ("POST" if body is not None else "GET"),
        f"http://127.0.0.1:{service}/api/v1/" + endpoint,
        json=body,
        headers=headers,
        cookies=cookies,
        trust_env=False,
    )


def letter(email, pattern):
    for _ in range(75):
        for file in Path(os.environ["TEST_MAILBOX"]).glob("*"):
            item = json.loads(file.read_text())
            m = re.search(pattern, item["text"])
            if item["email"] == email and m:
                return m[1]
        time.sleep(0.2)
    pytest.fail("No test message")


def register():
    data = {"email": uuid.uuid4().hex + "@example.com", "password": secrets.token_urlsafe(24)}
    assert call("auth/register", data).status_code == 202
    code = letter(data["email"], r"(\d{6})")
    return data, {**data, "code": code}


def login(data):
    res = call("auth/login", data)
    assert res.status_code == 200, res.text
    assert all("HttpOnly" in h and "Secure" in h for h in res.headers.get_list("set-cookie"))
    return dict(res.cookies)


def account(role):
    data, check = register()
    assert call("auth/verify-email", check).status_code == 200
    assert call("auth/verify-email", check).status_code == 400
    if role:
        sql(
            "identity",
            "insert into company_members select id,'training',%s from users where email=%s",
            (role, data["email"]),
        )
    return data, login(data)


def test_import():
    assert sql("orders", "select count(*) from orders where company in ('training','public')") == [
        (2,)
    ]
    assert sql("orders", "select count(*) from invoice_items") == [(18,)]
    assert sql("orders", "select count(*) from order_items") == [(20,)]
    for service in ["identity", "orders", "notifications"]:
        assert sql(service, "select version_num from alembic_version") == [("001",)]
    with pytest.raises(psycopg.errors.RaiseException):
        sql("orders", "update invoices set total=0")
    assert call("demo/order").json()["totalKopecks"] == 13178600
    r = call("demo/invoice/download")
    assert r.headers["content-type"] == "application/pdf"
    assert (
        hashlib.sha256(r.content).hexdigest()
        == Path("contracts/source.sha256").read_text().split()[0]
    )
    assert call("demo/invoice/other").status_code == 404


def test_access_and_lifecycle():
    data, tokens = account(None)
    uid = call("users/me", cookies=tokens).json()["id"]
    for path in ["orders/853933", "orders/853933/invoice/download", "orders/853933/export"]:
        assert (
            call(
                path + "?company=training",
                cookies=tokens,
                extra={"X-Role": "admin", "X-User-ID": uid},
            ).status_code
            == 403
        )
    assert (
        call(
            "users/membership", {"email": data["email"], "role": "admin"}, tokens, "PUT"
        ).status_code
        == 403
    )
    assert call("auth/register", {**data, "role": "admin"}).status_code == 422
    assert call("auth/register", data).status_code == 202
    assert (
        call("auth/refresh", {}, tokens, extra={"Origin": "https://example.org"}).status_code == 403
    )
    assert call("auth/refresh", {}, tokens, extra={"X-Gektor-CSRF": ""}).status_code == 403
    new = call("auth/refresh", {}, tokens)
    assert new.status_code == 200 and new.cookies["refresh"] != tokens["refresh"]
    assert call("auth/refresh", {}, tokens).status_code == 401
    assert call("users/me", cookies=dict(new.cookies)).status_code == 401
    t = login(data)
    other = login(data)
    sid = call("users/me", cookies=other).json()["sid"]
    assert call("users/me/sessions/" + sid, None, t, "DELETE").status_code == 200
    assert call("users/me", cookies=other).status_code == 401
    assert call("auth/forgot-password", {"email": data["email"]}).status_code == 202
    token = letter(data["email"], r"reset#([\w-]+)")
    reset = {"token": token, "password": secrets.token_urlsafe(24)}
    assert call("auth/reset-password", reset).status_code == 200
    assert call("auth/reset-password", reset).status_code == 400
    assert call("users/me", cookies=t).status_code == 401
    assert call("auth/login", data).status_code == 401


def test_manager_and_invoice():
    _, buyer = account("buyer")
    _, manager = account("manager")
    path = "orders/853933"
    current = call(path, cookies=buyer).json()
    assert current["allowed"] == []
    assert (
        call(path + "/invoice/download", cookies=buyer).content
        == call("demo/invoice/download").content
    )
    assert call("orders?q=%27", cookies=buyer).json() == []
    assert call("orders/999", cookies=buyer).status_code == 404
    assert call("orders/999/invoice/download", cookies=buyer).status_code == 404
    change = "manager/" + path + "/status"
    body = {"stage": "confirmed", "version": current["version"], "reason": "Тест подтверждения"}
    assert call(change, body, buyer, "PATCH").status_code == 403
    for field in ("payment", "total", "company"):
        assert call(change, {**body, field: "paid"}, manager, "PATCH").status_code == 422
    assert call(change, {**body, "stage": "offer_ready"}, manager, "PATCH").status_code == 409
    try:
        with ThreadPoolExecutor(2) as pool:
            codes = list(
                pool.map(lambda _: call(change, body, manager, "PATCH").status_code, range(2))
            )
        assert sorted(codes) == [200, 409]
        updated = call(path, cookies=buyer).json()
        assert updated["stage"] == "confirmed" and updated["invoice"] == current["invoice"]
        assert call("demo/order").json()["stage"] == "partial_offer_ready"
    finally:
        sql(
            "orders",
            "update orders set stage='partial_offer_ready',version=version+1 where company='training'",
        )


def test_security():
    data, check = register()
    bad = {**check, "code": "000000" if check["code"] != "000000" else "111111"}
    for _ in range(5):
        assert call("auth/verify-email", bad).status_code == 400
    assert call("auth/verify-email", check).status_code == 400
    assert call("auth/resend-code", {"email": data["email"]}).status_code == 202
    sql(
        "identity",
        "update email_verifications set expires=now()-interval '1 minute' where user_id=(select id from users where email=%s)",
        (data["email"],),
    )
    assert call("auth/verify-email", check).status_code == 400
    for _ in range(8):
        assert call("auth/login", data).status_code == 401
    assert call("auth/login", data).status_code == 429
    _, session = account(None)
    profile = call("users/me", cookies=session).json()
    for name, value in [
        ("exp", 1),
        ("iss", "other"),
        ("aud", "other"),
        ("sig", "invalid"),
        ("alg", "none"),
    ]:
        claims = {
            "iss": "gektor.identity",
            "aud": "gektor.portal",
            "iat": int(time.time()),
            "exp": int(time.time()) + 600,
            "sub": profile["id"],
            "sid": profile["sid"],
            name: value,
        }
        token = jwt.encode(
            claims,
            "" if name == "alg" else Path("secrets/private.pem").read_bytes(),
            algorithm="none" if name == "alg" else "RS256",
        )
        if name == "sig":
            token = token.rsplit(".", 1)[0] + ".invalid"
        assert call("users/me", cookies={"access": token}).status_code == 401


async def test_rollback_and_retry():
    from contextlib import asynccontextmanager

    from common.db import database, execute, one
    from common.events import enqueue, publish_once

    db = database("orders")
    async with db.begin() as conn:
        await execute(
            conn,
            "create temporary table outbox_events (like public.outbox_events including all) on commit drop",
        )

        class Unit:
            @asynccontextmanager
            async def begin(self):
                async with conn.begin_nested():
                    yield conn

        class BrokerDown:
            async def publish(self, *args, **kwargs):
                raise ConnectionError()

        with pytest.raises(RuntimeError):
            async with Unit().begin() as c:
                await enqueue(
                    c,
                    "orders.status_changed.v1",
                    company="training",
                    number="853933",
                    status="Тест",
                )
                raise RuntimeError("abort")
        assert await one(conn, "select count(*) from outbox_events") == 0
        await enqueue(conn, "orders.invoice_available.v1", company="training", number="853933")
        with pytest.raises(ConnectionError):
            await publish_once(Unit(), BrokerDown())
        assert await one(conn, "select count(*) from outbox_events") == 1
    await db.dispose()


async def test_delivery_idempotence(monkeypatch):
    from services.notifications.app import main

    sent = []

    async def unreliable(event, email, identifier):
        sent.append(identifier)
        if len(sent) == 1:
            raise httpx.ReadTimeout("test")
        return "accepted-by-test-provider"

    monkeypatch.setattr(main, "send", unreliable)
    data = {"id": str(uuid.uuid4()), "kind": "identity.password_changed.v1"}
    with pytest.raises(httpx.ReadTimeout):
        await main.deliver(data, "test@example.com")
    await main.deliver(data, "test@example.com")
    await main.deliver(data, "test@example.com")
    assert len(sent) == 2 and sent[0] == sent[1]
    assert sql(
        "notifications", "select status,attempts from deliveries where id=%s", (sent[0],)
    ) == [("accepted", 2)]
    await main.db.dispose()


def test_change_password():
    user, session = account(None)
    second = login(user)
    new = secrets.token_urlsafe(24)
    assert (
        call(
            "users/me/password", {"current": user["password"], "password": new}, session
        ).status_code
        == 200
    )
    assert call("users/me", cookies=second).status_code == 401
    assert call("users/me", cookies=session).status_code == 401
    tokens = login({**user, "password": new})
    assert call("auth/logout-all", {}, tokens).status_code == 200
    assert call("users/me", cookies=tokens).status_code == 401


def test_other_company():
    user, tokens = account(None)
    company = uuid.uuid4().hex
    sql("identity", "insert into companies values(%s,'Изолированная компания')", (company,))
    sql(
        "identity",
        "insert into company_members select id,%s,'buyer' from users where email=%s",
        (company, user["email"]),
    )
    for resource in ["", "/invoice/download", "/export"]:
        assert (
            call(
                "orders/853933" + resource + "?company=training",
                cookies=tokens,
                extra={"X-Role": "admin"},
            ).status_code
            == 404
        )
    assert call("orders", cookies=tokens).json() == []


def test_realtime_order_updates():
    _, buyer = account("buyer")
    _, manager = account("manager")

    path = "orders/853933"
    current = call(path, cookies=buyer).json()

    assert call(path + "/events").status_code == 401
    assert call("orders/999/events", cookies=buyer).status_code == 404

    try:
        with httpx.stream(
            "GET",
            "http://127.0.0.1:8112/api/v1/" + path + "/events",
            cookies=buyer,
            timeout=15,
            trust_env=False,
        ) as stream:
            assert stream.status_code == 200
            assert stream.headers["content-type"].startswith(
                "text/event-stream"
            )

            lines = stream.iter_lines()

            for line in lines:
                if line == "event: ready":
                    break
            else:
                pytest.fail("SSE ready event not received")

            response = call(
                "manager/" + path + "/status",
                {
                    "stage": "confirmed",
                    "version": current["version"],
                    "reason": "SSE integration test",
                },
                manager,
                "PATCH",
            )

            assert response.status_code == 200, response.text

            for line in lines:
                if line == "event: order_updated":
                    payload = next(lines)
                    assert payload.startswith("data: ")
                    event = json.loads(payload[6:])
                    assert event["version"] == current["version"] + 1
                    break
            else:
                pytest.fail("Order update event not received")

        assert call(path, cookies=buyer).json()["stage"] == "confirmed"

    finally:
        sql(
            "orders",
            "update orders set stage='partial_offer_ready',"
            "version=version+1 where company='training'",
        )
