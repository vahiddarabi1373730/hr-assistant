"""Scheduled collection uses saved tenant choices and existing employer sessions."""

import os
import subprocess
from contextlib import nullcontext
from types import SimpleNamespace

from sqlalchemy import text

from app import employer_job_collection as employer
from app import job_refresh
from app import market_job_categories as market
from app.jobinja_categories import CategoryListing

from .test_ingest_api import signup


async def test_market_refresh_respects_two_hours_and_previous_category(
    api_client, app_session_factory, monkeypatch
):
    seen = []
    category = "Engineering"
    url = "https://jobinja.ir/jobs?category=engineering"
    monkeypatch.setattr(market, "read_category_catalog", lambda: {category: url})
    monkeypatch.setattr(
        market, "jobinja_crawler", lambda: nullcontext(SimpleNamespace(setup=lambda: True))
    )

    def listing(_, page, name):
        seen.append((page, name))
        return CategoryListing(0, None, {})

    monkeypatch.setattr(market, "read_listing", listing)
    await signup(api_client, "scheduled@example.com", "Scheduled")
    await job_refresh.refresh_market(app_session_factory)
    assert not seen
    response = await api_client.post("/api/market-jobs/category-crawl", json={"category": category})
    assert response.status_code == 202
    await job_refresh.refresh_market(app_session_factory)
    assert seen == [(url, category)]

    async with app_session_factory.begin() as session:
        await market.set_current_org(session, (await session.scalar(text("select id from orgs"))))
        await session.execute(
            text("update market_job_category_crawls set updated_at = now() - interval '2 hours'")
        )
    await job_refresh.refresh_market(app_session_factory)
    await job_refresh.refresh_market(app_session_factory)
    assert seen == [(url, category), (url, category)]


async def test_daily_employer_refresh_is_private_and_ads_only(
    api_client, app_session_factory, tmp_path, monkeypatch
):
    await signup(api_client, "ads@example.com", "Ads")
    me = (await api_client.get("/api/me")).json()
    owner = tmp_path / me["org"]["id"] / me["id"]
    monkeypatch.setattr(
        job_refresh, "owner_directory", lambda org, user: tmp_path / str(org) / str(user)
    )
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        assert not employer.start_collection(owner, "123", "uv")

    monkeypatch.setattr(employer.shutil, "which", lambda _: "uv")
    monkeypatch.setattr(employer.subprocess, "run", run)
    await job_refresh.refresh_employers(app_session_factory)
    assert calls == []
    (owner / ".jobvision-browser").mkdir(parents=True)
    await job_refresh.refresh_employers(app_session_factory)
    await job_refresh.refresh_employers(app_session_factory)
    assert len(calls) == 1
    assert calls[0][-4:] == ["--owner-directory", str(owner), "--ads-only", "--headless"]
    for marker in (".jobvision-ads-refreshed", ".jobvision-ads-attempt"):
        os.utime(owner / marker, (0, 0))
    await job_refresh.refresh_employers(app_session_factory)
    assert len(calls) == 2


def test_failed_employer_refresh_waits_before_retry(tmp_path, monkeypatch):
    (tmp_path / ".jobvision-browser").mkdir()
    attempts = []

    def fail(command, **kwargs):
        attempts.append(command)
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(employer.shutil, "which", lambda _: "uv")
    monkeypatch.setattr(employer.subprocess, "run", fail)
    employer.refresh_employer_ads(tmp_path)
    employer.refresh_employer_ads(tmp_path)
    assert len(attempts) == 1
    assert not (tmp_path / ".jobvision-ads-refreshed").exists()
    os.utime(tmp_path / ".jobvision-ads-attempt", (0, 0))
    employer.refresh_employer_ads(tmp_path)
    assert len(attempts) == 2
