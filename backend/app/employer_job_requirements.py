"""Resolve professional requirements from the original public job ad."""

from dataclasses import dataclass
from time import monotonic

import requests

from app.job_crawler import (
    AGENT,
    SITES,
    SiteCrawler,
    job_id,
    jobvision_details,
    normalized,
    parse_job,
    source_url,
)


@dataclass(frozen=True)
class AdRequirements:
    url: str
    text: str


def requirements_text(description: str, skills: str, details: dict | None) -> str:
    groups = details or {}
    fields = [*groups.get("highlights", []), *groups.get("qualifications", [])]
    fields.extend(field for field in groups.get("position", []) if field["label"] == "سطح ارشدیت")
    lines = [f"مهارت‌ها و شرایط احراز: {skills.strip()}"] if skills.strip() else []
    for field in fields:
        label = field["label"]
        if normalized(label).startswith((
            "مهارت", "دانش", "سابقه", "حداقل سابقه", "سطح ارشدیت", "تحصیلات",
            "مدرک", "رشته", "زبان", "نرم افزار", "گواهی",
        )) and field["values"]:
            lines.append(f"{label}: {', '.join(field['values'])}")
    lines.append(description.strip())
    return "\n\n".join(dict.fromkeys(filter(None, lines)))[:5000].rstrip()


def fetch_public_requirements(
    source: str, identifier: str, catalog_url: str | None,
) -> AdRequirements | None:
    root = SITES[source]
    url = source_url(source, root, catalog_url or "")
    if job_id(source, url) != identifier:
        if source != "jobvision" or not (identifier.isascii() and identifier.isdecimal()):
            return None
        url = f"{root}/jobs/{identifier}"
    with requests.Session() as session:
        session.headers.update({"User-Agent": AGENT, "Accept": "text/html"})
        crawler = SiteCrawler(
            source, session, delay=0, timeout=5, max_pages=4, deadline=monotonic() + 12,
        )
        page = crawler.html(url) if crawler.setup() else None
    if page is None or job_id(source, page.url) != identifier:
        return None
    canonical = page.soup.select_one('link[rel="canonical"][href]')
    canonical_id = job_id(source, str(canonical["href"])) if canonical else ""
    if canonical_id and canonical_id != identifier:
        return None
    if source == "jobvision":
        detail_id = jobvision_details(page.soup).get("id")
        if detail_id is not None and str(detail_id) != identifier:
            return None
    ad = parse_job(page.soup, source, page.url, include_expired=True)
    if ad is None:
        return None
    text = requirements_text(ad["description"], ad["skills"], ad.get("details"))
    return AdRequirements(ad["url"], text) if text else None
