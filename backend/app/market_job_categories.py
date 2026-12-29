"""Authenticated, resumable collection of public Jobinja categories."""

import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import async_session_factory
from app.job_crawler import JOBINJA_DETAILS_VERSION
from app.jobinja_categories import (
    CategoryListing,
    CategorySourceError,
    jobinja_crawler,
    read_category_ad,
    read_category_catalog,
    read_listing,
)
from app.market_job_models import (
    MarketJobAd,
    MarketJobCategoryCrawl,
    MarketJobCategoryEntry,
    MarketJobReference,
)
from app.market_jobs import SessionDep, store_job_ads
from app.rls import set_current_org
from app.tenancy import TenantContextDep

router = APIRouter(prefix="/api/market-jobs", tags=["market job categories"])
logger = logging.getLogger(__name__)
LEASE = timedelta(minutes=3)
DETAIL_FAILURE_LIMIT = 5
Crawl = MarketJobCategoryCrawl
Entry = MarketJobCategoryEntry


class CategoryRequest(BaseModel):
    category: str = Field(min_length=1, max_length=160)


class CategoryStatus(BaseModel):
    state: Literal["idle", "discovering", "fetching", "paused", "finished"] = "idle"
    category: str = ""
    expected: int | None = None
    pages: int = 0
    found: int = 0
    saved: int = 0
    gone: int = 0
    failed: int = 0
    pending: int = 0
    processed: int = 0
    error: str = ""


class LeaseLost(Exception):
    pass


def lease_active(crawl: Crawl, now: datetime) -> bool:
    return crawl.state == "running" and crawl.updated_at > now - LEASE


async def category_status(session: AsyncSession, org_id: uuid.UUID) -> CategoryStatus:
    crawl = await session.get(Crawl, org_id)
    if crawl is None:
        return CategoryStatus()
    statement = (
        select(Entry.listed, Entry.state, func.count())
        .where(Entry.org_id == org_id)
        .group_by(Entry.listed, Entry.state)
    )
    counts = {(listed, state): count for listed, state, count in (await session.execute(statement))}
    pending = counts.get((True, "waiting"), 0) + counts.get((False, "waiting"), 0)
    if lease_active(crawl, datetime.now(UTC)):
        state = "discovering" if crawl.next_url else "fetching"
    else:
        state = "finished" if crawl.state == "finished" else "paused"
    return CategoryStatus(
        state=state,
        category=crawl.category,
        expected=crawl.expected,
        pages=crawl.pages,
        found=sum(count for (listed, _), count in counts.items() if listed),
        saved=counts.get((True, "saved"), 0),
        gone=counts.get((True, "gone"), 0) + counts.get((False, "gone"), 0),
        failed=counts.get((True, "failed"), 0) + counts.get((False, "failed"), 0),
        pending=pending,
        processed=sum(counts.values()) - pending,
        error=crawl.error,
    )


async def claim_category(
    session: AsyncSession,
    org_id: uuid.UUID,
    category: str,
    url: str | None = None,
) -> uuid.UUID:
    now = datetime.now(UTC)
    lease = uuid.uuid4()
    if url is not None:
        await session.execute(
            insert(Crawl)
            .values(
                org_id=org_id,
                lease_id=lease,
                category=category,
                state="running",
                next_url=url,
                pages=0,
                expected=None,
                updated_at=now,
                error="",
            )
            .on_conflict_do_nothing(index_elements=["org_id"])
        )
    crawl = await session.scalar(
        select(Crawl)
        .where(Crawl.org_id == org_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if crawl is None:
        raise HTTPException(422, "MARKET_JOB_CATEGORY_INVALID")
    if crawl.lease_id == lease:
        return lease
    if lease_active(crawl, now):
        raise HTTPException(409, "MARKET_JOB_CATEGORY_RUNNING")

    same_category = crawl.category == category
    resume = same_category and crawl.state != "finished"
    if same_category:
        retried = await session.execute(
            update(Entry)
            .where(Entry.org_id == org_id, Entry.state == "failed")
            .values(state="waiting")
        )
        resume = resume or retried.rowcount > 0
    if not resume:
        if url is None:
            raise HTTPException(422, "MARKET_JOB_CATEGORY_INVALID")
        await session.execute(delete(Entry).where(Entry.org_id == org_id))
        crawl.category = category
        crawl.next_url = url
        crawl.pages = 0
        crawl.expected = None
    else:
        ad = MarketJobAd
        missing_details = (
            select(ad.source_id)
            .where(
                ad.org_id == Entry.org_id,
                ad.source == "jobinja",
                ad.source_id == Entry.source_id,
                ad.details.contains({"version": JOBINJA_DETAILS_VERSION}).is_not(True),
            )
            .exists()
        )
        await session.execute(
            update(Entry)
            .where(Entry.org_id == org_id, Entry.state == "saved", Entry.listed, missing_details)
            .values(state="waiting")
        )
    crawl.lease_id = lease
    crawl.state = "running"
    crawl.updated_at = now
    crawl.error = ""
    return lease


@asynccontextmanager
async def checkpoint(org_id: uuid.UUID, lease: uuid.UUID):
    async with async_session_factory.begin() as session:
        await set_current_org(session, org_id)
        crawl = await session.scalar(
            select(Crawl)
            .where(Crawl.org_id == org_id, Crawl.lease_id == lease, Crawl.state == "running")
            .with_for_update()
        )
        if crawl is None:
            raise LeaseLost
        yield session, crawl
        crawl.updated_at = datetime.now(UTC)


async def record_listing_page(
    session: AsyncSession, crawl: Crawl, listing: CategoryListing
) -> None:
    org_id, category = crawl.org_id, crawl.category
    ad = MarketJobAd
    if listing.jobs:
        current_details = ad.details.contains({"version": JOBINJA_DETAILS_VERSION})
        stored = dict(
            (
                await session.execute(
                    select(ad.source_id, current_details).where(
                        ad.org_id == org_id, ad.source == "jobinja", ad.source_id.in_(listing.jobs)
                    )
                )
            ).all()
        )
        await session.execute(
            insert(Entry)
            .values(
                [
                    {
                        "org_id": org_id,
                        "source_id": identifier,
                        "url": url,
                        "state": "saved" if stored.get(identifier) else "waiting",
                    }
                    for identifier, url in listing.jobs.items()
                ]
            )
            .on_conflict_do_nothing(index_elements=["org_id", "source_id"])
        )
        if stored:
            await session.execute(
                update(ad)
                .where(
                    ad.org_id == org_id,
                    ad.source == "jobinja",
                    ad.source_id.in_(stored),
                    ~ad.categories.contains([category]),
                )
                .values(categories=func.array_append(ad.categories, category))
            )

    if crawl.expected is None:
        crawl.expected = listing.expected
    crawl.next_url = listing.next_url
    crawl.pages += 1
    if crawl.next_url is not None:
        return

    found = await session.scalar(
        select(func.count()).select_from(Entry).where(Entry.org_id == org_id, Entry.listed)
    )
    if found != crawl.expected or found != listing.expected:
        crawl.error = "listing_count_changed"
        return

    # Absence is a reason to check the saved URL. It can also mean a category change.
    is_listed = (
        select(Entry.source_id)
        .where(Entry.org_id == org_id, Entry.source_id == ad.source_id, Entry.listed)
        .exists()
    )
    await session.execute(
        insert(Entry)
        .from_select(
            ["org_id", "source_id", "url", "state", "listed"],
            select(ad.org_id, ad.source_id, ad.url, literal("waiting"), literal(False)).where(
                ad.org_id == org_id,
                ad.source == "jobinja",
                ad.categories.contains([category]),
                ~is_listed,
            ),
        )
        .on_conflict_do_nothing(index_elements=["org_id", "source_id"])
    )


async def collect_category(org_id: uuid.UUID, lease: uuid.UUID) -> None:
    try:
        with jobinja_crawler() as crawler:
            if not await asyncio.to_thread(crawler.setup):
                raise CategorySourceError("source_unavailable")
            consecutive_failures = 0
            while True:
                async with checkpoint(org_id, lease) as (session, crawl):
                    url, category = crawl.next_url, crawl.category
                    entry = None
                    if url is None:
                        entry = await session.scalar(
                            select(Entry)
                            .where(Entry.org_id == org_id, Entry.state == "waiting")
                            .order_by(Entry.source_id)
                            .limit(1)
                        )
                        if entry is None:
                            found = await session.scalar(
                                select(func.count())
                                .select_from(Entry)
                                .where(Entry.org_id == org_id, Entry.listed)
                            )
                            if crawl.expected is not None and found != crawl.expected:
                                crawl.error = "listing_count_changed"
                            crawl.state = "finished"
                            return

                if url is not None:
                    listing = await asyncio.to_thread(read_listing, crawler, url, category)
                    async with checkpoint(org_id, lease) as (session, crawl):
                        await record_listing_page(session, crawl, listing)
                    continue

                ad, state = await asyncio.to_thread(
                    read_category_ad, crawler, entry.url, entry.source_id
                )
                async with checkpoint(org_id, lease) as (session, _):
                    stored_ad = MarketJobAd
                    identity = (
                        stored_ad.org_id == org_id,
                        stored_ad.source == "jobinja",
                        stored_ad.source_id == entry.source_id,
                    )
                    if ad:
                        await store_job_ads(session, org_id, [ad])
                    if ad and entry.listed:
                        await session.execute(
                            update(stored_ad)
                            .where(*identity, ~stored_ad.categories.contains([category]))
                            .values(categories=func.array_append(stored_ad.categories, category))
                        )
                    if state == "gone":
                        await session.execute(delete(stored_ad).where(*identity))
                    await session.execute(
                        update(Entry)
                        .where(Entry.org_id == org_id, Entry.source_id == entry.source_id)
                        .values(state=state)
                    )
                consecutive_failures = consecutive_failures + 1 if state == "failed" else 0
                if consecutive_failures >= DETAIL_FAILURE_LIMIT:
                    logger.warning(
                        "Jobinja category paused after consecutive detail failures (HTTP %s)",
                        crawler.last_status,
                    )
                    raise CategorySourceError("detail_unavailable")
    except LeaseLost:
        return
    except asyncio.CancelledError:
        await pause_category(org_id, lease, "interrupted")
        raise
    except CategorySourceError as error:
        await pause_category(org_id, lease, str(error))
    except Exception:
        logger.exception("Jobinja category collection failed")
        await pause_category(org_id, lease, "interrupted")


async def pause_category(org_id: uuid.UUID, lease: uuid.UUID, reason: str) -> None:
    try:
        async with checkpoint(org_id, lease) as (_, crawl):
            crawl.state = "paused"
            crawl.error = reason
    except LeaseLost:
        return


@router.get("/categories")
async def list_categories(_: TenantContextDep) -> list[str]:
    try:
        return list(await asyncio.to_thread(read_category_catalog))
    except CategorySourceError as error:
        raise HTTPException(503, "MARKET_JOB_CATEGORY_SOURCE_UNAVAILABLE") from error


@router.get("/category-crawl")
async def get_category_crawl(ctx: TenantContextDep, session: SessionDep) -> CategoryStatus:
    return await category_status(session, ctx.org.id)


async def prepare_category(session: AsyncSession, org_id: uuid.UUID, category: str) -> uuid.UUID:
    reference = await session.get(MarketJobReference, (org_id, "categories", category))
    if reference and reference.hidden:
        raise HTTPException(422, "MARKET_JOB_CATEGORY_INVALID")
    current = await session.get(Crawl, org_id)
    if current and lease_active(current, datetime.now(UTC)):
        raise HTTPException(409, "MARKET_JOB_CATEGORY_RUNNING")
    existing = (
        await category_status(session, org_id) if current and current.category == category else None
    )
    url = None
    if existing is None or (existing.state == "finished" and not existing.failed):
        try:
            catalog = await asyncio.to_thread(read_category_catalog)
        except CategorySourceError as error:
            raise HTTPException(503, "MARKET_JOB_CATEGORY_SOURCE_UNAVAILABLE") from error
        url = catalog.get(category)
        if url is None:
            raise HTTPException(422, "MARKET_JOB_CATEGORY_INVALID")
    return await claim_category(session, org_id, category, url)


async def refresh_market_jobs(org_id: uuid.UUID) -> None:
    """Refresh the last category chosen by this organization, or resume its checkpoint."""
    async with async_session_factory.begin() as session:
        await set_current_org(session, org_id)
        crawl = await session.scalar(
            select(Crawl)
            .where(
                Crawl.org_id == org_id,
                Crawl.updated_at <= datetime.now(UTC) - timedelta(hours=2),
            )
            .with_for_update(skip_locked=True)
        )
        if crawl is None:
            return
        try:
            lease = await prepare_category(session, org_id, crawl.category)
        except HTTPException as error:
            if error.status_code == 422:
                return
            raise
    await collect_category(org_id, lease)


@router.post("/category-crawl", status_code=202)
async def start_category_crawl(
    body: CategoryRequest,
    tasks: BackgroundTasks,
    ctx: TenantContextDep,
    session: SessionDep,
) -> CategoryStatus:
    org_id = ctx.org.id
    category = body.category.strip()
    lease = await prepare_category(session, org_id, category)
    status = await category_status(session, org_id)
    await session.commit()
    tasks.add_task(collect_category, org_id, lease)
    return status
