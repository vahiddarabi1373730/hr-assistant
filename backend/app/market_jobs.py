"""Authenticated collection and browsing of external job ads."""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import String, func, literal, literal_column, or_, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.job_crawler import Job, JobDetails, normalized
from app.market_job_models import IranCity, MarketJobAd
from app.tenancy import TenantContextDep

router = APIRouter(prefix="/api/market-jobs", tags=["market jobs"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
Source = Literal["jobinja", "jobvision"]


class JobAdItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source: Source
    source_id: str
    title: str
    company: str
    location: str
    salary: str
    published_on: date | None
    description: str
    skills: str
    url: str
    details: JobDetails | None = None
    categories: list[str] = Field(default_factory=list)


class JobAdList(BaseModel):
    items: list[JobAdItem]
    total: int


async def store_job_ads(session: AsyncSession, org_id: uuid.UUID, ads: list[Job]) -> None:
    rows = {}
    for ad in ads:
        try:
            published_on = date.fromisoformat(ad["date_posted"][:10])
        except ValueError:
            published_on = None
        row = {
            key: value.replace("\x00", "")
            for key, value in ad.items()
            if isinstance(value, str) and key != "date_posted"
        }
        rows[ad["source"], ad["source_id"]] = {
            **row,
            "org_id": org_id,
            "published_on": published_on,
            "details": ad.get("details"),
        }
    if rows:
        statement = insert(MarketJobAd).values(list(rows.values()))
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=["org_id", "source", "source_id"],
                set_={
                    "details": func.coalesce(statement.excluded.details, MarketJobAd.details),
                    "description": func.coalesce(
                        func.nullif(statement.excluded.description, ""), MarketJobAd.description
                    ),
                    **{
                        key: statement.excluded[key]
                        for key in (
                            "title",
                            "company",
                            "location",
                            "salary",
                            "published_on",
                            "skills",
                            "url",
                        )
                    },
                },
            )
        )


def normalized_text(column):
    canonical = func.normalize(column, literal_column("NFKC"))
    persian = func.translate(canonical, "يىك‌ـ", "ییک ")
    collapsed = func.regexp_replace(func.lower(persian), r"[[:space:]]+", " ", "g")
    return func.trim(collapsed, type_=String)


def city_text(column):
    return func.trim(func.split_part(func.replace(column, ",", "،"), "،", 1))


def compact_city(column):
    return func.replace(func.regexp_replace(column, "^شهر ", ""), " ", "")


def ad_matches_city(city: str):
    ad = MarketJobAd
    first = normalized_text(city_text(ad.location))
    second = normalized_text(func.split_part(func.replace(ad.location, ",", "،"), "،", 2))
    # Jobinja can list the province before the city. Validate both against the
    # catalog to distinguish province-first and city-first location strings.
    location = tuple_(func.replace(first, " ", ""), compact_city(second))
    catalog = select(
        func.replace(normalized_text(IranCity.province), " ", ""),
        compact_city(IranCity.filter_value),
    )
    jobinja = ad.source == "jobinja"
    return or_(
        jobinja & location.in_(catalog.where(IranCity.filter_value == city)),
        (first == city) & ~(jobinja & location.in_(catalog)),
    )


@router.get("")
async def list_ads(
    ctx: TenantContextDep,
    session: SessionDep,
    category: Annotated[str, Query(max_length=160)] = "",
    source: Annotated[str, Query(max_length=160)] = "",
    city: Annotated[str, Query(max_length=160)] = "",
    search: Annotated[str, Query(max_length=120)] = "",
    location: Annotated[str, Query(max_length=80)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> JobAdList:
    ad = MarketJobAd
    conditions = [ad.org_id == ctx.org.id]
    if source:
        conditions.append(ad.source == source)
    if category:
        conditions.append(ad.categories.contains([category]))
    if city:
        conditions.append(ad_matches_city(normalized(city)))
    if location.strip():
        conditions.append(
            normalized_text(ad.location).contains(normalized(location), autoescape=True)
        )
    if search.strip():
        separator = literal(" ")
        content = (
            ad.title + separator + ad.company + separator + ad.description + separator + ad.skills
        )
        conditions.append(normalized_text(content).contains(normalized(search), autoescape=True))

    total = await session.scalar(select(func.count()).select_from(ad).where(*conditions))
    rows = await session.scalars(
        select(ad)
        .where(*conditions)
        .order_by(ad.published_on.desc().nulls_last(), ad.source, ad.source_id)
        .offset(offset)
        .limit(limit)
    )
    return JobAdList(items=[JobAdItem.model_validate(row) for row in rows], total=total or 0)
