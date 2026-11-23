"""Organisation-owned department catalogue; preserve existing employee units."""

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        create table departments (
            org_id uuid not null references orgs(id) on delete cascade,
            name text not null check(length(btrim(name)) between 1 and 160),
            primary key(org_id,name)
        )
    """)
    # Copy exact legacy names before adding the reference constraint.
    op.execute("""
        insert into departments(org_id,name)
        select distinct org_id,department from employees
        where department is not null and btrim(department) <> ''
        on conflict do nothing
    """)
    op.execute("""
        insert into departments(org_id,name)
        select o.id,d.name from orgs o cross join
        (values ('منابع انسانی'),('IT'),('مالی'),('عملیات'),('فروش'),
                ('بازاریابی'),('پشتیبانی'),('فناوری')) as d(name)
        on conflict do nothing
    """)
    op.execute("alter table employees alter column department drop not null")
    op.execute("update employees set department=null where btrim(department)=''")
    op.execute("""
        alter table employees add constraint employees_department_fk
        foreign key(org_id,department) references departments(org_id,name)
    """)
    op.execute("create index employees_department_idx on employees(org_id,department)")
    op.execute("alter table departments enable row level security")
    op.execute("alter table departments force row level security")
    op.execute("revoke all on departments from public")
    scope = "org_id=(select nullif(current_setting('app.current_org_id',true),'')::uuid)"
    op.execute(
        f"create policy departments_isolation on departments for all to hr_app "
        f"using ({scope}) with check ({scope})"
    )
    op.execute("grant select,insert on departments to hr_app")


def downgrade():
    op.execute("alter table employees drop constraint employees_department_fk")
    op.execute("drop index employees_department_idx")
    op.execute("update employees set department='' where department is null")
    op.execute("alter table employees alter column department set not null")
    op.drop_table("departments")
