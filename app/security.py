import hmac
import os
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from . import config as cfg
from .db import get_db, now
from .models import Account, Audit, Control, Login
from .schemas import Credentials, Profile
from .tenant import scope

router = APIRouter()
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe(32))
oauth = OAuth()
if cfg.GOOGLE:
    oauth.register(
        "google",
        client_id=os.environ["GOOGLE_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email", "code_challenge_method": "S256"},
    )


def digest(value):
    return hmac.digest(cfg.key, value.encode(), "sha256").hex()


def audit(db, user, action):
    db.add(Audit(actor=user.id, action=action))


def issue(db, user, response, request):
    token = secrets.token_urlsafe(32)
    db.flush()
    db.execute(
        delete(Login).where(Login.token == digest(request.cookies.get(cfg.COOKIE, "")))
    )
    db.add(
        Login(token=digest(token), user_id=user.id, expires=now() + timedelta(days=7))
    )
    user.seen = now()
    audit(db, user, "login")
    db.commit()
    response.set_cookie(
        cfg.COOKIE,
        token,
        httponly=True,
        secure=cfg.SECURE,
        samesite="lax",
        max_age=604800,
    )


def current(request: Request, db=Depends(get_db)):
    user = db.scalar(
        select(Account)
        .join(Login)
        .where(
            Login.token == digest(request.cookies.get(cfg.COOKIE, "")),
            Login.expires > now(),
        )
    )
    if not user:
        raise HTTPException(401, "ログインしてください")
    scope(db, user.id)
    if not user.admin and db.get(Control, 1).maintenance:
        raise HTTPException(503, "メンテナンス中です")
    if user.seen < now() - timedelta(hours=1):
        user.seen = now()
        db.commit()
    return user


def admin(user=Depends(current)):
    if not user.admin or cfg.PREVIEW:
        raise HTTPException(403, "管理者専用です")
    return user


@router.get("/config")
def config():
    return {
        "google": cfg.GOOGLE and not cfg.PREVIEW,
        "local": cfg.LOCAL and not cfg.PREVIEW,
        "preview": cfg.PREVIEW,
    }


def preview(db, response, request):
    if request.headers.get("x-tensyokuman") != "1":
        raise HTTPException(401)
    user = Account(
        email="demo@example.com",
        identity=secrets.token_hex(32),
        profile=Profile(
            summary="クラウド基盤とデータ処理の設計・開発を担当。Pythonでサービスの運用を自動化。",
            skills=[
                "Python",
                "Go",
                "AWS",
                "Kubernetes",
                "Docker",
                "SQL",
                "Terraform",
                "Linux",
                "GCP",
            ],
            years=6,
            details={"経験職種": "インフラエンジニア、バックエンドエンジニア"},
            preferences=[
                dict(key="雇用形態", value="インターン", priority="除外"),
                dict(
                    key="希望職種",
                    value="インフラエンジニア、バックエンドエンジニア",
                    priority="かなり重視",
                ),
                dict(key="勤務地", value="東京", priority="重視"),
                dict(key="希望技術", value="Python", priority="できれば"),
            ],
        ).model_dump(),
    )
    db.add(user)
    issue(db, user, response, request)
    return user


@router.get("/me")
def me(request: Request, response: Response, db=Depends(get_db)):
    from .service import public

    try:
        user = current(request, db)
    except HTTPException as e:
        if not cfg.PREVIEW or e.status_code != 401:
            raise
        user = preview(db, response, request)
    return public(db, user)


@router.post("/register")
@router.post("/login")
def local(body: Credentials, request: Request, response: Response, db=Depends(get_db)):
    from .service import public

    if not cfg.LOCAL or cfg.PREVIEW:
        raise HTTPException(404)
    email = body.email.lower()
    identity = digest("local:" + email)
    if request.url.path.endswith("/register"):
        user = Account(
            identity=identity, email=email, password=hasher.hash(body.password)
        )
        db.add(user)
    else:
        user = db.scalar(select(Account).filter_by(identity=identity))
        try:
            hasher.verify(user.password if user else dummy, body.password)
        except VerifyMismatchError:
            raise HTTPException(401, "メールアドレスまたはパスワードが違います")
        if not user:
            raise HTTPException(401)
    try:
        issue(db, user, response, request)
    except IntegrityError:
        raise HTTPException(409, "アカウントを作成できませんでした")
    return public(db, user)


@router.get("/auth/google")
async def google(request: Request):
    if not cfg.GOOGLE or cfg.PREVIEW:
        raise HTTPException(404)
    return await oauth.google.authorize_redirect(
        request, cfg.ORIGIN + "/api/auth/callback"
    )


@router.get("/auth/callback")
async def callback(request: Request, db=Depends(get_db)):
    if not cfg.GOOGLE or cfg.PREVIEW:
        raise HTTPException(404)
    try:
        token = await oauth.google.authorize_access_token(request)
        info = token["userinfo"]
        if info.get("email_verified") is not True or not info["email"]:
            raise ValueError
        identity = digest("google:" + info["sub"])
    except Exception:
        raise HTTPException(401, "Google認証を完了できませんでした")
    user = db.scalar(select(Account).filter_by(identity=identity))
    if user is None:
        user = Account(identity=identity, email=info["email"])
        db.add(user)
    response = RedirectResponse("/", 303)
    issue(db, user, response, request)
    return response


@router.post("/logout")
def logout(request: Request, response: Response, db=Depends(get_db)):
    db.execute(
        delete(Login).where(Login.token == digest(request.cookies.get(cfg.COOKIE, "")))
    )
    db.commit()
    response.delete_cookie(cfg.COOKIE, secure=cfg.SECURE, httponly=True)
    return {"ok": True}
