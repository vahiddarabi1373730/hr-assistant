"""Employee lifecycle checklists and participant-private HR requests."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import exists, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.models import Membership, MembershipRole, OrgActivity, User
from app.notifications import notify
from app.people_models import (
    Department,
    Employee,
    EmployeeRequest,
    EmploymentTask,
    EmploymentWorkflow,
    RequestEntry,
)
from app.pipeline import owner_for
from app.resumes import SessionDep
from app.tenancy import TenantContextDep

router = APIRouter(prefix="/api/people", tags=["people-operations"])
Kind = Literal["onboarding", "offboarding"]
Category = Literal["employment_certificate", "information_change", "introduction", "other"]
RequestStatus = Literal["in_progress", "approved", "rejected", "completed", "cancelled"]
DEFAULT_TASKS = {
    "onboarding": [
        "دریافت مدارک و امضای قرارداد",
        "آماده‌سازی تجهیزات",
        "ایجاد دسترسی‌های سازمانی",
        "معرفی به تیم و برنامهٔ هفتهٔ اول",
        "آشنایی با قوانین و مزایا",
    ],
    "offboarding": [
        "انتقال کارها و مستندات",
        "تحویل تجهیزات و وسایل",
        "قطع دسترسی‌های سازمانی",
        "بررسی تعهدات و تسویه‌حساب",
        "گفت‌وگوی خروج",
    ],
}


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EmployeeInput(Input):
    full_name: str = Field(min_length=1, max_length=160)
    department: str = Field(default="", max_length=160)
    job_title: str = Field(default="", max_length=160)


class DepartmentInput(Input):
    name: str = Field(min_length=1, max_length=160)


class WorkflowInput(Input):
    employee_id: UUID
    kind: Kind
    target_date: date
    use_template: bool = True


class Version(Input):
    revision: int = Field(ge=1)


class WorkflowStatus(Version):
    status: Literal["completed", "cancelled"]


class TaskInput(Version):
    title: str = Field(min_length=1, max_length=300)
    assignee_id: UUID | None = None
    due_date: date | None = None


class TaskDone(Version):
    done: bool


class RequestInput(Input):
    category: Category
    subject: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)


class RequestTransition(Version):
    status: RequestStatus
    body: str = Field(default="", max_length=3000)


class Assignment(Version):
    assignee_id: UUID


class Comment(Input):
    body: str = Field(min_length=1, max_length=3000)


def admin(ctx):
    return ctx.membership.role == MembershipRole.ADMIN


def require_admin(ctx):
    if not admin(ctx):
        raise HTTPException(403, "PEOPLE_ADMIN_REQUIRED")


def current_revision(obj, revision):
    if obj.revision != revision:
        raise HTTPException(409, "PEOPLE_STALE")


def audit(session, ctx, action, **data):
    session.add(
        OrgActivity(org_id=ctx.org.id, actor_user_id=ctx.user.id, event_type=action, data=data)
    )


async def people_notify(session, ctx, recipient, kind, key):
    # ON CONFLICT reads recipient-private rows. Scope the trusted delivery and
    # restore the actor before returning to the request's normal queries.
    await session.execute(
        text("select set_config('app.current_user_id', :u, true)"), {"u": str(recipient)}
    )
    await notify(session, org_id=ctx.org.id, recipient_id=recipient, kind=kind, dedupe_key=key)
    await session.execute(
        text("select set_config('app.current_user_id', :u, true)"), {"u": str(ctx.user.id)}
    )


def values(obj, *fields):
    return {field: getattr(obj, field) for field in fields}


def employee_data(employee):
    return {
        **values(employee, "id", "full_name", "job_title"),
        "department": employee.department or "",
    }


async def employee_values(session, ctx, data):
    if data.department and not await session.scalar(
        select(Department.name)
        .where(Department.org_id == ctx.org.id, Department.name == data.department)
        .with_for_update(read=True, key_share=True)
    ):
        raise HTTPException(422, "PEOPLE_DEPARTMENT_INVALID")
    return {**data.model_dump(), "department": data.department or None}


@router.get("/departments")
async def departments(ctx: TenantContextDep, session: SessionDep) -> dict:
    require_admin(ctx)
    rows = (
        await session.execute(
            select(Department.name, func.count(Employee.id))
            .outerjoin(
                Employee,
                (Employee.org_id == Department.org_id) & (Employee.department == Department.name),
            )
            .where(Department.org_id == ctx.org.id)
            .group_by(Department.name)
            .order_by(Department.name)
        )
    ).all()
    return {"items": [{"name": name, "employee_count": count} for name, count in rows]}


@router.post("/departments", status_code=201)
async def create_department(
    data: DepartmentInput, ctx: TenantContextDep, session: SessionDep
) -> dict:
    require_admin(ctx)
    name = await session.scalar(
        insert(Department)
        .values(org_id=ctx.org.id, name=data.name)
        .on_conflict_do_nothing(index_elements=["org_id", "name"])
        .returning(Department.name)
    )
    if name is None:
        raise HTTPException(409, "PEOPLE_DEPARTMENT_EXISTS")
    audit(session, ctx, "department_created", name=data.name)
    await session.commit()
    return {"name": data.name}


async def department_for(session, ctx, name):
    item = await session.scalar(
        select(Department)
        .where(Department.org_id == ctx.org.id, Department.name == name)
        .with_for_update()
    )
    if item is None:
        raise HTTPException(404, "PEOPLE_NOT_FOUND")
    return item


@router.patch("/departments/{department_name:path}")
async def rename_department(
    department_name: str, data: DepartmentInput, ctx: TenantContextDep, session: SessionDep
) -> dict:
    require_admin(ctx)
    item = await department_for(session, ctx, department_name)
    item.name = data.name
    audit(session, ctx, "department_renamed", previous_name=department_name, name=data.name)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "PEOPLE_DEPARTMENT_EXISTS") from exc
        raise
    return {"name": data.name}


@router.delete("/departments/{department_name:path}")
async def delete_department(
    department_name: str, ctx: TenantContextDep, session: SessionDep
) -> dict:
    require_admin(ctx)
    item = await department_for(session, ctx, department_name)
    if await session.scalar(
        select(Employee.id)
        .where(Employee.org_id == ctx.org.id, Employee.department == department_name)
        .limit(1)
    ):
        raise HTTPException(409, "PEOPLE_DEPARTMENT_IN_USE")
    audit(session, ctx, "department_deleted", name=department_name)
    await session.delete(item)
    await session.commit()
    return {"deleted": True}


def task_data(task, ctx):
    return {
        **values(task, "id", "title", "assignee_id", "due_date", "done", "completed_at"),
        "can_complete": admin(ctx) or task.assignee_id == ctx.user.id,
        "overdue": not task.done and task.due_date is not None and task.due_date < local_today(),
    }


def local_today():
    return datetime.now(ZoneInfo("Asia/Tehran")).date()


def workflow_scope(ctx):
    scope = EmploymentWorkflow.org_id == ctx.org.id
    if not admin(ctx):
        scope &= exists().where(
            EmploymentTask.org_id == ctx.org.id,
            EmploymentTask.workflow_id == EmploymentWorkflow.id,
            EmploymentTask.assignee_id == ctx.user.id,
        )
    return scope


async def workflow_for(session, ctx, workflow_id, *, lock=False):
    stmt = select(EmploymentWorkflow).where(
        workflow_scope(ctx), EmploymentWorkflow.id == workflow_id
    )
    item = await session.scalar(stmt.with_for_update() if lock else stmt)
    if item is None:
        raise HTTPException(404, "PEOPLE_NOT_FOUND")
    return item


def editable(workflow):
    if workflow.status != "active":
        raise HTTPException(409, "PEOPLE_WORKFLOW_CLOSED")


async def workflow_detail(session, ctx, workflow):
    employee = await session.scalar(
        select(Employee).where(Employee.org_id == ctx.org.id, Employee.id == workflow.employee_id)
    )
    stmt = select(EmploymentTask).where(
        EmploymentTask.org_id == ctx.org.id, EmploymentTask.workflow_id == workflow.id
    )
    if not admin(ctx):
        stmt = stmt.where(EmploymentTask.assignee_id == ctx.user.id)
    tasks = (
        await session.scalars(
            stmt.order_by(
                EmploymentTask.done, EmploymentTask.due_date.asc().nulls_last(), EmploymentTask.id
            )
        )
    ).all()
    history = []
    if admin(ctx):
        history = (
            await session.scalars(
                select(OrgActivity)
                .where(
                    OrgActivity.org_id == ctx.org.id,
                    OrgActivity.data["workflow_id"].astext == str(workflow.id),
                )
                .order_by(OrgActivity.created_at.desc())
                .limit(100)
            )
        ).all()
    return {
        **values(workflow, "id", "kind", "target_date", "status", "revision", "created_at"),
        "employee": employee_data(employee),
        "can_manage": admin(ctx),
        "tasks": [task_data(t, ctx) for t in tasks],
        "history": [values(h, "id", "event_type", "created_at", "actor_user_id") for h in history],
    }


@router.get("/employees")
async def employees(ctx: TenantContextDep, session: SessionDep) -> dict:
    require_admin(ctx)
    rows = (
        await session.scalars(
            select(Employee)
            .where(Employee.org_id == ctx.org.id)
            .order_by(Employee.full_name, Employee.id)
        )
    ).all()
    return {"items": [employee_data(e) for e in rows]}


@router.post("/employees", status_code=201)
async def create_employee(data: EmployeeInput, ctx: TenantContextDep, session: SessionDep) -> dict:
    require_admin(ctx)
    employee = Employee(org_id=ctx.org.id, **await employee_values(session, ctx, data))
    session.add(employee)
    await session.flush()
    audit(session, ctx, "employee_created", employee_id=str(employee.id))
    result = employee_data(employee)
    await session.commit()
    return result


@router.put("/employees/{employee_id}")
async def edit_employee(
    employee_id: UUID, data: EmployeeInput, ctx: TenantContextDep, session: SessionDep
) -> dict:
    require_admin(ctx)
    # Lock the target department before the employee, matching rename/cascade order.
    changes = await employee_values(session, ctx, data)
    employee = await session.scalar(
        select(Employee)
        .where(Employee.org_id == ctx.org.id, Employee.id == employee_id)
        .with_for_update()
    )
    if employee is None:
        raise HTTPException(404, "PEOPLE_NOT_FOUND")
    for field, value in changes.items():
        setattr(employee, field, value)
    audit(session, ctx, "employee_updated", employee_id=str(employee.id))
    result = employee_data(employee)
    await session.commit()
    return result


@router.get("/workflows")
async def workflows(
    ctx: TenantContextDep,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    rows = (
        await session.execute(
            select(EmploymentWorkflow, Employee)
            .join(
                Employee,
                (Employee.org_id == EmploymentWorkflow.org_id)
                & (Employee.id == EmploymentWorkflow.employee_id),
            )
            .where(workflow_scope(ctx))
            .order_by(EmploymentWorkflow.created_at.desc(), EmploymentWorkflow.id)
            .offset(offset)
            .limit(limit)
        )
    ).all()
    ids = [w.id for w, _ in rows]
    counts = select(
        EmploymentTask.workflow_id,
        func.count(),
        func.count().filter(EmploymentTask.done),
        func.count().filter(~EmploymentTask.done & (EmploymentTask.due_date < local_today())),
    )
    counts = counts.where(EmploymentTask.org_id == ctx.org.id, EmploymentTask.workflow_id.in_(ids))
    if not admin(ctx):
        counts = counts.where(EmploymentTask.assignee_id == ctx.user.id)
    totals = (
        {
            r[0]: r[1:]
            for r in (await session.execute(counts.group_by(EmploymentTask.workflow_id))).all()
        }
        if ids
        else {}
    )
    return {
        "items": [
            {
                **values(w, "id", "kind", "target_date", "status", "revision"),
                "employee": employee_data(e),
                "task_count": totals.get(w.id, (0, 0, 0))[0],
                "done_count": totals.get(w.id, (0, 0, 0))[1],
                "overdue_count": totals.get(w.id, (0, 0, 0))[2],
            }
            for w, e in rows
        ]
    }


@router.post("/workflows", status_code=201)
async def create_workflow(data: WorkflowInput, ctx: TenantContextDep, session: SessionDep) -> dict:
    require_admin(ctx)
    employee = await session.scalar(
        select(Employee)
        .where(Employee.org_id == ctx.org.id, Employee.id == data.employee_id)
        .with_for_update()
    )
    if employee is None:
        raise HTTPException(404, "PEOPLE_NOT_FOUND")
    if await session.scalar(
        select(EmploymentWorkflow.id).where(
            EmploymentWorkflow.org_id == ctx.org.id,
            EmploymentWorkflow.employee_id == employee.id,
            EmploymentWorkflow.status == "active",
        )
    ):
        raise HTTPException(409, "PEOPLE_WORKFLOW_EXISTS")
    workflow = EmploymentWorkflow(
        org_id=ctx.org.id,
        created_by=ctx.user.id,
        employee_id=employee.id,
        kind=data.kind,
        target_date=data.target_date,
    )
    session.add(workflow)
    await session.flush()
    if data.use_template:
        for title in DEFAULT_TASKS[data.kind]:
            session.add(
                EmploymentTask(
                    org_id=ctx.org.id,
                    workflow_id=workflow.id,
                    title=title,
                    due_date=data.target_date,
                )
            )
    audit(session, ctx, "workflow_created", workflow_id=str(workflow.id))
    await session.flush()
    result = await workflow_detail(session, ctx, workflow)
    await session.commit()
    return result


@router.get("/workflows/{workflow_id}")
async def get_workflow(workflow_id: UUID, ctx: TenantContextDep, session: SessionDep) -> dict:
    return await workflow_detail(session, ctx, await workflow_for(session, ctx, workflow_id))


@router.post("/workflows/{workflow_id}/status")
async def workflow_status(
    workflow_id: UUID, data: WorkflowStatus, ctx: TenantContextDep, session: SessionDep
) -> dict:
    require_admin(ctx)
    item = await workflow_for(session, ctx, workflow_id, lock=True)
    current_revision(item, data.revision)
    editable(item)
    if data.status == "completed":
        count, remaining = (
            await session.execute(
                select(func.count(), func.count().filter(~EmploymentTask.done)).where(
                    EmploymentTask.org_id == ctx.org.id, EmploymentTask.workflow_id == item.id
                )
            )
        ).one()
        if not count or remaining:
            raise HTTPException(409, "PEOPLE_TASKS_REMAIN")
    item.status = data.status
    item.revision += 1
    audit(session, ctx, f"workflow_{data.status}", workflow_id=str(item.id))
    await session.flush()
    result = await workflow_detail(session, ctx, item)
    await session.commit()
    return result


async def task_for(session, ctx, workflow, task_id):
    task = await session.scalar(
        select(EmploymentTask).where(
            EmploymentTask.org_id == ctx.org.id,
            EmploymentTask.workflow_id == workflow.id,
            EmploymentTask.id == task_id,
        )
    )
    if task is None:
        raise HTTPException(404, "PEOPLE_NOT_FOUND")
    return task


async def save_task(session, ctx, workflow, data, task=None):
    current_revision(workflow, data.revision)
    editable(workflow)
    if data.assignee_id:
        await owner_for(session, ctx.org.id, data.assignee_id)
    if task is None:
        count = await session.scalar(
            select(func.count())
            .select_from(EmploymentTask)
            .where(EmploymentTask.org_id == ctx.org.id, EmploymentTask.workflow_id == workflow.id)
        )
        if count >= 100:
            raise HTTPException(409, "PEOPLE_TASK_LIMIT")
        task = EmploymentTask(org_id=ctx.org.id, workflow_id=workflow.id)
        session.add(task)
    previous = task.assignee_id
    for field, value in data.model_dump(exclude={"revision"}).items():
        setattr(task, field, value)
    workflow.revision += 1
    await session.flush()
    audit(session, ctx, "workflow_task_saved", workflow_id=str(workflow.id), task_id=str(task.id))
    if task.assignee_id and previous != task.assignee_id:
        await people_notify(
            session,
            ctx,
            task.assignee_id,
            "people_task_assigned",
            f"workflow:{workflow.id}:{task.id}:{workflow.revision}",
        )
    await session.flush()
    result = await workflow_detail(session, ctx, workflow)
    await session.commit()
    return result


@router.post("/workflows/{workflow_id}/tasks", status_code=201)
async def add_task(
    workflow_id: UUID, data: TaskInput, ctx: TenantContextDep, session: SessionDep
) -> dict:
    require_admin(ctx)
    return await save_task(
        session, ctx, await workflow_for(session, ctx, workflow_id, lock=True), data
    )


@router.put("/workflows/{workflow_id}/tasks/{task_id}")
async def edit_task(
    workflow_id: UUID, task_id: UUID, data: TaskInput, ctx: TenantContextDep, session: SessionDep
) -> dict:
    require_admin(ctx)
    workflow = await workflow_for(session, ctx, workflow_id, lock=True)
    return await save_task(
        session, ctx, workflow, data, await task_for(session, ctx, workflow, task_id)
    )


@router.delete("/workflows/{workflow_id}/tasks/{task_id}")
async def delete_task(
    workflow_id: UUID, task_id: UUID, data: Version, ctx: TenantContextDep, session: SessionDep
) -> dict:
    require_admin(ctx)
    workflow = await workflow_for(session, ctx, workflow_id, lock=True)
    current_revision(workflow, data.revision)
    editable(workflow)
    await session.delete(await task_for(session, ctx, workflow, task_id))
    workflow.revision += 1
    audit(session, ctx, "workflow_task_removed", workflow_id=str(workflow.id), task_id=str(task_id))
    await session.flush()
    result = await workflow_detail(session, ctx, workflow)
    await session.commit()
    return result


@router.patch("/workflows/{workflow_id}/tasks/{task_id}/done")
async def complete_task(
    workflow_id: UUID, task_id: UUID, data: TaskDone, ctx: TenantContextDep, session: SessionDep
) -> dict:
    workflow = await workflow_for(session, ctx, workflow_id, lock=True)
    current_revision(workflow, data.revision)
    editable(workflow)
    task = await task_for(session, ctx, workflow, task_id)
    if not admin(ctx) and task.assignee_id != ctx.user.id:
        raise HTTPException(403, "PEOPLE_ASSIGNEE_REQUIRED")
    task.done = data.done
    task.completed_at = datetime.now(UTC) if data.done else None
    workflow.revision += 1
    audit(
        session,
        ctx,
        "workflow_task_completed" if data.done else "workflow_task_reopened",
        workflow_id=str(workflow.id),
        task_id=str(task.id),
    )
    await session.flush()
    result = await workflow_detail(session, ctx, workflow)
    await session.commit()
    return result


def request_scope(ctx):
    scope = EmployeeRequest.org_id == ctx.org.id
    if not admin(ctx):
        scope &= or_(
            EmployeeRequest.requester_id == ctx.user.id, EmployeeRequest.assignee_id == ctx.user.id
        )
    return scope


async def request_for(session, ctx, request_id, *, lock=False):
    stmt = select(EmployeeRequest).where(request_scope(ctx), EmployeeRequest.id == request_id)
    item = await session.scalar(stmt.with_for_update() if lock else stmt)
    if item is None:
        raise HTTPException(404, "PEOPLE_NOT_FOUND")
    return item


def request_data(item, ctx):
    return {
        **values(
            item,
            "id",
            "category",
            "subject",
            "description",
            "status",
            "revision",
            "requester_id",
            "assignee_id",
            "created_at",
        ),
        "can_handle": admin(ctx) or item.assignee_id == ctx.user.id,
        "can_assign": admin(ctx),
        "is_requester": item.requester_id == ctx.user.id,
    }


async def request_detail(session, ctx, item):
    entries = (
        await session.scalars(
            select(RequestEntry)
            .where(RequestEntry.org_id == ctx.org.id, RequestEntry.request_id == item.id)
            .order_by(RequestEntry.created_at, RequestEntry.id)
        )
    ).all()
    return {
        **request_data(item, ctx),
        "entries": [
            values(e, "id", "author_id", "action", "body", "status", "created_at") for e in entries
        ],
    }


async def entry(session, ctx, item, action, body=""):
    session.add(
        RequestEntry(
            org_id=ctx.org.id,
            request_id=item.id,
            author_id=ctx.user.id,
            action=action,
            body=body,
            status=item.status,
        )
    )
    await session.flush()
    for recipient in {item.requester_id, item.assignee_id} - {None, ctx.user.id}:
        await people_notify(
            session, ctx, recipient, "people_request_updated", f"request:{item.id}:{item.revision}"
        )


@router.get("/requests")
async def requests(
    ctx: TenantContextDep,
    session: SessionDep,
    view: Literal["all", "mine", "assigned"] = "all",
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    stmt = select(EmployeeRequest).where(request_scope(ctx))
    if view == "mine":
        stmt = stmt.where(EmployeeRequest.requester_id == ctx.user.id)
    elif view == "assigned":
        stmt = stmt.where(EmployeeRequest.assignee_id == ctx.user.id)
    items = (
        await session.scalars(
            stmt.order_by(EmployeeRequest.created_at.desc(), EmployeeRequest.id)
            .offset(offset)
            .limit(limit)
        )
    ).all()
    return {"items": [request_data(i, ctx) for i in items]}


@router.post("/requests", status_code=201)
async def create_request(data: RequestInput, ctx: TenantContextDep, session: SessionDep) -> dict:
    assignee = await session.scalar(
        select(Membership.user_id)
        .join(User)
        .where(
            Membership.org_id == ctx.org.id,
            Membership.role == MembershipRole.ADMIN,
            User.is_active.is_(True),
        )
        .order_by(Membership.created_at, Membership.user_id)
        .limit(1)
    )
    item = EmployeeRequest(
        org_id=ctx.org.id, requester_id=ctx.user.id, assignee_id=assignee, **data.model_dump()
    )
    session.add(item)
    await session.flush()
    await entry(session, ctx, item, "created")
    result = await request_detail(session, ctx, item)
    await session.commit()
    return result


@router.get("/requests/{request_id}")
async def get_request(request_id: UUID, ctx: TenantContextDep, session: SessionDep) -> dict:
    return await request_detail(session, ctx, await request_for(session, ctx, request_id))


@router.post("/requests/{request_id}/status")
async def request_status(
    request_id: UUID, data: RequestTransition, ctx: TenantContextDep, session: SessionDep
) -> dict:
    item = await request_for(session, ctx, request_id, lock=True)
    current_revision(item, data.revision)
    if data.status == "cancelled":
        allowed = item.requester_id == ctx.user.id or admin(ctx)
    else:
        allowed = admin(ctx) or item.assignee_id == ctx.user.id
        # Requesters cannot approve their own requests, including an Admin.
        if data.status in {"approved", "rejected"} and item.requester_id == ctx.user.id:
            allowed = False
    if not allowed:
        raise HTTPException(403, "PEOPLE_ASSIGNEE_REQUIRED")
    transitions = {
        "pending": {"in_progress", "approved", "rejected", "cancelled"},
        "in_progress": {"approved", "rejected", "cancelled"},
        "approved": {"completed"},
    }
    if data.status not in transitions.get(item.status, set()):
        raise HTTPException(409, "PEOPLE_INVALID_TRANSITION")
    if data.status == "rejected" and not data.body:
        raise HTTPException(422, "PEOPLE_REASON_REQUIRED")
    item.status = data.status
    item.revision += 1
    await entry(session, ctx, item, "status_changed", data.body)
    result = await request_detail(session, ctx, item)
    await session.commit()
    return result


@router.patch("/requests/{request_id}/assignee")
async def assign_request(
    request_id: UUID, data: Assignment, ctx: TenantContextDep, session: SessionDep
) -> dict:
    require_admin(ctx)
    item = await request_for(session, ctx, request_id, lock=True)
    current_revision(item, data.revision)
    if item.status in {"completed", "rejected", "cancelled"}:
        raise HTTPException(409, "PEOPLE_REQUEST_CLOSED")
    await owner_for(session, ctx.org.id, data.assignee_id)
    item.assignee_id = data.assignee_id
    item.revision += 1
    await entry(session, ctx, item, "assigned")
    result = await request_detail(session, ctx, item)
    await session.commit()
    return result


@router.post("/requests/{request_id}/comments", status_code=201)
async def add_comment(
    request_id: UUID, data: Comment, ctx: TenantContextDep, session: SessionDep
) -> dict:
    item = await request_for(session, ctx, request_id, lock=True)
    if item.status in {"completed", "rejected", "cancelled"}:
        raise HTTPException(409, "PEOPLE_REQUEST_CLOSED")
    item.revision += 1
    await entry(session, ctx, item, "comment", data.body)
    result = await request_detail(session, ctx, item)
    await session.commit()
    return result
