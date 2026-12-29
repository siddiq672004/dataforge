"""add ETL job retry relationship

Revision ID: 23adc8dd9866
Revises: 7468b46e3178
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "23adc8dd9866"
down_revision: str | Sequence[str] | None = "7468b46e3178"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "etl_jobs",
        sa.Column("parent_job_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_etl_jobs_parent_job_id",
        "etl_jobs",
        ["parent_job_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_etl_jobs_parent_job_id_etl_jobs",
        "etl_jobs",
        "etl_jobs",
        ["parent_job_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_etl_jobs_parent_job_id_etl_jobs",
        "etl_jobs",
        type_="foreignkey",
    )
    op.drop_index(
        "ix_etl_jobs_parent_job_id",
        table_name="etl_jobs",
    )
    op.drop_column("etl_jobs", "parent_job_id")
