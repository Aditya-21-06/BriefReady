from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

MAX_REQUEST_CHARS = 30_000


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    request: Annotated[str, StringConstraints(min_length=1, max_length=MAX_REQUEST_CHARS)]


class RequirementDetail(BaseModel):
    key: str
    label: str
    icon: str
    question: str
    confirmed: list[str]
    unresolved: list[str]
    evidence: list[str]
    status: Literal["Confirmed", "Unclear", "Missing"]
    detail: str


class ClientQuestion(BaseModel):
    text: str
    source: str


class AnalyzeResponse(BaseModel):
    details: list[RequirementDetail]
    brief: str
    questions: list[ClientQuestion]
    confirmedCount: int
    provider: Literal["gemini", "rule_based"]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    provider: Literal["gemini", "rule_based"]
