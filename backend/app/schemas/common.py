"""Shared Pydantic schemas."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class MessageOut(BaseModel):
    """Generic acknowledgement response."""

    detail: str


class Page(BaseModel, Generic[T]):
    """Simple offset pagination envelope."""

    items: list[T]
    total: int = Field(ge=0)
    page: int = Field(ge=1, default=1)
    page_size: int = Field(ge=1, le=200, default=20)
