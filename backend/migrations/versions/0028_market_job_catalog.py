"""Expose only public job ad fields to the job seeker's matching flow."""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The view uses the migration owner's read policy. Direct hr_app queries
    # still use the existing organization policy on the underlying table.
    op.execute("""
        create policy market_job_catalog_read on public.market_job_ads
        for select to current_user using (true)
    """)
    op.execute("""
        create view public.market_job_catalog with (security_barrier = true) as
        select distinct on (source, source_id)
            source, source_id, title, company, location, salary, published_on,
            left(description, 8000) as description, left(skills, 2000) as skills, url
        from public.market_job_ads
        order by source, source_id, published_on desc nulls last,
            (skills <> '') desc, length(description) desc, org_id
    """)
    op.execute("revoke all on public.market_job_catalog from public")
    op.execute("grant select on public.market_job_catalog to hr_app")


def downgrade() -> None:
    op.execute("drop view public.market_job_catalog")
    op.execute("drop policy market_job_catalog_read on public.market_job_ads")
