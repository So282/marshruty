from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import Latitude, Longitude, ShortText
from app.schemas.tags import TagOut

MAX_WAYPOINTS = 25
MAX_TAGS_PER_ROUTE = 10


class RouteSort(StrEnum):
    POPULAR = "popular"
    RATING = "rating"
    LIKES = "likes"
    VIEWS = "views"
    NEW = "new"
    DURATION = "duration"
    DISTANCE = "distance"


class WaypointIn(BaseModel):
    lat: Latitude
    lng: Longitude


class GeoJSONLineString(BaseModel):
    type: Literal["LineString"] = "LineString"
    coordinates: list[list[float]]


class BuildRouteRequest(BaseModel):
    waypoints: list[WaypointIn] = Field(min_length=2, max_length=MAX_WAYPOINTS)


class BuildRouteResponse(BaseModel):
    geometry: GeoJSONLineString
    duration: int
    distance: int


class RouteCreate(BaseModel):
    name: ShortText
    description: str = Field(default="", max_length=5000)
    waypoints: list[WaypointIn] = Field(min_length=2, max_length=MAX_WAYPOINTS)
    tag_ids: list[int] = Field(default_factory=list, max_length=MAX_TAGS_PER_ROUTE)
    is_public: bool = True


class RouteUpdate(BaseModel):
    name: ShortText | None = None
    description: str | None = Field(default=None, max_length=5000)
    waypoints: list[WaypointIn] | None = Field(default=None, min_length=2, max_length=MAX_WAYPOINTS)
    tag_ids: list[int] | None = Field(default=None, max_length=MAX_TAGS_PER_ROUTE)
    is_public: bool | None = None

    @field_validator("name", "description", "waypoints", "tag_ids", "is_public")
    @classmethod
    def _not_null(cls, v):  # explicit null is not a valid way to "unset" these fields
        if v is None:
            raise ValueError("Field cannot be null")
        return v

    @model_validator(mode="after")
    def _not_empty(self) -> "RouteUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")
        return self


class AuthorOut(BaseModel):
    id: int
    username: str
    avatar_url: str


class RouteOut(BaseModel):
    id: int
    name: str
    description: str
    city: str = ""
    author: AuthorOut
    duration: int
    distance: int
    is_public: bool
    is_hidden: bool
    tags: list[TagOut]
    views_count: int
    likes_count: int
    rating_avg: float = 0.0
    reviews_count: int = 0
    geometry: GeoJSONLineString
    created_at: datetime
    updated_at: datetime
    is_liked: bool = False
    distance_from_user: int | None = None
    summary: str = ""
    why: str = ""
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)


class WaypointOut(BaseModel):
    lat: float
    lng: float


class RouteDetail(RouteOut):
    waypoints: list[WaypointOut]


class LikeState(BaseModel):
    liked: bool
    likes_count: int


class VisibilityUpdate(BaseModel):
    is_hidden: bool


class VisibilityOut(BaseModel):
    id: int
    is_hidden: bool


# --------------------------------------------------------------------- suggestions

Mood = Literal["calm", "explore", "food", "nature"]


class SuggestRequest(BaseModel):
    lat: Latitude
    lng: Longitude
    radius: int = Field(default=1500, ge=200, le=6000, description="search radius, metres")
    duration_min: int = Field(default=60, ge=15, le=360)
    mood: Mood = "calm"
    categories: list[str] = Field(default_factory=list, max_length=6)


class SuggestStop(BaseModel):
    name: str
    category: str
    category_label: str
    lat: float
    lng: float
    address: str = ""
    order: int
    place_id: int | None = None
    rating_avg: float = 0.0
    reviews_count: int = 0


class SuggestResponse(BaseModel):
    geometry: GeoJSONLineString
    distance: int
    duration: int
    stops: list[SuggestStop]
    city: str = ""
    fallback: bool = False
    message: str = ""
    summary: str = ""
    why: str = ""
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)
