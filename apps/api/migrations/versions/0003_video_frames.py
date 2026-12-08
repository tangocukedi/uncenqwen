import sqlalchemy as sa
from alembic import op

revision = "0003_video_frames"
down_revision = "0002_job_kind"


def upgrade() -> None:
    op.add_column("generation_jobs", sa.Column("num_frames", sa.Integer(), nullable=True))
    op.execute("UPDATE generation_jobs SET num_frames = 124 WHERE kind = 'video'")


def downgrade() -> None:
    op.drop_column("generation_jobs", "num_frames")
