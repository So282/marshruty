"""Verifies the portable SQLite schema created by ``ensure_schema``.

The ORM models are the single source of truth for both dev (SQLite) and
production (PostgreSQL) now that PostGIS is gone: geometry is GeoJSON text and
spatial filtering uses the centroid/bounding-box columns.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.session import ensure_schema

EXPECTED_TABLES = {
    "users",
    "routes",
    "tags",
    "route_tags",
    "likes",
    "reviews",
    "places",
    "complaints",
    "route_views",
}

EXPECTED_INDEXES = {
    "idx_routes_author",
    "idx_routes_public",
    "idx_routes_created",
    "idx_routes_center",
    "idx_routes_city",
    "idx_route_tags_tag",
    "idx_views_date",
    "idx_views_route",
    "idx_reviews_route",
    "idx_places_coords",
    "idx_places_category",
    "uq_users_username_lower",
}

ROUTE_INSERT = (
    "INSERT INTO routes (id, name, author_id, waypoints, route_geometry, duration, distance) "
    "VALUES (:id, :name, :author_id, '[]', '{\"type\":\"LineString\","
    "\"coordinates\":[[4.89,52.37],[4.90,52.38]]}', :duration, :distance)"
)


async def scalar(app, sql, **params):
    async with app.state.session_factory() as session:
        return await session.scalar(text(sql), params)


async def execute(app, sql, **params):
    async with app.state.session_factory() as session:
        await session.execute(text(sql), params)
        await session.commit()


async def rows(app, sql, **params):
    async with app.state.session_factory() as session:
        return (await session.execute(text(sql), params)).all()


async def table_info(app, table: str) -> dict[str, str]:
    return {row[1]: row[2] for row in await rows(app, f"PRAGMA table_info({table})")}


async def test_all_tables_exist(app):
    names = {row[0] for row in await rows(app, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert EXPECTED_TABLES <= names


async def test_route_columns_are_portable_scalars(app):
    columns = await table_info(app, "routes")
    assert columns["route_geometry"] == "TEXT"  # GeoJSON text, not PostGIS geography
    for name in (
        "city",
        "center_lat",
        "center_lng",
        "bbox_min_lat",
        "bbox_min_lng",
        "bbox_max_lat",
        "bbox_max_lng",
        "rating_count",
        "rating_sum",
    ):
        assert name in columns, name


async def test_review_and_place_columns(app):
    reviews = await table_info(app, "reviews")
    assert reviews["text"] == "TEXT"  # mapped to Review.review_text
    assert "rating" in reviews and "is_hidden" in reviews and "user_id" in reviews
    places = await table_info(app, "places")
    assert {"source", "external_id", "name", "category", "lat", "lng", "address"} <= set(places)


async def test_indexes_exist(app):
    names = {row[0] for row in await rows(app, "SELECT name FROM sqlite_master WHERE type='index'")}
    assert EXPECTED_INDEXES <= names


async def test_ensure_schema_is_idempotent(app):
    await ensure_schema(app.state.engine)
    names = {row[0] for row in await rows(app, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert EXPECTED_TABLES <= names


async def test_role_check_constraint(app):
    with pytest.raises(IntegrityError):
        await execute(
            app,
            "INSERT INTO users (email, username, password_hash, role) "
            "VALUES ('a@x.com','a','h','hacker')",
        )


async def test_username_uniqueness_is_case_insensitive(app):
    await execute(
        app, "INSERT INTO users (email, username, password_hash) VALUES ('a@x.com','Admin','h')"
    )
    with pytest.raises(IntegrityError):
        await execute(
            app,
            "INSERT INTO users (email, username, password_hash) VALUES ('b@x.com','admin','h')",
        )


async def test_negative_counters_are_rejected(app):
    await execute(
        app, "INSERT INTO users (id, email, username, password_hash) VALUES (1,'a@x.com','a','h')"
    )
    with pytest.raises(IntegrityError):
        await execute(
            app,
            "INSERT INTO routes (id, name, author_id, waypoints, route_geometry, duration, "
            "distance, likes_count) VALUES (1, 'r', 1, '[]', "
            "'{\"type\":\"LineString\",\"coordinates\":[]}', 10, 100, -1)",
        )
    with pytest.raises(IntegrityError):
        await execute(
            app,
            "INSERT INTO routes (id, name, author_id, waypoints, route_geometry, duration, "
            "distance) VALUES (2, 'r', 1, '[]', "
            "'{\"type\":\"LineString\",\"coordinates\":[]}', -5, 100)",
        )


async def test_review_rating_check_constraint(app):
    await execute(
        app, "INSERT INTO users (id, email, username, password_hash) VALUES (1,'a@x.com','a','h')"
    )
    await execute(app, ROUTE_INSERT, id=1, name="r", author_id=1, duration=10, distance=100)
    with pytest.raises(IntegrityError):
        await execute(
            app,
            "INSERT INTO reviews (route_id, user_id, rating, text) VALUES (1, 1, 6, 'bad')",
        )


async def test_cascades_and_set_null_follow_the_specification(app):
    await execute(
        app,
        "INSERT INTO users (id, email, username, password_hash) "
        "VALUES (1,'a@x.com','a','h'),(2,'b@x.com','b','h')",
    )
    await execute(app, ROUTE_INSERT, id=1, name="r", author_id=1, duration=10, distance=100)
    await execute(app, "INSERT INTO likes (user_id, route_id) VALUES (2, 1)")
    await execute(app, "INSERT INTO complaints (user_id, route_id, description) VALUES (2, 1, 'bad')")
    await execute(app, "INSERT INTO reviews (route_id, user_id, rating, text) VALUES (1, 2, 5, 'ok')")
    await execute(app, "INSERT INTO route_views (route_id, user_id) VALUES (1, 2)")

    await execute(app, "DELETE FROM users WHERE id = 2")
    assert await scalar(app, "SELECT count(*) FROM likes") == 0
    assert await scalar(app, "SELECT count(*) FROM complaints") == 0
    assert await scalar(app, "SELECT count(*) FROM reviews") == 0
    assert await scalar(app, "SELECT count(*) FROM route_views") == 1
    assert await scalar(app, "SELECT user_id FROM route_views") is None

    await execute(app, "DELETE FROM users WHERE id = 1")
    assert await scalar(app, "SELECT count(*) FROM routes") == 0
    assert await scalar(app, "SELECT count(*) FROM route_views") == 0


async def test_likes_are_unique_per_user_and_route(app):
    await execute(
        app, "INSERT INTO users (id, email, username, password_hash) VALUES (1,'a@x.com','a','h')"
    )
    await execute(app, ROUTE_INSERT, id=1, name="r", author_id=1, duration=10, distance=100)
    await execute(app, "INSERT INTO likes (user_id, route_id) VALUES (1, 1)")
    with pytest.raises(IntegrityError):
        await execute(app, "INSERT INTO likes (user_id, route_id) VALUES (1, 1)")


async def test_reviews_are_unique_per_user_and_route(app):
    await execute(
        app,
        "INSERT INTO users (id, email, username, password_hash) "
        "VALUES (1,'a@x.com','a','h'),(2,'b@x.com','b','h')",
    )
    await execute(app, ROUTE_INSERT, id=1, name="r", author_id=1, duration=10, distance=100)
    await execute(app, "INSERT INTO reviews (route_id, user_id, rating, text) VALUES (1, 2, 5, '')")
    with pytest.raises(IntegrityError):
        await execute(
            app, "INSERT INTO reviews (route_id, user_id, rating, text) VALUES (1, 2, 4, '')"
        )


async def test_places_are_unique_per_source_and_external_id(app):
    await execute(
        app,
        "INSERT INTO places (source, external_id, name, category, lat, lng) "
        "VALUES ('osm', 'node/1', 'Cafe', 'food', 52.37, 4.89)",
    )
    with pytest.raises(IntegrityError):
        await execute(
            app,
            "INSERT INTO places (source, external_id, name, category, lat, lng) "
            "VALUES ('osm', 'node/1', 'Cafe again', 'food', 52.37, 4.89)",
        )


async def test_positive_counters_accept_zero_values(app):
    await execute(
        app, "INSERT INTO users (id, email, username, password_hash) VALUES (1,'a@x.com','a','h')"
    )
    await execute(
        app,
        "INSERT INTO routes (id, name, author_id, waypoints, route_geometry, duration, distance, "
        "likes_count, views_count, rating_count, rating_sum) "
        "VALUES (1, 'r', 1, '[]', '{\"type\":\"LineString\",\"coordinates\":[]}', 10, 100, 0, 0, 0, 0)",
    )
    assert await scalar(app, "SELECT bbox_min_lat FROM routes WHERE id = 1") == 0.0
