"""Test process only. Does not ship in service images."""

import json
import os
from pathlib import Path

import uvicorn

from services.notifications.app import main
from services.notifications.app.mail import template


async def capture(event, email, identifier):
    if not email.endswith("@example.com"):
        raise ValueError("reserved test addresses only")
    path = Path(os.environ["TEST_MAILBOX"])
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    (path / identifier).write_text(json.dumps({"email": email, **template(event)}))
    return "test-" + identifier


if __name__ == "__main__":
    if os.environ.get("ENVIRONMENT") != "test" or os.getenv("RESEND_API_KEY"):
        raise RuntimeError("test only")
    main.send = capture
    uvicorn.run(main.app, host="127.0.0.1", port=8113, access_log=False)
