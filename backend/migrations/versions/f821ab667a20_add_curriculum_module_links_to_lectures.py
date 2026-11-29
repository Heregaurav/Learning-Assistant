"""add curriculum module links to classroom lectures

Revision ID: f821ab667a20
Revises: d4e21fc7b302
Create Date: 2026-11-29 12:30:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f821ab667a20"
down_revision: Union[str, None] = "d4e21fc7b302"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("classroom_lectures", sa.Column("sourceType", sa.String(length=40), nullable=True))
    op.add_column(
        "classroom_lectures",
        sa.Column("moduleId", sa.String(length=255), sa.ForeignKey("curriculum_modules.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column(
        "classroom_lectures",
        sa.Column("generationJobId", sa.String(length=255), sa.ForeignKey("agent_generation_jobs.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_lectures_class_module", "classroom_lectures", ["classroomId", "moduleId"])


def downgrade() -> None:
    op.drop_index("ix_lectures_class_module", table_name="classroom_lectures")
    op.drop_column("classroom_lectures", "generationJobId")
    op.drop_column("classroom_lectures", "moduleId")
    op.drop_column("classroom_lectures", "sourceType")
