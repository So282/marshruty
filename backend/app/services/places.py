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
from app.core.geo import METERS_PER_DEG_LAT, haversine_m
from app.db.models import Place
from app.services import routes as routes_service
from app.services.external import CATEGORY_LABELS, POI, ExternalServices
from app.services.routing import BuiltLeg, RoutingClient, RoutingError
from app.services.story import place_story, route_story

logger = logging.getLogger(__name__)

SCENIC_CATEGORIES = ("nature", "view", "sight", "culture", "history")
FOOD_CATEGORIES = ("food",)

# Every mood mixes walking and food: a route should always have something to see
# and somewhere to eat when both exist nearby.
MOOD_SCENIC: dict[str, tuple[str, ...]] = {
    "calm": ("nature", "view", "sight"),
    "explore": ("culture", "history", "sight"),
    "food": ("sight", "nature", "view"),
    "nature": ("nature", "view"),
}

# Slot plans: "scenic" = a walk/landmark stop, "food" = café/restaurant stop.
MOOD_PLANS: dict[str, list[str]] = {
    "calm": ["scenic", "scenic", "food", "scenic", "scenic", "food", "scenic", "scenic"],
    "explore": ["scenic", "scenic", "food", "scenic", "scenic", "scenic", "food", "scenic"],
    "food": ["scenic", "food", "scenic", "food", "scenic", "food", "scenic", "food"],
    "nature": ["scenic", "scenic", "food", "scenic", "scenic", "scenic", "food"],
}


def mood_categories(mood: str) -> list[str]:
    """All place categories worth fetching for a mood."""
    scenic = list(MOOD_SCENIC.get(mood, MOOD_SCENIC["calm"]))
    return list(dict.fromkeys([*scenic, *FOOD_CATEGORIES, "sight"]))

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
    mood: str = "calm",
) -> list[Place]:
    """Pick a balanced walk: scenery stops plus food, alternating along the path."""
    candidates = [p for p in places if p.name]
    if not candidates:
        return []

    scenic_pref = MOOD_SCENIC.get(mood, MOOD_SCENIC["calm"])
    scenic = [p for p in candidates if p.category in SCENIC_CATEGORIES]
    food = [p for p in candidates if p.category in FOOD_CATEGORIES]
    other = [p for p in candidates if p.category not in SCENIC_CATEGORIES + FOOD_CATEGORIES]

    def sort_for(previous: tuple[float, float], pool: list[Place]) -> list[Place]:
        def key(place: Place) -> tuple[int, float]:
            preference = (
                scenic_pref.index(place.category) if place.category in scenic_pref else len(scenic_pref)
            )
            return preference, haversine_m(previous, (place.lng, place.lat))

        return sorted(pool, key=key)

    plan = MOOD_PLANS.get(mood, MOOD_PLANS["calm"])
    previous = (origin[1], origin[0])
    budget = target_distance_m * 0.85
    walked = 0.0
    chosen: list[Place] = []

    for slot in plan[:max_points]:
        pool = food if slot == "food" else scenic
        pick: Place | None = None
        for candidate in sort_for(previous, pool):
            step = haversine_m(previous, (candidate.lng, candidate.lat))
            if not chosen or walked + step <= budget:
                pick = candidate
                break
        if pick is None:
            for candidate in sort_for(previous, other):
                step = haversine_m(previous, (candidate.lng, candidate.lat))
                if not chosen or walked + step <= budget:
                    pick = candidate
                    break
        if pick is None:
            continue
        pool.remove(pick)
        walked += haversine_m(previous, (pick.lng, pick.lat))
        previous = (pick.lng, pick.lat)
        chosen.append(pick)
        if len(chosen) >= max_points:
            break

    chosen = _repair_balance(chosen, scenic, food, scenic_pref, origin)
    return _scenic_first(chosen)


def _is_scenic(place: Place, scenic_pref: Sequence[str]) -> bool:
    return place.category in scenic_pref or (
        place.category in SCENIC_CATEGORIES and place.category not in FOOD_CATEGORIES
    )


def _repair_balance(
    chosen: list[Place],
    scenic_left: list[Place],
    food_left: list[Place],
    scenic_pref: Sequence[str],
    origin: tuple[float, float],
) -> list[Place]:
    """Guarantee at least one place to see and one place to eat when available."""
    if not chosen:
        return chosen
    has_scenic = any(_is_scenic(p, scenic_pref) for p in chosen)
    has_food = any(p.category in FOOD_CATEGORIES for p in chosen)
    if not has_scenic and scenic_left:
        nearest = min(scenic_left, key=lambda p: haversine_m((origin[1], origin[0]), (p.lng, p.lat)))
        if len(chosen) >= 3:
            chosen[-1] = nearest
        else:
            chosen.append(nearest)
        has_scenic = True
    if not has_food and food_left:
        nearest = min(food_left, key=lambda p: haversine_m((origin[1], origin[0]), (p.lng, p.lat)))
        if len(chosen) >= 3:
            for index in range(len(chosen) - 1, -1, -1):
                if _is_scenic(chosen[index], scenic_pref):
                    chosen[index] = nearest
                    break
            else:
                chosen[-1] = nearest
        else:
            chosen.append(nearest)
    return chosen


def _scenic_first(chosen: list[Place]) -> list[Place]:
    """A walk should start with a place to see, not with a café."""
    if len(chosen) < 2 or chosen[0].category not in FOOD_CATEGORIES:
        return chosen
    for index in range(1, len(chosen)):
        if chosen[index].category not in FOOD_CATEGORIES:
            chosen[0], chosen[index] = chosen[index], chosen[0]
            break
    return chosen


def serialize_place(place: Place) -> dict:
    count = int(place.rating_count or 0)
    total = int(place.rating_sum or 0)
    rating = round(total / count, 2) if count else 0.0
    story = place_story(
        name=place.name,
        category=place.category,
        category_label=CATEGORY_LABELS.get(place.category, place.category),
        city=place.city,
        address=place.address,
        rating=rating,
        reviews=count,
    )
    return {
        "id": place.id,
        "name": place.name,
        "category": place.category,
        "category_label": CATEGORY_LABELS.get(place.category, place.category),
        "lat": place.lat,
        "lng": place.lng,
        "address": place.address,
        "city": place.city,
        "rating_avg": rating,
        "reviews_count": count,
        **story,
    }


async def get_place(session: AsyncSession, place_id: int) -> Place | None:
    return await session.get(Place, place_id)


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
    categories = list(categories or mood_categories(mood))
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
        mood=mood,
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
    notes: list[str] = []
    requested_seconds = duration_min * 60
    if built.duration_s < requested_seconds * 0.6:
        notes.append(
            "Маршрут получился короче запланированного: рядом не так много мест. "
            "Попробуйте увеличить радиус или выбрать другую тему."
        )
    elif len(stops) < 3:
        notes.append("Мест рядом немного — попробуйте больший радиус или другую тему прогулки.")
    has_food = any(place.category in FOOD_CATEGORIES for place in stops)
    has_scenic = any(place.category in SCENIC_CATEGORIES for place in stops)
    if stops and not has_food:
        notes.append("Рядом не нашлось кафе — маршрут пока только для прогулки.")
    if stops and not has_scenic:
        notes.append("Вокруг в основном кафе — попробуйте другой район или больший радиус.")
    stops_payload = [
        {
            "name": place.name,
            "category": place.category,
            "category_label": CATEGORY_LABELS.get(place.category, place.category),
            "lat": place.lat,
            "lng": place.lng,
            "address": place.address,
            "order": index + 1,
            "place_id": place.id,
            "rating_avg": (
                round(int(place.rating_sum) / int(place.rating_count), 2)
                if place.rating_count
                else 0.0
            ),
            "reviews_count": int(place.rating_count or 0),
        }
        for index, place in enumerate(stops)
    ]
    mood_phrases = {
        "calm": "спокойная прогулка",
        "explore": "познавательная прогулка",
        "food": "гастрономическая прогулка",
        "nature": "прогулка на природе",
    }
    story = route_story(
        city=city,
        distance=built.distance_m,
        duration=built.duration_s,
        stops=stops_payload,
        fallback=built.fallback,
        review_hint=False,
    )
    if stops_payload:
        intro = f"Маршрут на {duration_min} минут — {mood_phrases.get(mood, 'прогулка')}."
        story["why"] = f"{intro} {story.get('why', '')}".strip()
        story["pros"] = ["Маршрут собран по вашим параметрам — без ручной сборки.", *story["pros"]][:5]
    return {
        "geometry": {"type": "LineString", "coordinates": [list(c) for c in built.coordinates]},
        "distance": built.distance_m,
        "duration": built.duration_s,
        "stops": stops_payload,
        "city": city,
        "fallback": built.fallback,
        "message": " ".join(notes),
        **story,
    }
