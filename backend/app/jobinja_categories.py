"""Read Jobinja's public category form, listing pages and ad details."""

import re
import time
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock
from urllib.parse import urlencode, urlsplit

import requests

from app.job_crawler import (
    AGENT,
    SITES,
    HtmlPage,
    Job,
    SiteCrawler,
    job_id,
    jobinja_expired,
    normalized,
    parse_job,
    source_url,
)

ROOT = SITES["jobinja"]
CATALOG_TTL = 3600
CATALOG_LOCK = Lock()
_catalog: dict[str, str] = {}
_catalog_checked = 0.0


class CategorySourceError(Exception):
    """The source could not complete the current category operation."""


def requires_browser_check(page: HtmlPage | None) -> bool:
    return page is not None and any(
        heading.get_text(" ", strip=True)
        .casefold()
        .startswith("checking your browser before accessing the website")
        for heading in page.soup.select("h1")
    )


@contextmanager
def jobinja_crawler(*, max_pages=24000):
    with requests.Session() as session:
        session.headers.update({"User-Agent": AGENT, "Accept": "text/html"})
        yield SiteCrawler("jobinja", session, delay=1, timeout=14, max_pages=max_pages)


def read_category_catalog() -> dict[str, str]:
    global _catalog_checked, _catalog
    with CATALOG_LOCK:
        if _catalog and time.monotonic() - _catalog_checked < CATALOG_TTL:
            return _catalog
        with jobinja_crawler(max_pages=3) as crawler:
            page = crawler.html(ROOT + "/jobs") if crawler.setup() else None
        if requires_browser_check(page):
            if _catalog:
                return _catalog
            raise CategorySourceError("browser_check")
        if page is None:
            if _catalog:
                return _catalog
            raise CategorySourceError("source_unavailable")
        categories = {}
        for control in page.soup.select('input[name^="filters[job_categories]"][value]'):
            category = control["value"].strip()
            if category and len(category) <= 160:
                query = urlencode({control["name"]: category})
                categories[category] = ROOT + "/jobs?" + query
        if not categories:
            if _catalog:
                return _catalog
            raise CategorySourceError("catalog_unavailable")
        _catalog = categories
        _catalog_checked = time.monotonic()
        return _catalog


@dataclass(frozen=True)
class CategoryListing:
    expected: int
    next_url: str | None
    jobs: dict[str, str]


def read_listing(crawler: SiteCrawler, url: str, category: str) -> CategoryListing:
    page = crawler.html(url)
    if requires_browser_check(page):
        raise CategorySourceError("browser_check")
    if page is None:
        raise CategorySourceError("listing_unavailable")
    controls = page.soup.select(
        'select[name="category"] option[selected][value], '
        'input[name^="filters[job_categories]"][checked][value]'
    )
    path = urlsplit(page.url).path.rstrip("/")
    allowed_path = path == "/jobs" or path.startswith("/jobs/category/")
    if not allowed_path or not any(
        normalized(tag["value"]) == normalized(category) for tag in controls
    ):
        raise CategorySourceError("category_mismatch")
    heading = page.soup.select_one(".c-jobSearchState__numberOfResults")
    count = re.search(r"[\d,٬]+", heading.get_text(" ", strip=True)) if heading else None
    if count is None:
        raise CategorySourceError("listing_unavailable")
    expected = int(re.sub(r"[,٬]", "", count[0]))
    jobs = {}
    for anchor in page.soup.select(".c-jobListView__list .c-jobListView__item a[href]"):
        href = source_url("jobinja", page.url, anchor["href"])
        if identifier := job_id("jobinja", href):
            jobs.setdefault(identifier, href)
    if expected and not jobs:
        raise CategorySourceError("listing_unavailable")
    return CategoryListing(expected, crawler.next_listing_page(page) or None, jobs)


def read_category_ad(crawler: SiteCrawler, url: str, identifier: str) -> tuple[Job | None, str]:
    page = crawler.html(url)
    if requires_browser_check(page):
        raise CategorySourceError("browser_check")
    if crawler.stopped:
        raise CategorySourceError("source_unavailable")
    if crawler.last_status in (404, 410):
        return None, "gone"
    if page and job_id("jobinja", page.url) == identifier:
        if result := parse_job(page.soup, "jobinja", page.url):
            return result, "saved"
        if jobinja_expired(page.soup):
            return None, "gone"
    return None, "failed"
