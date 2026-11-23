"""Daily deduplicated in-app reminders for overdue employment checklist tasks."""

import asyncio
import logging
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text

from app.models import Org
from app.notifications import notify
from app.people_models import EmploymentTask, EmploymentWorkflow
from app.rls import set_current_org


async def deliver_people_reminders(session_factory, *, now=None):
    today = (now or datetime.now(UTC)).astimezone(ZoneInfo("Asia/Tehran")).date()
    async with session_factory() as session:
        if not await session.scalar(select(func.to_regclass("employment_tasks"))):
            return
        org_ids = (await session.scalars(select(Org.id))).all()
    for org_id in org_ids:
        async with session_factory() as session:
            await set_current_org(session, org_id)
            rows = (
                await session.execute(
                    select(EmploymentTask, EmploymentWorkflow.created_by)
                    .join(
                        EmploymentWorkflow,
                        (EmploymentWorkflow.org_id == EmploymentTask.org_id)
                        & (EmploymentWorkflow.id == EmploymentTask.workflow_id),
                    )
                    .where(
                        EmploymentTask.org_id == org_id,
                        ~EmploymentTask.done,
                        EmploymentTask.due_date < today,
                        EmploymentWorkflow.status == "active",
                    )
                    .with_for_update(skip_locked=True)
                )
            ).all()
            for task, creator in rows:
                for recipient in {task.assignee_id, creator} - {None}:
                    await session.execute(
                        text("select set_config('app.current_user_id', :u, true)"),
                        {"u": str(recipient)},
                    )
                    await notify(
                        session,
                        org_id=org_id,
                        recipient_id=recipient,
                        kind="people_task_overdue",
                        dedupe_key=f"workflow:{task.workflow_id}:{task.id}:{today}",
                    )
            await session.commit()


async def run_people_reminders_forever(session_factory):
    while True:
        try:
            await deliver_people_reminders(session_factory)
        except Exception:
            logging.getLogger(__name__).exception("People reminder iteration failed")
        await asyncio.sleep(60)
