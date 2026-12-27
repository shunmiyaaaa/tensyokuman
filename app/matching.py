"""Deterministic, explainable first pass. Never uses age, name or profile free text."""

import re
from dataclasses import dataclass
from typing import Literal

from .criteria import (
    FLAGS,
    OVERLAP_TARGET,
    PREFERENCES,
    PRIORITIES,
    WEIGHTS,
    contains,
    normalize,
    roles,
    skill,
)

UNKNOWN = {"", "不明", "未確認", "記載なし", "unknown", "n/a", "応相談", "要確認"}
NEGATIVE = {
    "なし",
    "不要",
    "不可",
    "希望しない",
    "避けたい",
    "ng",
    "no",
    "false",
    "いいえ",
}
FULL_REMOTE = {
    "フルリモート",
    "完全在宅",
    "完全リモート",
    "fully remote",
    "remote only",
}


@dataclass(frozen=True)
class Finding:
    result: Literal["match", "partial", "miss", "unknown"]
    text: str


def _salary(value: str, job: dict) -> Finding:
    match = re.search(r"\d+(?:\.\d+)?", value.replace(",", ""))
    if not match:
        return Finding("unknown", "希望年収の金額を確認してください（万円単位）")
    goal = float(match[0])
    if goal >= 100000:
        goal /= 10000
    low, high = job.get("salary_min"), job.get("salary_max")
    if high is not None and high < goal:
        return Finding("miss", f"提示上限{high:g}万円は希望の{goal:g}万円未満")
    if low is not None and low >= goal:
        return Finding("match", f"提示下限{low:g}万円は希望の{goal:g}万円以上")
    if high is not None and high >= goal:
        lower = f"下限{low:g}万円は希望未満" if low is not None else "下限不明"
        return Finding("partial", f"上限{high:g}万円は希望の範囲内だが{lower}")
    return Finding("unknown", f"希望年収{goal:g}万円以上の提示可否は未確認")


def _location(value: str, job: dict) -> Finding:
    location = normalize(job.get("location") or "")
    if location in UNKNOWN:
        return Finding("unknown", "勤務地の記載を確認してください")
    aliases = {
        "東京": "tokyo",
        "大阪": "osaka",
        "神奈川": "kanagawa",
        "横浜": "yokohama",
        "福岡": "fukuoka",
        "名古屋": "nagoya",
        "札幌": "sapporo",
        "京都": "kyoto",
        "日本": "japan",
        "埼玉": "saitama",
        "千葉": "chiba",
        "兵庫": "hyogo",
    }

    def translate(s: str) -> str:
        for jp, en in aliases.items():
            s = s.replace(jp, en)
        return s

    places = [
        p.strip().replace("東京都", "東京").rstrip("府県")
        for p in re.split("[、,/・]", value)
    ]
    if any(translate(p) in translate(location) for p in places if p):
        return Finding("match", f"希望勤務地と一致（{job['location']}）")
    return Finding("miss", f"希望勤務地と要照合（{job['location']}）")


def _working_style(key: str, value: str, job: dict) -> Finding:
    remote = normalize(job.get("remote") or "")
    if key == "フルリモート":
        if remote in FULL_REMOTE:
            return Finding("match", "フルリモートの記載あり")
        if remote in {"ハイブリッド", "出社", "オンサイト", "hybrid", "on-site"}:
            return Finding("miss", f"勤務形態は{job['remote']}（完全在宅以外）")
        return Finding("unknown", "完全在宅で勤務できるかは未確認")
    maximum = re.search(r"\d+", value)
    days = job.get("office_days")
    if remote in FULL_REMOTE:
        days = 0
    if days is not None and maximum:
        return Finding(
            "match" if days <= int(maximum[0]) else "miss", f"週{days}日の出社"
        )
    if maximum and int(maximum[0]) == 0 and remote in {"ハイブリッド", "出社"}:
        return Finding("miss", "出社の可能性あり")
    return Finding("unknown", "週の出社日数は未確認")


def _preference(key: str, value: str, job: dict) -> Finding:
    if key in {"希望年収", "最低希望年収"}:
        return _salary(value, job)
    if key in {"週の出社可能回数", "フルリモート"}:
        return _working_style(key, value, job)
    if key == "勤務地":
        return _location(value, job)
    tokens = [t.strip() for t in re.split("[、,/・]", value) if t.strip()]
    if key in {"希望技術", "避けたい技術"}:
        listed = {
            skill(t)
            for field in ("skills", "required", "preferred")
            for t in job.get(field, [])
        }
        found = [t for t in tokens if skill(t) in listed]
        if found:
            return Finding("match", f"{key}に該当（{'、'.join(found)}）")
        return Finding("unknown", f"{key}「{value}」の利用は未確認")
    if key == "雇用形態" and job.get("employment"):
        # Full-time only indicates hours, not permanent employment in Japan.
        actual = normalize(job["employment"])
        if actual in tokens:
            return Finding("match", f"希望雇用形態に該当（{job['employment']}）")
        if actual in {"契約社員", "正社員", "業務委託", "アルバイト"}:
            return Finding("miss", f"雇用形態は{job['employment']}")
    if key == "福利厚生":
        benefits = [v for v in job.get("benefits", []) if normalize(v) in tokens]
        if benefits:
            return Finding("match", f"希望の福利厚生に該当（{'、'.join(benefits)}）")
    if key == "希望職種":
        title = normalize(job.get("title") or "")
        if title not in UNKNOWN:
            if roles(value) & roles(title) or any(contains(title, t) for t in tokens):
                return Finding("match", f"希望職種に該当（{value}）")
            return Finding(
                "miss", f"求人名から希望職種「{value}」との一致を確認できません"
            )
    if key in FLAGS:
        description = normalize(
            (job.get("description") or "") + " " + job.get("title", "")
        )
        for token in FLAGS[key]:
            token = normalize(token)
            if contains(description, token):
                if re.search(
                    re.escape(token)
                    + r"(?:を|は|が|の)?(?:不可|なし|禁止|ありません|ではな|しな)",
                    description,
                ):
                    return Finding("miss", f"{key}に否定的な記載あり")
                return Finding("match", f"{key}に関連する記載あり")
    elif key in PREFERENCES:
        # Additional normalized source fields take precedence over guessing
        # from incidental word occurrences in a job description.
        actual = normalize(str(job.get("conditions", {}).get(key) or ""))
        if actual not in UNKNOWN:
            return Finding(
                "match" if actual in tokens else "miss", f"{key}の記載は「{actual}」"
            )
    return Finding("unknown", f"{key}の条件は未確認")


def match(profile: dict, job: dict) -> dict:
    reasons, concerns = [], []
    excluded = False
    points = total = 0
    for preference in profile.get("preferences", []):
        priority, key = preference["priority"], preference["key"]
        value = normalize(preference["value"])
        if (
            priority not in PRIORITIES
            or priority == "気にしない"
            or not value
            or key not in PREFERENCES
        ):
            continue
        result = _preference(key, value, job)
        if (
            priority == "除外"
            or key == "避けたい技術"
            or ((key in FLAGS or key == "フルリモート") and value in NEGATIVE)
        ):
            if result.result == "match":
                concerns.append("除外条件に該当：" + result.text)
                excluded = True
            elif result.result == "unknown":
                concerns.append(result.text)
            continue
        total += PRIORITIES[priority]
        if result.result == "match":
            points += PRIORITIES[priority]
            reasons.append(result.text)
        else:
            if result.result == "partial":
                points += PRIORITIES[priority] * 0.5
            elif priority == "必須":
                excluded = True
            concerns.append(f"{priority}：{result.text}")

    known = {skill(t) for t in profile.get("skills", []) if normalize(t) not in UNKNOWN}
    seen = set()
    for field, label in [
        ("required", "必須技術"),
        ("preferred", "歓迎技術"),
        ("skills", "技術"),
    ]:
        listed = {
            skill(t): t
            for t in job.get(field, [])
            if normalize(t) not in UNKNOWN and skill(t) not in seen
        }
        if not listed:
            if field == "required" and known:
                total += WEIGHTS[label]
                concerns.append("必須技術を公式求人で確認してください")
            continue
        seen.update(listed)
        yes = [s for k, s in listed.items() if k in known]
        no = [s for k, s in listed.items() if k not in known]
        if known or field == "required":
            total += WEIGHTS[label]
            points += WEIGHTS[label] * len(yes) / len(listed)
        if yes:
            reasons.append(f"{label}が一致：{'、'.join(yes[:6])}")
        if no and (field == "required" or known):
            concerns.append(f"{label}の経験は未確認：{'、'.join(no[:6])}")
    if known:
        # A single keyword match on a sparse posting should not outrank
        # substantial overlap across several required and preferred skills.
        overlap = len(known & seen)
        target = min(OVERLAP_TARGET, max(2, len(known)))
        total += WEIGHTS["技術の重なり"]
        points += WEIGHTS["技術の重なり"] * min(1, overlap / target)
        if 0 < overlap < target:
            concerns.append(f"求人で確認できる共通技術は{overlap}件。利用範囲を要確認")
    if not seen:
        concerns.append("求人の技術要件が未確認")
    elif not known:
        concerns.append("保有スキルを登録すると技術の一致を確認できます")

    minimum = job.get("years_min")
    if minimum is not None:
        total += WEIGHTS["経験年数"]
        if profile.get("years") is not None and profile["years"] >= minimum:
            points += WEIGHTS["経験年数"]
            reasons.append(f"経験年数が{minimum}年以上")
        else:
            concerns.append(f"経験{minimum}年以上の条件を要確認")

    user_roles = roles(profile.get("details", {}).get("経験職種", ""))
    job_roles = roles(job.get("title", ""))
    if user_roles:
        total += WEIGHTS["経験職種"]
        if user_roles & job_roles:
            points += WEIGHTS["経験職種"]
            reasons.append(
                "経験職種に関連：" + "、".join(sorted(user_roles & job_roles))
            )
        else:
            concerns.append("経験職種との一致を要確認")
    if not reasons:
        concerns.append("一致を判断する情報が不足しています")
    return {
        "score": round(100 * points / total) if total else 0,
        "reasons": reasons,
        "concerns": concerns,
        "excluded": excluded,
    }
