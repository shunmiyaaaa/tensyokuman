import json

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
)

from .config import cipher
from .db import Base, now


class Private(TypeDecorator):
    """Authenticated encryption of private JSON, including generated documents."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return cipher.encrypt(json.dumps(value, ensure_ascii=False).encode()).decode()

    def process_result_value(self, value, dialect):
        if value is not None:
            return json.loads(cipher.decrypt(value.encode()))


def owner(**kwargs):
    return Column(
        Integer, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, **kwargs
    )


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = {"sqlite_autoincrement": True}
    id = Column(Integer, primary_key=True)
    identity = Column(String(64), nullable=False, unique=True)
    email = Column(Private, nullable=False)
    password = Column(Text)
    admin = Column(Boolean, default=False, nullable=False)
    seen = Column(DateTime, default=now)
    plan = Column(String(32), default="free")
    profile = Column(Private, default=dict)
    excluded = Column(Private, default=list)
    learned = Column(Private, default=dict)
    consent = Column(Boolean, default=False)
    notify = Column(Boolean, default=True)
    digest = Column(Private, default=dict)
    monthly_limit = Column(Integer)


class Login(Base):
    __tablename__ = "logins"
    token = Column(String(64), primary_key=True)
    user_id = owner(index=True)
    expires = Column(DateTime, nullable=False)


class Record(Base):
    __tablename__ = "records"
    user_id = owner(primary_key=True)
    job_id = Column(Integer, primary_key=True)
    data = Column(Private, nullable=False)
    company_key = Column(String(64))
    __table_args__ = (Index("one_application", "user_id", "company_key", unique=True),)


class Revision(Base):
    __tablename__ = "revisions"
    id = Column(Integer, primary_key=True)
    user_id = owner(index=True)
    filename = Column(Private)
    profile = Column(Private)
    at = Column(DateTime, default=now)


class Usage(Base):
    __tablename__ = "ai_usage"
    id = Column(Integer, primary_key=True)
    user_id = owner(index=True)
    at = Column(DateTime, default=now, index=True)
    model = Column(String(100))
    kind = Column(String(32))
    tokens = Column(Integer, default=0)
    cost = Column(Float, default=0)
    ms = Column(Integer)
    success = Column(Boolean, default=False)


class Cached(Base):
    __tablename__ = "ai_cache"
    user_id = owner(primary_key=True)
    key = Column(String(64), primary_key=True)
    at = Column(DateTime, default=now)
    result = Column(Private)


class Control(Base):
    __tablename__ = "controls"
    id = Column(Integer, primary_key=True)
    enabled = Column(Boolean, default=False)
    disabled = Column(JSON, default=dict, nullable=False)
    plans = Column(JSON, default=lambda: {"free": 20, "plus": 150})
    notice = Column(Text, default="")
    maintenance = Column(Boolean, default=False)
    due = Column(DateTime, default=now)


class Audit(Base):
    __tablename__ = "audit"
    id = Column(Integer, primary_key=True)
    actor = Column(Integer)
    action = Column(String(128))
    at = Column(DateTime, default=now)


class Run(Base):
    __tablename__ = "runs"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=now)
    status = Column(String(32), default="queued")
    message = Column(String(200), default="")
    attempts = Column(Integer, default=0)
    lease = Column(String(24))
    due = Column(DateTime, default=now)
    slot = Column(Integer, unique=True, default=1)
