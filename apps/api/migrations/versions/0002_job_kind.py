import sqlalchemy as sa
from alembic import op

revision = "0002_job_kind"
down_revision = "0001_generation_jobs"


def upgrade() -> None:
    op.add_column(
        "generation_jobs", sa.Column("kind", sa.String(5), nullable=False, server_default="image")
    )


def downgrade() -> None:
    op.drop_column("generation_jobs", "kind")
