from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app import intelligence, worker
from app.catalog import Company, Job
from app.db import Base, SessionLocal, engine, now
from app.main import app, windows
from app.models import Account, Cached, Control, Login, Record, Revision, Run, Usage


@pytest.fixture(autouse=True)
def init():
    assert engine.url.database.endswith("/tests.db")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    windows.clear()
    with SessionLocal() as db:
        db.add(Control(id=1))
        db.add(Company(id=1, name="架空", key="x"))
        db.flush()
        for i, skill in enumerate(["Python", "Ruby"], 1):
            db.add(
                Job(
                    id=i,
                    company_id=1,
                    company="架空",
                    facts=dict(
                        title=skill + "開発",
                        skills=[skill],
                        required=[skill],
                        preferred=[],
                        location="東京",
                        url="https://example.com",
                        salary_min=i * 500,
                        salary_max=i * 700,
                    ),
                )
            )
        db.commit()


def account(name="alice"):
    client = TestClient(app, headers={"X-Tensyokuman": "1"})
    data = dict(email=name + "@example.com", password="passw0rd123456")
    assert client.post("/api/register", json=data).status_code == 200
    return client


def test_tenants_and_deletion():
    a, b = account(), account("bob")
    assert (
        a.put("/api/profile", json={"summary": "秘密A", "skills": ["Python"]}).status_code
        == 200
    )
    assert (
        b.put("/api/profile", json={"summary": "秘密B", "skills": ["Ruby"]}).status_code == 200
    )
    assert a.get("/api/jobs").json()[0]["id"] == 1
    assert b.get("/api/jobs").json()[0]["id"] == 2
    assert a.get("/api/history/1").json()["summary"] == "秘密A"
    assert b.get("/api/history/1").status_code == 404
    assert b.delete("/api/history/1").status_code == 404
    assert b.patch("/api/jobs/1", json={"user_id": 1}).status_code == 422
    assert (
        a.patch(
            "/api/jobs/1",
            json={
                "status": "応募準備中",
                "notes": "秘密A",
                "documents": {"pr": "秘密A"},
            },
        ).status_code
        == 200
    )
    assert b.get("/api/jobs/1?user_id=1").json()["state"] is None
    assert "秘密A" not in b.get("/api/export").text
    assert b.get("/api/admin").status_code == 403
    assert b.post("/api/admin/sync").status_code == 403
    assert b.post("/api/jobs/1/generate", json={"kind": "pr"}).status_code == 409
    assert "Python" in a.post("/api/jobs/1/generate", json={"kind": "pr"}).json()["text"]
    assert (
        a.patch("/api/jobs/1", json={"status": "応募済み"}).json()["snapshot"]["title"]
        == "Python開発"
    )
    assert a.patch("/api/jobs/2", json={"status": "応募済み"}).status_code == 409
    assert b.patch("/api/jobs/2", json={"status": "応募済み"}).status_code == 200
    with SessionLocal() as db:
        assert "秘密" not in db.scalar(text("select profile from accounts where id=1"))
        assert "秘密" not in db.scalar(text("select data from records where user_id=1"))
    assert a.delete("/api/account").status_code == 200
    assert a.get("/api/me").status_code == 401
    assert b.get("/api/me").json()["profile"]["summary"] == "秘密B"
    with SessionLocal() as db:
        for model in (Login, Record, Revision, Cached, Usage):
            assert not db.scalar(select(model).filter_by(user_id=1))


def test_auth_csrf_expiry_and_validation():
    client = account()
    assert (
        client.put(
            "/api/profile", json={}, headers={"Origin": "https://bad.example"}
        ).status_code
        == 403
    )
    assert client.post("/api/logout", headers={"X-Tensyokuman": "0"}).status_code == 403
    assert client.post("/api/extract", files={"file": ("x.pdf", b"bad")}).status_code == 422
    assert client.post("/api/extract", data={"text": "Python の経験3年"}).json()["skills"] == [
        "Python"
    ]
    assert client.get("/api/me").json()["profile"]["skills"] == []
    assert client.post("/api/logout").status_code == 200
    assert client.get("/api/jobs").status_code == 401
    creds = {"email": "alice@example.com", "password": "passw0rd123456"}
    assert (
        client.post("/api/login", json={**creds, "password": "wrongpassword"}).status_code
        == 401
    )
    assert client.post("/api/login", json=creds).status_code == 200
    with SessionLocal() as db:
        db.scalar(select(Login)).expires = now() - timedelta(seconds=1)
        db.commit()
    assert client.get("/api/export").status_code == 401


def test_meter_cache_and_control(monkeypatch):
    a, b = account(), account("bob")
    with SessionLocal() as db:
        db.get(Account, 1).admin = True
        db.commit()
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")
    calls = []

    def fake(kind, data, model):
        calls.append(kind)
        return f"private{len(calls)}", 50, 10

    monkeypatch.setattr(intelligence, "ai_call", fake)
    config = dict(enabled=True, notice="", maintenance=False, plans={"free": 1})
    assert a.put("/api/admin", json=config).status_code == 200
    for client in [a, b]:
        client.put("/api/profile", json={"skills": ["Python"]})
        assert not client.post("/api/jobs/1/generate", json={"kind": "assessment"}).json()[
            "ai"
        ]
        client.put("/api/settings", json=dict(excluded=[], notify=True, consent=True))
    for client, expected in [(a, "private1"), (a, "private1"), (b, "private2")]:
        assert (
            client.post("/api/jobs/1/generate", json={"kind": "assessment"}).json()["text"]
            == expected
        )
        assert client.get("/api/jobs/1").json()["assessment"] == expected
    assert not a.post(
        "/api/jobs/1/generate", json={"kind": "assessment", "refresh": True}
    ).json()["ai"]
    report = a.get("/api/admin")
    assert "private" not in report.text and "bob@example" not in report.text
    assert report.json()["usage"] == 2 and report.json()["cost"] > 0
    assert (
        a.put("/api/admin/accounts/2", json={"plan": "free", "monthly_limit": 5}).status_code
        == 200
    )
    assert (
        a.put("/api/admin", json={**config, "disabled": {"free": ["assessment"]}}).status_code
        == 200
    )
    assert not b.post("/api/jobs/2/generate", json={"kind": "assessment"}).json()["ai"]
    assert a.put("/api/admin", json={**config, "disabled": {}}).status_code == 200
    a.put("/api/admin", json={**config, "enabled": False})
    assert not b.post("/api/jobs/2/generate", json={"kind": "assessment"}).json()["ai"]
    assert len(calls) == 2


def test_daily_and_recovery(monkeypatch):
    a, b = account(), account("bob")
    a.put("/api/profile", json={"skills": ["Python"]})
    b.put("/api/profile", json={"skills": ["Ruby"]})

    def broken(db):
        raise RuntimeError("not logged")

    monkeypatch.setattr(worker.catalog, "sync", broken)
    assert worker.tick() == "retry"
    with SessionLocal() as db:
        run = db.scalar(select(Run))
        assert not worker.enqueue(db) and "not logged" not in run.message
        run.due = now()
        db.commit()
    monkeypatch.setattr(worker.catalog, "sync", lambda db: dict(fetched=0, failed=0))
    assert worker.tick() == "done"
    assert not worker.tick()
    assert a.get("/api/me").json()["digest"]["jobs"] == [1]
    assert b.get("/api/me").json()["digest"]["jobs"] == [2]
    a.put("/api/settings", json=dict(excluded=["架空"], notify=True))
    assert all(r["excluded"] for r in a.get("/api/jobs").json())
    assert not any(r["excluded"] for r in b.get("/api/jobs").json())
