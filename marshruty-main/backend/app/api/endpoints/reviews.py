from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.deps import CacheDep, CurrentUser, OptionalUser, SessionDep
from app.api.limits import rate_limit_ip, rate_limit_user
from app.core.errors import NotFoundError
from app.schemas.reviews import ReviewCreate, ReviewOut, ReviewPage, ReviewUpdate
from app.services import reviews as svc
from app.services import routes as routes_service

router = APIRouter(tags=["reviews"])

write_limit = Depends(rate_limit_user("review", "rate_limit_expensive_per_minute"))
read_limit = Depends(rate_limit_ip("review_read", "rate_limit_global_per_minute"))


async def _visible_route(session, route_id: int, viewer) -> None:
    route = await session.get(routes_service.Route, route_id)
    if route is None or not routes_service.can_view(route, viewer):
        raise NotFoundError("Route not found", code="route_not_found")


@router.get(
    "/routes/{route_id}/reviews",
    response_model=ReviewPage,
    dependencies=[read_limit],
)
async def list_reviews(
    route_id: int,
    session: SessionDep,
    viewer: OptionalUser,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    sort: Annotated[str, Query(pattern="^(new|rating)$")] = "new",
):
    await _visible_route(session, route_id, viewer)
    return await svc.list_reviews(
        session, route_id=route_id, viewer=viewer, page=page, limit=limit, sort=sort
    )


@router.post(
    "/routes/{route_id}/reviews",
    response_model=ReviewOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[write_limit],
)
async def create_review(
    route_id: int,
    payload: ReviewCreate,
    user: CurrentUser,
    session: SessionDep,
    redis: CacheDep,
):
    return await svc.create_review(session, redis, route_id=route_id, user=user, data=payload)


@router.put("/reviews/{review_id}", response_model=ReviewOut, dependencies=[write_limit])
async def update_review(
    review_id: int,
    payload: ReviewUpdate,
    user: CurrentUser,
    session: SessionDep,
    redis: CacheDep,
):
    review = await svc.get_review(session, review_id)
    if review is None:
        raise NotFoundError("Review not found", code="review_not_found")
    return await svc.update_review(session, redis, review=review, editor=user, data=payload)


@router.delete("/reviews/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_review(
    review_id: int,
    user: CurrentUser,
    session: SessionDep,
    redis: CacheDep,
) -> Response:
    review = await svc.get_review(session, review_id)
    if review is None:
        raise NotFoundError("Review not found", code="review_not_found")
    await svc.delete_review(session, redis, review=review, editor=user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
