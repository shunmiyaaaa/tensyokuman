"""Owner-only synthetic demo, always separate from the configured application DB."""
import os
import re

host = os.environ["CODEX_PREVIEW_HOST"]
if not re.fullmatch(r"[a-z0-9.-]+", host):
    raise RuntimeError("Missing preview hostname")
os.environ.update(
    PREVIEW="1",
    LOCAL_AUTH="0",
    APP_ORIGIN="https://"+host,
    DATABASE_URL="sqlite:///demo.db",
    GOOGLE_CLIENT_ID="",
    GOOGLE_CLIENT_SECRET="",
    OPENAI_API_KEY="",
)
from .main import app  # noqa: E402,F401
