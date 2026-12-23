import os
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text


def migrate(service, revision="head"):
    if service not in ("orders", "identity", "notifications"):
        raise ValueError("unknown service")
    config = Config()
    config.set_main_option("script_location", f"services/{service}/migrations")
    engine = create_engine(os.environ[service.upper() + "_DATABASE_URL"])
    with engine.begin() as conn:
        conn.execute(text("select pg_advisory_xact_lock(853933)"))
        config.attributes["connection"] = conn
        command.upgrade(config, revision)


if __name__ == "__main__":
    migrate(*sys.argv[1:])
