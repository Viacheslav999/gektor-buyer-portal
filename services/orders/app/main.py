import asyncio
import csv
import io
import json
import os
from datetime import datetime
from typing import Literal

import httpx
from fastapi import Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from redis.exceptions import RedisError

from common.api import application, claims, correlation
from common.db import database, execute, rows
from common.events import enqueue, lifecycle

from .domain import STAGES, Item, Model, Payer, projection, safe_cell, totals, transitions
from .realtime import channel, publish, redis
from .storage import LocalInvoice

db = database("orders")


async def warm_cache():
    while True:
        for scenario in ("actual", "received", "sourcing", "confirmed", "paid"):
            await demo(scenario)
        await asyncio.sleep(45)


app = application(
    "orders",
    db,
    lifecycle("orders", db, maintenance=warm_cache),
)
API = "/api/v1"
Scenario = Literal["actual", "received", "sourcing", "confirmed", "paid"]


class History(BaseModel):
    previous: str | None
    current_stage: str
    actor: str
    at: datetime
    reason: str


class Bill(Model):
    id: int
    number: str
    total: int
    payment: str


class Detail(Model):
    number: str
    version: int
    payer: Payer
    stage: str
    items: list[Item]
    totalCount: int
    processedCount: int
    totalKopecks: int
    invoice: Bill | None
    allowed: list[str]
    history: list[History]


class Change(Model):
    stage: Literal["sourcing", "partial_offer_ready", "offer_ready", "confirmed", "cancelled"]
    version: int = Field(gt=0)
    reason: str = Field(min_length=3, max_length=300, pattern=r"\S")


class Summary(Model):
    number: str
    stage: str
    version: int


async def member(request: Request):
    ctl = claims(request)
    try:
        async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
            response = await client.get(
                os.environ["IDENTITY_URL"] + "/internal/member",
                headers={
                    "X-Service": os.environ["ORDERS_IDENTITY_KEY"],
                    "X-Correlation-ID": str(correlation.get()),
                },
                cookies={"access": request.cookies["access"]},
            )
    except httpx.HTTPError:
        raise HTTPException(503, "Сервис доступа недоступен") from None
    if response.status_code != 200:
        raise HTTPException(
            401 if response.status_code == 401 else 503, "Не удалось проверить доступ"
        )
    data = response.json()
    if data["id"] != ctl["sub"] or data["company"] in ("public", None):
        raise HTTPException(403, "Нет доступа к компании")
    return data


async def read(c, scope, number, scenario="actual", manage=False):
    found = await rows(
        c,
        """select o.id,o.number,o.stage,o.version,p.details,i.id as invoice,i.number as bill,i.total,i.payment
    from orders o join payer_details p on p.order_id=o.id left join invoices i on i.order_id=o.id
    where o.company=:s and o.number=:n for share of o""",
        s=scope,
        n=number,
    )
    if not found:
        raise HTTPException(404, "Заявка не найдена")
    row = found[0]
    raw = await rows(
        c,
        """select a.id,a.client_name as "clientName",a.quantity,a.unit,a.status,
    b.supplier_name as "supplierName",b.sku as "supplierSku",b.price as "unitPriceKopecks",
    a.quantity*b.price as "lineTotalKopecks",b.eta as "shippingEta"
    from order_items a left join product_offers b on a.order_id=b.order_id and a.id=b.item_id
    where a.order_id=:oid order by a.id""",
        oid=row["id"],
    )
    items = projection([Item(**x) for x in raw], scenario)
    counts = totals(items)
    actual = scenario in ("actual", "paid")
    stage = row["stage"] if actual else scenario
    invoice = None
    if row["invoice"] and scenario not in ("received", "sourcing"):
        invoice = Bill(
            id=row["invoice"],
            number=row["bill"],
            total=row["total"],
            payment="paid" if scenario == "paid" else row["payment"],
        )
    history = (
        await rows(
            c,
            "select previous,current_stage,at,actor,reason from order_status_history where order_id=:oid order by id",
            oid=row["id"],
        )
        if scope != "public"
        else []
    )
    return Detail(
        number=number,
        stage=stage,
        payer=row["details"],
        version=row["version"],
        invoice=invoice,
        items=items,
        history=[History(**h) for h in history],
        allowed=transitions(stage, counts["processedCount"], len(items)) if manage else [],
        **counts,
    )


@app.get(API + "/demo/order")
async def demo(scenario: Scenario = "actual") -> Detail:
    cache_key = f"gektor:orders:demo:v1:{scenario}"

    try:
        cached = await redis.get(cache_key)
        if cached:
            return Detail.model_validate_json(cached)
    except (RedisError, ValueError):
        pass

    async with db.begin() as c:
        result = await read(c, "public", "853933", scenario)

    try:
        await redis.set(
            cache_key,
            result.model_dump_json(),
            ex=120,
        )
    except RedisError:
        pass

    return result


MEMBER = Depends(member)


@app.get(API + "/orders")
async def orders(
    user=MEMBER,
    page: int = Query(1, ge=1, le=10000),
    q: str = Query("", max_length=64),
    sort: Literal["asc", "desc"] = "desc",
) -> list[Summary]:
    async with db.connect() as c:
        sql = """select number,stage,version from orders where company=:s and strpos(number,:q)>0
        order by case when :sort='asc' then number end asc,number desc limit 20 offset :offset"""
        return [
            Summary(**x)
            for x in await rows(c, sql, s=user["company"], q=q, sort=sort, offset=(page - 1) * 20)
        ]


@app.get(API + "/orders/{number}")
async def detail(number: str, user=MEMBER) -> Detail:
    async with db.begin() as c:
        return await read(c, user["company"], number, manage=user["role"] in ("manager", "admin"))


@app.get(API + "/orders/{number}/events")
async def order_events(number: str, request: Request, user=MEMBER):
    async def version():
        async with db.connect() as c:
            found = await rows(
                c,
                "select version from orders where company=:s and number=:n",
                s=user["company"],
                n=number,
            )
        return found[0]["version"] if found else None

    initial = await version()
    if initial is None:
        raise HTTPException(404, "Заявка не найдена")

    async def stream():
        previous = initial
        subscription = redis.pubsub()
        connected = False

        try:
            yield "retry: 3000\nevent: ready\ndata: {}\n\n"

            for tick in range(60):
                if await request.is_disconnected():
                    return

                try:
                    current_user = await member(request)
                    if current_user != user:
                        return
                except HTTPException:
                    return

                try:
                    if not connected:
                        await subscription.subscribe(channel(user["company"], number))
                        connected = True

                    await subscription.get_message(
                        ignore_subscribe_messages=True,
                        timeout=5.0,
                    )
                except RedisError:
                    await subscription.aclose()
                    subscription = redis.pubsub()
                    connected = False
                    await asyncio.sleep(5)

                current = await version()
                if current is None:
                    return

                if current != previous:
                    previous = current
                    payload = json.dumps({"version": current})
                    yield f"event: order_updated\ndata: {payload}\n\n"
                else:
                    yield ": heartbeat\n\n"
        finally:
            await subscription.aclose()

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "X-Accel-Buffering": "no",
            "Cache-Control": "no-cache, no-store",
        },
    )


def export_csv(order: Detail):
    out = io.StringIO()
    writer = csv.writer(out, quoting=csv.QUOTE_ALL)
    writer.writerow(Item.model_fields.keys())
    for item in order.items:
        writer.writerow([safe_cell(v) for v in item.model_dump().values()])
    return Response(
        out.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="order-{order.number}.csv"'},
    )


@app.get(API + "/demo/export")
async def demo_csv(scenario: Scenario = "actual"):
    return export_csv(await demo(scenario))


@app.get(API + "/orders/{number}/export")
async def private_csv(number: str, user=MEMBER):
    return export_csv(await detail(number, user))


async def download(scope, number):
    async with db.connect() as c:
        records = await rows(
            c,
            "select i.number,i.digest from invoices i join orders o on o.id=i.order_id where o.company=:s and o.number=:n",
            s=scope,
            n=number,
        )
    if not records or records[0]["number"] != "DEMO-853933":
        raise HTTPException(404, "Счёт не найден")
    try:
        data = LocalInvoice().read(records[0]["digest"])
    except (OSError, ValueError):
        raise HTTPException(503, "Файл временно недоступен") from None
    return Response(
        data,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="invoice-demo.pdf"'},
    )


@app.get(API + "/demo/invoice/download")
async def demo_pdf():
    return await download("public", "853933")


@app.get(API + "/orders/{number}/invoice/download")
async def private_pdf(number: str, user=MEMBER):
    return await download(user["company"], number)


@app.patch(API + "/manager/orders/{number}/status")
async def change(number: str, body: Change, user=MEMBER) -> Detail:
    if user["role"] not in ("manager", "admin"):
        raise HTTPException(403, "Требуется роль менеджера")
    async with db.begin() as c:
        found = await rows(
            c,
            "select id,stage,version from orders where company=:s and number=:n for update",
            s=user["company"],
            n=number,
        )
        if not found:
            raise HTTPException(404, "Заявка не найдена")
        row = found[0]
        if body.version != row["version"]:
            raise HTTPException(409, "Заявка уже изменена. Обновите страницу")
        current = await read(c, user["company"], number, manage=True)
        if body.stage not in current.allowed:
            raise HTTPException(409, "Переход недоступен")
        await execute(
            c,
            "update orders set stage=:stage,version=version+1 where id=:id",
            stage=body.stage,
            id=row["id"],
        )
        await execute(
            c,
            "insert into order_status_history(order_id,previous,current_stage,actor,reason) values (:id,:prev,:stage,:actor,:reason)",
            id=row["id"],
            prev=row["stage"],
            stage=body.stage,
            actor=user["id"],
            reason=body.reason,
        )
        await execute(
            c,
            "insert into audit_logs(order_id,actor,action) values (:id,:actor,:action)",
            id=row["id"],
            actor=user["id"],
            action=body.stage,
        )
        await enqueue(
            c,
            "orders.status_changed.v1",
            company=user["company"],
            number=number,
            status=STAGES[body.stage],
        )
        result = await read(c, user["company"], number, manage=True)

    await publish(user["company"], number, result.version)
    return result


@app.post(API + "/manager/orders/{number}/notify-invoice", status_code=202)
async def notify_invoice(number: str, user=MEMBER):
    if user["role"] not in ("manager", "admin"):
        raise HTTPException(403, "Требуется роль менеджера")
    async with db.begin() as c:
        found = await rows(
            c,
            """select o.id from orders o join invoices i on i.order_id=o.id
        where o.number=:n and o.company=:s and o.stage!='cancelled' and i.payment='awaiting_payment' for update of o""",
            n=number,
            s=user["company"],
        )
        if not found:
            raise HTTPException(404, "Счёт недоступен")
        oid = found[0]["id"]
        if not await rows(
            c, "select id from audit_logs where order_id=:id and action='invoice_notice'", id=oid
        ):
            await execute(
                c,
                "insert into audit_logs(order_id,actor,action) values (:id,:actor,'invoice_notice')",
                id=oid,
                actor=user["id"],
            )
            await enqueue(c, "orders.invoice_available.v1", company=user["company"], number=number)
    return {"queued": True}
