"""Shared job inventory. Does not read or depend on any user data."""

import hashlib
import os
import re
import time
from datetime import timedelta

import httpx
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    select,
    update,
)
from sqlalchemy.orm import Session

from . import lever
from .criteria import normalize
from .db import Base, now

# Slower public feeds can use a longer interval. Worker polling never bypasses this cap.
INTERVAL_HOURS = max(6, int(os.getenv("CATALOG_INTERVAL_HOURS", "23")))


class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (UniqueConstraint("kind", "slug"),)
    id = Column(Integer, primary_key=True)
    kind = Column(String(20), nullable=False)
    slug = Column(String(64), nullable=False)
    enabled = Column(Boolean, default=True)
    last_error = Column(String(120), default="")
    checked_at = Column(DateTime)
    next_check = Column(DateTime, nullable=False, default=now)
    failures = Column(Integer, default=0)
    etag = Column(String(500), default="")


class Company(Base):
    __tablename__ = "companies"
    id = Column(Integer, primary_key=True)
    name = Column(String(240), nullable=False)
    key = Column(String(240), unique=True, nullable=False)
    official_url = Column(String(500), default="")


class Job(Base):
    __tablename__ = "jobs"
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    company = Column(String(240), nullable=False, index=True)
    fingerprint = Column(String(64), index=True)
    facts = Column(JSON, nullable=False)
    created_at = Column(DateTime, nullable=False, default=now)
    checked_at = Column(DateTime, nullable=False, default=now)
    active = Column(Boolean, nullable=False, default=True, index=True)

    def to_dict(self):
        return dict(
            self.facts,
            id=self.id,
            company=self.company,
            active=self.active,
            created_at=self.created_at.isoformat() + "Z",
            checked_at=self.checked_at.isoformat() + "Z",
        )


class Listing(Base):
    """One external record per origin. A disappearing mirror must not remove a live job."""

    __tablename__ = "listings"
    source_id = Column(Integer, ForeignKey("sources.id"), primary_key=True)
    external_id = Column(String(64), primary_key=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False, index=True)
    facts = Column(JSON, nullable=False)
    missing = Column(Integer, default=0, nullable=False)
    checked_at = Column(DateTime, nullable=False, default=now)


class JobChange(Base):
    __tablename__ = "job_changes"
    id = Column(Integer, primary_key=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False, index=True)
    at = Column(DateTime, nullable=False, default=now)
    snapshot = Column(JSON, nullable=False)


def sources(db: Session):
    return [
        {
            "id": s.id,
            "kind": s.kind,
            "slug": s.slug,
            "enabled": s.enabled,
            "last_error": s.last_error,
            "checked_at": s.checked_at.isoformat() + "Z" if s.checked_at else None,
            "next_check": s.next_check.isoformat() + "Z",
        }
        for s in db.scalars(select(Source).order_by(Source.id))
    ]


def add_source(db: Session, kind: str, slug: str):
    if kind != "lever" or not lever.SLUG.fullmatch(slug):
        raise ValueError("Lever の公開ボード名を指定してください")
    if db.scalar(
        select(Source.id).where(Source.kind == kind, Source.slug == slug.lower())
    ):
        raise ValueError("登録済みの取得元です")
    source = Source(kind=kind, slug=slug.lower())
    db.add(source)
    return source


def toggle_source(db: Session, id: int, enabled: bool):
    source = db.get(Source, id)
    if source is None:
        raise ValueError("取得元が見つかりません")
    source.enabled = enabled


def _key(value):
    return re.sub(r"\s+", "", normalize(value))


def _fingerprint(facts: dict) -> str:
    parts = [
        _key(facts[field])
        for field in ("company", "title", "location", "team", "employment")
    ]
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()


def _find_job(db, facts):
    fingerprint = _fingerprint(facts)
    job = db.scalar(select(Job).where(Job.fingerprint == fingerprint).order_by(Job.id))
    if job:
        return job
    key = _key(facts["company"])
    company = db.scalar(select(Company).where(Company.key == key))
    if not company:
        company = Company(
            key=key, name=facts["company"], official_url=facts["official_url"]
        )
        db.add(company)
        db.flush()
    job = Job(
        company_id=company.id, company=company.name, fingerprint=fingerprint, facts={}
    )
    db.add(job)
    db.flush()
    return job


def _merge(db, job_id, checked_at):
    job = db.get(Job, job_id)
    listings = list(
        db.scalars(
            select(Listing)
            .where(Listing.job_id == job_id)
            .order_by(Listing.missing, Listing.source_id, Listing.external_id)
        )
    )
    best = listings[0]
    active = best.missing < 2
    combined = dict(best.facts, source_urls=sorted({x.facts["url"] for x in listings}))
    if combined != job.facts or active != job.active:
        job.active = active
        job.facts = combined
        job.fingerprint = _fingerprint(combined)
        db.add(JobChange(job_id=job_id, snapshot=dict(combined, active=active)))
    job.checked_at = checked_at


def _apply(db, source, feed: lever.Feed):
    # Validate the full payload before checking absences. Never interpret errors as removals.
    rows = {}
    if feed.postings is not None:
        for posting in feed.postings:
            data = lever.facts(source.slug, posting)
            if data:
                if posting["id"] in rows:
                    raise ValueError("duplicate posting")
                rows[posting["id"]] = data
    stamp = now()
    previous = {
        listing.external_id: listing
        for listing in db.scalars(select(Listing).where(Listing.source_id == source.id))
    }
    affected = set()
    for key, data in rows.items():
        item = previous.pop(key, None)
        if not item:
            job = _find_job(db, data)
            item = Listing(source_id=source.id, external_id=key, job_id=job.id)
            db.add(item)
        item.facts = data
        item.missing = 0
        item.checked_at = stamp
        affected.add(item.job_id)
    for item in previous.values():
        if item.missing >= 2:
            continue
        if feed.postings is not None:
            item.missing += 1
        item.checked_at = stamp
        affected.add(item.job_id)
    db.flush()
    for job_id in sorted(affected):
        _merge(db, job_id, stamp)
    # Require a second complete 200 after any disappearance, even if the ETag stays unchanged.
    source.etag = "" if any(x.missing == 1 for x in previous.values()) else feed.etag
    source.checked_at = stamp
    source.failures = 0
    source.last_error = ""
    source.next_check = stamp + timedelta(hours=INTERVAL_HOURS)
    return len(rows)


def sync(db: Session):
    """Worker entry. A rejected or malformed board cannot invalidate other sources."""
    if not db.scalar(select(Source.id).limit(1)):
        for slug in lever.BOARDS:
            add_source(db, "lever", slug)
        db.commit()
    ids = list(db.scalars(select(Source.id).order_by(Source.id)))
    stats = {"fetched": 0, "failed": 0, "skipped": 0, "sources": len(ids)}
    last_request = 0
    for source_id in ids:
        stamp = now()
        claim = db.execute(
            update(Source)
            .where(Source.id == source_id, Source.enabled, Source.next_check <= stamp)
            .values(next_check=stamp + timedelta(minutes=30))
        )
        db.commit()
        if not claim.rowcount:
            stats["skipped"] += 1
            continue
        source = db.get(Source, source_id, populate_existing=True)
        slug, etag = source.slug, source.etag
        db.commit()
        try:
            if last_request:
                time.sleep(max(0, 1.0 - (time.monotonic() - last_request)))
            last_request = time.monotonic()
            feed = lever.fetch(slug, etag)
            count = _apply(db, source, feed)
            db.commit()
            stats["fetched"] += count
        except (
            lever.Unavailable,
            httpx.HTTPError,
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
            RecursionError,
        ) as e:
            db.rollback()
            source = db.get(Source, source_id)
            source.failures += 1
            source.last_error = (
                str(e)
                if isinstance(e, lever.Unavailable)
                else (
                    "接続エラー" if isinstance(e, httpx.HTTPError) else "取得データ不正"
                )
            )
            delay = max(
                900 * 2 ** min(7, source.failures - 1), getattr(e, "retry_after", 0)
            )
            source.next_check = now() + timedelta(seconds=delay)
            db.commit()
            stats["failed"] += 1
    return stats
