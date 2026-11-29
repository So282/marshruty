from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import CacheDep, ExternalDep, SessionDep, SettingsDep
from app.api.limits import rate_limit_ip
from app.schemas.geo import GeoPlaceOut, GeoSearchResponse, NearbyPlacesResponse, PlaceOut
from app.services import places as places_service
from app.services.external import CATEGORY_LABELS

router = APIRouter(tags=["geo"])

geo_limit = Depends(rate_limit_ip("geo", "rate_limit_expensive_per_minute"))


@router.get("/geo/search", response_model=GeoSearchResponse, dependencies=[geo_limit])
async def search_cities(
    external: ExternalDep,
    q: Annotated[str, Query(min_length=2, max_length=120)],
    limit: Annotated[int, Query(ge=1, le=10)] = 6,
):
    places = await external.search_cities(q, limit)
    return {
        "items": [
            GeoPlaceOut(
                display_name=p.display_name,
                city=p.city,
                region=p.region,
                lat=p.lat,
                lng=p.lng,
            )
            for p in places
        ]
    }


@router.get("/geo/reverse", response_model=GeoPlaceOut | None, dependencies=[geo_limit])
async def reverse_geocode(
    external: ExternalDep,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lng: Annotated[float, Query(ge=-180, le=180)],
):
    place = await external.reverse(lat, lng)
    if place is None:
        return None
    return GeoPlaceOut(
        display_name=place.display_name, city=place.city, region=place.region, lat=place.lat, lng=place.lng
    )


@router.get("/places", response_model=NearbyPlacesResponse, dependencies=[geo_limit])
async def nearby_places(
    session: SessionDep,
    redis: CacheDep,
    external: ExternalDep,
    settings: SettingsDep,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lng: Annotated[float, Query(ge=-180, le=180)],
    radius: Annotated[int, Query(ge=100, le=6000)] = 1500,
    categories: Annotated[list[str] | None, Query(max_length=6)] = None,
):
    places = await places_service.places_nearby(
        session,
        redis,
        external,
        settings,
        lat=lat,
        lng=lng,
        radius=radius,
        categories=categories or [],
    )
    city = await places_service.city_name(session, redis, external, settings, lat, lng)
    return {
        "items": [
            PlaceOut(
                id=p.id,
                name=p.name,
                category=p.category,
                category_label=CATEGORY_LABELS.get(p.category, p.category),
                lat=p.lat,
                lng=p.lng,
                address=p.address,
            )
            for p in places[:60]
        ],
        "total": len(places),
        "city": city,
    }
