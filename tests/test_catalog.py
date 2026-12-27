"""No access to live employers required. Use only synthetic postings and isolated databases."""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import catalog, lever
from app.catalog import Company, Job, JobChange, Listing, Source, add_source, sync
from app.db import Base, now


@pytest.fixture
def db(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(catalog.time, "sleep", lambda *_: None)
    with Session(engine, expire_on_commit=False) as session:
        add_source(session, "lever", "sample")
        session.commit()
        yield session


def posting(slug="sample", title="Backend"):
    external_id = "d2135b4d-ea1f-4b94-881f-2d30ce1f1f55"
    return {
        "id": external_id,
        "hostedUrl": f"https://jobs.lever.co/{slug}/{external_id}",
        "text": title,
        "country": "JP",
        "workplaceType": "hybrid",
        "categories": {"location": "Tokyo", "team": "Team"},
        "lists": [
            {"text": "必須条件", "content": "<li>非公開の長文 Python</li>"},
            {"text": "歓迎条件", "content": "<li>PostgreSQL</li>"},
        ],
        "salaryRange": {
            "min": 5000000,
            "max": 9000000,
            "currency": "JPY",
            "interval": "per-year-salary",
        },
    }


def allow_sync(db):
    for source in db.scalars(select(Source)):
        source.next_check = now() - timedelta(seconds=1)
    db.commit()


def test_limit_diff_history_and_lifecycle(db, monkeypatch):
    values = [posting()]

    def feed(slug, etag):
        return lever.Feed(values, "v1")

    monkeypatch.setattr(lever, "fetch", feed)
    assert sync(db)["fetched"] == 1
    job = db.scalars(select(Job)).one()
    assert job.facts["salary_min"] == 500 and job.facts["salary_max"] == 900
    assert job.facts["required"] == ["Python"]
    assert job.facts["preferred"] == ["PostgreSQL"]
    assert "非公開の長文" not in str(job.to_dict())
    assert sync(db)["skipped"] == 1
    allow_sync(db)
    assert sync(db)["fetched"] == 1
    assert db.query(JobChange).count() == 1
    values = None
    allow_sync(db)
    assert sync(db)["fetched"] == 0 and job.active
    values = [posting(title="Backend 2")]
    allow_sync(db)
    sync(db)
    assert job.facts["title"] == "Backend 2"
    assert db.query(JobChange).count() == 2
    values = []
    allow_sync(db)
    sync(db)
    assert job.active and db.get(Source, 1).etag == ""
    values = [{"malformed": "data"}]
    allow_sync(db)
    assert sync(db)["failed"] == 1 and job.active
    values = []
    allow_sync(db)
    sync(db)
    assert not job.active
    values = [posting()]
    allow_sync(db)
    sync(db)
    assert job.active and db.query(Job).count() == 1


def test_two_origins_merge_and_one_disappears(db, monkeypatch):
    add_source(db, "lever", "mirror")
    db.commit()
    for slug in ["sample", "mirror"]:
        monkeypatch.setitem(lever.BOARDS, slug, ("共通企業", "https://example.org/"))
    show_sample = True

    def feed(slug, etag):
        return lever.Feed([posting(slug)] if slug != "sample" or show_sample else [])

    monkeypatch.setattr(lever, "fetch", feed)
    assert sync(db)["fetched"] == 2
    assert db.query(Company).count() == 1 and db.query(Listing).count() == 2
    job = db.scalars(select(Job)).one()
    assert len(job.facts["source_urls"]) == 2
    show_sample = False
    for _ in range(2):
        allow_sync(db)
        sync(db)
    assert job.active and "/mirror/" in job.facts["url"]
    assert len(job.facts["source_urls"]) == 2


def test_timeout_backoff_pause_and_retry(db, monkeypatch):
    monkeypatch.setattr(lever, "fetch", lambda *_: lever.Feed([posting()]))
    sync(db)
    source = db.get(Source, 1)
    for attempt, error in enumerate(
        [httpx.ReadTimeout("sensitive"), lever.Unavailable("HTTP 429", 7200)]
    ):

        def failed(*_, error=error):
            raise error

        monkeypatch.setattr(lever, "fetch", failed)
        allow_sync(db)
        assert sync(db)["failed"] == 1
        assert source.failures == attempt + 1
        assert source.next_check > now() + timedelta(seconds=(899, 7199)[attempt])
        assert "sensitive" not in source.last_error
        assert db.get(Job, 1).active
    catalog.toggle_source(db, 1, False)
    allow_sync(db)
    assert sync(db)["skipped"] == 1


def test_source_validation_and_link_safety(db):
    for slug in [
        "../test",
        "",
        "user:pw@host",
        "file://",
        "https://example.org",
        "sample",
    ]:
        with pytest.raises(ValueError):
            add_source(db, "lever", slug)
    with pytest.raises(ValueError):
        lever.facts("sample", dict(posting(), hostedUrl="javascript:alert(1)"))
    assert not lever.facts("sample", dict(posting(), country="GB"))
    assert lever.salary_bounds(
        {"interval": "per-month", "currency": "JPY", "min": 500000}
    ) == (None, None)


def test_no_redirect_and_no_cached_absence(monkeypatch):
    def stream(method, url, **kwargs):
        assert not kwargs["follow_redirects"] and method == "GET"
        assert url == "https://api.lever.co/v0/postings/sample?mode=json"
        assert kwargs["headers"]["If-None-Match"] == "v1"
        return httpx.Client(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    302, headers={"location": "http://127.0.0.1/"}
                )
            )
        ).stream(method, url)

    monkeypatch.setattr(httpx, "stream", stream)
    with pytest.raises(lever.Unavailable):
        lever.fetch("sample", "v1")


def test_fetch_etag_and_payload_bound(monkeypatch):
    def respond(req):
        assert req.url.host == "api.lever.co"
        if req.headers.get("if-none-match") == 'W/"v1"':
            return httpx.Response(304)
        return httpx.Response(200, json=[posting()], headers={"etag": 'W/"v1"'})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(httpx, "stream", client.stream)
        first = lever.fetch("sample", "")
        assert first.postings == [posting()]
        assert lever.fetch("sample", first.etag).postings is None
        monkeypatch.setattr(lever, "MAX_BYTES", 30)
        with pytest.raises(ValueError, match="response exceeded budget"):
            lever.fetch("sample", "")


def test_japanese_locale_and_international_filter():
    english = posting("woven-by-toyota")
    english["lists"] = [{"text": "Minimum qualifications", "content": "Python"}]
    assert lever.facts("woven-by-toyota", english) is None
    domestic = posting("woven-by-toyota")
    domestic["country"] = None
    domestic["categories"]["location"] = "東京都"
    assert (
        lever.facts("woven-by-toyota", domestic)["company"] == "ウーブン・バイ・トヨタ"
    )
