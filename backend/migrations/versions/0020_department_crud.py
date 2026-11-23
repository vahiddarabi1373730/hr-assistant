"""Rename departments with employee references; grant narrow CRUD privileges."""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("alter table employees drop constraint employees_department_fk")
    op.execute("""
        alter table employees add constraint employees_department_fk
        foreign key(org_id,department) references departments(org_id,name) on update cascade
    """)
    op.execute("grant update(name),delete on departments to hr_app")


def downgrade():
    op.execute("revoke update(name),delete on departments from hr_app")
    op.execute("alter table employees drop constraint employees_department_fk")
    op.execute("""
        alter table employees add constraint employees_department_fk
        foreign key(org_id,department) references departments(org_id,name)
    """)
