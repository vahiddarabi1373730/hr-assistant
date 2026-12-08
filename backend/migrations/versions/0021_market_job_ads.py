"""Add organisation-scoped public job ads and crawl status."""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        create table market_job_ads (
            org_id uuid not null references orgs(id) on delete cascade,
            source text not null check(source in ('jobinja', 'jobvision')),
            source_id text not null,
            title text not null,
            company text not null,
            location text not null,
            salary text not null,
            published_on date,
            description text not null,
            skills text not null,
            url text not null,
            topics text[] not null,
            primary key(org_id, source, source_id)
        )
    """)
    op.execute("""
        create index market_job_ads_org_published_idx
        on market_job_ads (org_id, published_on desc nulls last)
    """)
    op.execute("""
        create table market_job_crawls (
            org_id uuid primary key references orgs(id) on delete cascade,
            run_id uuid not null,
            topic text not null,
            state text not null check(state in ('running', 'finished', 'failed')),
            started_at timestamptz not null,
            counts jsonb not null,
            unavailable text[] not null
        )
    """)
    scope = "org_id=(select nullif(current_setting('app.current_org_id',true),'')::uuid)"
    for table in ("market_job_ads", "market_job_crawls"):
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(f"revoke all on {table} from public")
        op.execute(f"grant select,insert,update on {table} to hr_app")
        op.execute(
            f"create policy {table}_isolation on {table} for all to hr_app "
            f"using ({scope}) with check ({scope})"
        )


def downgrade():
    op.drop_table("market_job_crawls")
    op.drop_table("market_job_ads")
