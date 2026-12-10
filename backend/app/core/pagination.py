"""Reusable pagination, sorting, and filtering contracts."""

from math import ceil
from typing import Literal

from pydantic import BaseModel, Field


class PageParams(BaseModel):
    """Standard pagination & sorting query parameters."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=200)
    search: str | None = Field(default=None, max_length=200)
    sort_by: str | None = Field(default=None, max_length=64)
    sort_order: Literal["asc", "desc"] = "desc"

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class PaginationMeta(BaseModel):
    """Pagination metadata returned with list endpoints."""

    page: int
    page_size: int
    total_items: int
    total_pages: int


class PaginatedResponse[T](BaseModel):
    """Consistent paginated list envelope across all MEDIXORA APIs."""

    items: list[T]
    meta: PaginationMeta

    @classmethod
    def build(
        cls, *, items: list[T], total_items: int, page: int, page_size: int
    ) -> "PaginatedResponse[T]":
        total_pages = ceil(total_items / page_size) if total_items > 0 else 0
        return cls(
            items=items,
            meta=PaginationMeta(
                page=page,
                page_size=page_size,
                total_items=total_items,
                total_pages=total_pages,
            ),
        )
