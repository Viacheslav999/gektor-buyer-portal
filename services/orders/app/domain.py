from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Item(Model):
    id: int = Field(gt=0)
    clientName: str = Field(min_length=1)
    supplierName: str | None
    supplierSku: str | None
    quantity: int = Field(gt=0, le=1000000)
    unit: str = Field(min_length=1)
    unitPriceKopecks: int | None = Field(ge=0, le=10**9)
    lineTotalKopecks: int | None
    shippingEta: str | None
    status: Literal["matched", "pending", "unavailable"]

    @model_validator(mode="after")
    def check_offer(self):
        if self.status == "matched":
            if (
                not self.supplierSku
                or not self.supplierName
                or self.unitPriceKopecks is None
                or self.lineTotalKopecks != self.quantity * self.unitPriceKopecks
            ):
                raise ValueError("inconsistent offer")
        elif any(
            v is not None
            for v in [
                self.unitPriceKopecks,
                self.lineTotalKopecks,
                self.shippingEta,
                self.supplierSku,
                self.supplierName,
            ]
        ):
            raise ValueError("unexpected offer")
        return self


class Payer(Model):
    name: str
    inn: str = Field(pattern=r"^\d{10}$")
    kpp: str = Field(pattern=r"^\d{9}$")
    address: str
    email: str
    isFictional: Literal[True]
    note: str


class Invoice(Model):
    number: str = Field(pattern=r"^DEMO-\d+$")
    filename: Literal["invoice-demo.pdf"]
    url: Literal["/materials/invoice-demo.pdf"]
    isTraining: Literal[True]
    note: str


def totals(items: list[Item]):
    priced = [i for i in items if i.status == "matched"]
    return {
        "processedCount": len(priced),
        "totalCount": len(items),
        "totalKopecks": sum(i.lineTotalKopecks for i in priced if i.lineTotalKopecks is not None),
    }


class Source(Model):
    number: str = Field(pattern=r"^\d+$")
    paymentStatus: Literal["unpaid"]
    processedCount: int
    totalCount: int
    currency: Literal["RUB"]
    totalKopecks: int
    payer: Payer
    invoice: Invoice
    items: list[Item]
    processingNote: str

    @model_validator(mode="after")
    def reconcile(self):
        if (
            len({i.id for i in self.items}) != len(self.items)
            or self.invoice.number != "DEMO-" + self.number
            or any(getattr(self, k) != v for k, v in totals(self.items).items())
        ):
            raise ValueError("summary mismatch")
        return self


STAGES = {
    "received": "Заявка принята",
    "sourcing": "Подбираем товары",
    "partial_offer_ready": "Часть предложения готова",
    "offer_ready": "Предложение готово",
    "confirmed": "Подтверждена",
    "cancelled": "Отменена",
}


def transitions(stage: str, matched: int, count: int) -> list[str]:
    if stage in ("confirmed", "cancelled"):
        return []
    options = ["cancelled"]
    if stage == "received":
        options.append("sourcing")
    if stage == "sourcing" and 0 < matched < count:
        options.append("partial_offer_ready")
    if stage in ("sourcing", "partial_offer_ready") and matched == count:
        options.append("offer_ready")
    if stage in ("partial_offer_ready", "offer_ready") and matched > 0:
        options.append("confirmed")
    return options


def projection(items: list[Item], scenario: str):
    if scenario in ("received", "sourcing"):
        return [
            Item.model_validate(
                {
                    **i.model_dump(),
                    "status": "pending",
                    "supplierName": None,
                    "supplierSku": None,
                    "shippingEta": None,
                    "unitPriceKopecks": None,
                    "lineTotalKopecks": None,
                }
            )
            for i in items
        ]
    return items


def safe_cell(value):
    s = "" if value is None else str(value)
    return (
        "'" + s
        if s.lstrip().startswith(("=", "+", "-", "@")) or s.startswith(("\r", "\t", "\n"))
        else s
    )
