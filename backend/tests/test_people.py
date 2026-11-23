"""Employee operations over HTTP, real migrations and the restricted Postgres role."""

from datetime import UTC, datetime, timedelta
from urllib.parse import quote
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.main import app
from app.people_reminders import deliver_people_reminders
from app.rls import set_current_org

from .test_ingest_api import PASSWORD, signup
from .test_notes_notifications import seed_member


async def employee(client):
    response = await client.post(
        "/api/people/employees",
        json={"full_name": "سارا احمدی", "department": "فناوری", "job_title": "توسعه‌دهنده"},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def workflow(client, *, use_template=True):
    person = await employee(client)
    response = await client.post(
        "/api/people/workflows",
        json={
            "employee_id": person["id"],
            "kind": "onboarding",
            "target_date": "2026-11-20",
            "use_template": use_template,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def member_client(admin_client, engine, email):
    me = (await admin_client.get("/api/me")).json()
    member_id = await seed_member(engine, me["org"]["id"], email)
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    response = await client.post("/auth/login", data={"username": email, "password": PASSWORD})
    assert response.status_code == 204, response.text
    cookies = client.cookies
    await client.aclose()
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", cookies=cookies
    ), member_id


async def test_workflow_template_revision_completion_and_closed_state(api_client):
    await signup(api_client, "people-admin@example.com", "People")
    w = await workflow(api_client)
    assert len(w["tasks"]) == 5 and w["can_manage"]
    response = await api_client.post(
        "/api/people/workflows",
        json={
            "employee_id": w["employee"]["id"],
            "kind": "offboarding",
            "target_date": "2026-12-01",
        },
    )
    assert response.status_code == 409
    response = await api_client.post(
        f"/api/people/workflows/{w['id']}/status",
        json={"status": "completed", "revision": w["revision"]},
    )
    assert response.status_code == 409
    for task in w["tasks"]:
        response = await api_client.patch(
            f"/api/people/workflows/{w['id']}/tasks/{task['id']}/done",
            json={"revision": w["revision"], "done": True},
        )
        assert response.status_code == 200, response.text
        w = response.json()
    response = await api_client.post(
        f"/api/people/workflows/{w['id']}/status", json={"revision": 1, "status": "completed"}
    )
    assert response.status_code == 409 and response.json()["detail"] == "PEOPLE_STALE"
    response = await api_client.post(
        f"/api/people/workflows/{w['id']}/status",
        json={"revision": w["revision"], "status": "completed"},
    )
    assert response.status_code == 200, response.text
    w = response.json()
    assert w["status"] == "completed"
    response = await api_client.post(
        f"/api/people/workflows/{w['id']}/tasks",
        json={"revision": w["revision"], "title": "کار جدید"},
    )
    assert response.status_code == 409
    assert any(e["event_type"] == "workflow_completed" for e in w["history"])


async def test_assigned_member_only_sees_and_completes_their_tasks(api_client, superuser_engine):
    await signup(api_client, "workflow-manager@example.com", "Workflow members")
    member, member_id = await member_client(api_client, superuser_engine, "it@example.com")
    async with member:
        w = await workflow(api_client)
        assert (await member.get("/api/people/workflows")).json()["items"] == []
        assert (await member.get(f"/api/people/workflows/{w['id']}")).status_code == 404
        task = w["tasks"][0]
        response = await api_client.put(
            f"/api/people/workflows/{w['id']}/tasks/{task['id']}",
            json={
                "revision": w["revision"],
                "title": task["title"],
                "assignee_id": member_id,
                "due_date": "2026-01-01",
            },
        )
        assert response.status_code == 200, response.text
        w = response.json()
        assigned = (await member.get(f"/api/people/workflows/{w['id']}")).json()
        assert len(assigned["tasks"]) == 1 and assigned["history"] == []
        assert not assigned["can_manage"]
        assert (await member.get("/api/people/employees")).status_code == 403
        response = await member.patch(
            f"/api/people/workflows/{w['id']}/tasks/{task['id']}/done",
            json={"revision": w["revision"], "done": True},
        )
        assert response.status_code == 200, response.text
        other = next(t for t in w["tasks"] if t["id"] != task["id"])
        response = await member.patch(
            f"/api/people/workflows/{w['id']}/tasks/{other['id']}/done",
            json={"revision": response.json()["revision"], "done": True},
        )
        assert response.status_code == 403
        inbox = (await member.get("/api/notifications")).json()["items"]
        assert any(n["href"] == f"/people/workflows/{w['id']}" for n in inbox)


async def test_request_approval_comments_privacy_reassignment_and_terminal_state(
    api_client, superuser_engine
):
    await signup(api_client, "requests-admin@example.com", "Requests")
    requester, requester_id = await member_client(api_client, superuser_engine, "staff@example.com")
    outsider, outsider_id = await member_client(api_client, superuser_engine, "other@example.com")
    async with requester, outsider:
        response = await requester.post(
            "/api/people/requests",
            json={
                "category": "employment_certificate",
                "subject": "گواهی اشتغال",
                "description": "برای بانک",
            },
        )
        assert response.status_code == 201, response.text
        r = response.json()
        assert r["requester_id"] == requester_id and r["status"] == "pending"
        assert (await outsider.get("/api/people/requests")).json()["items"] == []
        assert (await outsider.get(f"/api/people/requests/{r['id']}")).status_code == 404
        response = await requester.post(
            f"/api/people/requests/{r['id']}/status",
            json={"revision": r["revision"], "status": "approved"},
        )
        assert response.status_code == 403
        response = await api_client.patch(
            f"/api/people/requests/{r['id']}/assignee",
            json={"revision": r["revision"], "assignee_id": outsider_id},
        )
        assert response.status_code == 200, response.text
        r = response.json()
        response = await outsider.post(
            f"/api/people/requests/{r['id']}/comments", json={"body": "نام شعبه را بنویسید"}
        )
        assert response.status_code == 201, response.text
        r = response.json()
        for status in ("in_progress", "approved", "completed"):
            response = await outsider.post(
                f"/api/people/requests/{r['id']}/status",
                json={"revision": r["revision"], "status": status},
            )
            assert response.status_code == 200, response.text
            r = response.json()
        assert r["status"] == "completed" and len(r["entries"]) == 6
        response = await requester.post(
            f"/api/people/requests/{r['id']}/comments", json={"body": "متن"}
        )
        assert response.status_code == 409
        notifications = (await requester.get("/api/notifications")).json()["items"]
        assert any(n["href"] == f"/people/requests/{r['id']}" for n in notifications)


async def test_request_rejection_requires_reason_and_requester_can_cancel(
    api_client, superuser_engine
):
    await signup(api_client, "approval-admin@example.com", "Approval")
    member, _ = await member_client(api_client, superuser_engine, "requester@example.com")
    async with member:
        r = (
            await member.post(
                "/api/people/requests", json={"category": "other", "subject": "درخواست"}
            )
        ).json()
        url = f"/api/people/requests/{r['id']}/status"
        response = await api_client.post(
            url, json={"revision": 1, "status": "rejected", "body": " "}
        )
        assert response.status_code == 422
        response = await member.post(url, json={"revision": 1, "status": "cancelled"})
        assert response.status_code == 200
        r2 = (
            await member.post("/api/people/requests", json={"category": "other", "subject": "دوم"})
        ).json()
        response = await api_client.post(
            f"/api/people/requests/{r2['id']}/status",
            json={"revision": 1, "status": "rejected", "body": "مدارک ناقص است"},
        )
        assert response.status_code == 200
        assert response.json()["entries"][-1]["body"] == "مدارک ناقص است"


async def test_cross_tenant_http_and_rls(api_client, app_session_factory):
    await signup(api_client, "tenant-one@example.com", "One")
    w = await workflow(api_client)
    org_one = (await api_client.get("/api/me")).json()["org"]["id"]
    r = (
        await api_client.post(
            "/api/people/requests", json={"category": "other", "subject": "خصوصی"}
        )
    ).json()
    await api_client.post("/auth/logout")
    await signup(api_client, "tenant-two@example.com", "Two")
    org_two = (await api_client.get("/api/me")).json()["org"]["id"]
    assert (await api_client.get(f"/api/people/workflows/{w['id']}")).status_code == 404
    assert (await api_client.get(f"/api/people/requests/{r['id']}")).status_code == 404
    async with app_session_factory() as session:
        await set_current_org(session, UUID(org_two))
        for table in (
            "employees",
            "employment_workflows",
            "employment_tasks",
            "employee_requests",
            "employee_request_entries",
        ):
            assert await session.scalar(text(f"select count(*) from {table}")) == 0
        with pytest.raises(DBAPIError):
            await session.execute(
                text(
                    "insert into employees(id,org_id,full_name,department,job_title) "
                    "values(gen_random_uuid(),:org,'bad','','')"
                ),
                {"org": UUID(org_one)},
            )
        await session.rollback()


async def test_task_assignment_rejects_other_tenant_and_reminders_dedupe(
    api_client, app_session_factory, superuser_engine
):
    await signup(api_client, "reminder-admin@example.com", "Reminder")
    me = (await api_client.get("/api/me")).json()
    w = await workflow(api_client, use_template=False)
    response = await api_client.post(
        f"/api/people/workflows/{w['id']}/tasks",
        json={
            "revision": w["revision"],
            "title": "پیگیری",
            "assignee_id": me["id"],
            "due_date": (datetime.now(UTC) - timedelta(days=2)).date().isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    w = response.json()
    await deliver_people_reminders(app_session_factory)
    await deliver_people_reminders(app_session_factory)
    reminders = [
        n
        for n in (await api_client.get("/api/notifications")).json()["items"]
        if n["kind"] == "people_task_overdue"
    ]
    assert len(reminders) == 1
    await api_client.post(
        f"/api/people/workflows/{w['id']}/status",
        json={"revision": w["revision"], "status": "cancelled"},
    )
    await deliver_people_reminders(app_session_factory, now=datetime.now(UTC) + timedelta(days=1))
    reminders = [
        n
        for n in (await api_client.get("/api/notifications")).json()["items"]
        if n["kind"] == "people_task_overdue"
    ]
    assert len(reminders) == 1


async def test_invalid_people_input(api_client):
    await signup(api_client, "validation@example.com", "Validation")
    for body in ({"full_name": " "}, {"full_name": "نام", "candidate_id": "ignored"}):
        assert (await api_client.post("/api/people/employees", json=body)).status_code == 422
    for body in ({"category": "unknown", "subject": "متن"}, {"category": "other", "subject": " "}):
        assert (await api_client.post("/api/people/requests", json=body)).status_code == 422


async def test_departments_are_server_owned_validated_and_editable(api_client):
    await signup(api_client, "departments@example.com", "Departments")
    departments = await api_client.get("/api/people/departments")
    assert departments.status_code == 200
    assert "IT" in {item["name"] for item in departments.json()["items"]}
    custom = await api_client.post("/api/people/departments", json={"name": "واحد طراحی"})
    assert custom.status_code == 201
    response = await api_client.post(
        "/api/people/employees", json={"full_name": "کارمند", "department": "واحد طراحی"}
    )
    assert response.status_code == 201, response.text
    person = response.json()
    invalid = await api_client.put(
        f"/api/people/employees/{person['id']}",
        json={"full_name": "کارمند", "department": "نام دلخواه ثبت‌نشده"},
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"] == "PEOPLE_DEPARTMENT_INVALID"
    unchanged = (await api_client.get("/api/people/employees")).json()["items"][0]
    assert unchanged["department"] == "واحد طراحی"
    cleared = await api_client.put(
        f"/api/people/employees/{person['id']}", json={"full_name": "کارمند", "department": ""}
    )
    assert cleared.status_code == 200 and cleared.json()["department"] == ""


async def test_departments_are_tenant_scoped_and_admin_only(api_client, superuser_engine):
    await signup(api_client, "department-org-one@example.com", "One")
    await api_client.post("/api/people/departments", json={"name": "واحد اختصاصی سازمان اول"})
    member, _ = await member_client(api_client, superuser_engine, "dept-member@example.com")
    async with member:
        assert (await member.get("/api/people/departments")).status_code == 403
        assert (
            await member.post("/api/people/departments", json={"name": "غیرمجاز"})
        ).status_code == 403
    await api_client.post("/auth/logout")
    await signup(api_client, "department-org-two@example.com", "Two")
    items = (await api_client.get("/api/people/departments")).json()["items"]
    assert "واحد اختصاصی سازمان اول" not in {item["name"] for item in items}
    response = await api_client.post(
        "/api/people/employees",
        json={"full_name": "کارمند", "department": "واحد اختصاصی سازمان اول"},
    )
    assert response.status_code == 422


async def test_department_rename_preserves_employees_and_delete_requires_empty(api_client):
    await signup(api_client, "department-crud@example.com", "Department CRUD")
    person = await employee(api_client)
    name = person["department"]
    url = f"/api/people/departments/{quote(name, safe='')}"
    rows = (await api_client.get("/api/people/departments")).json()["items"]
    assert next(row for row in rows if row["name"] == name)["employee_count"] == 1
    blocked = await api_client.delete(url)
    assert blocked.status_code == 409 and blocked.json()["detail"] == "PEOPLE_DEPARTMENT_IN_USE"
    renamed = "پژوهش / توسعه"
    response = await api_client.patch(url, json={"name": renamed})
    assert response.status_code == 200, response.text
    people = (await api_client.get("/api/people/employees")).json()["items"]
    assert people[0]["department"] == renamed
    duplicate = await api_client.patch(
        f"/api/people/departments/{quote(renamed, safe='')}", json={"name": "IT"}
    )
    assert duplicate.status_code == 409
    assert (await api_client.get("/api/people/employees")).json()["items"][0][
        "department"
    ] == renamed
    await api_client.put(f"/api/people/employees/{person['id']}", json={"full_name": "سارا"})
    deleted = await api_client.delete(f"/api/people/departments/{quote(renamed, safe='')}")
    assert deleted.status_code == 200, deleted.text
    assert (await api_client.delete(url)).status_code == 404
    assert (
        await api_client.post("/api/people/departments", json={"name": "IT"})
    ).status_code == 409


async def test_department_catalogue_can_stay_empty_and_seed_new_organisations(api_client):
    await signup(api_client, "department-empty@example.com", "Empty catalogue")
    rows = (await api_client.get("/api/people/departments")).json()["items"]
    for row in rows:
        assert (
            await api_client.delete(f"/api/people/departments/{quote(row['name'], safe='')}")
        ).status_code == 200
    assert (await api_client.get("/api/people/departments")).json()["items"] == []
    await api_client.post("/api/people/employees", json={"full_name": "بدون واحد"})
    assert (await api_client.get("/api/people/departments")).json()["items"] == []
    response = await api_client.post("/api/organizations", json={"name": "سازمان تازه"})
    assert response.status_code == 201, response.text
    response = await api_client.get(
        "/api/people/departments", headers={"X-Organization-ID": response.json()["id"]}
    )
    assert len(response.json()["items"]) == 8


async def test_department_mutations_are_admin_and_tenant_scoped(api_client, superuser_engine):
    await signup(api_client, "department-permissions@example.com", "Permissions")
    await api_client.post("/api/people/departments", json={"name": "واحد محرمانه"})
    url = f"/api/people/departments/{quote('واحد محرمانه', safe='')}"
    member, _ = await member_client(api_client, superuser_engine, "no-dept-admin@example.com")
    async with member:
        assert (await member.patch(url, json={"name": "جدید"})).status_code == 403
        assert (await member.delete(url)).status_code == 403
    await api_client.post("/auth/logout")
    await signup(api_client, "department-other@example.com", "Other organisation")
    assert (await api_client.patch(url, json={"name": "جدید"})).status_code == 404
    assert (await api_client.delete(url)).status_code == 404
