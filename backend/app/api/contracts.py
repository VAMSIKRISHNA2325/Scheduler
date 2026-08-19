"""Shared typed API envelopes and pagination metadata."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class ApiMeta(ApiModel):
    request_id: str
    api_version: str = "1.0"
    app_version: str | None = None


class PaginationMeta(ApiMeta):
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)
    total_pages: int = Field(ge=0)
    sort: str


class SuccessEnvelope[DataT](ApiModel):
    data: DataT
    meta: ApiMeta


class PaginatedEnvelope[DataT](ApiModel):
    data: list[DataT]
    meta: PaginationMeta


class ErrorBody(ApiModel):
    code: str
    message: str
    request_id: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorEnvelope(ApiModel):
    error: ErrorBody
