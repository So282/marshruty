from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

ReviewText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: ReviewText = ""

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class ReviewUpdate(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    text: ReviewText | None = None
    # moderators only; ignored for regular users
    is_hidden: bool | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> "ReviewUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if v is not None else None


class ReviewAuthor(BaseModel):
    id: int
    username: str
    avatar_url: str


class ReviewOut(BaseModel):
    id: int
    route_id: int
    rating: int
    text: str
    user: ReviewAuthor
    is_mine: bool = False
    created_at: datetime
    updated_at: datetime


class RatingSummary(BaseModel):
    average: float = 0.0
    count: int = 0
    distribution: dict[int, int] = Field(default_factory=dict)


class ReviewPage(BaseModel):
    items: list[ReviewOut]
    total: int
    page: int
    limit: int
    pages: int
    summary: RatingSummary
    my_review: ReviewOut | None = None
