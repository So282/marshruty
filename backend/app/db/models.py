"""ORM models.

Portable between PostgreSQL (production) and SQLite (dev/demo/tests):
JSON columns use ``JSONB`` on PostgreSQL, geometry is stored as GeoJSON text
plus a bounding box / centroid used for fast radius filtering.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")


class Role(StrEnum):
    USER = "user"
    MANAGER = "manager"
    ADMIN = "admin"


class ComplaintStatus(StrEnum):
    PENDING = "pending"
    RESOLVED = "resolved"
    REJECTED = "rejected"


class User(Base):
    __tablename__ = "users"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (
        CheckConstraint("role IN ('user', 'manager', 'admin')", name="role_valid"),
        # case-insensitive username uniqueness (prevents "Admin" vs "admin" impersonation)
        Index("uq_users_username_lower", text("lower(username)"), unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    avatar_url: Mapped[str] = mapped_column(String(500), nullable=False, server_default="")
    bio: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    role: Mapped[str] = mapped_column(String(20), nullable=False, server_default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Route(Base):
    __tablename__ = "routes"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (
        CheckConstraint("duration >= 0", name="duration_non_negative"),
        CheckConstraint("distance >= 0", name="distance_non_negative"),
        CheckConstraint("views_count >= 0", name="views_non_negative"),
        CheckConstraint("likes_count >= 0", name="likes_non_negative"),
        CheckConstraint("rating_count >= 0", name="rating_count_non_negative"),
        CheckConstraint("rating_sum >= 0", name="rating_sum_non_negative"),
        Index("idx_routes_author", "author_id"),
        Index("idx_routes_public", "is_public"),
        Index("idx_routes_created", "created_at"),
        Index("idx_routes_center", "center_lat", "center_lng"),
        Index("idx_routes_city", "city"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    city: Mapped[str] = mapped_column(String(120), nullable=False, server_default="")
    waypoints: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False)
    # GeoJSON LineString, e.g. {"type": "LineString", "coordinates": [[lng, lat], ...]}
    route_geometry: Mapped[str] = mapped_column(Text, nullable=False)
    center_lat: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0"))
    center_lng: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0"))
    bbox_min_lat: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0"))
    bbox_min_lng: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0"))
    bbox_max_lat: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0"))
    bbox_max_lng: Mapped[float] = mapped_column(Float, nullable=False, server_default=text("0"))
    duration: Mapped[int] = mapped_column(Integer, nullable=False)
    distance: Mapped[int] = mapped_column(Integer, nullable=False)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    is_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    views_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    likes_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    rating_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    rating_sum: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Tag(Base):
    __tablename__ = "tags"
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    color: Mapped[str] = mapped_column(String(7), nullable=False, server_default="#2a7fff")


class RouteTag(Base):
    __tablename__ = "route_tags"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (Index("idx_route_tags_tag", "tag_id"),)

    route_id: Mapped[int] = mapped_column(
        ForeignKey("routes.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)


class Like(Base):
    __tablename__ = "likes"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (UniqueConstraint("user_id", "route_id", name="idx_likes_unique"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    route_id: Mapped[int] = mapped_column(
        ForeignKey("routes.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Review(Base):
    """One review per user per route; rating 1..5 plus an optional comment."""

    __tablename__ = "reviews"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="rating_range"),
        UniqueConstraint("user_id", "route_id", name="uq_reviews_user_route"),
        Index("idx_reviews_route", "route_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    route_id: Mapped[int] = mapped_column(
        ForeignKey("routes.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    # column stays "text" in the database; the attribute avoids shadowing sqlalchemy.text
    review_text: Mapped[str] = mapped_column("text", Text, nullable=False, server_default="")
    is_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Place(Base):
    """Cached OpenStreetMap point of interest (cafés, museums, parks, ...)."""

    __tablename__ = "places"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_places_source_external"),
        Index("idx_places_coords", "lat", "lng"),
        Index("idx_places_category", "category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(20), nullable=False, server_default="osm")
    external_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False, server_default="")
    city: Mapped[str] = mapped_column(String(120), nullable=False, server_default="")
    rating_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    rating_sum: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PlaceReview(Base):
    """One review per user per place; rating 1..5 plus an optional comment."""

    __tablename__ = "place_reviews"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="rating_range"),
        UniqueConstraint("user_id", "place_id", name="uq_place_reviews_user_place"),
        Index("idx_place_reviews_place", "place_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    place_id: Mapped[int] = mapped_column(
        ForeignKey("places.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    review_text: Mapped[str] = mapped_column("text", Text, nullable=False, server_default="")
    is_hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Complaint(Base):
    __tablename__ = "complaints"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'resolved', 'rejected')", name="status_valid"),
        Index("idx_complaints_status", "status"),
        # one open complaint per (user, route): race-safe anti-spam
        Index(
            "uq_complaints_pending_user_route",
            "user_id",
            "route_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
            sqlite_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    route_id: Mapped[int] = mapped_column(
        ForeignKey("routes.id", ondelete="CASCADE"), nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RouteView(Base):
    __tablename__ = "route_views"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (
        Index("idx_views_date", "viewed_at"),
        Index("idx_views_route", "route_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    route_id: Mapped[int] = mapped_column(
        ForeignKey("routes.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    viewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
