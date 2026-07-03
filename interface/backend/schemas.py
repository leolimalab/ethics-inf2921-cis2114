"""Modelos Pydantic da API."""
from __future__ import annotations

from pydantic import BaseModel


class AskRequest(BaseModel):
    question: str
    k: int | None = None
    source: str | None = None
    scope: str = "all"  # official | private | all


class PageRef(BaseModel):
    source: str
    page: int
    score: float
    has_text_layer: bool


class AskResponse(BaseModel):
    answer: str
    pages: list[PageRef]
