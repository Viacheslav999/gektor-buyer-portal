import base64
import hashlib
import json
import os
import secrets
from pathlib import Path

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

os.umask(0o077)


def token():
    return secrets.token_hex(32)


s = Path("secrets")
s.mkdir(exist_ok=True)
env = Path(".env")
if env.exists():
    print("Existing .env preserved")
    raise SystemExit()
if any((s / name).exists() for name in ("private.pem", "public.pem", "rabbit.json")):
    raise RuntimeError("Restore the matching .env before continuing")
key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
(s / "private.pem").write_bytes(
    key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
)
(s / "public.pem").write_bytes(
    key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
)
values = {
    "POSTGRES_PASSWORD": token(),
    "REDIS_IDENTITY_PASSWORD": token(),
    "REDIS_ORDERS_PASSWORD": token(),
    "REDIS_HEALTH_PASSWORD": token(),
    "ORDERS_IDENTITY_KEY": token(),
    "NOTIFICATIONS_IDENTITY_KEY": token(),
    "HMAC_KEY": token(),
    "PUBLIC_APP_URL": "http://localhost:8080",
    "RESEND_FROM_EMAIL": "",
    "RESEND_API_KEY": "",
    "GRAFANA_PASSWORD": token(),
}
defs: dict[str, list] = {"users": [], "permissions": [], "vhosts": [{"name": "gektor"}]}
for service in ["identity", "orders", "notifications"]:
    prefix = service.upper()
    values[prefix + "_PASSWORD"] = token()
    passwd = values[prefix + "_MQ"] = token()
    if service != "notifications":
        values[prefix + "_EVENT_KEY"] = Fernet.generate_key().decode()
    salt = secrets.token_bytes(4)
    hashed = base64.b64encode(salt + hashlib.sha256(salt + passwd.encode()).digest()).decode()
    defs["users"].append(
        {
            "name": service,
            "password_hash": hashed,
            "hashing_algorithm": "rabbit_password_hashing_sha256",
            "tags": [],
        }
    )
    consumer = service == "notifications"
    defs["permissions"].append(
        {
            "user": service,
            "vhost": "gektor",
            "configure": "^(mail|mail[.]dead|events)$" if consumer else "^events$",
            "write": "^(mail|mail[.]dead|amq[.]default)$" if consumer else "^events$",
            "read": "^(events|mail|mail[.]dead)$" if consumer else "^$",
        }
    )
(s / "rabbit.json").write_text(json.dumps(defs))
env.write_text("".join(f"{k}={v}\n" for k, v in values.items()))
(s / "rabbit.json").chmod(0o644)
with env.open("a") as out:
    out.write(f"APP_UID={os.getuid() or 10001}\n")
if os.getuid() == 0:
    for name in ("public.pem", "private.pem"):
        os.chown(s / name, 10001, 10001)
