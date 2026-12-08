"""Ad storage, reference filters and workspace isolation."""

import json
from uuid import UUID

import pytest
from bs4 import BeautifulSoup
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app import market_job_references, market_jobs
from app.job_crawler import HtmlPage, SiteCrawler
from app.jobinja_categories import CategorySourceError
from app.main import app
from app.rls import set_current_org

from .test_ingest_api import signup

PATH = "/api/market-jobs"


def public_ads():
    return [
        {
            "source": source,
            "source_id": source_id,
            "title": "Senior Full-Stack Software Engineer"
            if source == "jobvision"
            else "Developer",
            "company": "Example",
            "location": location,
            "salary": "",
            "date_posted": "2026-11-20T12:00:00Z",
            "description": "Angular and TypeScript",
            "skills": "تایپ اسکریپت",
            "url": url,
        }
        for source, source_id, location, url in [
            (
                "jobinja",
                "abcd",
                "تهران، شهر اسلامشهر",
                "https://jobinja.ir/companies/example/jobs/abcd",
            ),
            ("jobvision", "123", "تهران، پونک", "https://jobvision.ir/jobs/123"),
        ]
    ]


async def save_public_ads(api_client, app_session_factory, ads):
    org_id = UUID((await api_client.get("/api/me")).json()["org"]["id"])
    async with app_session_factory.begin() as session:
        await set_current_org(session, org_id)
        await market_jobs.store_job_ads(session, org_id, ads)


async def test_ad_storage_is_idempotent_and_supports_exact_city_filters(
    api_client, app_session_factory, app_engine
):
    assert (await api_client.get(PATH)).status_code == 401
    await signup(api_client, "market-jobs@example.com", "Market jobs")
    await save_public_ads(api_client, app_session_factory, public_ads())
    await save_public_ads(api_client, app_session_factory, public_ads())
    assert (await api_client.get(PATH)).json()["total"] == 2

    city = "تهران"
    filtered = await api_client.get(PATH, params={"city": city})
    assert [ad["source_id"] for ad in filtered.json()["items"]] == ["123"]
    filtered = await api_client.get(PATH, params={"city": "اسلامشهر"})
    assert [ad["source_id"] for ad in filtered.json()["items"]] == ["abcd"]
    filtered = await api_client.get(PATH, params={"source": "jobvision", "search": "engineer"})
    assert [ad["source_id"] for ad in filtered.json()["items"]] == ["123"]
    assert (await api_client.get(PATH, params={"location": city})).json()["total"] == 2
    assert (await api_client.get(PATH, params={"search": "%"})).json()["total"] == 0

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        await signup(other, "other-market-jobs@example.com", "Other market jobs")
        assert (await other.get(PATH)).json() == {"items": [], "total": 0}
        cities = (await other.get(f"{PATH}/references/cities")).json()["items"]
        by_value = {city["value"]: city for city in cities}
        assert sum(len(city["areas"]) for city in cities) == 1481
        assert by_value["تهران"]["areas"] == ["تهران"]
        assert set(by_value["گلوگاه"]["areas"]) == {"مازندران، بابل", "مازندران، گلوگاه"}
        assert (await other.get(PATH, params={"city": "گلوگاه"})).json()["total"] == 0
    async with app_engine.connect() as connection:
        assert await connection.scalar(text("select count(*) from market_job_ads")) == 0
        assert await connection.scalar(text("select count(*) from market_job_references")) == 0
        provinces = await connection.scalar(
            text("select count(distinct province) from iran_cities")
        )
        assert provinces == 31
        assert not await connection.scalar(
            text("select has_table_privilege(current_user, 'iran_cities', 'INSERT,UPDATE,DELETE')")
        )


@pytest.mark.parametrize(
    ("kind", "value", "default", "new_value"),
    [
        ("categories", "Web / UI", "Web / UI", "Design"),
        ("sources", "jobvision", "جاب‌ویژن", "new-source"),
        ("cities", "تهران", "تهران", "Berlin"),
    ],
)
async def test_reference_crud_uses_real_filter_values_and_is_workspace_scoped(
    api_client, app_session_factory, monkeypatch, kind, value, default, new_value
):
    url = f"{PATH}/references/{kind}"
    monkeypatch.setattr(market_job_references, "read_category_catalog", lambda: {"Web / UI": "url"})
    assert (await api_client.get(url)).status_code == 401
    await signup(api_client, "references@example.com", "References")
    await save_public_ads(api_client, app_session_factory, public_ads())
    extra = {"areas": ["تهران"]} if kind == "cities" else {}
    assert {"value": value, "name": default, **extra} in (await api_client.get(url)).json()["items"]

    assert (await api_client.post(url, json={"name": default, "value": value})).status_code == 409
    created = await api_client.post(url, json={"name": "New entry", "value": new_value})
    assert created.status_code == 201
    assert created.json() in (await api_client.get(url)).json()["items"]
    rename = await api_client.put(url, params={"value": value}, json={"name": "New label"})
    assert rename.json() == {"value": value, "name": "New label"}
    assert {**rename.json(), **extra} in (await api_client.get(url)).json()["items"]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        await signup(other, "isolated-references@example.com", "Isolated references")
        assert all(item["name"] != "New label" for item in (await other.get(url)).json()["items"])
        assert (await other.delete(url, params={"value": new_value})).status_code == 404

    assert (await api_client.delete(url, params={"value": value})).status_code == 204
    listed = (await api_client.get(url)).json()
    assert all(item["value"] != value for item in listed["items"])
    assert value not in listed["collectable"]
    assert (await api_client.get(PATH)).json()["total"] == 2
    assert (
        await api_client.put(url, params={"value": value}, json={"name": "Hidden"})
    ).status_code == 404
    restored = await api_client.post(url, json={"value": value, "name": "Restored"})
    assert restored.status_code == 201
    assert {**restored.json(), **extra} in (await api_client.get(url)).json()["items"]


async def test_city_reference_search_and_pagination(api_client):
    await signup(api_client, "city-options@example.com", "City options")
    url = f"{PATH}/references/cities"

    first = (await api_client.get(url, params={"limit": 10})).json()
    second = (await api_client.get(url, params={"limit": 10, "offset": 10})).json()
    assert first["total"] == second["total"] > 20
    assert len(first["items"]) == len(second["items"]) == 10
    assert {item["value"] for item in first["items"]}.isdisjoint(
        item["value"] for item in second["items"]
    )

    for search in ("گلـوگاه", "مازندر ان، بابل"):
        result = (await api_client.get(url, params={"search": search, "limit": 10})).json()
        assert 0 < len(result["items"]) <= 10
        assert any(item["value"] == "گلوگاه" for item in result["items"])

    empty = (await api_client.get(url, params={"search": "%%%", "limit": 10})).json()
    assert empty["items"] == [] and empty["total"] == 0


async def test_custom_categories_stay_available_when_provider_is_unavailable(
    api_client, monkeypatch
):
    def unavailable():
        raise CategorySourceError("source_unavailable")

    monkeypatch.setattr(market_job_references, "read_category_catalog", unavailable)
    await signup(api_client, "reference-offline@example.com", "References")
    url = f"{PATH}/references/categories"
    assert (await api_client.post(url, json={"name": "Design"})).status_code == 201
    assert (await api_client.get(url)).json() == {
        "items": [{"value": "Design", "name": "Design"}],
        "collectable": [],
        "provider_available": False,
    }
    for route in ("skills", "topics", "crawl"):
        assert (await api_client.get(f"{PATH}/{route}")).status_code == 404


def test_jobvision_opens_ad_with_skill_only_in_details(monkeypatch):
    root = "https://jobvision.ir"
    match = root + "/jobs/100/senior-full-stack-software-engineer"
    unrelated = root + "/jobs/200/technical-lead"
    other_match = root + "/jobs/300/solutions-architect"

    class Sitemap:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def iter_content(self, _):
            entries = "".join(
                f"<url><loc>{url}</loc><lastmod>2026-11-22</lastmod></url>"
                for url in (match, unrelated, other_match)
            )
            yield f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>'.encode()

    def details(url):
        if url == root + "/jobs/keyword/angular":
            return html_page(
                url,
                '<base href="/">'
                '<a href="jobs/100/senior-full-stack-software-engineer">Engineer</a>',
            )
        job = {
            match: {
                "title": "Senior Full-Stack Software Engineer",
                "description": "<p>We use Angular</p>",
            },
            unrelated: {
                "title": "Technical Lead",
                "description": "<p>Experience with AngularJS</p>",
            },
            other_match: {
                "title": "Solutions Architect",
                "softwareRequirements": [
                    {"software": {"titleFa": "انگولار", "titleEn": "Angular"}}
                ],
            },
        }[url]
        data = json.dumps({"/JobPost/Detail?id=123": {"b": job}})
        return html_page(url, f'<script id="ng-state" type="application/json">{data}</script>')

    crawler = SiteCrawler("jobvision", None, delay=1, timeout=15, max_pages=10)
    monkeypatch.setattr(crawler, "setup", lambda: True)
    monkeypatch.setattr(crawler, "get", lambda url: Sitemap())
    monkeypatch.setattr(crawler, "html", details)
    ads = list(crawler.crawl(("Angular",)))
    assert [job["source_id"] for job in ads] == ["100", "300"]
    assert ads[0]["description"] == "We use Angular"
    assert "Angular" in ads[1]["skills"]


def html_page(url, html):
    return HtmlPage(url, BeautifulSoup(html, "html.parser"))


def test_crawler_follows_linked_ads_company_listings_and_search_pagination(monkeypatch):
    root = "https://jobinja.ir"
    company = "/companies/example/jobs"
    search = "/jobs?filters%5Bkeywords%5D%5B0%5D=Angular"
    requests = []
    pages = {
        search: f"""
            <a href="{company}/first?ref=1">Engineer</a>
            <link rel="next" href="/jobs?filters%5Bkeywords%5D%5B0%5D=Java&amp;page=2">
            <nav class="pagination"><a href="{search}&amp;page=2">۲</a></nav>
        """,
        search + "&page=2": f'<a href="{company}/page2">Engineer</a>',
        company: f'<a href="{company}/publisher1">Engineer</a>',
        "/jobs": "",
    }

    def ad(links=""):
        job = json.dumps(
            {"@type": "JobPosting", "title": "Engineer", "description": "Experience with Angular."}
        )
        return f'<script type="application/ld+json">{job}</script>' + links

    pages[company + "/first"] = ad(f"""
        <a href="{company}/related">Related engineering role</a>
        <a href="{company}/related?ref=2">Duplicate</a>
        <a href="{company}">Openings at this company</a>
        <a href="/companies/other/jobs">Another company</a>
        <a href="https://example.com/companies/example/jobs/outside">Outside</a>
    """)
    pages[company + "/related"] = ad(f'<a href="{company}/first#detail">Previous</a>')
    pages[company + "/publisher1"] = ad()
    pages[company + "/page2"] = ad()
    pages[company + "/input"] = ad()

    def get_page(url):
        requests.append(url)
        return html_page(url, pages[url.removeprefix(root)])

    crawler = SiteCrawler("jobinja", None, delay=1, timeout=15, max_pages=15)
    monkeypatch.setattr(crawler, "setup", lambda: True)
    monkeypatch.setattr(crawler, "html", get_page)
    ads = list(crawler.crawl(("Angular",), seeds=(root + company + "/input",)))
    assert requests[0] == root + company + "/input"
    assert len(requests) == len(set(requests))
    assert {job["source_id"] for job in ads} == {
        "input",
        "first",
        "related",
        "page2",
        "publisher1",
    }
