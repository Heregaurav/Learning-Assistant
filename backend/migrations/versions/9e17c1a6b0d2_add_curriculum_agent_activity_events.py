"""add persisted curriculum-agent activity events

Revision ID: 9e17c1a6b0d2
Revises: f821ab667a20
Create Date: 2026-11-29 18:56:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "9e17c1a6b0d2"
down_revision: Union[str, None] = "f821ab667a20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_execution_events",
        sa.Column("id", sa.String(length=255), primary_key=True),
        sa.Column(
            "generationJobId",
            sa.String(length=255),
            sa.ForeignKey("agent_generation_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "classroomId",
            sa.String(length=255),
            sa.ForeignKey("classrooms.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "createdBy",
            sa.String(length=255),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("eventType", sa.String(length=40), nullable=False),
        sa.Column("stepId", sa.String(length=120), nullable=False),
        sa.Column("stepName", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("durationMs", sa.Integer(), nullable=True),
        sa.UniqueConstraint("generationJobId", "sequence", name="uq_agent_event_job_sequence"),
    )
    op.create_index(
        "ix_agent_events_job_sequence",
        "agent_execution_events",
        ["generationJobId", "sequence"],
    )


def downgrade() -> None:
    op.drop_index("ix_agent_events_job_sequence", table_name="agent_execution_events")
    op.drop_table("agent_execution_events")
