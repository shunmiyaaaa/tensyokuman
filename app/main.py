import hmac
from collections import OrderedDict
from hashlib import sha256
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import admin, config, personal, security

if not config.SECURE and not config.LOCAL and not config.PREVIEW:
    raise RuntimeError("HTTPS APP_ORIGIN required")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    SessionMiddleware,
    secret_key=hmac.new(config.key, b"oauth", sha256).hexdigest(),
    session_cookie="oauth",
    max_age=600,
    same_site="lax",
    https_only=config.SECURE,
)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[urlsplit(config.ORIGIN).hostname]
    + (["localhost", "127.0.0.1", "testserver"] if config.LOCAL else []),
)
windows = OrderedDict()


def blocked(request):
    login = request.url.path in ("/api/register", "/api/login", "/api/auth/google")
    heavy = request.url.path in (
        "/api/extract",
        "/api/preferences",
    ) or request.url.path.endswith("/generate")
    ip = request.client.host if request.client else "unknown"
    key = (ip, login, heavy)
    start, n = windows.pop(key, (monotonic(), 0))
    if monotonic() - start >= 60:
        start, n = monotonic(), 0
    windows[key] = (start, n + 1)
    if len(windows) > 10000:
        windows.popitem(last=False)
    return n >= (15 if login else 30 if heavy else 300)


def error(status, detail):
    return JSONResponse(
        {"detail": detail}, status_code=status, headers={"Cache-Control": "no-store"}
    )


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return error(422, "入力形式・文字数を確認してください")


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.url.path.startswith("/api/") and blocked(request):
        return error(429, "しばらく待ってからお試しください")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if (
            request.headers.get("x-tensyokuman") != "1"
            or request.headers.get("origin", config.ORIGIN) != config.ORIGIN
        ):
            return error(403, "送信元を確認してください")
        length = request.headers.get("content-length", "0")
        if (
            not length.isdigit()
            or len(length) > 8
            or int(length) > 6 * 1024 * 1024
            or "transfer-encoding" in request.headers
        ):
            return error(413, "リクエストが大きすぎます")
    try:
        response = await call_next(request)
    except Exception as e:
        print("request error", type(e).__name__, flush=True)
        return error(500, "処理に失敗しました")
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        }
    )
    if config.SECURE:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


for router in [security.router, personal.router, admin.router]:
    app.include_router(router, prefix="/api")


@app.get("/health")
def health():
    return {"ok": True}


assets = Path(__file__).resolve().parent.parent / "web/dist"
if assets.exists():
    app.mount("/", StaticFiles(directory=assets, html=True))
