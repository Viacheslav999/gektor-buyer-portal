import csv
import hashlib
from pathlib import Path

from .domain import Source

ROOT = Path(__file__).resolve().parents[3]
MATERIALS = ROOT / "materials"
DIGESTS = {
    s.split()[1].split("/")[-1]: s.split()[0]
    for s in (ROOT / "contracts/source.sha256").read_text().splitlines()
}


class LocalInvoice:
    def read(self, digest: str) -> bytes:
        data = (MATERIALS / "invoice-demo.pdf").read_bytes()
        if hashlib.sha256(data).hexdigest() != digest or digest != DIGESTS["invoice-demo.pdf"]:
            raise ValueError("checksum")
        return data


def load_source():
    for name, digest in DIGESTS.items():
        if hashlib.sha256((MATERIALS / name).read_bytes()).hexdigest() != digest:
            raise ValueError(name)
    data = Source.model_validate_json((MATERIALS / "order.json").read_bytes())
    with (MATERIALS / "positions.csv").open(encoding="utf-8-sig", newline="") as stream:
        if list(csv.DictReader(stream)) != [
            {k: "" if v is None else str(v) for k, v in i.model_dump().items()} for i in data.items
        ]:
            raise ValueError("CSV mismatch")
    return data
