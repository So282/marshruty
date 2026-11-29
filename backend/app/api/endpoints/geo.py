from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import (
    CacheDep,
    CurrentUser,
    ExternalDep,
    OptionalUser,
    SessionDep,
    SettingsDep,
)
from app.api.limits import rate_limit_ip, rate_limit_user
from app.core.errors import NotFoundError
from app.schemas.geo import (
    GeoPlaceOut,
    GeoSearchResponse,
    NearbyPlacesResponse,
    PlaceDetail,
    PlaceOut,
)
from app.schemas.place_reviews import (
    PlaceReviewCreate,
    PlaceReviewOut,
    PlaceReviewPage,
    PlaceReviewUpdate,
)
from app.services import place_reviews as place_reviews_service
from app.services import places as places_service

router = APIRouter(tags=["geo"])

geo_limit = Depends(rate_limit_ip("geo", "rate_limit_expensive_per_minute"))
place_write_limit = Depends(rate_limit_user("place_review", "rate_limit_expensive_per_minute"))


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
        "items": [PlaceOut(**places_service.serialize_place(p)) for p in places[:60]],
        "total": len(places),
        "city": city,
    }


@router.get("/places/{place_id}", response_model=PlaceDetail, dependencies=[geo_limit])
async def place_detail(place_id: int, session: SessionDep):
    place = await places_service.get_place(session, place_id)
    if place is None:
        raise NotFoundError("Place not found", code="place_not_found")
    data = places_service.serialize_place(place)
    return PlaceDetail(**data, external_id=place.external_id, source=place.source)


@router.get(
    "/places/{place_id}/reviews",
    response_model=PlaceReviewPage,
    dependencies=[geo_limit],
)
async def list_place_reviews(
    place_id: int,
    session: SessionDep,
    viewer: OptionalUser,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    sort: Annotated[str, Query(pattern="^(new|rating)$")] = "new",
):
    place = await places_service.get_place(session, place_id)
    if place is None:
        raise NotFoundError("Place not found", code="place_not_found")
    return await place_reviews_service.list_place_reviews(
        session, place_id=place_id, viewer=viewer, page=page, limit=limit, sort=sort
    )


@router.post(
    "/places/{place_id}/reviews",
    response_model=PlaceReviewOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[place_write_limit],
)
async def create_place_review(
    place_id: int,
    payload: PlaceReviewCreate,
    user: CurrentUser,
    session: SessionDep,
):
    return await place_reviews_service.create_place_review(
        session, place_id=place_id, user=user, data=payload
    )


@router.put(
    "/place-reviews/{review_id}",
    response_model=PlaceReviewOut,
    dependencies=[place_write_limit],
)
async def update_place_review(
    review_id: int,
    payload: PlaceReviewUpdate,
    user: CurrentUser,
    session: SessionDep,
):
    review = await place_reviews_service.get_place_review(session, review_id)
    if review is None:
        raise NotFoundError("Review not found", code="review_not_found")
    return await place_reviews_service.update_place_review(
        session, review=review, editor=user, data=payload
    )


@router.delete("/place-reviews/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_place_review(
    review_id: int,
    user: CurrentUser,
    session: SessionDep,
) -> Response:
    review = await place_reviews_service.get_place_review(session, review_id)
    if review is None:
        raise NotFoundError("Review not found", code="review_not_found")
    await place_reviews_service.delete_place_review(session, review=review, editor=user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
