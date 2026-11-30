from pydantic import BaseModel, Field

from app.schemas.common import Latitude, Longitude


class GeoPlaceOut(BaseModel):
    display_name: str
    city: str
    region: str
    lat: float
    lng: float


class GeoSearchResponse(BaseModel):
    items: list[GeoPlaceOut]


class PlaceOut(BaseModel):
    id: int
    name: str
    category: str
    category_label: str
    lat: float
    lng: float
    address: str = ""
    city: str = ""
    rating_avg: float = 0.0
    reviews_count: int = 0
    summary: str = ""
    why: str = ""
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)
    price_level: int | None = None
    price_hint: str = ""


class PlaceDetail(PlaceOut):
    external_id: str = ""
    source: str = "osm"


class NearbyPlacesResponse(BaseModel):
    items: list[PlaceOut]
    total: int
    city: str = ""


class NearbyQuery(BaseModel):
    lat: Latitude
    lng: Longitude
    radius: int = Field(default=1500, ge=100, le=6000)
    categories: list[str] = Field(default_factory=list, max_length=6)
