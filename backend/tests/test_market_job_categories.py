"""Category pagination, durable resume and per-ad outcomes."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from bs4 import BeautifulSoup
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app import market_job_categories
from app.job_crawler import JOBINJA_DETAILS_VERSION, HtmlPage
from app.jobinja_categories import (
    CategoryListing,
    CategorySourceError,
    read_category_ad,
    read_listing,
)
from app.main import app

from .test_ingest_api import signup
from .test_market_jobs import save_public_ads

PATH = "/api/market-jobs"
WEB = "وب، برنامه‌نویسی و نرم‌افزار"
FINANCE = "مالی و حسابداری"
WEB_URL = "https://jobinja.ir/jobs/category/web"
FINANCE_URL = "https://jobinja.ir/jobs/category/accounting"
JOB_URL = "https://jobinja.ir/companies/example/jobs/"


def job_details(identifier, url):
    return {
        "source": "jobinja",
        "source_id": identifier,
        "title": "Senior Full-Stack Software Engineer",
        "company": "Example",
        "location": "تهران",
        "salary": "",
        "skills": "",
        "date_posted": "2026-11-20T12:00:00Z",
        "description": "Experience with Angular",
        "url": url,
        "details": {
            "position": [{"label": "نوع همکاری", "values": ["تمام وقت"]}],
            "highlights": [],
            "qualifications": [],
            "version": JOBINJA_DETAILS_VERSION,
        },
    }


def test_browser_check_with_success_status_pauses_collection():
    challenge = BeautifulSoup(
        "<h1></h1><h1>Checking your browser before accessing the website...</h1>",
        "html.parser",
    )
    crawler = SimpleNamespace(
        html=lambda url: HtmlPage(url, challenge), last_status=200, stopped=False
    )
    with pytest.raises(CategorySourceError, match="browser_check"):
        read_listing(crawler, WEB_URL, WEB)
    with pytest.raises(CategorySourceError, match="browser_check"):
        read_category_ad(crawler, "https://jobinja.ir/companies/example/jobs/one", "one")


@pytest.mark.parametrize("status, closed", [(200, True), (200, False), (404, False), (410, False)])
def test_jobinja_expiration_detection(status, closed):
    description = "این آگهی منقضی شده است"
    alert = (
        '<div class="c-jobView__applyWrap"><div class="c-alert c-alert--error">'
        "این آگهی منقضی\n شده است</div></div>"
        if closed
        else f'<p class="job-description">{description}</p>'
    )
    soup = BeautifulSoup(
        '<script type="application/ld+json">{"@type":"JobPosting","title":"Engineer"}</script>'
        + alert,
        "html.parser",
    )
    crawler = SimpleNamespace(
        html=lambda url: HtmlPage(url, soup) if status == 200 else None,
        last_status=status,
        stopped=False,
    )
    ad, state = read_category_ad(crawler, JOB_URL + "one", "one")
    assert (state, bool(ad)) == (("gone", False) if closed or status != 200 else ("saved", True))


@pytest.mark.parametrize("failure_limit, failure_state", [(1, "paused"), (5, "finished")])
async def test_category_crawl_resumes_and_retries_only_unsaved_ads(
    api_client, app_engine, monkeypatch, failure_limit, failure_state
):
    pages = []
    details = []
    can_resume = False
    can_read_broken_ad = False

    def listing(_, url, category):
        assert category == WEB
        pages.append(url)
        if url == WEB_URL:
            return CategoryListing(3, WEB_URL + "?page=2", {"one": JOB_URL + "one"})
        assert url == WEB_URL + "?page=2"
        if not can_resume:
            raise CategorySourceError("listing_unavailable")
        return CategoryListing(3, None, {name: JOB_URL + name for name in ("one", "two", "gone")})

    def ad(_, url, identifier):
        details.append(identifier)
        if identifier == "gone":
            return None, "gone"
        if identifier == "two" and not can_read_broken_ad:
            return None, "failed"
        return job_details(identifier, url), "saved"

    monkeypatch.setattr(
        market_job_categories, "read_category_catalog", lambda: {WEB: WEB_URL, FINANCE: FINANCE_URL}
    )
    monkeypatch.setattr(
        market_job_categories,
        "jobinja_crawler",
        lambda: nullcontext(SimpleNamespace(setup=lambda: True, last_status=200)),
    )
    monkeypatch.setattr(market_job_categories, "DETAIL_FAILURE_LIMIT", failure_limit)
    monkeypatch.setattr(market_job_categories, "read_listing", listing)
    monkeypatch.setattr(market_job_categories, "read_category_ad", ad)

    crawl_url = f"{PATH}/category-crawl"
    assert (await api_client.get(crawl_url)).status_code == 401
    await signup(api_client, "job-categories@example.com", "Job categories")
    assert (await api_client.get(f"{PATH}/categories")).json() == [WEB, FINANCE]
    assert (await api_client.post(crawl_url, json={"category": "missing"})).status_code == 422

    run = await api_client.post(crawl_url, json={"category": WEB})
    assert run.status_code == 202
    assert run.json()["state"] == "discovering"
    status = (await api_client.get(crawl_url)).json()
    assert (status["state"], status["pages"], status["expected"], status["found"]) == (
        "paused",
        1,
        3,
        1,
    )
    assert not details

    can_resume = True
    assert (await api_client.post(crawl_url, json={"category": WEB})).status_code == 202
    status = (await api_client.get(crawl_url)).json()
    assert (status["state"], status["pages"], status["found"]) == (failure_state, 2, 3)
    assert (status["saved"], status["gone"], status["failed"]) == (1, 1, 1)
    assert status["error"] == ("detail_unavailable" if failure_state == "paused" else "")
    assert pages == [WEB_URL, WEB_URL + "?page=2", WEB_URL + "?page=2"]
    assert sorted(details) == ["gone", "one", "two"]

    can_read_broken_ad = True
    assert (await api_client.post(crawl_url, json={"category": WEB})).status_code == 202
    status = (await api_client.get(crawl_url)).json()
    assert (status["state"], status["saved"], status["failed"]) == ("finished", 2, 0)
    assert details.count("one") == 1 and details.count("two") == 2
    filtered = (await api_client.get(PATH, params={"category": WEB, "search": "Angular"})).json()
    assert filtered["total"] == 2
    assert (await api_client.get(PATH, params={"category": FINANCE})).json()["total"] == 0

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        await signup(other, "other-job-categories@example.com", "Other job categories")
        assert (await other.get(crawl_url)).json()["state"] == "idle"
        assert (await other.get(PATH, params={"category": WEB})).json()["total"] == 0
    async with app_engine.connect() as connection:
        assert (
            await connection.scalar(text("select count(*) from market_job_category_entries")) == 0
        )


async def test_category_refresh_checks_only_changes_and_deletes_confirmed_expired(
    api_client, monkeypatch
):
    original = ["same", "expired", "active", "unavailable"]
    advertised = len(original)
    listed = original
    expired = set()
    unavailable = set()
    details = []

    def listing(_, url, category):
        assert (url, category) == (WEB_URL, WEB)
        return CategoryListing(advertised, None, {name: JOB_URL + name for name in listed})

    def ad(_, url, identifier):
        details.append(identifier)
        if identifier in expired:
            return None, "gone"
        if identifier in unavailable:
            return None, "failed"
        return job_details(identifier, url), "saved"

    monkeypatch.setattr(market_job_categories, "read_category_catalog", lambda: {WEB: WEB_URL})
    monkeypatch.setattr(
        market_job_categories,
        "jobinja_crawler",
        lambda: nullcontext(SimpleNamespace(setup=lambda: True)),
    )
    monkeypatch.setattr(market_job_categories, "read_listing", listing)
    monkeypatch.setattr(market_job_categories, "read_category_ad", ad)
    await signup(api_client, "category-refresh@example.com", "Category refresh")
    crawl_url = f"{PATH}/category-crawl"

    async def refresh():
        assert (await api_client.post(crawl_url, json={"category": WEB})).status_code == 202
        return (await api_client.get(crawl_url)).json()

    async def saved_ids():
        response = (await api_client.get(PATH, params={"category": WEB})).json()
        return {ad["source_id"] for ad in response["items"]}

    assert (await refresh())["saved"] == len(original)
    assert await saved_ids() == set(original)
    details.clear()

    listed = ["same"]
    expired = {"expired", "unavailable"}
    assert (await refresh())["error"] == "listing_count_changed"
    assert details == []
    assert await saved_ids() == set(original)

    listed = ["same", "new"]
    advertised = len(listed)
    expired = {"expired"}
    unavailable = {"unavailable"}
    status = await refresh()
    assert status["state"] == "finished" and not status["error"]
    assert (status["found"], status["saved"], status["gone"], status["failed"]) == (2, 2, 1, 1)
    assert (status["processed"], status["pending"]) == (5, 0)
    assert sorted(details) == ["active", "expired", "new", "unavailable"]
    assert await saved_ids() == {"same", "new", "active", "unavailable"}
    assert "expired" not in {ad["source_id"] for ad in (await api_client.get(PATH)).json()["items"]}

    details.clear()
    expired = {"unavailable"}
    unavailable.clear()
    assert (await refresh())["gone"] == 2
    assert details == ["unavailable"]
    assert await saved_ids() == {"same", "new", "active"}


async def test_category_refresh_reloads_legacy_details_once(
    api_client, app_session_factory, monkeypatch
):
    legacy = job_details("legacy", JOB_URL + "legacy")
    del legacy["details"]
    outdated = job_details("outdated", JOB_URL + "outdated")
    del outdated["details"]["version"]
    complete = job_details("complete", JOB_URL + "complete")
    original = [legacy, complete, outdated]
    await signup(api_client, "older-job-details@example.com", "Older job details")
    await save_public_ads(api_client, app_session_factory, original)
    assert (await api_client.get(PATH)).json()["total"] == 3

    requested = []

    def read_detail(_, url, identifier):
        requested.append(identifier)
        updated = job_details(identifier, url)
        updated["description"] = "## Tech Stack\n- Angular"
        return updated, "saved"

    monkeypatch.setattr(market_job_categories, "read_category_catalog", lambda: {WEB: WEB_URL})
    monkeypatch.setattr(
        market_job_categories,
        "jobinja_crawler",
        lambda: nullcontext(SimpleNamespace(setup=lambda: True)),
    )
    monkeypatch.setattr(
        market_job_categories,
        "read_listing",
        lambda *_: CategoryListing(3, None, {ad["source_id"]: ad["url"] for ad in original}),
    )
    monkeypatch.setattr(market_job_categories, "read_category_ad", read_detail)

    for _ in range(2):
        assert (
            await api_client.post(f"{PATH}/category-crawl", json={"category": WEB})
        ).status_code == 202
        status = (await api_client.get(f"{PATH}/category-crawl")).json()
        assert (status["state"], status["saved"]) == ("finished", 3)
        items = (await api_client.get(PATH, params={"category": WEB})).json()["items"]
        assert len(items) == 3 and all(
            item["details"]["version"] == JOBINJA_DETAILS_VERSION for item in items
        )
        assert {
            item["source_id"] for item in items if item["description"] == "## Tech Stack\n- Angular"
        } == {"legacy", "outdated"}
    assert requested == ["legacy", "outdated"]
