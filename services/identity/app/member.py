import asyncio
import sys

from .main import Membership, db, grant


async def manage():
    data = Membership.model_validate({"email": sys.argv[1], "role": sys.argv[2]})
    async with db.begin() as c:
        await grant(c, data.email, data.role, "training", "operator")
    await db.dispose()


if __name__ == "__main__":
    asyncio.run(manage())
