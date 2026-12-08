"""Add workspace-specific names and visibility for job ad reference values."""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        create table market_job_references (
            org_id uuid not null references orgs(id) on delete cascade,
            kind text not null check (kind in ('categories', 'sources', 'cities')),
            value text not null check (char_length(value) between 1 and 160),
            name text not null check (char_length(name) between 1 and 160),
            hidden boolean not null default false,
            primary key (org_id, kind, value)
        )
    """)
    op.execute("alter table market_job_references enable row level security")
    op.execute("alter table market_job_references force row level security")
    op.execute("revoke all on market_job_references from public")
    op.execute("grant select, insert, update on market_job_references to hr_app")
    op.execute("""
        create policy market_job_references_isolation on market_job_references for all to hr_app
        using (org_id = (select nullif(current_setting('app.current_org_id', true), '')::uuid))
        with check (org_id = (select nullif(current_setting('app.current_org_id', true), '')::uuid))
    """)


def downgrade():
    op.drop_table("market_job_references")
