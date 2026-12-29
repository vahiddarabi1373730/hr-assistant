"""Poll durable collection timestamps independently of browser tabs and API requests."""

import asyncio
import logging

from sqlalchemy import select

from app.employer_job_collection import refresh_employer_ads
from app.employer_jobs import owner_directory
from app.market_job_categories import refresh_market_jobs
from app.models import Membership, Org, User

logger = logging.getLogger(__name__)


async def refresh_market(session_factory):
    async with session_factory() as session:
        organizations = (await session.scalars(select(Org.id))).all()

    async def refresh_one(org_id):
        try:
            await refresh_market_jobs(org_id)
        except Exception:
            logger.exception("Market ad refresh failed for organization %s", org_id)

    await asyncio.gather(*(refresh_one(org_id) for org_id in organizations))


async def refresh_employers(session_factory):
    async with session_factory() as session:
        owners = (
            await session.execute(
                select(Membership.org_id, Membership.user_id)
                .join(User, User.id == Membership.user_id)
                .where(User.is_active)
            )
        ).all()
    for org_id, user_id in owners:
        try:
            await asyncio.to_thread(refresh_employer_ads, owner_directory(org_id, user_id))
        except Exception:
            logger.exception("Employer ad refresh failed for %s/%s", org_id, user_id)


async def poll(session_factory, refresh):
    while True:
        try:
            await refresh(session_factory)
        except Exception:
            logger.exception("Unable to check scheduled collections: %s", refresh.__name__)
        await asyncio.sleep(60)


async def run_job_refreshes_forever(session_factory):
    async with asyncio.TaskGroup() as tasks:
        tasks.create_task(poll(session_factory, refresh_market))
        tasks.create_task(poll(session_factory, refresh_employers))
