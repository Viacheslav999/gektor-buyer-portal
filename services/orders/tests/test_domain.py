from hashlib import sha256

import pytest
from pydantic import ValidationError

from services.orders.app.domain import Item, Source, projection, safe_cell, totals, transitions
from services.orders.app.storage import DIGESTS, LocalInvoice, load_source


def test_materials():
    data = load_source()
    assert totals(data.items) == {"processedCount": 9, "totalCount": 10, "totalKopecks": 13178600}
    assert [i.lineTotalKopecks for i in data.items] == [
        1630400,
        2896000,
        492000,
        455000,
        588000,
        371000,
        152000,
        4870000,
        1724200,
        None,
    ]
    assert data.items[-1].unitPriceKopecks is None
    assert projection(data.items, "paid") == data.items
    assert totals(projection(data.items, "received"))["processedCount"] == 0
    digest = DIGESTS[data.invoice.filename]
    assert sha256(LocalInvoice().read(digest)).hexdigest() == digest
    with pytest.raises(ValueError):
        LocalInvoice().read("0" * 64)


@pytest.mark.parametrize(
    "index,field,value",
    [
        (0, "quantity", 0),
        (0, "unitPriceKopecks", 2.5),
        (1, "lineTotalKopecks", 42),
        (9, "unitPriceKopecks", 0),
        (2, "supplierSku", None),
    ],
)
def test_bad_row(index, field, value):
    raw = load_source().items[index].model_dump()
    raw[field] = value
    with pytest.raises(ValidationError):
        Item.model_validate(raw)


def test_header():
    raw = load_source().model_dump()
    raw["items"].append(raw["items"][0])
    with pytest.raises(ValidationError):
        Source.model_validate(raw)


def test_transitions():
    assert transitions("received", 0, 10) == ["cancelled", "sourcing"]
    assert "partial_offer_ready" in transitions("sourcing", 9, 10)
    assert "offer_ready" not in transitions("partial_offer_ready", 9, 10)
    assert "offer_ready" in transitions("partial_offer_ready", 10, 10)
    assert "confirmed" in transitions("partial_offer_ready", 9, 10)
    assert not transitions("confirmed", 9, 10)
    assert not transitions("cancelled", 0, 10)


@pytest.mark.parametrize("s", ["=A1", " +42", "-42", "@sum", "\t123", "\r=SUM()"])
def test_export(s):
    assert safe_cell(s).startswith("'")
    assert safe_cell(None) == ""
    assert safe_cell("DEMO-009") == "DEMO-009"
