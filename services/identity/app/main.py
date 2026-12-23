import asyncio
import os
import secrets
from typing import Literal
from uuid import UUID

from fastapi import Depends, HTTPException, Request, Response
from redis.asyncio import Redis

from common.api import application, claims, internal
from common.db import database, execute, one, rows
from common.events import enqueue, lifecycle

from .domain import (
    Address,
    Change,
    Login,
    Reset,
    Strict,
    Verify,
    access,
    digest,
    dummy,
    encode,
    matches,
)

db = database("identity")
cache = Redis.from_url(os.environ["REDIS_URL"], socket_timeout=2, socket_connect_timeout=2)


async def cleanup():
    while True:
        async with db.begin() as c:
            for stmt in [
                "delete from sessions where expires<now()",
                "delete from email_verifications where expires<now()",
                "delete from password_resets where expires<now()",
                "delete from security_events where at<now()-interval '90 days'",
                "delete from outbox_events where expires<now()",
                "delete from users where not verified and created<now()-interval '24 hours' and not exists(select 1 from email_verifications e where e.user_id=users.id)",
            ]:
                await execute(c, stmt)
        await asyncio.sleep(600)


app = application("identity", db, lifecycle("identity", db, maintenance=cleanup))
app.state.check = cache.ping
AUTH = "/api/v1/auth/"
ME = "/api/v1/users/me"
OK = {"ok": True}


def require_mail():
    if os.getenv("ENVIRONMENT") != "test" and os.getenv("MAIL_ENABLED") != "1":
        raise HTTPException(503, "Отправка почты не настроена. Обратитесь к администратору.")


@app.get(AUTH + "options")
async def options():
    return {"mail": os.getenv("ENVIRONMENT") == "test" or os.getenv("MAIL_ENABLED") == "1"}


async def rate(req, email="", limit=8, seconds=300):
    ip = req.client.host if req.client else "unknown"
    checks = [("ip", ip, 60)]
    if email:
        checks.extend([("pair", ip + "|" + email, limit), ("address", email, limit * 4)])
    for key, value, n in checks:
        k = "rate:" + req.url.path + ":" + key + ":" + digest(value)
        async with cache.pipeline() as p:
            p.incr(k)
            p.expire(k, seconds, nx=True)
            count, _ = await p.execute()
        if count > n:
            raise HTTPException(429, "Слишком много попыток. Попробуйте позже")


async def audit(c, uid, action):
    await execute(c, "insert into security_events(user_id,action) values (:u,:a)", u=uid, a=action)


async def code_for(c, uid, email):
    code = f"{secrets.randbelow(1000000):06d}"
    await execute(
        c,
        """insert into email_verifications values (:u,:d,now()+interval '5 minutes',0)
    on conflict(user_id) do update set digest=excluded.digest,expires=excluded.expires,attempts=0""",
        u=uid,
        d=digest(email + ":" + code),
    )
    await enqueue(c, "identity.email_verification_requested.v1", 300, email=email, code=code)


@app.post(AUTH + "register", status_code=202)
async def register(req: Request, data: Login):
    require_mail()
    await rate(req, data.email, 3)
    password = await encode(data.password)
    async with db.begin() as c:
        uid = await one(
            c,
            """insert into users(email,password_hash) values(:e,:p) on conflict(email) do update set password_hash=excluded.password_hash,created=now() where not users.verified returning id""",
            e=data.email,
            p=password,
        )
        if uid:
            await code_for(c, uid, data.email)
    return OK


@app.post(AUTH + "resend-code", status_code=202)
async def resend(req: Request, data: Address):
    require_mail()
    await rate(req, data.email, 1, 60)
    async with db.begin() as c:
        uid = await one(
            c, "select id from users where email=:e and not verified for update", e=data.email
        )
        if uid:
            await code_for(c, uid, data.email)
    return OK


@app.post(AUTH + "verify-email")
async def verify(req: Request, data: Verify):
    await rate(req, data.email)
    async with db.begin() as c:
        uid = await one(
            c, "select id from users where email=:e and not verified for update", e=data.email
        )
        saved = await one(
            c,
            "update email_verifications set attempts=attempts+1 where user_id=:u and expires>now() and attempts<5 returning digest",
            u=uid,
        )
        encoded = await one(c, "select password_hash from users where id=:u", u=uid)
        correct = await matches(encoded or dummy, data.password)
        if (
            saved
            and correct
            and secrets.compare_digest(saved, digest(data.email + ":" + data.code))
        ):
            await execute(c, "update users set verified=true where id=:u", u=uid)
            await execute(c, "delete from email_verifications where user_id=:u", u=uid)
            await audit(c, uid, "verified")
            return OK
    raise HTTPException(400, "Проверьте пароль и срок действия кода")


async def issue(c, res, uid, sid):
    refresh = secrets.token_urlsafe(48)
    await execute(
        c, "insert into refresh_tokens(digest,sid) values(:d,:s)", d=digest(refresh), s=sid
    )
    res.set_cookie(
        "access",
        access(uid, sid),
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=600,
        path="/api/v1",
    )
    res.set_cookie(
        "refresh",
        refresh,
        httponly=True,
        secure=True,
        samesite="strict",
        max_age=604800,
        path="/api/v1/auth",
    )


def clear(res):
    for name, path in [("access", "/api/v1"), ("refresh", "/api/v1/auth")]:
        res.delete_cookie(name, path=path, secure=True, httponly=True)


@app.post(AUTH + "login")
async def login(req: Request, res: Response, data: Login):
    await rate(req, data.email)
    async with db.begin() as c:
        found = await rows(
            c,
            "select id,password_hash from users where email=:e and verified for share",
            e=data.email,
        )
        user = found[0] if found else None
        valid = await matches(user["password_hash"] if user else dummy, data.password)
        if valid and user:
            sid = await one(
                c, "insert into sessions(user_id) values(:u) returning id", u=user["id"]
            )
            await issue(c, res, user["id"], sid)
            await audit(c, user["id"], "login")
            return OK
        await audit(c, user["id"] if user else None, "failed_login")
    raise HTTPException(401, "Проверьте почту, пароль и подтверждение адреса")


@app.post(AUTH + "refresh")
async def refresh(req: Request, res: Response):
    await rate(req)
    key = digest(req.cookies.get("refresh", ""))
    async with db.begin() as c:
        found = await rows(
            c,
            """select r.used,s.id,s.user_id from sessions s join refresh_tokens r on s.id=r.sid
        where r.digest=:d and s.expires>now() and not s.revoked for update of s,r""",
            d=key,
        )
        if found:
            row = found[0]
            if not row["used"]:
                await execute(c, "update refresh_tokens set used=true where digest=:d", d=key)
                await issue(c, res, row["user_id"], row["id"])
                return OK
            await execute(c, "update sessions set revoked=true where id=:s", s=row["id"])
            await audit(c, row["user_id"], "replay")
    raise HTTPException(401, "Войдите повторно")


class Profile(Strict):
    id: str
    sid: str
    email: str
    role: str
    company: str | None


async def current(req: Request) -> Profile:
    data = claims(req)
    async with db.connect() as c:
        found = await rows(
            c,
            """select u.id::text as id,s.id::text as sid,u.email,coalesce(m.role,'buyer') as role,m.company
        from users u join sessions s on u.id=s.user_id left join company_members m on m.user_id=u.id
        where u.id=:u and s.id=:s and not s.revoked and s.expires>now() and u.verified""",
            u=data["sub"],
            s=data["sid"],
        )
    if not found:
        raise HTTPException(401, "Сессия завершена")
    return Profile(**found[0])


CURRENT = Depends(current)


@app.get(ME)
async def me(user: Profile = CURRENT) -> Profile:
    return user


@app.get("/internal/member", dependencies=[Depends(internal)], include_in_schema=False)
async def member(user: Profile = CURRENT) -> Profile:
    return user


@app.get(
    "/internal/recipients/{company}", dependencies=[Depends(internal)], include_in_schema=False
)
async def recipients(company: str):
    async with db.connect() as c:
        return [
            r["email"]
            for r in await rows(
                c,
                "select email from users u join company_members m on u.id=m.user_id where verified and role='buyer' and company=:s order by email",
                s=company,
            )
        ]


@app.post(AUTH + "logout")
async def logout(req: Request, res: Response):
    async with db.begin() as c:
        uid = await one(
            c,
            "update sessions set revoked=true where id=(select sid from refresh_tokens where digest=:d) returning user_id",
            d=digest(req.cookies.get("refresh", "")),
        )
        if uid:
            await audit(c, uid, "logout")
    clear(res)
    return OK


async def revoke(c, uid):
    await execute(c, "update sessions set revoked=true where user_id=:u", u=uid)
    await audit(c, uid, "revoked_all")


@app.post(AUTH + "logout-all")
async def logout_all(res: Response, user: Profile = CURRENT):
    async with db.begin() as c:
        await revoke(c, user.id)
    clear(res)
    return OK


@app.get(ME + "/sessions")
async def sessions(user: Profile = CURRENT):
    async with db.connect() as c:
        return await rows(
            c,
            "select id,created,expires from sessions where user_id=:u and not revoked and expires>now() order by created desc",
            u=user.id,
        )


@app.delete(ME + "/sessions/{sid}")
async def remove(sid: UUID, res: Response, user: Profile = CURRENT):
    async with db.begin() as c:
        if not await one(
            c,
            "update sessions set revoked=true where user_id=:u and id=:s returning id",
            u=user.id,
            s=sid,
        ):
            raise HTTPException(404, "Сессия не найдена")
        await audit(c, user.id, "revoked_session")
    if str(sid) == user.sid:
        clear(res)
    return OK


@app.post(AUTH + "forgot-password", status_code=202)
async def forgot(req: Request, data: Address):
    require_mail()
    await rate(req, data.email, 2)
    async with db.begin() as c:
        uid = await one(
            c, "select id from users where verified and email=:e for update", e=data.email
        )
        if uid:
            token = secrets.token_urlsafe(48)
            await execute(
                c,
                "insert into password_resets values(:u,:d,now()+interval '15 minutes') on conflict(user_id) do update set digest=excluded.digest,expires=excluded.expires",
                u=uid,
                d=digest(token),
            )
            await enqueue(
                c, "identity.password_reset_requested.v1", 900, email=data.email, token=token
            )
    return OK


async def replace(c, uid, password, res):
    email = await one(
        c,
        "update users set password_hash=:p where id=:u returning email",
        u=uid,
        p=await encode(password),
    )
    await execute(c, "delete from password_resets where user_id=:u", u=uid)
    await revoke(c, uid)
    await audit(c, uid, "password_changed")
    await enqueue(c, "identity.password_changed.v1", email=email)
    clear(res)


@app.post(AUTH + "reset-password")
async def reset(req: Request, res: Response, data: Reset):
    await rate(req)
    async with db.begin() as c:
        uid = await one(
            c,
            "select u.id from users u join password_resets r on r.user_id=u.id where r.digest=:d and r.expires>now() for update of u,r",
            d=digest(data.token),
        )
        if not uid:
            raise HTTPException(400, "Ссылка недействительна или устарела")
        await replace(c, uid, data.password, res)
    return OK


@app.post(ME + "/password")
async def change(req: Request, res: Response, data: Change, user: Profile = CURRENT):
    await rate(req, user.email, 5)
    async with db.begin() as c:
        encoded = await one(c, "select password_hash from users where id=:u for update", u=user.id)
        if not await matches(encoded, data.current):
            raise HTTPException(400, "Неверный текущий пароль")
        await replace(c, user.id, data.password, res)
    return OK


class Membership(Address):
    role: Literal["buyer", "manager", "admin", "remove"]


async def grant(c, email, role, company, actor):
    uid = await one(c, "select id from users where verified and email=:e for update", e=email)
    if not uid:
        raise HTTPException(404, "Подтверждённый пользователь не найден")
    old = await one(c, "select company from company_members where user_id=:u", u=uid)
    if old and old != company:
        raise HTTPException(403, "Другая компания")
    if role == "remove":
        await execute(c, "delete from company_members where user_id=:u", u=uid)
    else:
        await execute(
            c,
            "insert into company_members values(:u,:s,:r) on conflict(user_id) do update set role=excluded.role",
            u=uid,
            s=company,
            r=role,
        )
    await revoke(c, uid)
    await audit(c, uid, "role:" + role + " by " + actor)
    return OK


@app.put("/api/v1/users/membership")
async def membership(data: Membership, user: Profile = CURRENT):
    if user.role != "admin" or not user.company:
        raise HTTPException(403, "Требуется администратор")
    async with db.begin() as c:
        return await grant(c, data.email, data.role, user.company, user.id)
