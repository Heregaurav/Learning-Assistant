"""add curriculum agent jobs, execution steps, and video references

Revision ID: d4e21fc7b302
Revises: c1f58a2d9e01
Create Date: 2026-11-29 12:20:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d4e21fc7b302"
down_revision: Union[str, None] = "c1f58a2d9e01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_generation_jobs",
        sa.Column("id", sa.String(length=255), primary_key=True),
        sa.Column("classroomId", sa.String(length=255), sa.ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("curriculumId", sa.String(length=255), nullable=True),
        sa.Column("createdBy", sa.String(length=255), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="queued"),
        sa.Column("currentStage", sa.String(length=80), nullable=False, server_default="input_validation"),
        sa.Column("inputMetadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("executionPlan", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("executionState", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("generatedOutput", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("validationResult", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("errorDetails", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("createdAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updatedAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completedAt", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_agent_jobs_class_created", "agent_generation_jobs", ["classroomId", "createdAt"])
    op.create_index("ix_agent_jobs_status_created", "agent_generation_jobs", ["status", "createdAt"])

    op.create_table(
        "agent_execution_steps",
        sa.Column("id", sa.String(length=255), primary_key=True),
        sa.Column("generationJobId", sa.String(length=255), sa.ForeignKey("agent_generation_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stepType", sa.String(length=80), nullable=False),
        sa.Column("toolName", sa.String(length=120), nullable=True),
        sa.Column("inputMetadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("outputMetadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("executionStatus", sa.String(length=40), nullable=False, server_default="running"),
        sa.Column("retryCount", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errorMessage", sa.Text(), nullable=True),
        sa.Column("startedAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completedAt", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_agent_steps_job_started", "agent_execution_steps", ["generationJobId", "startedAt"])

    op.create_table(
        "agent_video_references",
        sa.Column("id", sa.String(length=255), primary_key=True),
        sa.Column("classroomId", sa.String(length=255), sa.ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("curriculumId", sa.String(length=255), nullable=True),
        sa.Column("moduleId", sa.String(length=255), nullable=False),
        sa.Column("videoId", sa.String(length=255), nullable=True),
        sa.Column("videoUrl", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False, server_default=""),
        sa.Column("channelName", sa.Text(), nullable=True),
        sa.Column("thumbnailUrl", sa.Text(), nullable=True),
        sa.Column("duration", sa.String(length=40), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("sourceType", sa.String(length=40), nullable=False, server_default="AI_RECOMMENDED"),
        sa.Column("discoveryMetadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("relevanceScore", sa.Float(), nullable=True),
        sa.Column("validationStatus", sa.String(length=40), nullable=False, server_default="pending"),
        sa.Column("approvalStatus", sa.String(length=40), nullable=False, server_default="pending"),
        sa.Column("publicationStatus", sa.String(length=40), nullable=False, server_default="draft"),
        sa.Column("createdBy", sa.String(length=255), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("generationJobId", sa.String(length=255), sa.ForeignKey("agent_generation_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("publishedAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("createdAt", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updatedAt", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("classroomId", "moduleId", "videoUrl", "generationJobId", name="uq_agent_video_reference"),
    )
    op.create_index("ix_agent_videos_class_module", "agent_video_references", ["classroomId", "moduleId"])
    op.create_index("ix_agent_videos_status", "agent_video_references", ["publicationStatus", "approvalStatus"])


def downgrade() -> None:
    op.drop_table("agent_video_references")
    op.drop_table("agent_execution_steps")
    op.drop_table("agent_generation_jobs")
