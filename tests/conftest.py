"""Force tests onto an isolated, temporary database before importing the API."""

import os
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet

_test_dir = TemporaryDirectory()
os.environ.update(
    LOCAL_AUTH="1",
    PREVIEW="0",
    APP_ORIGIN="http://localhost:3000",
    DATA_KEY=Fernet.generate_key().decode(),
    DATABASE_URL=f"sqlite:///{_test_dir.name}/tests.db",
    OPENAI_API_KEY="",
    GOOGLE_CLIENT_ID="",
)
