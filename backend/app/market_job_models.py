"""Collected public job ads, reference data and category crawls."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


class MarketJobAd(Base):
    __tablename__ = "market_job_ads"

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orgs.id", ondelete="CASCADE"), primary_key=True
    )
    source: Mapped[str] = mapped_column(Text, primary_key=True)
    source_id: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    company: Mapped[str] = mapped_column(Text)
    location: Mapped[str] = mapped_column(Text)
    salary: Mapped[str] = mapped_column(Text)
    published_on: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str] = mapped_column(Text)
    skills: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    details: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    categories: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))

    __table_args__ = (
        CheckConstraint("source in ('jobinja', 'jobvision')"),
        Index("market_job_ads_org_published_idx", "org_id", published_on.desc().nulls_last()),
    )


class IranCity(Base):
    __tablename__ = "iran_cities"

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    filter_value: Mapped[str] = mapped_column(Text)
    province: Mapped[str] = mapped_column(Text)
    county: Mapped[str] = mapped_column(Text)


class MarketJobReference(Base):
    __tablename__ = "market_job_references"

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orgs.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    hidden: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))

    __table_args__ = (CheckConstraint("kind in ('categories', 'sources', 'cities')"),)


class MarketJobCategoryCrawl(Base):
    __tablename__ = "market_job_category_crawls"

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orgs.id", ondelete="CASCADE"), primary_key=True
    )
    lease_id: Mapped[uuid.UUID]
    category: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    next_url: Mapped[str | None] = mapped_column(Text)
    pages: Mapped[int]
    expected: Mapped[int | None]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    error: Mapped[str] = mapped_column(Text)

    __table_args__ = (CheckConstraint("state in ('running', 'paused', 'finished')"),)


class MarketJobCategoryEntry(Base):
    __tablename__ = "market_job_category_entries"

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("market_job_category_crawls.org_id", ondelete="CASCADE"), primary_key=True
    )
    source_id: Mapped[str] = mapped_column(Text, primary_key=True)
    url: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text)
    listed: Mapped[bool] = mapped_column(server_default=text("true"))

    __table_args__ = (
        CheckConstraint("state in ('waiting', 'saved', 'gone', 'failed')"),
        Index(
            "market_job_category_entries_waiting",
            "org_id",
            "source_id",
            postgresql_where=text("state = 'waiting'"),
        ),
    )
