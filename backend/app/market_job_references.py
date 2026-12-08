"""Workspace-managed filters for the public job ads."""

import asyncio
import re
import uuid
from collections import Counter, defaultdict
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.job_crawler import normalized
from app.jobinja_categories import CategorySourceError, read_category_catalog
from app.market_job_models import IranCity, MarketJobAd, MarketJobReference
from app.market_jobs import SessionDep, city_text, normalized_text
from app.tenancy import TenantContextDep

router = APIRouter(prefix="/api/market-jobs/references", tags=["market job references"])
ReferenceKind = Literal["categories", "sources", "cities"]
ReferenceTerm = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]
ReferenceValue = Annotated[str, Query(min_length=1, max_length=160)]
SOURCE_NAMES = {"jobinja": "جابینجا", "jobvision": "جاب‌ویژن"}
SOURCE_CODE = re.compile(r"[a-z0-9][a-z0-9_-]{0,159}")


def reference_value(kind: ReferenceKind, value: str) -> str:
    value = value.strip()
    if kind == "cities":
        value = normalized(value)
    if not normalized(value) or "\x00" in value or len(value) > 160:
        raise HTTPException(422, "MARKET_JOB_REFERENCE_INVALID")
    if kind == "sources" and not SOURCE_CODE.fullmatch(value):
        raise HTTPException(422, "MARKET_JOB_SOURCE_CODE_INVALID")
    return value


class ReferenceName(BaseModel):
    name: ReferenceTerm

    @field_validator("name")
    @classmethod
    def validate_name(cls, name: str) -> str:
        if not normalized(name) or "\x00" in name:
            raise ValueError("Invalid display name")
        return name


class ReferenceCreate(ReferenceName):
    value: ReferenceTerm | None = None


class ReferenceItem(BaseModel):
    value: str
    name: str
    areas: list[str] | None = None


class ReferenceList(BaseModel):
    items: list[ReferenceItem]
    collectable: list[str] = Field(default_factory=list)
    provider_available: bool = True
    total: int | None = None


def search_key(text: str) -> str:
    return normalized(text).replace(" ", "")


async def city_references(org_id: uuid.UUID, session: AsyncSession) -> dict[str, ReferenceItem]:
    ad = MarketJobAd
    label = city_text(ad.location)
    value = normalized_text(label)
    rows = await session.execute(
        select(value, func.min(label)).where(ad.org_id == org_id, label != "").group_by(value)
    )
    items = {
        key: ReferenceItem(value=key, name=name) for key, name in rows if key and len(key) <= 160
    }

    catalog = await session.scalars(
        select(IranCity).order_by(IranCity.province, IranCity.county, IranCity.code)
    )
    by_name: dict[str, list[IranCity]] = defaultdict(list)
    for city in catalog:
        by_name[city.filter_value].append(city)
    for key, cities in by_name.items():
        province_counts = Counter(city.province for city in cities)
        areas = [
            f"{city.province}، {city.county}"
            if province_counts[city.province] > 1
            else city.province
            for city in cities
        ]
        items[key] = ReferenceItem(value=key, name=cities[0].name, areas=areas)
    return items


async def default_references(
    kind: ReferenceKind, org_id: uuid.UUID, session: AsyncSession
) -> tuple[dict[str, ReferenceItem], list[str], bool]:
    if kind == "sources":
        return (
            {value: ReferenceItem(value=value, name=name) for value, name in SOURCE_NAMES.items()},
            [],
            True,
        )
    if kind == "cities":
        return await city_references(org_id, session), [], True

    ad = MarketJobAd
    names = await session.scalars(
        select(func.unnest(ad.categories)).where(ad.org_id == org_id).distinct()
    )
    values = {name: ReferenceItem(value=name, name=name) for name in names if name}
    try:
        catalog = await asyncio.to_thread(read_category_catalog)
    except CategorySourceError:
        return values, [], False
    values.update({name: ReferenceItem(value=name, name=name) for name in catalog})
    return values, list(catalog), True


@router.get("/{kind}", response_model_exclude_none=True)
async def list_references(
    kind: ReferenceKind,
    ctx: TenantContextDep,
    session: SessionDep,
    search: Annotated[str, Query(max_length=160)] = "",
    limit: Annotated[int | None, Query(ge=1, le=50)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ReferenceList:
    values, collectable, available = await default_references(kind, ctx.org.id, session)
    overrides = await session.scalars(
        select(MarketJobReference).where(
            MarketJobReference.org_id == ctx.org.id, MarketJobReference.kind == kind
        )
    )
    for row in overrides:
        if row.hidden:
            values.pop(row.value, None)
        else:
            default = values.get(row.value)
            values[row.value] = ReferenceItem(
                value=row.value, name=row.name, areas=default.areas if default else None
            )
    query = search_key(search)
    items = sorted(
        (
            item
            for item in values.values()
            if not query
            or any(
                query in search_key(term) for term in (item.name, item.value, *(item.areas or []))
            )
        ),
        key=lambda item: (normalized(item.name), item.value),
    )
    return ReferenceList(
        items=items[offset : offset + limit] if limit is not None else items[offset:],
        collectable=[value for value in collectable if value in values],
        provider_available=available,
        total=len(items) if limit is not None else None,
    )


@router.post("/{kind}", status_code=201, response_model_exclude_none=True)
async def create_reference(
    kind: ReferenceKind, body: ReferenceCreate, ctx: TenantContextDep, session: SessionDep
) -> ReferenceItem:
    value = reference_value(kind, body.value or body.name)
    org_id = ctx.org.id
    previous = await session.get(MarketJobReference, (org_id, kind, value))
    if previous is None:
        defaults, _, _ = await default_references(kind, org_id, session)
        if value in defaults:
            raise HTTPException(409, "MARKET_JOB_REFERENCE_EXISTS")
    saved = await session.scalar(
        insert(MarketJobReference)
        .values(org_id=org_id, kind=kind, value=value, name=body.name)
        .on_conflict_do_update(
            index_elements=["org_id", "kind", "value"],
            where=MarketJobReference.hidden,
            set_={"name": body.name, "hidden": False},
        )
        .returning(MarketJobReference.value)
    )
    if saved is None:
        raise HTTPException(409, "MARKET_JOB_REFERENCE_EXISTS")
    await session.commit()
    return ReferenceItem(value=value, name=body.name)


async def change_reference(
    kind: ReferenceKind, value: str, org_id: uuid.UUID, session: AsyncSession, name: str | None
) -> None:
    previous = await session.get(MarketJobReference, (org_id, kind, value))
    if previous is not None:
        if previous.hidden:
            raise HTTPException(404, "MARKET_JOB_REFERENCE_NOT_FOUND")
        current_name = previous.name
    else:
        defaults, _, _ = await default_references(kind, org_id, session)
        default = defaults.get(value)
        if default is None:
            raise HTTPException(404, "MARKET_JOB_REFERENCE_NOT_FOUND")
        current_name = default.name

    changes = {"name": name} if name is not None else {"hidden": True}
    saved = await session.scalar(
        insert(MarketJobReference)
        .values(org_id=org_id, kind=kind, value=value, name=current_name)
        .values(**changes)
        .on_conflict_do_update(
            index_elements=["org_id", "kind", "value"],
            where=~MarketJobReference.hidden,
            set_=changes,
        )
        .returning(MarketJobReference.value)
    )
    if saved is None:
        raise HTTPException(404, "MARKET_JOB_REFERENCE_NOT_FOUND")
    await session.commit()


@router.put("/{kind}", response_model_exclude_none=True)
async def update_reference(
    kind: ReferenceKind,
    value: ReferenceValue,
    body: ReferenceName,
    ctx: TenantContextDep,
    session: SessionDep,
) -> ReferenceItem:
    value = reference_value(kind, value)
    await change_reference(kind, value, ctx.org.id, session, body.name)
    return ReferenceItem(value=value, name=body.name)


@router.delete("/{kind}", status_code=204)
async def delete_reference(
    kind: ReferenceKind, value: ReferenceValue, ctx: TenantContextDep, session: SessionDep
) -> Response:
    await change_reference(kind, reference_value(kind, value), ctx.org.id, session, None)
    return Response(status_code=204)
