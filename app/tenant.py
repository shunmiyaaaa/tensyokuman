"""Bind RLS to the authenticated account for each transaction, including after commits."""

from sqlalchemy import event, text

from .db import SessionLocal


def _bind(conn, uid):
    if conn.dialect.name == "postgresql":
        conn.execute(
            text("SELECT set_config('app.user_id', :uid, true)"), dict(uid=str(uid))
        )


@event.listens_for(SessionLocal, "after_begin")
def after_begin(session, transaction, connection):
    if (uid := session.info.get("tenant")) is not None:
        _bind(connection, uid)


def scope(db, uid):
    if db.info.get("tenant", uid) != uid:
        raise RuntimeError("Cannot switch tenant in active session")
    if db.in_transaction():
        _bind(db.connection(), uid)
    db.info["tenant"] = uid
