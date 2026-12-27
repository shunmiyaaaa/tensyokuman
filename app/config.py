import os
from pathlib import Path

from cryptography.fernet import Fernet

LOCAL = os.getenv("LOCAL_AUTH", "0") == "1"
PREVIEW = os.getenv("PREVIEW", "0") == "1"
ORIGIN = os.getenv("APP_ORIGIN", "http://localhost:3000").rstrip("/")
SECURE = ORIGIN.startswith("https://")
GOOGLE = bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET"))
COOKIE = "__Host-tm" if SECURE else "tm"


def load_key():
    if key := os.getenv("DATA_KEY"):
        return key.encode()
    if not (LOCAL or PREVIEW):
        raise RuntimeError("DATA_KEY required")
    path = Path(".local/key")
    path.parent.mkdir(exist_ok=True, mode=0o700)
    if not path.exists():
        with os.fdopen(
            os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
        ) as f:
            f.write(Fernet.generate_key())
    return path.read_bytes()


key = load_key()
cipher = Fernet(key)
