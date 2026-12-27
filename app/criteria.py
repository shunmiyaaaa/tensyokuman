"""Shared Japanese vocabulary. No applicant-specific rules."""

import re
import unicodedata

FIELDS = [
    "経験職種",
    "プログラミング言語",
    "フレームワーク",
    "データベース",
    "クラウド",
    "インフラ",
    "マネジメント経験",
    "担当工程",
    "業界経験",
    "資格",
    "実績",
    "個人開発",
    "ポートフォリオ",
    "GitHub",
    "AI駆動開発経験",
]
PREFERENCES = [
    "希望年収",
    "最低希望年収",
    "勤務地",
    "フルリモート",
    "週の出社可能回数",
    "フレックスタイム",
    "残業時間",
    "雇用形態",
    "希望職種",
    "希望業界",
    "企業規模",
    "上場、未上場",
    "自社サービス",
    "受託開発",
    "SES",
    "客先常駐",
    "希望技術",
    "避けたい技術",
    "AI活用状況",
    "英語利用",
    "マネジメント志向",
    "スペシャリスト志向",
    "休日",
    "副業",
    "福利厚生",
    "転職希望時期",
]
# Relative importance. The denominator includes unknowns.
OVERLAP_TARGET = 5
WEIGHTS = {
    "技術の重なり": 32,
    "技術": 25,
    "必須技術": 28,
    "歓迎技術": 10,
    "経験年数": 10,
    "経験職種": 12,
}
PRIORITIES = {
    "必須": 32,
    "かなり重視": 24,
    "重視": 16,
    "できれば": 8,
    "気にしない": 0,
    "除外": 0,
}
SKILLS = {
    "プログラミング言語": [
        "Python",
        "Ruby",
        "Java",
        "JavaScript",
        "TypeScript",
        "PHP",
        "Kotlin",
        "Swift",
        "C#",
        "C++",
        "Go",
        "Scala",
        "Rust",
        "Dart",
        "R",
        "SQL",
        "HTML",
        "CSS",
        "Perl",
        "Elixir",
    ],
    "フレームワーク": [
        "FastAPI",
        "Django",
        "Flask",
        "Rails",
        "React",
        "React Native",
        "Vue",
        "Next.js",
        "Angular",
        "Spring",
        "Spring Boot",
        "Laravel",
        "Node.js",
        "Nuxt.js",
        "Svelte",
        ".NET",
        "ASP.NET",
        "Flutter",
        "Unity",
        "Unreal Engine",
        "PyTorch",
        "TensorFlow",
    ],
    "データベース": [
        "MySQL",
        "PostgreSQL",
        "Oracle",
        "Redis",
        "MongoDB",
        "DynamoDB",
        "BigQuery",
        "SQL Server",
    ],
    "クラウド": ["AWS", "GCP", "Azure"],
    "インフラ": [
        "Kubernetes",
        "Docker",
        "Linux",
        "Terraform",
        "Ansible",
        "Git",
        "CI/CD",
        "GitHub Actions",
    ],
    "AI駆動開発経験": [
        "Copilot",
        "Cursor",
        "Codex",
        "Claude Code",
        "ChatGPT",
        "RAG",
        "LLM",
    ],
}
ALIASES = {
    "go": ["golang"],
    "postgresql": ["postgres"],
    "gcp": ["google cloud"],
    "aws": ["amazon web services"],
    "kubernetes": ["k8s"],
    "rails": ["ruby on rails"],
    "react": ["react.js", "reactjs"],
    "vue": ["vue.js", "vuejs"],
    "javascript": ["js"],
    "node.js": ["nodejs"],
    "next.js": ["nextjs"],
    "nuxt.js": ["nuxtjs"],
}
ROLES = {
    "Webエンジニア": ["web engineer", "webエンジニア", "web開発"],
    "バックエンド": [
        "backend",
        "back end",
        "back-end",
        "サーバーサイド",
        "サーバサイド",
    ],
    "フロントエンド": ["frontend", "front end", "front-end"],
    "フルスタック": ["fullstack", "full-stack", "full stack"],
    "インフラ": ["infrastructure", "sre", "devops", "site reliability"],
    "クラウド": ["cloud"],
    "AIエンジニア": [
        "ai engineer",
        "ml engineer",
        "ai",
        "machine learning",
        "機械学習",
        "生成ai",
    ],
    "ゲーム": ["game"],
    "テックリード": ["tech lead", "technical lead", "lead engineer"],
    "プロジェクトマネージャー": ["project manager", "pm", "プロジェクトマネージャ"],
    "エンジニアリングマネージャー": [
        "engineering manager",
        "em",
        "エンジニアリングマネージャ",
    ],
    "社内SE": ["corporate it", "コーポレートエンジニア"],
    "業務システム": ["業務系", "基幹システム"],
    "モバイル": ["mobile", "ios", "android"],
    "データエンジニア": ["data engineer"],
    "セキュリティ": ["security engineer"],
    "ソフトウェアエンジニア": ["software engineer", "software developer"],
}
FLAGS = {
    "自社サービス": ["自社サービス", "自社プロダクト", "自社製品"],
    "SES": ["SES", "システムエンジニアリングサービス"],
    "受託開発": ["受託開発"],
    "客先常駐": ["客先常駐"],
    "副業": ["副業可", "副業ok", "副業可能"],
    "フレックスタイム": ["フレックス", "flexible hours", "flextime"],
    "AI活用状況": [
        "ai活用",
        "aiを活用",
        "aiを積極的に活用",
        "ai駆動",
        "ai利用",
        "copilot",
        "cursor",
    ],
    "英語利用": ["英語", "english"],
}


def normalize(value: str) -> str:
    return unicodedata.normalize("NFKC", value).casefold().strip()


def contains(text: str, token: str) -> bool:
    # English word boundaries must also work next to Japanese characters.
    if not token:
        return False
    pattern = re.escape(token)
    if token[0].isascii() and token[0].isalnum():
        pattern = r"(?<![a-z0-9])" + pattern
    if token[-1].isascii() and token[-1].isalnum():
        pattern += r"(?![a-z0-9])"
    return bool(re.search(pattern, text))


def roles(text: str) -> set[str]:
    text = normalize(text)
    return {
        r
        for r, names in ROLES.items()
        if any(contains(text, normalize(n)) for n in [r, *names])
    }


_CANONICAL = {alias: key for key, aliases in ALIASES.items() for alias in aliases}


def skill(value: str) -> str:
    name = normalize(value)
    return _CANONICAL.get(name, name)


def detect_skills(text: str) -> dict:
    text = normalize(text)
    detected = {}
    for category, tokens in SKILLS.items():
        matches = [
            t
            for t in tokens
            if any(
                contains(text, alias)
                for alias in [normalize(t), *ALIASES.get(normalize(t), [])]
            )
        ]
        if matches:
            detected[category] = "、".join(matches)
    return detected
