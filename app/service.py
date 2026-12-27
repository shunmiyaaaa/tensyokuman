"""Tenant-scoped matching and metered AI. No HTTP request supplies an account ID."""

import json
import os
from datetime import timedelta
from time import monotonic

from pydantic import TypeAdapter
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from . import intelligence
from .catalog import Job
from .config import PREVIEW
from .db import now
from .models import Account, Cached, Control, Record, Usage
from .schemas import Preference, Profile
from .security import digest


def month_start():
    return (now() + timedelta(hours=9)).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    ) - timedelta(hours=9)


def limit(user, control):
    return (
        user.monthly_limit
        if user.monthly_limit is not None
        else control.plans.get(user.plan, 0)
    )


def count_calls(db, user):
    return db.scalar(
        select(func.count())
        .select_from(Usage)
        .filter_by(user_id=user.id)
        .where(Usage.at >= month_start())
    )


def available(control):
    return not PREVIEW and control.enabled and bool(os.getenv("OPENAI_API_KEY"))


def public(db, user):
    control = db.get(Control, 1)
    return dict(
        id=user.id,
        email=user.email,
        admin=user.admin,
        plan=user.plan,
        profile=Profile(**user.profile),
        notify=user.notify,
        excluded=user.excluded,
        consent=user.consent,
        learned=user.learned,
        usage=count_calls(db, user),
        limit=limit(user, control),
        ai=available(control),
        disabled=control.disabled.get(user.plan, []),
        notice=control.notice,
        digest=user.digest,
    )


def model_for(kind):
    return os.getenv("MODEL_" + kind.upper(), os.getenv("OPENAI_MODEL", "gpt-4.1-mini"))


def fingerprint(kind, data):
    return digest(
        json.dumps([1, kind, model_for(kind), data], sort_keys=True, ensure_ascii=False)
    )


def context(user, job):
    return dict(
        profile=user.profile,
        job={
            k: v
            for k, v in job.items()
            if k not in ("checked_at", "created_at", "active", "sources")
        },
    )


def validate(kind, value):
    if kind == "extract":
        return Profile.model_validate(value).model_dump()
    if kind == "preferences":
        return [
            p.model_dump()
            for p in TypeAdapter(list[Preference]).validate_python(value)[:60]
        ]
    if not isinstance(value, str) or not value.strip() or len(value) > 20000:
        raise ValueError
    return value


def ai(db, user, kind, data, refresh=False):
    """Reserve a call before external I/O. Failed and interrupted calls count."""
    feature = "documents" if kind in {"pr", "message", "resume", "motivation"} else kind
    control = db.get(Control, 1)
    if (
        not user.consent
        or not available(control)
        or feature in control.disabled.get(user.plan, [])
    ):
        return None
    key = fingerprint(kind, data)
    if not refresh and (entry := db.get(Cached, (user.id, key))):
        return entry.result
    # Serialize the short quota check even on SQLite. Never hold a lock during HTTP.
    db.execute(update(Control).where(Control.id == 1).values(enabled=Control.enabled))
    control = db.get(Control, 1, populate_existing=True)
    db.refresh(user)
    if (
        not available(control)
        or feature in control.disabled.get(user.plan, [])
        or not user.consent
        or count_calls(db, user) >= limit(user, control)
        or (data.get("profile") is not None and data["profile"] != user.profile)
    ):
        db.commit()
        return None
    model = model_for(kind)
    call = Usage(user_id=user.id, model=model, kind=kind)
    db.add(call)
    db.commit()
    start = monotonic()
    result = None
    try:
        raw, nin, nout = intelligence.ai_call(kind, data, model)
        call.tokens = nin + nout
        call.cost = (
            nin * float(os.getenv("INPUT_USD_M", "0.4"))
            + nout * float(os.getenv("OUTPUT_USD_M", "1.6"))
        ) / 1e6
        result = validate(kind, raw)
        call.success = True
        if db.scalar(
            select(Account.consent).where(Account.id == user.id).with_for_update()
        ):
            db.merge(Cached(user_id=user.id, key=key, result=result, at=now()))
    except Exception:
        # Upstream errors can contain source text, never log the exception.
        call.success = False
    call.ms = int(1000 * (monotonic() - start))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
    return result


def ranked(db, user, one=None):
    query = select(Record).filter_by(user_id=user.id)
    if one is not None:
        query = query.filter_by(job_id=one)
    states = {r.job_id: r.data for r in db.scalars(query)}
    jobs = (
        select(Job).where(Job.id == one)
        if one is not None
        else select(Job).where(Job.active.is_(True) | Job.id.in_(states))
    )
    cache = {}
    if user.consent and "assessment" not in db.get(Control, 1).disabled.get(
        user.plan, []
    ):
        needed = (
            select(Cached)
            .filter_by(user_id=user.id)
            .order_by(Cached.at.desc())
            .limit(200)
        )
        cache = {c.key: c.result for c in db.scalars(needed)}
    rows = []
    for job in db.scalars(jobs):
        row = job.to_dict()
        if cache:
            assessment = cache.get(fingerprint("assessment", context(user, row)))
            if assessment:
                row["assessment"] = assessment
        row.update(intelligence.match(user.profile, row))
        row["state"] = states.get(job.id)
        if job.company in user.excluded or not job.active:
            row["excluded"] = True
        bias = sum(user.learned.get(s, 0) for s in row["skills"])
        if bias and row["score"]:
            delta = max(-5, min(5, bias))
            row["score"] = min(100, max(0, row["score"] + delta))
            row["reasons" if delta > 0 else "concerns"].append(
                f"仕分け履歴による補正 {delta:+d}点"
            )
        rows.append(row)
    return sorted(rows, key=lambda r: (r["excluded"], -r["score"], -r["id"]))


def learn(user, job, old, new):
    weights = {
        "興味あり": 1,
        "興味なし": -1,
        "応募準備中": 1,
        "応募済み": 2,
        "辞退": -1,
        "内定": 2,
    }
    change = weights.get(new, 0) - weights.get(old, 0)
    if change:
        learned = dict(user.learned)
        for skill in job.to_dict()["skills"]:
            learned[skill] = max(-5, min(5, learned.get(skill, 0) + change))
        user.learned = {s: n for s, n in list(learned.items())[-200:] if n}
