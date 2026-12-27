"""Run on a disposable migrated Compose DB. Never reads or modifies existing accounts."""

from secrets import token_hex

from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import Account, Cached, Record, Revision
from app.tenant import scope

ids = []
try:
    with SessionLocal() as db:
        assert db.scalar(
            text(
                "select not rolsuper and not rolbypassrls from pg_roles where rolname=current_user"
            )
        )
        for _ in range(2):
            account = Account(identity=token_hex(32), email="synthetic@example.com")
            db.add(account)
            db.flush()
            ids.append(account.id)
        db.commit()
    for uid in ids:
        with SessionLocal() as db:
            scope(db, uid)
            db.add(Revision(user_id=uid, profile={"test": uid}))
            db.add(Cached(user_id=uid, key="test", result={"test": uid}))
            db.add(Record(user_id=uid, job_id=1, data={"test": uid}))
            db.commit()
            for model in (Revision, Cached, Record):
                assert db.scalars(select(model.user_id)).all() == [uid]
    with SessionLocal() as db:
        for model in (Revision, Cached, Record):
            assert not db.scalar(select(model.user_id))
    print("PostgreSQL: non-superuser, forced RLS, pooled connection reset OK")
finally:
    with SessionLocal() as db:
        for uid in ids:
            if account := db.get(Account, uid):
                db.delete(account)
        db.commit()
