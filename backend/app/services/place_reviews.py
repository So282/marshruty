"""Reviews for places (cafés, parks, cathedrals, sights): CRUD + moderation."""

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, desc, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.db.models import Place, PlaceReview, Role, User
from app.schemas.place_reviews import PlaceReviewCreate, PlaceReviewUpdate

logger = logging.getLogger(__name__)

MAX_PAGE = 100
STAFF_ROLES = (Role.MANAGER.value, Role.ADMIN.value)


def _serialize(row: Any, viewer: User | None) -> dict[str, Any]:
    m = row._mapping
    return {
        "id": m["id"],
        "place_id": m["place_id"],
        "rating": m["rating"],
        "text": m["text"],
        "user": {
            "id": m["user_id"],
            "username": m["username"],
            "avatar_url": m["avatar_url"],
        },
        "is_mine": viewer is not None and m["user_id"] == viewer.id,
        "is_hidden": bool(m["is_hidden"]),
        "created_at": m["created_at"],
        "updated_at": m["updated_at"],
    }


def _columns():
    return (
        PlaceReview.id,
        PlaceReview.place_id,
        PlaceReview.user_id,
        PlaceReview.rating,
        PlaceReview.review_text.label("text"),
        PlaceReview.is_hidden,
        PlaceReview.created_at,
        PlaceReview.updated_at,
        User.username,
        User.avatar_url,
    )


async def _summary(session: AsyncSession, place_id: int) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(PlaceReview.rating, func.count())
            .where(PlaceReview.place_id == place_id, PlaceReview.is_hidden.is_(False))
            .group_by(PlaceReview.rating)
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


async def _my_review(session: AsyncSession, place_id: int, viewer: User | None) -> dict | None:
    if viewer is None:
        return None
    row = (
        await session.execute(
            select(*_columns())
            .select_from(PlaceReview)
            .join(User, User.id == PlaceReview.user_id)
            .where(PlaceReview.place_id == place_id, PlaceReview.user_id == viewer.id)
        )
    ).first()
    return _serialize(row, viewer) if row else None


async def list_place_reviews(
    session: AsyncSession,
    *,
    place_id: int,
    viewer: User | None,
    page: int = 1,
    limit: int = 20,
    sort: str = "new",
) -> dict[str, Any]:
    is_staff = viewer is not None and viewer.role in STAFF_ROLES
    conditions = [PlaceReview.place_id == place_id]
    if not is_staff:
        conditions.append(PlaceReview.is_hidden.is_(False))
    total = int(
        await session.scalar(select(func.count()).select_from(PlaceReview).where(*conditions)) or 0
    )
    order = desc(PlaceReview.created_at) if sort != "rating" else desc(PlaceReview.rating)
    rows = (
        await session.execute(
            select(*_columns())
            .select_from(PlaceReview)
            .join(User, User.id == PlaceReview.user_id)
            .where(*conditions)
            .order_by(order, desc(PlaceReview.id))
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
        "summary": await _summary(session, place_id),
        "my_review": await _my_review(session, place_id, viewer),
    }


async def _ensure_place(session: AsyncSession, place_id: int) -> Place:
    place = await session.get(Place, place_id)
    if place is None:
        raise NotFoundError("Place not found", code="place_not_found")
    return place


async def recalculate_place_rating(session: AsyncSession, place_id: int) -> tuple[int, int]:
    row = (
        await session.execute(
            select(func.count(), func.coalesce(func.sum(PlaceReview.rating), 0)).where(
                PlaceReview.place_id == place_id, PlaceReview.is_hidden.is_(False)
            )
        )
    ).one()
    count, total = int(row[0] or 0), int(row[1] or 0)
    await session.execute(
        update(Place)
        .where(Place.id == place_id)
        .values(rating_count=count, rating_sum=total)
        .execution_options(synchronize_session=False)
    )
    return count, total


async def get_place_review(session: AsyncSession, review_id: int) -> PlaceReview | None:
    return await session.get(PlaceReview, review_id)


async def create_place_review(
    session: AsyncSession,
    *,
    place_id: int,
    user: User,
    data: PlaceReviewCreate,
) -> dict[str, Any]:
    await _ensure_place(session, place_id)
    review = PlaceReview(
        place_id=place_id,
        user_id=user.id,
        rating=data.rating,
        review_text=data.text,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    session.add(review)
    try:
        await session.flush()
        await recalculate_place_rating(session, place_id)
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError(
            "You have already reviewed this place", code="review_exists"
        ) from exc
    row = (
        await session.execute(
            select(*_columns())
            .select_from(PlaceReview)
            .join(User, User.id == PlaceReview.user_id)
            .where(PlaceReview.id == review.id)
        )
    ).first()
    return _serialize(row, user)


async def update_place_review(
    session: AsyncSession,
    *,
    review: PlaceReview,
    editor: User,
    data: PlaceReviewUpdate,
) -> dict[str, Any]:
    is_staff = editor.role in STAFF_ROLES
    own = review.user_id == editor.id
    if not own and not is_staff:
        raise ForbiddenError("You can only edit your own review", code="not_review_owner")
    if not own and data.model_fields_set - {"is_hidden"}:
        raise ForbiddenError("You can only moderate reviews", code="not_review_owner")
    if data.rating is not None:
        review.rating = data.rating
    if data.text is not None:
        review.review_text = data.text
    if data.is_hidden is not None and is_staff:
        review.is_hidden = data.is_hidden
    review.updated_at = datetime.now(UTC)
    await recalculate_place_rating(session, review.place_id)
    await session.commit()
    row = (
        await session.execute(
            select(*_columns())
            .select_from(PlaceReview)
            .join(User, User.id == PlaceReview.user_id)
            .where(PlaceReview.id == review.id)
        )
    ).first()
    return _serialize(row, editor)


async def delete_place_review(
    session: AsyncSession, *, review: PlaceReview, editor: User
) -> None:
    own = review.user_id == editor.id
    if not own and editor.role not in STAFF_ROLES:
        raise ForbiddenError("You can only delete your own review", code="not_review_owner")
    place_id = review.place_id
    await session.execute(delete(PlaceReview).where(PlaceReview.id == review.id))
    await recalculate_place_rating(session, place_id)
    await session.commit()
