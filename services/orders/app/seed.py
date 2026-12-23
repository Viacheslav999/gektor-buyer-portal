import asyncio

from common.db import database, execute, one

from .storage import DIGESTS, load_source


async def seed():
    data = load_source()
    db = database("orders")
    async with db.begin() as c:
        for scope in ("public", "training"):
            oid = await one(
                c,
                "INSERT INTO orders(company,number,stage) VALUES (:s,:n,'partial_offer_ready') ON CONFLICT DO NOTHING RETURNING id",
                s=scope,
                n=data.number,
            )
            if oid is None:
                continue
            await execute(
                c,
                "insert into payer_details values (:id,cast(:v as jsonb))",
                id=oid,
                v=data.payer.model_dump_json(),
            )
            inv = await one(
                c,
                "insert into invoices(order_id,number,digest,total,payment) values(:id,:n,:d,:t,'awaiting_payment') returning id",
                id=oid,
                n=data.invoice.number,
                d=DIGESTS[data.invoice.filename],
                t=data.totalKopecks,
            )
            for i in data.items:
                await execute(
                    c,
                    "insert into order_items values (:oid,:id,:name,:q,:unit,:status)",
                    oid=oid,
                    id=i.id,
                    name=i.clientName,
                    q=i.quantity,
                    unit=i.unit,
                    status=i.status,
                )
                if i.status == "matched":
                    await execute(
                        c,
                        "insert into product_offers values (:oid,:id,:name,:sku,:p,:eta)",
                        oid=oid,
                        id=i.id,
                        name=i.supplierName,
                        sku=i.supplierSku,
                        p=i.unitPriceKopecks,
                        eta=i.shippingEta,
                    )
                    await execute(
                        c,
                        "insert into invoice_items values (:inv,:id,cast(:v as jsonb))",
                        inv=inv,
                        id=i.id,
                        v=i.model_dump_json(),
                    )
            await execute(
                c,
                "insert into order_status_history(order_id,current_stage,actor,reason) values (:id,'partial_offer_ready','import','Импорт учебной заявки')",
                id=oid,
            )
            await execute(
                c,
                "insert into payment_status_history(invoice_id,current_status,actor) values (:id,'awaiting_payment','import')",
                id=inv,
            )
    await db.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
