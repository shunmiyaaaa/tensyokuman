from datetime import timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Response, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from . import intelligence
from .catalog import Job
from .config import COOKIE, SECURE
from .db import get_db, now
from .models import Cached, Record, Revision, Usage
from .schemas import Generation, Profile, Prompt, Settings, State
from .security import audit, current, digest
from .service import ai, context, learn, public, ranked, validate

router = APIRouter()


def revision(row):
    return {"id": row.id, "at": row.at, "filename": row.filename}


def owned(db, user, model):
    return select(model).where(model.user_id == user.id)


@router.put("/profile")
def profile(body: Profile, user=Depends(current), db=Depends(get_db)):
    user.profile = body.model_dump()
    user.digest = {}
    db.add(Revision(user_id=user.id, filename="保存プロフィール", profile=user.profile))
    db.commit()
    return public(db, user)


@router.post("/extract")
def extract(
    file: UploadFile | None = None,
    text: str = Form("", max_length=60000),
    user=Depends(current),
    db=Depends(get_db),
):
    try:
        if file:
            text = intelligence.extract_file(
                file.filename or "", file.file.read(5 * 1024 * 1024 + 1)
            )
        if not text.strip():
            raise ValueError
        proposal = ai(db, user, "extract", {"text": text}) or validate(
            "extract", intelligence.extract(text)
        )
    except ValueError:
        raise HTTPException(
            422,
            "読めるテキスト、PDF、Word (.docx) を指定してください。上限5MB・6万文字です。",
        )
    db.add(
        Revision(
            user_id=user.id,
            filename=(file.filename or "書類")[:200] if file else "テキスト",
            profile=proposal,
        )
    )
    db.commit()
    return proposal


@router.get("/history")
def history(user=Depends(current), db=Depends(get_db)):
    return [
        revision(r)
        for r in db.scalars(owned(db, user, Revision).order_by(Revision.id.desc()))
    ]


@router.get("/history/{item}")
def restore(item: int, user=Depends(current), db=Depends(get_db)):
    row = db.scalar(owned(db, user, Revision).filter_by(id=item))
    if not row:
        raise HTTPException(404)
    return row.profile


@router.delete("/history/{item}")
def forget(item: int, user=Depends(current), db=Depends(get_db)):
    result = db.execute(delete(Revision).filter_by(user_id=user.id, id=item))
    if not result.rowcount:
        raise HTTPException(404)
    db.commit()
    return {"ok": True}


@router.post("/preferences")
def preferences(body: Prompt, user=Depends(current), db=Depends(get_db)):
    proposal = ai(db, user, "preferences", body.model_dump())
    return (
        proposal
        if proposal is not None
        else validate("preferences", intelligence.parse_preferences(body.text))
    )


@router.put("/settings")
def settings(body: Settings, user=Depends(current), db=Depends(get_db)):
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(user, k, v)
    if body.consent is False:
        db.execute(delete(Cached).filter_by(user_id=user.id))
    user.digest = {}
    db.commit()
    return public(db, user)


@router.post("/reset")
def reset(user=Depends(current), db=Depends(get_db)):
    user.learned = {}
    user.digest = {}
    db.commit()
    return public(db, user)


@router.get("/jobs")
def jobs(user=Depends(current), db=Depends(get_db)):
    return ranked(db, user)


@router.get("/jobs/{item}")
def detail(item: int, user=Depends(current), db=Depends(get_db)):
    rows = ranked(db, user, item)
    if not rows:
        raise HTTPException(404)
    return rows[0]


@router.patch("/jobs/{item}")
def record(item: int, body: State, user=Depends(current), db=Depends(get_db)):
    job = db.get(Job, item)
    if not job:
        raise HTTPException(404)
    row = db.get(Record, (user.id, item), with_for_update=True)
    if row is None:
        row = Record(
            user_id=user.id,
            job_id=item,
            data=dict(**State().model_dump(), snapshot=None),
        )
        db.add(row)
    data = {**row.data, **body.model_dump(exclude_unset=True)}
    status = data["status"]
    if (
        status not in {"未確認", "興味あり", "興味なし", "保留", "応募準備中"}
        and not data["snapshot"]
    ):
        if not job.active:
            raise HTTPException(409, "掲載が終了しています")
        row.company_key = digest(job.company.casefold().strip())
        data["snapshot"] = job.to_dict()
        data["applied"] = (
            data["applied"] or (now() + timedelta(hours=9)).date().isoformat()
        )
    learn(user, job, row.data["status"], status)
    row.data = data
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(
            409, "同じ企業への応募が既に登録されています。応募管理をご確認ください。"
        )
    return data


@router.post("/jobs/{item}/generate")
def generate(item: int, body: Generation, user=Depends(current), db=Depends(get_db)):
    job = db.get(Job, item)
    if not job:
        raise HTTPException(404)
    state = db.get(Record, (user.id, item))
    if body.kind != "assessment" and (
        not state or state.data["status"] in {"未確認", "興味なし", "保留"}
    ):
        raise HTTPException(409, "興味あり、または応募準備に登録してください")
    data = context(user, job.to_dict())
    if body.kind == "research":
        data["job"]["checked_at"] = job.to_dict()["checked_at"]
    if body.kind == "assessment" and (
        job.company in user.excluded or intelligence.match(**data)["excluded"]
    ):
        raise HTTPException(409, "除外条件を確認してください")
    output = ai(db, user, body.kind, data, body.refresh)
    return {
        "text": output or intelligence.generate(body.kind, user.profile, job.to_dict()),
        "ai": bool(output),
    }


@router.get("/export")
def export(user=Depends(current), db=Depends(get_db)):
    payload = {
        "account": public(db, user),
        "records": [
            dict(job_id=r.job_id, **r.data) for r in db.scalars(owned(db, user, Record))
        ],
        "revisions": [
            dict(**revision(r), profile=r.profile)
            for r in db.scalars(owned(db, user, Revision))
        ],
        "usage": [
            dict(
                at=r.at,
                model=r.model,
                kind=r.kind,
                cost=r.cost,
                tokens=r.tokens,
                success=r.success,
            )
            for r in db.scalars(owned(db, user, Usage))
        ],
        "generated": [
            dict(at=r.at, result=r.result) for r in db.scalars(owned(db, user, Cached))
        ],
    }
    audit(db, user, "export")
    db.commit()
    return JSONResponse(
        jsonable_encoder(payload),
        headers={"Content-Disposition": 'attachment; filename="tensyokuman.json"'},
    )


@router.delete("/account")
def remove(response: Response, user=Depends(current), db=Depends(get_db)):
    audit(db, user, "delete")
    db.delete(user)
    db.commit()
    response.delete_cookie(COOKIE, secure=SECURE, httponly=True)
    return {"ok": True}
