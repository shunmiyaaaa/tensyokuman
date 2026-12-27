from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select

from . import catalog as c
from .db import get_db, now
from .models import Account, Audit, Control, Run, Usage
from .schemas import AdminBody, Plan, SourceBody, Toggle
from .security import admin, audit
from .service import month_start
from .worker import enqueue

router = APIRouter(prefix="/admin", dependencies=[Depends(admin)])


@router.get("")
def overview(user=Depends(admin), db=Depends(get_db)):
    def count(model, *filters):
        return db.scalar(select(func.count()).select_from(model).where(*filters))

    def recent(model):
        return db.scalars(select(model).order_by(model.id.desc()).limit(30))

    control = db.get(Control, 1)
    usage, cost, ms, failures = db.execute(
        select(
            func.count(),
            func.sum(Usage.cost),
            func.avg(Usage.ms),
            func.count().filter(Usage.success.is_(False)),
        ).where(Usage.at >= month_start())
    ).one()
    result = dict(
        users=count(Account),
        active=count(Account, Account.seen > now() - timedelta(days=30)),
        accounts=[
            dict(r._mapping)
            for r in db.execute(select(Account.id, Account.plan, Account.monthly_limit))
        ],
        companies=count(c.Company),
        jobs=count(c.Job, c.Job.active.is_(True)),
        closed=count(c.Job, c.Job.active.is_(False)),
        new_jobs=count(
            c.Job, c.Job.created_at > now() - timedelta(days=1), c.Job.active.is_(True)
        ),
        usage=usage,
        cost=cost or 0,
        average_ms=ms or 0,
        failures=failures,
        sources=c.sources(db),
        runs=[dict(at=r.at, status=r.status, message=r.message) for r in recent(Run)],
        audit=[dict(at=r.at, action=f"#{r.actor} {r.action}") for r in recent(Audit)],
        enabled=control.enabled,
        notice=control.notice,
        maintenance=control.maintenance,
        plans=control.plans,
        disabled=control.disabled,
    )
    audit(db, user, "admin.read")
    db.commit()
    return result


def finish(db, user, action):
    audit(db, user, action)
    db.commit()
    return {"ok": True}


@router.put("")
def configure(body: AdminBody, user=Depends(admin), db=Depends(get_db)):
    if "free" not in body.plans or db.scalar(
        select(Account.id).where(Account.plan.not_in(body.plans))
    ):
        raise HTTPException(422, "free または利用中のプランは削除できません")
    control = db.get(Control, 1)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(control, k, v)
    return finish(db, user, "admin.settings")


@router.put("/accounts/{uid}")
def assign(uid: int, body: Plan, user=Depends(admin), db=Depends(get_db)):
    if body.plan not in db.get(Control, 1).plans:
        raise HTTPException(422, "プランが存在しません")
    from sqlalchemy import update

    if not db.execute(
        update(Account).filter_by(id=uid).values(**body.model_dump())
    ).rowcount:
        raise HTTPException(404)
    return finish(db, user, f"admin.plan #{uid}")


@router.post("/sources")
def add(body: SourceBody, user=Depends(admin), db=Depends(get_db)):
    try:
        c.add_source(db, body.kind, body.slug)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return finish(db, user, "admin.source.add")


@router.patch("/sources/{item}")
def toggle(item: int, body: Toggle, user=Depends(admin), db=Depends(get_db)):
    try:
        c.toggle_source(db, item, body.enabled)
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    return finish(db, user, f"admin.source.toggle #{item}")


@router.post("/sync")
def sync(user=Depends(admin), db=Depends(get_db)):
    enqueue(db)
    return finish(db, user, "admin.sync")
