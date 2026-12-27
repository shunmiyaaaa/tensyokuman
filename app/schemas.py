from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


Short = Annotated[str, Field(max_length=100)]


class Credentials(Body):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class Preference(Body):
    key: Short
    value: str = Field(max_length=500)
    priority: Literal["必須", "かなり重視", "重視", "できれば", "気にしない", "除外"]


class Profile(Body):
    summary: str = Field(default="", max_length=4000)
    skills: list[Short] = Field(default_factory=list, max_length=100)
    years: float | None = Field(None, ge=0, le=90)
    details: dict[Short, Annotated[str, Field(max_length=2000)]] = Field(
        default_factory=dict, max_length=50
    )
    preferences: list[Preference] = Field(default_factory=list, max_length=60)


class Prompt(Body):
    text: str = Field(min_length=1, max_length=3000)


class Settings(Body):
    excluded: list[Annotated[str, Field(max_length=300)]] = Field(max_length=500)
    notify: bool
    learned: dict[Short, Annotated[int, Field(ge=-5, le=5)]] | None = Field(
        None, max_length=200
    )
    consent: bool | None = None


class Generation(Body):
    kind: Literal[
        "motivation", "pr", "interview", "research", "resume", "message", "assessment"
    ]
    refresh: bool = False


class State(Body):
    status: Literal[
        "未確認",
        "興味あり",
        "保留",
        "応募準備中",
        "応募済み",
        "書類選考",
        "カジュアル面談",
        "一次面接",
        "二次面接",
        "最終面接",
        "内定",
        "辞退",
        "不採用",
        "興味なし",
    ] = "未確認"
    notes: str = Field("", max_length=10000)
    contact: Short = ""
    interview: Short = ""
    deadline: Short = ""
    applied: Short = ""
    salary: Short = ""
    next: str = Field("", max_length=1000)
    documents: dict[Short, Annotated[str, Field(max_length=20000)]] = Field(
        default_factory=dict, max_length=12
    )


class Toggle(Body):
    enabled: bool


class AdminBody(Toggle):
    disabled: (
        dict[
            Short,
            list[
                Literal[
                    "extract",
                    "preferences",
                    "assessment",
                    "documents",
                    "research",
                    "interview",
                ]
            ],
        ]
        | None
    ) = Field(None, max_length=25)
    notice: str = Field(max_length=2000)
    maintenance: bool
    plans: dict[
        Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,32}$")],
        Annotated[int, Field(ge=0, le=10000)],
    ] = Field(min_length=1, max_length=25)


class Plan(Body):
    plan: Short
    monthly_limit: int | None = Field(None, ge=0, le=10000)


class SourceBody(Body):
    kind: Short
    slug: Short
