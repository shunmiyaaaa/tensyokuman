"""Read-only, public Lever Postings API. Never follow links supplied in text."""

import html
import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import httpx

from .criteria import detect_skills, normalize

BOARDS = {
    "woven-by-toyota": ("ウーブン・バイ・トヨタ", "https://woven.toyota/jp/"),
    "ispace-inc": ("ispace", "https://ispace-inc.com/jpn/"),
    "matchgroup": ("Match Group", "https://mtch.com/"),
}
SLUG = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")
POSTING_ID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
WORKPLACE = {
    "hybrid": "ハイブリッド",
    "remote": "リモート可",
    "on-site": "出社",
    "onsite": "出社",
}
MAX_BYTES = 10 * 1024 * 1024
MAX_RECORDS = 2000


@dataclass(frozen=True)
class Feed:
    postings: list[dict] | None  # None = cache hit
    etag: str = ""


class Unavailable(Exception):
    def __init__(self, message, retry_after=0):
        super().__init__(message)
        self.retry_after = retry_after


def retry_delay(value):
    try:
        if value.isdigit():
            return min(int(value), 365 * 86400)
        dt = parsedate_to_datetime(value)
        return min(
            365 * 86400, max(0, int((dt - datetime.now(UTC)).total_seconds()) + 1)
        )
    except (ValueError, TypeError, OverflowError):
        return 0


def fetch(slug: str, etag: str) -> Feed:
    if not SLUG.fullmatch(slug):
        raise ValueError("invalid board name")
    headers = {
        "User-Agent": "Tensyokuman/1.0 (personal job search)",
        "Accept-Encoding": "identity",
    }
    if etag:
        headers["If-None-Match"] = etag
    endpoint = f"https://api.lever.co/v0/postings/{quote(slug)}?mode=json"
    start = time.monotonic()
    with httpx.stream(
        "GET", endpoint, headers=headers, timeout=12, follow_redirects=False
    ) as r:
        if r.status_code == 304 and etag:
            return Feed(None, etag)
        if r.status_code != 200:
            raise Unavailable(
                f"HTTP {r.status_code}", retry_delay(r.headers.get("retry-after", ""))
            )
        if r.headers.get("content-encoding", "identity") != "identity":
            raise ValueError("unexpected compression")
        body = bytearray()
        for chunk in r.iter_bytes():
            if len(body) + len(chunk) > MAX_BYTES or time.monotonic() - start > 30:
                raise ValueError("response exceeded budget")
            body.extend(chunk)
        if b"\\u0000" in body:
            raise ValueError("invalid character")
        rows = json.loads(body)
        if not isinstance(rows, list) or len(rows) > MAX_RECORDS:
            raise ValueError("invalid feed")
        return Feed(rows, r.headers.get("etag", "")[:500])


def skills(text: str) -> list[str]:
    # Do not treat casual 'go', 'R&D', or heading fragments as programming languages.
    text = re.sub(r"\bgo\b|R\s*&\s*D", " ", text)
    return [
        item for group in detect_skills(text).values() for item in group.split("、")
    ]


def salary_bounds(salary):
    if (
        not salary
        or salary.get("currency") != "JPY"
        or salary.get("interval") not in {"per-year", "per-year-salary"}
    ):
        return None, None

    def yearly(key):
        amount = salary.get(key)
        return (
            int(amount / 10000)
            if type(amount) in (int, float) and 0 < amount < 10**10
            else None
        )

    return yearly("min"), yearly("max")


def facts(slug: str, raw: dict) -> dict | None:
    """Select domestic postings. Keep structured facts and the original URL, never source prose."""
    ident = raw["id"]
    if not POSTING_ID.fullmatch(ident):
        raise ValueError("invalid identifier")
    careers = f"https://jobs.lever.co/{slug}"
    url = f"{careers}/{ident}"
    if raw["hostedUrl"] != url:
        raise ValueError("unexpected destination")
    title = raw["text"].strip()
    categories = raw["categories"]
    location = (categories.get("location") or "").strip()
    country = raw.get("country")
    if not title or not location or len(title) > 300 or len(location) > 180:
        raise ValueError("missing posting fields")
    if country != "JP" and (
        country
        or not re.search("Japan|日本|東京都|静岡県|大阪府|北海道|神奈川県", location)
    ):
        return None
    # Woven publishes equivalent Japanese and English posts; only index Japanese ones.
    sections = raw["lists"]
    if slug == "woven-by-toyota" and not any(
        re.search("[ぁ-んァ-ヶ一-龯]", s["text"]) for s in sections
    ):
        return None
    company, site = BOARDS.get(slug, (slug, ""))
    if location in {"Tokyo", "Tokyo, Japan"}:
        location = "東京都"
    required, preferred, all_text = (
        [],
        [],
        [title, raw.get("descriptionBodyPlain") or ""],
    )
    for section in sections:
        heading = normalize(section["text"]).replace("’", "'")
        if len(section["content"]) > 100_000:
            raise ValueError("section too large")
        content = html.unescape(re.sub(r"<[^<>]*>", " ", section["content"]))
        all_text.append(content)
        if re.search(
            r"歓迎|尚可|preferred|nice to have|bonus|plus|things that will help",
            heading,
        ):
            preferred.append(content)
        elif re.search(
            r"必須|minimum|basic qual|key requirements|required|you'll need|^qualifications",
            heading,
        ):
            required.append(content)

    remote = WORKPLACE.get(raw.get("workplaceType"), "未確認")
    minimum, maximum = salary_bounds(raw.get("salaryRange"))
    employment = (categories.get("commitment") or "")[:90]
    team = (categories.get("team") or "")[:100]
    terms = raw.get("additionalPlain") or ""
    hours = "フレキシブルな勤務時間" if "フレキシブルな勤務時間" in terms else ""
    benefits = [
        s for s in ["社会保険", "住宅手当", "退職金制度", "社内研修制度"] if s in terms
    ]
    parts = [f"配属部門：{team}" if team else "", employment, hours]
    if benefits:
        parts.append("福利厚生：" + "・".join(benefits))

    return {
        "company": company,
        "official_url": site,
        "careers_url": careers,
        "url": url,
        "source": "Lever",
        "title": title,
        "location": location,
        "remote": remote,
        "description": " ／ ".join(filter(None, parts))
        or "仕事内容は公式求人をご確認ください。",
        "team": team,
        "employment": employment,
        "benefits": benefits,
        "working_hours": hours,
        "skills": skills(" ".join(all_text)),
        "required": skills(" ".join(required)),
        "preferred": skills(" ".join(preferred)),
        "salary_min": minimum,
        "salary_max": maximum,
    }
