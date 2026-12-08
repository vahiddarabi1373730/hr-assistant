"""Store source-provided position details and qualifications for job ads."""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("alter table market_job_ads add column details jsonb")


def downgrade():
    op.drop_column("market_job_ads", "details")
