"""Employee operations, independent of recruitment and application accounts."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class Department(Base):
    __tablename__ = "departments"
    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orgs.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(Text, primary_key=True)
    __table_args__ = (CheckConstraint("length(btrim(name)) between 1 and 160"),)


class Employee(Base):
    __tablename__ = "employees"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orgs.id", ondelete="CASCADE"))
    full_name: Mapped[str] = mapped_column(Text)
    department: Mapped[str | None] = mapped_column(Text)
    job_title: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        ForeignKeyConstraint(
            ["org_id", "department"],
            ["departments.org_id", "departments.name"],
            onupdate="CASCADE",
            name="employees_department_fk",
        ),
        Index("employees_org_idx", "org_id"),
        Index("employees_department_idx", "org_id", "department"),
    )


class EmploymentWorkflow(Base):
    __tablename__ = "employment_workflows"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orgs.id", ondelete="CASCADE"))
    employee_id: Mapped[uuid.UUID] = mapped_column()
    created_by: Mapped[uuid.UUID] = mapped_column()
    kind: Mapped[str] = mapped_column(Text)
    target_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, default="active")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        ForeignKeyConstraint(["org_id", "employee_id"], ["employees.org_id", "employees.id"]),
        ForeignKeyConstraint(
            ["org_id", "created_by"], ["memberships.org_id", "memberships.user_id"]
        ),
        CheckConstraint("kind in ('onboarding','offboarding')"),
        CheckConstraint("status in ('active','completed','cancelled')"),
        Index("employment_workflows_employee_idx", "org_id", "employee_id"),
        Index("employment_workflows_creator_idx", "org_id", "created_by"),
        Index(
            "employment_workflows_active_idx",
            "org_id",
            "employee_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )


class EmploymentTask(Base):
    __tablename__ = "employment_tasks"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orgs.id", ondelete="CASCADE"))
    workflow_id: Mapped[uuid.UUID] = mapped_column()
    title: Mapped[str] = mapped_column(Text)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column()
    due_date: Mapped[date | None] = mapped_column(Date)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "workflow_id"],
            ["employment_workflows.org_id", "employment_workflows.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "assignee_id"], ["memberships.org_id", "memberships.user_id"]
        ),
        Index("employment_tasks_workflow_idx", "org_id", "workflow_id"),
        Index("employment_tasks_assignee_idx", "org_id", "assignee_id", "due_date"),
    )


class EmployeeRequest(Base):
    __tablename__ = "employee_requests"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orgs.id", ondelete="CASCADE"))
    requester_id: Mapped[uuid.UUID] = mapped_column()
    assignee_id: Mapped[uuid.UUID | None] = mapped_column()
    category: Mapped[str] = mapped_column(Text)
    subject: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(Text, default="pending")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("org_id", "id"),
        ForeignKeyConstraint(
            ["org_id", "requester_id"], ["memberships.org_id", "memberships.user_id"]
        ),
        ForeignKeyConstraint(
            ["org_id", "assignee_id"], ["memberships.org_id", "memberships.user_id"]
        ),
        CheckConstraint(
            "category in ('employment_certificate','information_change','introduction','other')"
        ),
        CheckConstraint(
            "status in ('pending','in_progress','approved','rejected','completed','cancelled')"
        ),
        Index("employee_requests_requester_idx", "org_id", "requester_id", "created_at"),
        Index("employee_requests_assignee_idx", "org_id", "assignee_id", "status"),
    )


class RequestEntry(Base):
    __tablename__ = "employee_request_entries"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orgs.id", ondelete="CASCADE"))
    request_id: Mapped[uuid.UUID] = mapped_column()
    author_id: Mapped[uuid.UUID] = mapped_column()
    action: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "request_id"],
            ["employee_requests.org_id", "employee_requests.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "author_id"], ["memberships.org_id", "memberships.user_id"]
        ),
        Index("employee_request_entries_request_idx", "org_id", "request_id", "created_at"),
        Index("employee_request_entries_author_idx", "org_id", "author_id"),
    )
