"""Add an editable skill catalogue and match saved ads against its current terms."""

import re

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

DEFAULT_SKILLS = (
    ("Angular", ["انگولار", "آنگولار", "انگولر"]),
    ("React", ["ری‌اکت", "ری اکت", "ریاکت"]),
    ("Vue.js", ["Vue", "ویو"]),
    ("TypeScript", ["تایپ‌اسکریپت", "تایپ اسکریپت"]),
    ("Python", ["پایتون"]),
    (".NET", ["دات‌نت", "دات نت", "ASP.NET"]),
    ("Frontend", ["Front-End", "Front End", "فرانت‌اند", "فرانت اند", "فرانتند"]),
)


def upgrade():
    op.execute("""
        create table market_job_skills (
            id uuid primary key,
            org_id uuid not null references orgs(id) on delete cascade,
            name text not null,
            name_key text not null,
            aliases text[] not null,
            unique (org_id, name_key)
        )
    """)
    insert = sa.text("""
        insert into market_job_skills (id, org_id, name, name_key, aliases)
        select gen_random_uuid(), id, :name, :key, :aliases from orgs
    """)
    for name, aliases in DEFAULT_SKILLS:
        op.execute(
            insert.bindparams(
                sa.bindparam("aliases", value=aliases, type_=sa.ARRAY(sa.Text)),
                name=name,
                key=name.lower(),
            )
        )
    op.execute("alter table market_job_skills enable row level security")
    op.execute("alter table market_job_skills force row level security")
    op.execute("revoke all on market_job_skills from public")
    op.execute("grant select, insert, update, delete on market_job_skills to hr_app")
    op.execute("""
        create policy market_job_skills_isolation on market_job_skills for all to hr_app
        using (org_id = (select nullif(current_setting('app.current_org_id', true), '')::uuid))
        with check (org_id = (select nullif(current_setting('app.current_org_id', true), '')::uuid))
    """)
    op.drop_column("market_job_ads", "topics")


def downgrade():
    op.execute("alter table market_job_ads add column topics text[] not null default '{}'")
    restore = sa.text("""
        update market_job_ads set topics = array_append(topics, :name)
        where lower(translate(title || E'\n' || description || E'\n' || skills,
                              'يىك‌ـ', 'ییک ')) ~ :pattern
    """)
    for name, aliases in DEFAULT_SKILLS:
        terms = (re.escape(term.lower().replace("‌", " ")) for term in (name, *aliases))
        op.execute(
            restore.bindparams(name=name, pattern=r"(?<!\w)(?:" + "|".join(terms) + r")(?!\w)")
        )
    op.execute("alter table market_job_ads alter column topics drop default")
    op.drop_table("market_job_skills")
