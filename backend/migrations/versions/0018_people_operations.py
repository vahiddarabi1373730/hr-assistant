"""Employee workflows and service requests. Revision 0018, after 0017."""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """
        CREATE TABLE employees (
        id UUID NOT NULL,
        org_id UUID NOT NULL,
        full_name TEXT NOT NULL,
        department TEXT NOT NULL,
        job_title TEXT NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        UNIQUE (org_id, id),
        FOREIGN KEY(org_id) REFERENCES orgs (id) ON DELETE CASCADE
        )
        """
    )
    op.execute("CREATE INDEX employees_org_idx ON employees (org_id)")
    op.execute(
        """
        CREATE TABLE employment_workflows (
        id UUID NOT NULL,
        org_id UUID NOT NULL,
        employee_id UUID NOT NULL,
        created_by UUID NOT NULL,
        kind TEXT NOT NULL,
        target_date DATE NOT NULL,
        status TEXT NOT NULL,
        revision INTEGER NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        UNIQUE (org_id, id),
        FOREIGN KEY(org_id, employee_id) REFERENCES employees (org_id, id),
        FOREIGN KEY(org_id, created_by) REFERENCES memberships (org_id, user_id),
        CHECK (kind in ('onboarding','offboarding')),
        CHECK (status in ('active','completed','cancelled')),
        FOREIGN KEY(org_id) REFERENCES orgs (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX employment_workflows_active_idx ON employment_workflows (org_id,
        employee_id) WHERE status = 'active'
        """
    )
    op.execute(
        "CREATE INDEX employment_workflows_creator_idx ON employment_workflows (org_id, created_by)"
    )
    op.execute(
        "CREATE INDEX employment_workflows_employee_idx "
        "ON employment_workflows (org_id, employee_id)"
    )
    op.execute(
        """
        CREATE TABLE employment_tasks (
        id UUID NOT NULL,
        org_id UUID NOT NULL,
        workflow_id UUID NOT NULL,
        title TEXT NOT NULL,
        assignee_id UUID,
        due_date DATE,
        done BOOLEAN NOT NULL,
        completed_at TIMESTAMP WITH TIME ZONE,
        PRIMARY KEY (id),
        FOREIGN KEY(org_id, workflow_id) REFERENCES employment_workflows (org_id, id) ON DELETE
        CASCADE,
        FOREIGN KEY(org_id, assignee_id) REFERENCES memberships (org_id, user_id),
        FOREIGN KEY(org_id) REFERENCES orgs (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX employment_tasks_assignee_idx "
        "ON employment_tasks (org_id, assignee_id, due_date)"
    )
    op.execute(
        "CREATE INDEX employment_tasks_workflow_idx ON employment_tasks (org_id, workflow_id)"
    )
    op.execute(
        """
        CREATE TABLE employee_requests (
        id UUID NOT NULL,
        org_id UUID NOT NULL,
        requester_id UUID NOT NULL,
        assignee_id UUID,
        category TEXT NOT NULL,
        subject TEXT NOT NULL,
        description TEXT NOT NULL,
        status TEXT NOT NULL,
        revision INTEGER NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        UNIQUE (org_id, id),
        FOREIGN KEY(org_id, requester_id) REFERENCES memberships (org_id, user_id),
        FOREIGN KEY(org_id, assignee_id) REFERENCES memberships (org_id, user_id),
        CHECK (category in
        ('employment_certificate','information_change','introduction','other')),
        CHECK (status in
        ('pending','in_progress','approved','rejected','completed','cancelled')),
        FOREIGN KEY(org_id) REFERENCES orgs (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX employee_requests_assignee_idx "
        "ON employee_requests (org_id, assignee_id, status)"
    )
    op.execute(
        """
        CREATE INDEX employee_requests_requester_idx ON employee_requests (org_id, requester_id,
        created_at)
        """
    )
    op.execute(
        """
        CREATE TABLE employee_request_entries (
        id UUID NOT NULL,
        org_id UUID NOT NULL,
        request_id UUID NOT NULL,
        author_id UUID NOT NULL,
        action TEXT NOT NULL,
        body TEXT NOT NULL,
        status TEXT,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        FOREIGN KEY(org_id, request_id) REFERENCES employee_requests (org_id, id) ON DELETE
        CASCADE,
        FOREIGN KEY(org_id, author_id) REFERENCES memberships (org_id, user_id),
        FOREIGN KEY(org_id) REFERENCES orgs (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        """
        CREATE INDEX employee_request_entries_author_idx ON employee_request_entries (org_id,
        author_id)
        """
    )
    op.execute(
        """
        CREATE INDEX employee_request_entries_request_idx ON employee_request_entries (org_id,
        request_id, created_at)
        """
    )
    scope = "org_id=(select nullif(current_setting('app.current_org_id',true),'')::uuid)"
    for table in (
        "employees",
        "employment_workflows",
        "employment_tasks",
        "employee_requests",
        "employee_request_entries",
    ):
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(f"revoke all on {table} from public")
        op.execute(
            f"create policy {table}_isolation on {table} for all to hr_app "
            f"using ({scope}) with check ({scope})"
        )
        op.execute(f"grant select,insert on {table} to hr_app")
    for table, columns in {
        "employees": "full_name,department,job_title",
        "employment_workflows": "status,revision,target_date",
        "employment_tasks": "title,assignee_id,due_date,done,completed_at",
        "employee_requests": "assignee_id,status,revision",
    }.items():
        op.execute(f"grant update({columns}) on {table} to hr_app")
    op.execute("grant delete on employment_tasks to hr_app")


def downgrade():
    for table in (
        "employee_request_entries",
        "employee_requests",
        "employment_tasks",
        "employment_workflows",
        "employees",
    ):
        op.drop_table(table)
