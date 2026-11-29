"""Points of interest (OpenStreetMap) and route suggestions.

This is the heart of the product: pick a radius, a mood and a walking time and
get a real route through real places around the user — in any city.
"""

import hashlib
import json
import logging
import math
from collections.abc import Sequence
from datetime import UTC, datetime

from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.geo import (
    METERS_PER_DEG_LAT,
    haversine_m,
    order_points_nearest,
)
from app.db.models import Place
from app.services import routes as routes_service
from app.services.external import CATEGORY_LABELS, POI, ExternalServices
from app.services.routing import BuiltLeg, RoutingClient, RoutingError

logger = logging.getLogger(__name__)

MOOD_CATEGORIES: dict[str, list[str]] = {
    "calm": ["nature", "sight", "view"],
    "explore": ["culture", "history", "sight"],
    "food": ["food", "sight"],
    "nature": ["nature", "view"],
}

WALKING_METERS_PER_MINUTE = 80  # ~4.8 km/h
STRAIGHT_LINE_FACTOR = 1.25  # streets are longer than the straight line
POI_CACHE_PREFIX = "poi:v1:"
CITY_CACHE_PREFIX = "city:v1:"


def _cache_key(lat: float, lng: float, radius: int, categories: Sequence[str]) -> str:
    digest = hashlib.sha1(
        f"{lat:.3f}:{lng:.3f}:{radius}:{','.join(sorted(categories))}".encode()
    ).hexdigest()[:24]
    return f"{POI_CACHE_PREFIX}{digest}"


async def _cached_places(redis, key: str) -> list[Place] | None:
    try:
        raw = await redis.get(key)
    except RedisError:
        return None
    if not raw:
        return None
    try:
        return list(json.loads(raw))
    except (ValueError, TypeError):
        return None


async def _load_places_by_ids(session: AsyncSession, ids: Sequence[int]) -> list[Place]:
    if not ids:
        return []
    rows = (await session.scalars(select(Place).where(Place.id.in_(list(ids))))).all()
    order = {int(pid): i for i, pid in enumerate(ids)}
    return sorted(rows, key=lambda p: order.get(p.id, 0))


async def _store_places(
    session: AsyncSession, redis, key: str, pois: Sequence[POI], ttl: int
) -> list[Place]:
    stored: list[Place] = []
    external_ids = [poi.external_id for poi in pois]
    existing = {
        p.external_id: p
        for p in (
            await session.scalars(
                select(Place).where(
                    Place.source == "osm", Place.external_id.in_(external_ids)
                )
            )
        ).all()
    }
    now = datetime.now(UTC)
    for poi in pois:
        place = existing.get(poi.external_id)
        if place is None:
            place = Place(
                source="osm",
                external_id=poi.external_id,
                name=poi.name,
                category=poi.category,
                lat=poi.lat,
                lng=poi.lng,
                address=poi.address,
                updated_at=now,
            )
            session.add(place)
        else:
            place.name = poi.name
            place.category = poi.category
            place.lat = poi.lat
            place.lng = poi.lng
            place.address = poi.address
            place.updated_at = now
        stored.append(place)
    try:
        await session.commit()
    except Exception:  # pragma: no cover - duplicate race is harmless
        await session.rollback()
        return []
    ids = [p.id for p in stored if p.id is not None]
    if ttl > 0:
        try:
            await redis.set(key, json.dumps(ids), ex=ttl)
        except RedisError:
            logger.debug("Could not cache POI id list")
    return stored


async def places_nearby(
    session: AsyncSession,
    redis,
    external: ExternalServices,
    settings: Settings,
    *,
    lat: float,
    lng: float,
    radius: int,
    categories: Sequence[str] | None = None,
) -> list[Place]:
    categories = list(categories or [])
    key = _cache_key(lat, lng, radius, categories)
    cached = await _cached_places(redis, key)
    if cached:
        by_id = await _load_places_by_ids(session, [int(i) for i in cached])
        if by_id:
            return by_id

    pois = await external.pois(lat, lng, radius, categories or None)
    if pois:
        return await _store_places(session, redis, key, pois, settings.external_cache_ttl_seconds)

    # Offline / provider failure: fall back to what is already cached in the database.
    dlat = radius / METERS_PER_DEG_LAT
    dlng = radius / max(METERS_PER_DEG_LAT * math.cos(math.radians(lat)), 1.0)
    rows = (
        await session.scalars(
            select(Place)
            .where(
                Place.lat.between(lat - dlat, lat + dlat),
                Place.lng.between(lng - dlng, lng + dlng),
            )
            .limit(200)
        )
    ).all()
    if categories:
        rows = [p for p in rows if p.category in categories]
    return sorted(rows, key=lambda p: haversine_m((lng, lat), (p.lng, p.lat)))


async def city_name(
    session: AsyncSession, redis, external: ExternalServices, settings: Settings, lat: float, lng: float
) -> str:
    key = f"{CITY_CACHE_PREFIX}{lat:.2f}:{lng:.2f}"
    try:
        cached = await redis.get(key)
        if cached:
            return str(cached)
    except RedisError:
        pass
    place = await external.reverse(lat, lng)
    city = getattr(place, "city", "") if place else ""
    if city:
        try:
            await redis.set(key, city, ex=max(settings.external_cache_ttl_seconds, 60))
        except RedisError:
            pass
    return city


def _select_stops(
    origin: tuple[float, float],
    places: Sequence[Place],
    *,
    target_distance_m: float,
    max_points: int,
) -> list[Place]:
    if not places:
        return []
    candidates = [p for p in places if p.name]
    ordered_coords = order_points_nearest(
        (origin[1], origin[0]), [(p.lng, p.lat) for p in candidates]
    )
    position = {(round(p.lng, 6), round(p.lat, 6)): p for p in candidates}
    chosen: list[Place] = []
    walked = 0.0
    previous = (origin[1], origin[0])
    for coord in ordered_coords:
        place = position.get((round(coord[0], 6), round(coord[1], 6)))
        if place is None:
            continue
        step = haversine_m(previous, coord)
        if chosen and walked + step > target_distance_m * 0.85:
            break
        chosen.append(place)
        walked += step
        previous = coord
        if len(chosen) >= max_points:
            break
    return chosen


async def suggest_route(
    session: AsyncSession,
    redis,
    external: ExternalServices,
    router: RoutingClient,
    settings: Settings,
    *,
    lat: float,
    lng: float,
    radius: int,
    duration_min: int,
    mood: str,
    categories: Sequence[str] | None = None,
) -> dict:
    categories = list(categories or MOOD_CATEGORIES.get(mood, MOOD_CATEGORIES["calm"]))
    places = await places_nearby(
        session,
        redis,
        external,
        settings,
        lat=lat,
        lng=lng,
        radius=radius,
        categories=categories,
    )
    target = duration_min * WALKING_METERS_PER_MINUTE
    stops = _select_stops(
        (lat, lng),
        places,
        target_distance_m=target / STRAIGHT_LINE_FACTOR,
        max_points=min(settings.suggest_max_points, max(3, duration_min // 8)),
    )
    if not stops:
        return {
            "geometry": {"type": "LineString", "coordinates": [[lng, lat], [lng, lat]]},
            "distance": 0,
            "duration": 0,
            "stops": [],
            "city": "",
            "fallback": False,
            "message": "Рядом не нашлось подходящих мест — попробуйте увеличить радиус.",
        }

    points: list[tuple[float, float]] = [(lat, lng)] + [(p.lat, p.lng) for p in stops]
    # Return to the start when there is still time left: a pleasant loop.
    estimated = sum(
        haversine_m((points[i][1], points[i][0]), (points[i + 1][1], points[i + 1][0]))
        for i in range(len(points) - 1)
    ) * STRAIGHT_LINE_FACTOR
    if estimated + haversine_m((stops[-1].lng, stops[-1].lat), (lng, lat)) * STRAIGHT_LINE_FACTOR <= target:
        points.append((lat, lng))

    try:
        built: BuiltLeg = await routes_service.build_route(
            redis=redis, router=router, settings=settings, points=points
        )
    except RoutingError:
        built = await router.route(points)

    city = await city_name(session, redis, external, settings, lat, lng)
    message = ""
    requested_seconds = duration_min * 60
    if built.duration_s < requested_seconds * 0.6:
        message = (
            "Маршрут получился короче запланированного: рядом не так много мест. "
            "Попробуйте увеличить радиус или выбрать другую тему."
        )
    elif len(stops) < 3:
        message = "Мест рядом немного — попробуйте больший радиус или другую тему прогулки."
    return {
        "geometry": {"type": "LineString", "coordinates": [list(c) for c in built.coordinates]},
        "distance": built.distance_m,
        "duration": built.duration_s,
        "stops": [
            {
                "name": place.name,
                "category": place.category,
                "category_label": CATEGORY_LABELS.get(place.category, place.category),
                "lat": place.lat,
                "lng": place.lng,
                "address": place.address,
                "order": index + 1,
            }
            for index, place in enumerate(stops)
        ],
        "city": city,
        "fallback": built.fallback,
        "message": message,
    }
