"""Route reviews: create/update/delete, rating aggregation, moderation."""

import logging
from datetime import UTC, datetime
from typing import Any

from redis.exceptions import RedisError
from sqlalchemy import delete, desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.db.models import Review, Role, Route, User
from app.schemas.reviews import ReviewCreate, ReviewOut, ReviewUpdate
from app.services import routes as routes_service

logger = logging.getLogger(__name__)

MAX_PAGE = 100
STAFF_ROLES = (Role.MANAGER.value, Role.ADMIN.value)


def _serialize(row: Any, viewer: User | None) -> dict[str, Any]:
    m = row._mapping
    return {
        "id": m["id"],
        "route_id": m["route_id"],
        "rating": m["rating"],
        "text": m["text"],
        "user": {
            "id": m["user_id"],
            "username": m["username"],
            "avatar_url": m["avatar_url"],
        },
        "is_mine": viewer is not None and m["user_id"] == viewer.id,
        "created_at": m["created_at"],
        "updated_at": m["updated_at"],
    }


def _columns():
    return (
        Review.id,
        Review.route_id,
        Review.user_id,
        Review.rating,
        Review.review_text.label("text"),
        Review.created_at,
        Review.updated_at,
        User.username,
        User.avatar_url,
    )


async def _summary(session: AsyncSession, route_id: int) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(Review.rating, func.count())
            .where(Review.route_id == route_id, Review.is_hidden.is_(False))
            .group_by(Review.rating)
        )
    ).all()
    distribution = {star: 0 for star in range(1, 6)}
    for rating, count in rows:
        distribution[int(rating)] = int(count)
    total = sum(distribution.values())
    average = (
        round(sum(star * n for star, n in distribution.items()) / total, 2) if total else 0.0
    )
    return {"average": average, "count": total, "distribution": distribution}


async def _my_review(session: AsyncSession, route_id: int, viewer: User | None) -> dict | None:
    if viewer is None:
        return None
    row = (
        await session.execute(
            select(*_columns())
            .select_from(Review)
            .join(User, User.id == Review.user_id)
            .where(Review.route_id == route_id, Review.user_id == viewer.id)
        )
    ).first()
    return _serialize(row, viewer) if row else None


async def list_reviews(
    session: AsyncSession,
    *,
    route_id: int,
    viewer: User | None,
    page: int = 1,
    limit: int = 20,
    sort: str = "new",
) -> dict[str, Any]:
    is_staff = viewer is not None and viewer.role in STAFF_ROLES
    conditions = [Review.route_id == route_id]
    if not is_staff:
        conditions.append(Review.is_hidden.is_(False))
    total = int(await session.scalar(select(func.count()).select_from(Review).where(*conditions)) or 0)
    order = desc(Review.created_at) if sort != "rating" else desc(Review.rating)
    rows = (
        await session.execute(
            select(*_columns())
            .select_from(Review)
            .join(User, User.id == Review.user_id)
            .where(*conditions)
            .order_by(order, desc(Review.id))
            .limit(min(limit, MAX_PAGE))
            .offset((page - 1) * min(limit, MAX_PAGE))
        )
    ).all()
    return {
        "items": [_serialize(row, viewer) for row in rows],
        "total": total,
        "page": page,
        "limit": min(limit, MAX_PAGE),
        "pages": (total + limit - 1) // limit if total else 0,
        "summary": await _summary(session, route_id),
        "my_review": await _my_review(session, route_id, viewer),
    }


async def _ensure_route(session: AsyncSession, route_id: int, viewer: User | None) -> Route:
    route = await session.get(Route, route_id)
    if route is None or not routes_service.can_view(route, viewer):
        raise NotFoundError("Route not found", code="route_not_found")
    return route


async def create_review(
    session: AsyncSession,
    redis,
    *,
    route_id: int,
    user: User,
    data: ReviewCreate,
) -> dict[str, Any]:
    await _ensure_route(session, route_id, user)
    review = Review(
        route_id=route_id,
        user_id=user.id,
        rating=data.rating,
        review_text=data.text,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    session.add(review)
    try:
        await session.flush()
        await routes_service.recalculate_rating(session, route_id)
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError(
            "You have already reviewed this route", code="review_exists"
        ) from exc
    await routes_service.bump_list_version(redis)
    row = (
        await session.execute(
            select(*_columns())
            .select_from(Review)
            .join(User, User.id == Review.user_id)
            .where(Review.id == review.id)
        )
    ).first()
    return _serialize(row, user)


def _may_moderate(review: Review, user: User) -> bool:
    return review.user_id == user.id or user.role in STAFF_ROLES


async def get_review(session: AsyncSession, review_id: int) -> Review | None:
    return await session.get(Review, review_id)


async def update_review(
    session: AsyncSession,
    redis,
    *,
    review: Review,
    editor: User,
    data: ReviewUpdate,
) -> dict[str, Any]:
    is_staff = editor.role in STAFF_ROLES
    if not _may_moderate(review, editor):
        raise ForbiddenError("You can only edit your own review", code="not_review_owner")
    own = review.user_id == editor.id
    # staff may hide a review, but only the author may rewrite someone's opinion
    if not own and data.model_fields_set - {"is_hidden"}:
        raise ForbiddenError("You can only moderate reviews", code="not_review_owner")
    if data.rating is not None:
        review.rating = data.rating
    if data.text is not None:
        review.review_text = data.text
    if data.is_hidden is not None and is_staff:
        review.is_hidden = data.is_hidden
    review.updated_at = datetime.now(UTC)
    await routes_service.recalculate_rating(session, review.route_id)
    await session.commit()
    await routes_service.bump_list_version(redis)
    row = (
        await session.execute(
            select(*_columns())
            .select_from(Review)
            .join(User, User.id == Review.user_id)
            .where(Review.id == review.id)
        )
    ).first()
    return _serialize(row, editor)


async def delete_review(session: AsyncSession, redis, *, review: Review, editor: User) -> None:
    if not _may_moderate(review, editor):
        raise ForbiddenError("You can only delete your own review", code="not_review_owner")
    route_id = review.route_id
    await session.execute(delete(Review).where(Review.id == review.id))
    await routes_service.recalculate_rating(session, route_id)
    await session.commit()
    await routes_service.bump_list_version(redis)


async def routes_reviews_count(session: AsyncSession, route_ids: list[int]) -> dict[int, int]:
    if not route_ids:
        return {}
    rows = (
        await session.execute(
            select(Review.route_id, func.count())
            .where(Review.route_id.in_(route_ids), Review.is_hidden.is_(False))
            .group_by(Review.route_id)
        )
    ).all()
    return {int(route_id): int(count) for route_id, count in rows}


async def top_reviewed_routes(session: AsyncSession, limit: int = 5) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(Route.id, Route.name, Route.rating_sum, Route.rating_count)
            .where(Route.is_public.is_(True), Route.is_hidden.is_(False), Route.rating_count > 0)
            .order_by(desc(Route.rating_sum), desc(Route.rating_count))
            .limit(limit)
        )
    ).all()
    return [
        {
            "route_id": row.id,
            "name": row.name,
            "average": round(row.rating_sum / row.rating_count, 2) if row.rating_count else 0.0,
            "count": row.rating_count,
        }
        for row in rows
    ]


__all__ = [
    "create_review",
    "delete_review",
    "get_review",
    "list_reviews",
    "ReviewOut",
    "update_review",
]

_ = (RedisError, logger)  # keep imports used for type checking/debugging


