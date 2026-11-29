"""Place reviews and place ratings.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-30
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

NOW = sa.text("now()")


def upgrade() -> None:
    op.add_column(
        "places",
        sa.Column("rating_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "places",
        sa.Column("rating_sum", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )

    op.create_table(
        "place_reviews",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("place_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.PrimaryKeyConstraint("id", name="pk_place_reviews"),
        sa.ForeignKeyConstraint(
            ["place_id"], ["places.id"], name="fk_place_reviews_place_id_places", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_place_reviews_user_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("user_id", "place_id", name="uq_place_reviews_user_place"),
        sa.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_place_reviews_rating_range"),
    )
    op.create_index("idx_place_reviews_place", "place_reviews", ["place_id", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_place_reviews_place", table_name="place_reviews")
    op.drop_table("place_reviews")
    op.drop_column("places", "rating_sum")
    op.drop_column("places", "rating_count")
