"""Durable single-slot queue. Run independently of API processes."""

import os
import secrets
import time
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from . import catalog
from .config import PREVIEW
from .db import SessionLocal, now
from .models import Account, Audit, Cached, Control, Login, Revision, Run, Usage
from .service import ai, context, ranked
from .tenant import scope

LEASE = timedelta(minutes=15)
HOUR = int(os.getenv("SYNC_HOUR_JST", "5"))
TOP = min(10, max(0, int(os.getenv("AI_DAILY_TOP", "1"))))


def enqueue(db):
    if db.scalar(select(Run.id).filter_by(slot=1)):
        return False
    try:
        with db.begin_nested():
            db.add(Run())
        return True
    except IntegrityError:
        return False


def schedule(db):
    next_time = (now() + timedelta(hours=9)).replace(
        hour=HOUR, minute=0, second=0, microsecond=0
    ) - timedelta(hours=9)
    if next_time <= now():
        next_time += timedelta(days=1)
    if db.execute(
        update(Control)
        .where(Control.id == 1, Control.due <= now())
        .values(due=next_time)
    ).rowcount:
        enqueue(db)
    db.commit()


def cleanup(db):
    for model, days in [
        (Audit, 365),
        (Usage, 365),
    ]:
        db.execute(delete(model).where(model.at < now() - timedelta(days=days)))
    db.execute(delete(Login).where(Login.expires <= now()))
    db.execute(
        delete(Run).where(Run.slot.is_(None), Run.at < now() - timedelta(days=90))
    )
    if PREVIEW:
        db.execute(delete(Account).where(Account.seen < now() - timedelta(days=1)))
    db.commit()


def recommend(db, uid):
    scope(db, uid)
    for model, days in [
        (Cached, 30),
        (Revision, int(os.getenv("HISTORY_DAYS", "180"))),
    ]:
        db.execute(
            delete(model).where(
                model.user_id == uid, model.at < now() - timedelta(days=days)
            )
        )
    db.commit()
    user = db.get(Account, uid)
    if not user or not user.profile:
        return
    rows = [
        r
        for r in ranked(db, user)
        if not r["excluded"]
        and r["score"]
        and (not r["state"] or r["state"]["status"] == "未確認")
    ]
    if user.consent:
        for row in rows[:TOP]:
            if not row.get("assessment"):
                job = db.get(catalog.Job, row["id"])
                ai(db, user, "assessment", context(user, job.to_dict()))
    db.refresh(user)
    user.digest = (
        dict(at=now().isoformat() + "Z", jobs=[r["id"] for r in rows[:12]])
        if user.notify
        else {}
    )
    db.commit()


def tick(manual=False):
    with SessionLocal() as db:
        if manual:
            enqueue(db)
        schedule(db)
        run = db.scalar(
            select(Run).where(Run.slot == 1, Run.due <= now()).with_for_update()
        )
        if not run:
            return
        if run.attempts >= 3:
            run.status, run.slot, run.message = "failed", None, "処理期限を超過"
            db.commit()
            return
        lease = secrets.token_hex(12)
        if not db.execute(
            update(Run)
            .where(Run.id == run.id, Run.due <= now())
            .values(
                due=now() + LEASE,
                attempts=Run.attempts + 1,
                status="running",
                lease=lease,
            )
        ).rowcount:
            db.rollback()
            return
        rid = run.id
        db.commit()
        try:
            cleanup(db)
            stats = catalog.sync(db)
            ids = db.scalars(select(Account.id)).all()
            errors = 0
            for uid in ids:
                if db.scalar(select(Run.lease).filter_by(id=rid)) != lease:
                    return
                if run.due - now() < LEASE / 2:
                    run.due = now() + LEASE
                db.commit()
                try:
                    with SessionLocal() as session:
                        recommend(session, uid)
                except Exception:
                    errors += 1
            if db.scalar(select(Run.lease).filter_by(id=rid)) != lease:
                return
            run.message = f"取得 {stats['fetched']} 件・取得失敗 {stats['failed']} 件・推薦対象 {len(ids)} 人・推薦失敗 {errors} 人"
            run.status = "partial" if errors or stats["failed"] else "done"
            if run.status == "partial" and run.attempts < 3:
                retry_at = db.scalars(
                    select(catalog.Source.next_check).where(
                        catalog.Source.enabled, catalog.Source.failures > 0
                    )
                ).all()
                run.due = max([now() + timedelta(minutes=2**run.attempts), *retry_at])
                run.status = "retry"
                if run.due >= db.get(Control, 1).due:
                    run.status, run.slot = "partial", None
            else:
                run.slot = None
        except Exception as error:
            db.rollback()
            db.refresh(run)
            if run.lease != lease:
                return
            run.message = type(error).__name__
            if run.attempts >= 3:
                run.status, run.slot = "failed", None
            else:
                run.status = "retry"
                run.due = now() + timedelta(minutes=2**run.attempts)
        db.commit()
        print(run.status, run.message, flush=True)
        return run.status


if __name__ == "__main__":
    import sys

    if "--once" in sys.argv:
        sys.exit(0 if tick(True) in ("done", None) else 1)
    while True:
        tick()
        time.sleep(15)
