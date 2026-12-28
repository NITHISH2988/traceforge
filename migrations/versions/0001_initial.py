"""Initial traces, spans, and eval tables.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-28
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "traces",
        sa.Column("trace_id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("service_name", sa.String(128), nullable=False),
        sa.Column("started_at", sa.Float(), nullable=False),
        sa.Column("ended_at", sa.Float()),
        sa.Column("duration_ms", sa.Float()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("span_count", sa.Integer(), nullable=False),
        sa.Column("attributes", sa.Text(), nullable=False),
    )
    op.create_index("ix_traces_started_at", "traces", ["started_at"])
    op.create_index("ix_traces_status", "traces", ["status"])
    op.create_table(
        "spans",
        sa.Column("span_id", sa.String(32), primary_key=True),
        sa.Column("trace_id", sa.String(64), nullable=False),
        sa.Column("parent_span_id", sa.String(32)),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("started_at", sa.Float(), nullable=False),
        sa.Column("ended_at", sa.Float()),
        sa.Column("duration_ms", sa.Float()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error_message", sa.Text()),
        sa.Column("attributes", sa.Text(), nullable=False),
        sa.Column("events", sa.Text(), nullable=False),
        sa.Column("input", sa.Text()),
        sa.Column("output", sa.Text()),
    )
    op.create_index("ix_spans_trace_id", "spans", ["trace_id"])
    op.create_table(
        "eval_reports",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("eval_reports")
    op.drop_index("ix_spans_trace_id", table_name="spans")
    op.drop_table("spans")
    op.drop_index("ix_traces_status", table_name="traces")
    op.drop_index("ix_traces_started_at", table_name="traces")
    op.drop_table("traces")
