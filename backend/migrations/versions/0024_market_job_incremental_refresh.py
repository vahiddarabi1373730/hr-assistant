"""Track saved ads that are being checked outside the current Jobinja listing."""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "alter table market_job_category_entries add column listed boolean not null default true"
    )
    op.execute("grant delete on market_job_ads to hr_app")
    op.execute("""
        create policy market_job_ads_delete_jobinja on market_job_ads
        as restrictive for delete to hr_app using (source = 'jobinja')
    """)


def downgrade():
    op.execute("drop policy market_job_ads_delete_jobinja on market_job_ads")
    op.execute("revoke delete on market_job_ads from hr_app")
    op.drop_column("market_job_category_entries", "listed")
