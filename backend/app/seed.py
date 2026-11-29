"""Demo content for a fresh installation.

Creates staff/demo accounts, tags, routes in several Russian cities and a small
set of nearby places, so the product is usable immediately after install.

    python -m app.seed            # idempotent
    python -m app.seed --reset    # wipe demo data first
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select

from app.core.config import get_settings
from app.core.geo import bounds_of, haversine_m, interpolate_straight, to_geojson
from app.core.security import hash_password
from app.db.models import (
    Place,
    Review,
    Role,
    Route,
    RouteTag,
    Tag,
    User,
)
from app.db.session import create_engine, create_session_factory, ensure_schema

WALKING_MPS = 1.33


def _line(points: list[tuple[float, float]]) -> tuple[str, dict[str, float], int]:
    """Densify a waypoint list into a GeoJSON LineString + bounds + length."""
    coords: list[tuple[float, float]] = []
    for a, b in zip(points, points[1:], strict=False):
        segment = interpolate_straight((a[1], a[0]), (b[1], b[0]), steps=12)
        if coords:
            segment = segment[1:]
        coords.extend(segment)
    geometry = {"type": "LineString", "coordinates": [[round(c[0], 6), round(c[1], 6)] for c in coords]}
    distance = sum(haversine_m(coords[i], coords[i + 1]) for i in range(len(coords) - 1))
    return json.dumps(geometry, separators=(",", ":")), bounds_of(coords), int(round(distance))


# (name, description, city, tag names, waypoints, rating)
ROUTES: list[tuple[str, str, str, list[str], list[tuple[float, float]], float]] = [
    (
        "От Дворцовой до Летнего сада",
        "Парадный центр, набережные и тихий сад в финале. Хороший первый маршрут для знакомства с городом.",
        "Санкт-Петербург",
        ["прогулка", "исторический"],
        [
            (59.9398, 30.3141),
            (59.9412, 30.3230),
            (59.9425, 30.3300),
            (59.9450, 30.3346),
        ],
        4.8,
    ),
    (
        "Модерн и кофе на Петроградской",
        "Доходные дома начала XX века, два проверенных кофейных места и вид на Неву.",
        "Санкт-Петербург",
        ["еда", "исторический"],
        [
            (59.9605, 30.3086),
            (59.9630, 30.3150),
            (59.9660, 30.3200),
            (59.9680, 30.3120),
        ],
        4.6,
    ),
    (
        "Новая Голландия и набережные",
        "Остров-парк, кирпичные склады, вода и лучшие закаты в Адмиралтейском районе.",
        "Санкт-Петербург",
        ["прогулка", "природа"],
        [
            (59.9330, 30.3430),
            (59.9310, 30.3200),
            (59.9290, 30.2920),
            (59.9275, 30.2850),
        ],
        4.7,
    ),
    (
        "Красная площадь и Александровский сад",
        "Кремль, ГУМ, сад у стены и набережная Москвы-реки — всё в одной короткой прогулке.",
        "Москва",
        ["исторический", "прогулка"],
        [
            (55.7539, 37.6208),
            (55.7550, 37.6160),
            (55.7559, 37.6087),
            (55.7500, 37.6180),
        ],
        4.9,
    ),
    (
        "Патриаршие и тихий Арбат",
        "Бульвары, дворики, книжные и кофейни — маршрут для спокойного вечера.",
        "Москва",
        ["еда", "прогулка"],
        [
            (55.7639, 37.5920),
            (55.7600, 37.5930),
            (55.7540, 37.5940),
            (55.7490, 37.5935),
        ],
        4.5,
    ),
    (
        "Парк Горького на закате",
        "Набережная, скульптуры, смотровая у Крымского моста и длинные аллеи.",
        "Москва",
        ["природа", "вид"],
        [
            (55.7310, 37.6010),
            (55.7330, 37.6050),
            (55.7360, 37.6090),
            (55.7380, 37.6010),
        ],
        4.8,
    ),
    (
        "Красный проспект без спешки",
        "Главная ось Новосибирска: оперный театр, скверы и набережная Оби.",
        "Новосибирск",
        ["прогулка", "исторический"],
        [
            (55.0302, 82.9204),
            (55.0279, 82.9217),
            (55.0339, 82.9176),
            (55.0185, 82.9140),
        ],
        4.4,
    ),
    (
        "Плотинка и Литературный квартал",
        "Исторический центр Екатеринбурга: плотина, храм на Крови, музеи и книжные.",
        "Екатеринбург",
        ["исторический", "прогулка"],
        [
            (56.8389, 60.5975),
            (56.8440, 60.6090),
            (56.8390, 60.6110),
            (56.8450, 60.5900),
        ],
        4.6,
    ),
    (
        "Казанский кремль и Баумана",
        "Белая башня, мечеть Кул-Шариф, пешеходная Баумана и кофе у Чёрного озера.",
        "Казань",
        ["исторический", "еда"],
        [
            (55.7980, 49.1064),
            (55.7940, 49.1040),
            (55.7880, 49.1180),
            (55.7820, 49.1360),
        ],
        4.9,
    ),
]

# (name, category, lat, lng, address, city)
PLACES: list[tuple[str, str, float, float, str, str]] = [
    ("Кофейня «Смена»", "food", 59.9405, 30.3170, "наб. реки Мойки, 14", "Санкт-Петербург"),
    ("Музей-квартира А. С. Пушкина", "culture", 59.9355, 30.3270, "наб. реки Мойки, 12", "Санкт-Петербург"),
    ("Летний сад", "nature", 59.9450, 30.3346, "Летний сад", "Санкт-Петербург"),
    ("Новая Голландия", "nature", 59.9290, 30.2920, "наб. Адмиралтейского канала, 2", "Санкт-Петербург"),
    ("Спас на Крови", "history", 59.9401, 30.3289, "наб. канала Грибоедова, 2б", "Санкт-Петербург"),
    ("Север-Метрополь", "food", 59.9620, 30.3090, "Невский пр., 100", "Санкт-Петербург"),
    ("Таврический сад", "nature", 59.9467, 30.3780, "Таврический сад", "Санкт-Петербург"),
    ("Кофемания на Патриарших", "food", 55.7635, 37.5925, "Малая Бронная, 4", "Москва"),
    ("Храм Христа Спасителя", "history", 55.7447, 37.6055, "ул. Волхонка, 15", "Москва"),
    ("Александровский сад", "nature", 55.7559, 37.6087, "Александровский сад", "Москва"),
    ("Третьяковская галерея", "culture", 55.7415, 37.6207, "Лаврушинский пер., 10", "Москва"),
    ("Парк Горького", "nature", 55.7310, 37.6010, "Крымский Вал, 9", "Москва"),
    ("Смотровая на Крымском мосту", "view", 55.7345, 37.6000, "Крымский мост", "Москва"),
    ("Театр оперы и балета", "culture", 55.0279, 82.9217, "Красный пр., 36", "Новосибирск"),
    ("Кофейня «Кимнара»", "food", 55.0300, 82.9190, "Красный пр., 22", "Новосибирск"),
    ("Набережная Оби", "view", 55.0185, 82.9140, "Михайловская наб.", "Новосибирск"),
    ("Плотинка", "history", 56.8389, 60.5975, "Плотинка", "Екатеринбург"),
    ("Ельцин-центр", "culture", 56.8450, 60.5900, "ул. Бориса Ельцина, 3", "Екатеринбург"),
    ("Казанский кремль", "history", 55.7980, 49.1064, "Кремль", "Казань"),
    ("Кул-Шариф", "history", 55.7975, 49.1055, "Кремль", "Казань"),
    ("Чёрное озеро", "nature", 55.7820, 49.1360, "ул. Дзержинского", "Казань"),
]

TAGS = [
    ("еда", "#ff7a45"),
    ("развлечения", "#9254de"),
    ("прогулка", "#36cfc9"),
    ("исторический", "#d4a017"),
    ("природа", "#4f9d69"),
    ("вид", "#4f7dd9"),
]

USERS = [
    ("admin@idu.ru", "admin", "Admin12345", Role.ADMIN.value, "Куратор платформы"),
    ("manager@idu.ru", "manager", "Manager12345", Role.MANAGER.value, "Редактор маршрутов"),
    ("user@idu.ru", "anna", "User12345", Role.USER.value, "Люблю длинные прогулки и кофе"),
    ("user2@idu.ru", "ivan", "User12345", Role.USER.value, "Фотографирую город"),
]

REVIEWS = [
    ("user@idu.ru", 0, 5, "Идеальный первый маршрут по городу — всё рядом и без спешки."),
    ("user2@idu.ru", 0, 4, "Красиво, но в сезон много людей. Лучше идти утром."),
    ("user@idu.ru", 3, 5, "Взяли с собой термос и прошли за час. Очень понравилось."),
    ("user2@idu.ru", 3, 5, "Кремль на закате — обязательно вернусь."),
    ("user@idu.ru", 8, 4, "Хорошие кофейни по пути, но маршрут хочется длиннее."),
]


async def seed(reset: bool, online: bool = False) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    if settings.is_sqlite:
        await ensure_schema(engine)
    factory = create_session_factory(engine)
    now = datetime.now(UTC)
    http_client = None
    router = None
    if online:
        import httpx

        from app.services.routing import RoutingClient

        http_client = httpx.AsyncClient(
            timeout=settings.routing_timeout_seconds, headers={"User-Agent": settings.external_user_agent}
        )
        router = RoutingClient(
            settings.routing_url,
            http_client,
            settings.routing_profile,
            fallback_enabled=True,
        )

    async with factory() as session:
        if reset:
            await session.execute(
                delete(Review), execution_options={"synchronize_session": False}
            )
            await session.execute(delete(RouteTag))
            await session.execute(delete(Route))
            await session.commit()

        users: dict[str, User] = {}
        for email, username, password, role, bio in USERS:
            user = await session.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(
                    email=email,
                    username=username,
                    password_hash=await asyncio.to_thread(hash_password, password, settings.bcrypt_rounds),
                    role=role,
                    bio=bio,
                )
                session.add(user)
            users[email] = user
        await session.commit()

        tags: dict[str, Tag] = {}
        for name, color in TAGS:
            tag = await session.scalar(select(Tag).where(func.lower(Tag.name) == name))
            if tag is None:
                tag = Tag(name=name, color=color)
                session.add(tag)
            tags[name] = tag
        await session.commit()

        author = users["manager@idu.ru"]
        created: list[Route] = []
        for name, description, city, tag_names, waypoints, rating in ROUTES:
            existing = await session.scalar(select(Route).where(Route.name == name))
            built = None
            if router is not None:
                try:
                    built = await router.route(waypoints)
                except Exception:  # routing is optional for seeding
                    built = None
            if built is not None:
                geometry = json.dumps(to_geojson(built.coordinates), separators=(",", ":"))
                bbox = bounds_of(built.coordinates)
                distance = built.distance_m
                duration = built.duration_s
            else:
                geometry, bbox, distance = _line(waypoints)
                duration = max(int(distance / WALKING_MPS), 300)
            if existing is not None:
                if online:
                    existing.route_geometry = geometry
                    existing.distance = distance
                    existing.duration = duration
                    existing.city = city
                    for field, value in bbox.items():
                        setattr(existing, field, value)
                continue
            route = Route(
                name=name,
                description=description,
                city=city,
                author_id=author.id,
                waypoints=[{"lat": lat, "lng": lng} for lat, lng in waypoints],
                route_geometry=geometry,
                duration=duration,
                distance=distance,
                is_public=True,
                views_count=120 + len(name) * 7,
                likes_count=int(rating * 40),
                **bbox,
            )
            session.add(route)
            await session.flush()
            for tag_name in tag_names:
                session.add(RouteTag(route_id=route.id, tag_id=tags[tag_name].id))
            created.append(route)
        await session.commit()

        routes = (await session.scalars(select(Route).order_by(Route.id))).all()

        for name, category, lat, lng, address, city in PLACES:
            exists = await session.scalar(
                select(Place.id).where(Place.name == name, Place.source == "demo")
            )
            if exists is None:
                session.add(
                    Place(
                        source="demo",
                        external_id=f"demo/{name}",
                        name=name,
                        category=category,
                        lat=lat,
                        lng=lng,
                        address=address,
                        city=city,
                        updated_at=now,
                    )
                )
        await session.commit()

        for email, route_index, stars, text in REVIEWS:
            if route_index >= len(routes):
                continue
            route = routes[route_index]
            reviewer = users.get(email)
            if reviewer is None:
                continue
            exists = await session.scalar(
                select(Review.id).where(Review.user_id == reviewer.id, Review.route_id == route.id)
            )
            if exists is None:
                session.add(
                    Review(
                        route_id=route.id,
                        user_id=reviewer.id,
                        rating=stars,
                        review_text=text,
                        created_at=now - timedelta(days=len(text) % 14 + 1),
                        updated_at=now,
                    )
                )
        await session.commit()

        for route in routes:
            row = (
                await session.execute(
                    select(func.count(), func.coalesce(func.sum(Review.rating), 0)).where(
                        Review.route_id == route.id, Review.is_hidden.is_(False)
                    )
                )
            ).one()
            route.rating_count = int(row[0])
            route.rating_sum = int(row[1])
        await session.commit()

        print(f"Seeded: {len(users)} users, {len(tags)} tags, {len(routes)} routes, {len(PLACES)} places")
        print("Demo accounts:")
        for email, _, password, role, _bio in USERS:
            print(f"  {email} / {password}  ({role})")

    if http_client is not None:
        await http_client.aclose()
    await engine.dispose()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Seed demo content")
    parser.add_argument("--reset", action="store_true", help="delete existing routes and reviews")
    parser.add_argument(
        "--online",
        action="store_true",
        help="snap route geometries to real walking paths via the routing service",
    )
    args = parser.parse_args(argv)
    asyncio.run(seed(args.reset, args.online))


if __name__ == "__main__":
    sys.exit(main())
