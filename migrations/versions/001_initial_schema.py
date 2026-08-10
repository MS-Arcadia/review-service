from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Apply the migration - create all tables"""

    # ============ Reviews Table ============
    op.create_table(
        "reviews",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("author_id", sa.String(36), nullable=False),
        sa.Column("game_id", sa.String(36), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("sentiment", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="ACTIVE"),
        sa.Column("like_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("dislike_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("edited_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "idx_reviews_game_status",
        "reviews",
        ["game_id", "status"],
        unique=False,
    )
    op.create_index(
        "idx_reviews_author_status",
        "reviews",
        ["author_id", "status"],
        unique=False,
    )

    # ============ Reactions Table ============
    op.create_table(
        "reactions",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("review_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("reaction_type", sa.String(10), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "idx_reactions_review_user",
        "reactions",
        ["review_id", "user_id"],
        unique=True,
    )
    op.create_index(
        "idx_reactions_user",
        "reactions",
        ["user_id"],
        unique=False,
    )

    # ============ Review Reports Table ============
    op.create_table(
        "review_reports",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("review_id", sa.String(36), nullable=False),
        sa.Column("reporter_id", sa.String(36), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="OPEN"),
        sa.Column(
            "created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "idx_reports_review",
        "review_reports",
        ["review_id"],
        unique=False,
    )
    op.create_index(
        "idx_reports_reporter",
        "review_reports",
        ["reporter_id"],
        unique=False,
    )
    op.create_index(
        "idx_reports_status",
        "review_reports",
        ["status"],
        unique=False,
    )

    # ============ Outbox Table ============
    op.create_table(
        "outbox",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("topic", sa.String(100), nullable=False),
        sa.Column("key", sa.String(100), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "idx_outbox_status_created",
        "outbox",
        ["status", "created_at"],
        unique=False,
    )

    # ============ Audit Log Table (Immutable) ============
    op.create_table(
        "audit_log",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("aggregate_id", sa.String(36), nullable=False),
        sa.Column("actor_id", sa.String(36), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "idx_audit_aggregate",
        "audit_log",
        ["aggregate_id"],
        unique=False,
    )
    op.create_index(
        "idx_audit_actor",
        "audit_log",
        ["actor_id"],
        unique=False,
    )


def downgrade() -> None:

    op.drop_table("audit_log")
    op.drop_table("outbox")
    op.drop_table("review_reports")
    op.drop_table("reactions")
    op.drop_table("reviews")
