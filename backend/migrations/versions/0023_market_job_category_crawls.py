"""Persist resumable Jobinja category collection and associations to saved ads."""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("alter table market_job_ads add column categories text[] not null default '{}'")
    op.execute("""
        create table market_job_category_crawls (
            org_id uuid primary key references orgs(id) on delete cascade,
            lease_id uuid not null,
            category text not null,
            state text not null check(state in ('running', 'paused', 'finished')),
            next_url text,
            pages integer not null,
            expected integer,
            updated_at timestamptz not null,
            error text not null
        )
    """)
    op.execute("""
        create table market_job_category_entries (
            org_id uuid not null references market_job_category_crawls(org_id) on delete cascade,
            source_id text not null,
            url text not null,
            state text not null check(state in ('waiting', 'saved', 'gone', 'failed')),
            primary key (org_id, source_id)
        )
    """)
    op.execute("""
        create index market_job_category_entries_waiting
        on market_job_category_entries (org_id, source_id) where state = 'waiting'
    """)
    scope = "org_id = (select nullif(current_setting('app.current_org_id', true), '')::uuid)"
    for table in ("market_job_category_crawls", "market_job_category_entries"):
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(f"revoke all on {table} from public")
        op.execute(f"grant select, insert, update, delete on {table} to hr_app")
        op.execute(
            f"create policy {table}_isolation on {table} for all to hr_app "
            f"using ({scope}) with check ({scope})"
        )


def downgrade():
    op.drop_table("market_job_category_entries")
    op.drop_table("market_job_category_crawls")
    op.drop_column("market_job_ads", "categories")
