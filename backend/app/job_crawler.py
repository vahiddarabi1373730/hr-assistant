#!/usr/bin/env python3
"""Collect matching public job ads from Jobinja and Jobvision."""

import json
import logging
import re
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from itertools import islice, zip_longest
from tempfile import SpooledTemporaryFile
from typing import NotRequired, TypedDict
from unicodedata import normalize
from urllib.parse import parse_qs, quote, unquote, urlencode, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from lxml import etree
from requests.utils import requote_uri

SITES = {"jobinja": "https://jobinja.ir", "jobvision": "https://jobvision.ir"}

TOPICS = {
    "Angular": ("انگولار", "آنگولار", "انگولر"),
    "React": ("ری‌اکت", "ری اکت", "ریاکت"),
    "Vue.js": ("Vue", "ویو"),
    "TypeScript": ("تایپ‌اسکریپت", "تایپ اسکریپت"),
    "Python": ("پایتون",),
    ".NET": ("دات‌نت", "دات نت", "ASP.NET"),
    "Frontend": ("Front-End", "Front End", "فرانت‌اند", "فرانت اند", "فرانتند"),
}
PERSIAN_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "\u200c": " ", "ـ": ""})


class JobDetailField(TypedDict):
    label: str
    values: list[str]


class JobDetails(TypedDict):
    position: list[JobDetailField]
    highlights: list[JobDetailField]
    qualifications: list[JobDetailField]
    version: NotRequired[int]


class Job(TypedDict):
    source: str
    source_id: str
    title: str
    company: str
    location: str
    salary: str
    date_posted: str
    description: str
    skills: str
    url: str
    details: NotRequired[JobDetails]


def normalized(text: str) -> str:
    return " ".join(normalize("NFKC", text).translate(PERSIAN_LETTERS).lower().split())


def keywords(topic: str) -> tuple[str, ...]:
    value = normalized(topic)
    for name, aliases in TOPICS.items():
        if any(value == normalized(term) for term in (name, *aliases)):
            return (name, *aliases)
    return (topic.strip(),) if value else ()


def keyword_pattern(terms: tuple[str, ...]) -> re.Pattern:
    alternatives = "|".join(re.escape(normalized(term)) for term in terms)
    return re.compile(r"(?<!\w)(?:" + alternatives + r")(?!\w)")


def matches_job(job: Job, pattern: re.Pattern) -> bool:
    return any(
        pattern.search(normalized(job[field])) for field in ("title", "description", "skills")
    )


AGENT = "HRPublicJobsResearchBot"
JOBINJA_DETAILS_VERSION = 1
HTML_LIMIT = 3_000_000
SITEMAP_LIMIT = 50 * 1024 * 1024
JOBVISION_SITEMAP = "/sitemap/jobposts.xml"
POST_PATHS = {
    "jobinja": re.compile(r"/companies/[^/]+/jobs/([a-zA-Z0-9]+)(?:/[^/]+)?/?"),
    "jobvision": re.compile(r"/jobs/([0-9]+)(?:/[^/]+)?/?"),
}
JOBINJA_COMPANY_JOBS = re.compile(r"/companies/([^/]+)/jobs/?")
MAX_INTERNAL_DEPTH = 2
MAX_LINKS_PER_PAGE = 8
MAX_COMPANY_LISTINGS = 8
FRONTEND_HINTS = (
    "frontend",
    "front end",
    "فرانت‌ اند",
    "فرانتند",
    "full stack",
    "fullstack",
    "فول استک",
    "web developer",
    "توسعه دهنده وب",
    "javascript developer",
)
SOFTWARE_HINTS = ("software engineer", "software developer", "توسعه دهنده نرم افزار", "برنامه نویس")
RELATED_TITLES = {
    "Angular": FRONTEND_HINTS,
    "React": FRONTEND_HINTS,
    "Vue.js": FRONTEND_HINTS,
    "TypeScript": (*FRONTEND_HINTS, "node js"),
    "Python": ("django", "fastapi", "back end", "backend", "پردازش داده"),
    ".NET": ("asp net", "c sharp", "back end", "backend"),
}


@dataclass
class SourceReport:
    requests: int = 0
    matched: int = 0
    warnings: list[str] = field(default_factory=list)


def source_url(source: str, base: str, link: str, *, keep_query=False) -> str:
    try:
        parts = urlsplit(urljoin(base, link))
        if parts.scheme != "https" or parts.netloc.lower() != urlsplit(SITES[source]).netloc:
            return ""
        return requote_uri(
            parts._replace(query=parts.query if keep_query else "", fragment="").geturl()
        )
    except ValueError:
        return ""


def job_id(source: str, url: str) -> str:
    match = POST_PATHS[source].fullmatch(urlsplit(url).path)
    return match[1] if match else ""


def resolve_job_links(links: list[str]) -> dict[str, tuple[str, ...]]:
    by_source: dict[str, dict[str, str]] = {}
    for link in links:
        if not link.startswith("/") and not link.lower().startswith("https://"):
            raise ValueError("Expected a Jobinja or Jobvision ad URL")
        for source, root in SITES.items():
            url = source_url(source, root, link)
            if identifier := job_id(source, url):
                by_source.setdefault(source, {}).setdefault(identifier, url)
                break
        else:
            raise ValueError("Expected a Jobinja or Jobvision ad URL")
    return {source: tuple(ads.values()) for source, ads in by_source.items()}


def title_words(value: str) -> str:
    return re.sub(r"[._-]+", " ", unquote(value))


@dataclass(frozen=True)
class HtmlPage:
    url: str
    soup: BeautifulSoup

    def base(self, source: str) -> str:
        element = self.soup.select_one("base[href]")
        if element:
            return source_url(source, self.url, element["href"], keep_query=True) or self.url
        return self.url


def clean(value) -> str:
    if isinstance(value, dict):
        return clean(
            value.get("name")
            or value.get("titleFa")
            or value.get("titleEn")
            or value.get("title")
            or value.get("value")
        )
    if isinstance(value, list):
        return ", ".join(filter(None, (clean(item) for item in value)))
    return " ".join(str(value if value is not None else "").replace("\x00", "").split())


def distinct_text(values) -> str:
    return "، ".join(dict.fromkeys(filter(None, (clean(value) for value in values))))


def job_postings(data):
    if isinstance(data, list):
        for item in data:
            yield from job_postings(item)
    elif isinstance(data, dict):
        kind = data.get("@type")
        if kind == "JobPosting" or isinstance(kind, list) and "JobPosting" in kind:
            yield data
        for field in ("@graph", "mainEntity", "itemListElement", "item"):
            yield from job_postings(data.get(field))


def json_ld_documents(soup: BeautifulSoup):
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or script.get_text())
        except TypeError, ValueError:
            continue
        yield data


def page_job_links(source: str, page: HtmlPage, pattern: re.Pattern | None) -> list[str]:
    base = page.base(source)
    candidates: dict[str, tuple[str, bool]] = {}

    def add(href: str, label: str) -> None:
        url = source_url(source, base, href)
        if not (identifier := job_id(source, url)):
            return
        slug = title_words(urlsplit(url).path.rsplit("/", 1)[-1])
        matches = bool(
            pattern and (pattern.search(normalized(label)) or pattern.search(normalized(slug)))
        )
        previous = candidates.get(identifier)
        if previous is None or (matches and not previous[1]):
            candidates[identifier] = (url, matches)

    for anchor in page.soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if href and not href.startswith(("#", "?")):
            add(href, anchor.get_text(" ", strip=True))
    for data in json_ld_documents(page.soup):
        for posting in job_postings(data):
            if isinstance(posting.get("url"), str):
                add(posting["url"], clean(posting.get("title")))
    return [url for url, _ in sorted(candidates.values(), key=lambda entry: entry[1], reverse=True)]


def structured_salaries(data) -> str:
    if not isinstance(data, dict):
        return clean(data)
    value = data.get("value")
    if isinstance(value, dict) and value.get("value") is None:
        amount = " – ".join(
            dict.fromkeys(
                clean(value[key]) for key in ("minValue", "maxValue") if value.get(key) is not None
            )
        )
    else:
        amount = clean(value)
    return " ".join(filter(None, (amount, clean(data.get("currency"))))) if amount else ""


def jobvision_details(soup: BeautifulSoup) -> dict:
    state = soup.select_one("script#ng-state")
    if not state or not state.string:
        return {}
    try:
        entries = json.loads(state.string)
    except ValueError:
        return {}
    if isinstance(entries, dict):
        for key, entry in entries.items():
            if "/JobPost/Detail?" in key and isinstance(entry, dict):
                body = entry.get("b", entry)
                if isinstance(body, dict):
                    return body
    return {}


def jobinja_expired(soup: BeautifulSoup) -> bool:
    alerts = soup.select(".c-jobView > .c-alert--error, .c-jobView__applyWrap .c-alert--error")
    return any(
        normalized(alert.get_text(" ", strip=True)).rstrip(".") == "این آگهی منقضی شده است"
        for alert in alerts
    )


def description_text(*markups) -> str:
    for markup in markups:
        if not isinstance(markup, str) or not markup.strip():
            continue
        fragment = BeautifulSoup(markup, "html.parser")
        for node in fragment.select("script, style, .no-desc-display"):
            node.decompose()
        if not clean(fragment.get_text(" ", strip=True)):
            continue

        for node in fragment.select("h1,h2,h3,h4,h5,h6"):
            title = clean(node.get_text(" ", strip=True))
            node.replace_with(f"\n\n## {title}\n\n" if title else "\n\n")
        for node in reversed(fragment.select("strong, b")):
            title = clean(node.get_text(" ", strip=True))
            before, after = node.previous_sibling, node.next_sibling
            starts_line = (
                before is None or getattr(before, "name", None) == "br" or not str(before).strip()
            )
            ends_line = (
                after is None or getattr(after, "name", None) == "br" or not str(after).strip()
            )
            if (
                0 < len(title) <= 96
                and starts_line
                and (ends_line or title.endswith(":"))
                and not node.find_parent("li")
            ):
                node.replace_with(f"\n\n## {title}\n\n")
        for group in fragment.select("ul, ol"):
            for number, item in enumerate(group.find_all("li", recursive=False), 1):
                marker = f"{number}." if group.name == "ol" else "-"
                item.insert_before(f"\n{marker} ")
                item.insert_after("\n")
        for node in fragment.select("br"):
            node.replace_with("\n")
        for node in fragment.select("p, div, section, blockquote"):
            node.insert_after("\n\n")
        lines = "\n".join(clean(line) for line in fragment.get_text().splitlines())
        lines = re.sub(r"(?m)^([#]{2,6})(?=[^#\s])", r"\1 ", lines)
        lines = re.sub(r"(?m)^(?:·\s*|--\s+|-(?=[^\W\d_]))(?=\S)", "- ", lines)
        return re.sub(r"\n{3,}", "\n\n", lines).strip()
    return ""


def jobinja_description(soup: BeautifulSoup, fallback) -> str:
    body = soup.select_one(".c-jobView .s-jobDesc")
    description = description_text(str(body) if body else None, fallback)
    heading = next(
        (
            node
            for node in soup.select(".c-jobView > .o-box__title")
            if normalized(node.get_text(" ", strip=True)).rstrip(":") == "معرفی شرکت"
        ),
        None,
    )
    profile = heading.find_next_sibling() if heading else None
    if profile is not None and "o-box__text" in profile.get("class", []):
        if company := description_text(str(profile)):
            return f"{description}\n\n## معرفی شرکت\n\n{company}".strip()
    return description


def detail_fields(items) -> list[JobDetailField]:
    fields = []
    for label, value in items:
        values = list(
            dict.fromkeys(
                filter(
                    None, (clean(item) for item in (value if isinstance(value, list) else [value]))
                )
            )
        )
        if values:
            fields.append({"label": clean(label), "values": values})
    return fields


def jobinja_fields(soup: BeautifulSoup) -> dict[str, list[str]]:
    fields = {}
    scope = soup.select_one(".c-jobView") or soup
    for row in scope.select("ul.c-infoBox > li"):
        title = row.select_one(".c-infoBox__itemTitle")
        tags = row.select_one(".tags")
        if title and tags:
            values = [
                clean(tag.get_text(" ", strip=True)) for tag in tags.find_all(recursive=False)
            ]
            label = clean(title.get_text(" ", strip=True))
            values = list(filter(None, values)) or [clean(tags.get_text(" ", strip=True))]
            fields[label] = list(dict.fromkeys([*fields.get(label, []), *values]))
    return fields


def jobinja_detail_groups(fields: dict[str, list[str]]) -> JobDetails:
    groups: JobDetails = {"position": [], "highlights": [], "qualifications": []}
    position = {
        "دسته بندی شغلی",
        "نوع همکاری",
        "روزهای کاری",
        "مزایا",
        "مزایا و تسهیلات",
        "تسهیلات و مزایا",
    }
    for label, values in fields.items():
        name = normalized(label)
        if name in {"موقعیت مکانی", "حقوق"}:
            continue
        if name in position:
            groups["position"].extend(detail_fields([(label, values)]))
        elif name.startswith(("مهارت", "حداقل سابقه", "سابقه کار")):
            groups["highlights"].extend(detail_fields([(label, values)]))
        else:
            groups["qualifications"].extend(detail_fields([(label, values)]))
    return groups


def requirements_with_level(records, *keys: str) -> list[str]:
    return [
        " · ".join(filter(None, (clean(item.get(key)) for key in keys)))
        for item in (records if isinstance(records, list) else [])
        if isinstance(item, dict) and clean(item.get(keys[0]))
    ]


def jobvision_detail_groups(detail: dict) -> JobDetails:
    minimum, maximum = detail.get("requiredAgeMin"), detail.get("requiredAgeMax")
    age = ""
    if minimum and maximum:
        age = f"{minimum} تا {maximum} سال"
    elif minimum:
        age = f"از {minimum} سال"
    elif maximum:
        age = f"تا {maximum} سال"
    experience = detail.get("requiredRelatedExperienceYears")
    return {
        "position": detail_fields(
            [
                ("دسته‌بندی شغلی", detail.get("jobCategories")),
                ("نوع همکاری", detail.get("workType")),
                ("سطح ارشدیت", detail.get("seniorityLevel")),
                ("شیوهٔ کار", "دورکاری" if detail.get("isRemote") is True else None),
                ("مزایا", detail.get("benefits")),
            ]
        ),
        "highlights": detail_fields(
            [
                ("سابقهٔ کار مرتبط", f"{experience} سال" if type(experience) is int else experience),
                ("مهارت‌ها", detail.get("skills")),
                ("دانش مورد نیاز", detail.get("requiredKnowledge")),
            ]
        ),
        "qualifications": detail_fields(
            [
                ("سن", age),
                ("جنسیت", detail.get("gender")),
                (
                    "تحصیلات",
                    requirements_with_level(
                        detail.get("academicRequirements"), "degreeLevel", "academicField"
                    ),
                ),
                (
                    "زبان",
                    requirements_with_level(
                        detail.get("languageRequirements"), "language", "skill"
                    ),
                ),
                (
                    "نرم‌افزارها",
                    requirements_with_level(
                        detail.get("softwareRequirements"), "software", "skill"
                    ),
                ),
            ]
        ),
    }


def parse_job(
    page: bytes | BeautifulSoup, source: str, url: str, *, include_expired: bool = False,
) -> Job | None:
    soup = (
        BeautifulSoup(page, "html.parser", from_encoding="utf-8")
        if isinstance(page, bytes)
        else page
    )
    canonical = soup.select_one('link[rel="canonical"][href]')
    identifier = job_id(source, url)
    detail = jobvision_details(soup) if source == "jobvision" else {}
    if not include_expired and (
        detail.get("isExpired") is True or (source == "jobinja" and jobinja_expired(soup))
    ):
        return None
    item = {}
    for data in json_ld_documents(soup):
        item = next((job for job in job_postings(data) if clean(job.get("title"))), {})
        if item:
            break
    title = clean(detail.get("title")) or clean(item.get("title"))
    if not identifier or not title:
        return None
    public_url = source_url(
        source, url, (canonical["href"] if canonical else item.get("url")) or url
    )
    if job_id(source, public_url) != identifier:
        public_url = url
    location = item.get("jobLocation")
    if isinstance(location, list):
        location = next((entry for entry in location if isinstance(entry, dict)), None)
    address = location.get("address") if isinstance(location, dict) else None
    city = (
        distinct_text((address.get("addressLocality"), address.get("addressRegion")))
        if isinstance(address, dict)
        else clean(address)
    )
    salary = structured_salaries(item.get("baseSalary"))
    company = clean(item.get("hiringOrganization")) or clean(detail.get("company"))
    skills = [item.get("skills"), item.get("qualifications"), detail.get("skills")]
    dates = clean(item.get("datePosted")) or clean(detail.get("activationTime"))
    if source == "jobinja":
        fields = jobinja_fields(soup)
        groups = jobinja_detail_groups(fields)
        description = jobinja_description(soup, item.get("description"))
        for label, values in fields.items():
            name = normalized(label)
            tags_text = "، ".join(values)
            if name == "موقعیت مکانی":
                city = distinct_text(re.split(r"[,،]", tags_text)) or city
            elif name == "حقوق":
                salary = clean(tags_text) or salary
            elif name.startswith("مهارت"):
                skills.append(tags_text)
    else:
        groups = jobvision_detail_groups(detail)
        description = description_text(detail.get("description"), item.get("description"))
        position = detail.get("location")
        if isinstance(position, dict):
            city = (
                distinct_text(position.get(key) for key in ("city", "province", "region")) or city
            )
        salary = clean(detail.get("salary")) or salary
        software_requirements = detail.get("softwareRequirements")
        for requirement in software_requirements if isinstance(software_requirements, list) else []:
            software = requirement.get("software") if isinstance(requirement, dict) else None
            if isinstance(software, dict):
                skills.extend(software.get(key) for key in ("titleFa", "titleEn", "title"))
            else:
                skills.append(software)
    job: Job = {
        "source": source,
        "source_id": identifier,
        "title": title,
        "company": company,
        "location": city,
        "salary": salary,
        "date_posted": dates,
        "description": description,
        "skills": distinct_text(skills),
        "url": public_url,
    }
    if any(groups.values()):
        if source == "jobinja":
            groups["version"] = JOBINJA_DETAILS_VERSION
        job["details"] = groups
    return job


class SiteCrawler:
    def __init__(self, source, session, *, delay, timeout, max_pages, deadline=float("inf")):
        self.source = source
        self.root = SITES[source]
        self.session = session
        self.delay = delay
        self.timeout = timeout
        self.max_pages = max_pages
        self.deadline = deadline
        self.last_request = 0.0
        self.last_status: int | None = None
        self.stopped = False
        self.robots = RobotFileParser()
        self.report = SourceReport()

    def time_left(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            self.warn("crawl time limit reached")
        return remaining

    def warn(self, message):
        if message not in self.report.warnings:
            self.report.warnings.append(message)
            logging.warning("%s: %s", self.source, message)

    def setup(self):
        robots_url = self.root + "/robots.txt"
        self.robots.set_url(robots_url)
        try:
            self.last_request = time.monotonic()
            with self.session.get(
                robots_url,
                timeout=min(self.timeout, max(0.1, self.time_left())),
                allow_redirects=False,
            ) as response:
                if response.status_code != 200:
                    self.warn(f"robots.txt unavailable (HTTP {response.status_code})")
                    return False
                self.robots.parse(response.text.splitlines())
        except requests.RequestException as error:
            logging.debug("%s: %s", robots_url, error)
            self.warn("robots.txt could not be fetched")
            return False
        agent = self.session.headers["User-Agent"]
        crawl_delay = self.robots.crawl_delay(agent)
        request_rate = self.robots.request_rate(agent)
        if crawl_delay:
            self.delay = max(self.delay, crawl_delay)
        if request_rate and request_rate.requests > 0:
            self.delay = max(self.delay, request_rate.seconds / request_rate.requests)
        return True

    def get(self, url):
        self.last_status = None
        url = source_url(self.source, self.root, url, keep_query=True)
        if not url:
            return None
        for _ in range(4):
            if self.stopped:
                return None
            if self.report.requests >= self.max_pages:
                self.warn("crawl request limit reached")
                self.stopped = True
                return None
            if not self.robots.can_fetch(self.session.headers["User-Agent"], url):
                self.warn("robots.txt disallowed a requested path")
                return None
            wait = max(0, self.delay - (time.monotonic() - self.last_request))
            if self.time_left() <= wait:
                self.warn("crawl time limit reached")
                self.stopped = True
                return None
            time.sleep(wait)
            self.last_request = time.monotonic()
            self.report.requests += 1
            try:
                response = self.session.get(
                    url,
                    timeout=min(self.timeout, max(0.1, self.time_left())),
                    allow_redirects=False,
                    stream=True,
                )
            except requests.RequestException as error:
                logging.debug("%s: %s", url, error)
                self.warn("one or more requests failed")
                return None
            self.last_status = response.status_code
            if response.status_code == 200:
                return response
            with response:
                if response.status_code in (401, 403, 429):
                    self.warn(f"site stopped the crawl (HTTP {response.status_code})")
                    self.stopped = True
                    return None
                if not response.is_redirect:
                    if response.status_code != 404:
                        self.warn(f"site returned HTTP {response.status_code}")
                    return None
                try:
                    location = self.session.get_redirect_target(response)
                except UnicodeError:
                    location = response.headers["Location"]
                target = source_url(self.source, url, location or "", keep_query=True)
                identifier = job_id(self.source, url)
                if identifier and job_id(self.source, target) != identifier:
                    return None
                url = target
                if not url:
                    return None
        return None

    def html(self, url) -> HtmlPage | None:
        response = self.get(url)
        if response is None:
            return None
        try:
            with response:
                if "html" not in response.headers.get("Content-Type", "").lower():
                    return None
                body = bytearray()
                for chunk in response.iter_content(65_536):
                    if self.time_left() <= 0:
                        self.stopped = True
                        return None
                    if len(body) + len(chunk) > HTML_LIMIT:
                        self.warn("an HTML page exceeded the download limit")
                        return None
                    body.extend(chunk)
                final_url = source_url(self.source, url, response.url, keep_query=True)
                if final_url:
                    soup = BeautifulSoup(body, "html.parser", from_encoding="utf-8")
                    return HtmlPage(final_url, soup)
        except requests.RequestException as error:
            logging.debug("%s: %s", url, error)
            self.warn("an HTML page download failed")
            return None
        return None

    def listing_links(self, url, pattern):
        seen_pages = set()
        while url and url not in seen_pages and not self.stopped:
            seen_pages.add(url)
            page = self.html(url)
            if page is None:
                return
            seen_pages.add(page.url)
            yield from page_job_links(self.source, page, pattern)
            url = self.next_listing_page(page)

    def next_listing_page(self, page):
        parts = urlsplit(page.url)
        filters = parse_qs(parts.query)
        current = filters.pop("page", ["1"])[0]
        page_number = int(current) if current.isdecimal() and len(current) <= 6 else 1
        candidates = {}
        for anchor in page.soup.select('[rel~="next"][href], [class*="paginat"] a[href]'):
            url = source_url(self.source, page.url, anchor["href"], keep_query=True)
            next_parts = urlsplit(url)
            params = parse_qs(next_parts.query)
            target = params.pop("page", [""])[0]
            if (
                next_parts.path.rstrip("/") == parts.path.rstrip("/")
                and params == filters
                and target.isdecimal()
                and len(target) <= 6
                and int(target) > page_number
            ):
                candidates.setdefault(int(target), url)
        return candidates[min(candidates)] if candidates else ""

    def jobinja_links(self, terms, pattern):
        searches = []
        for term in terms:
            query = urlencode({"filters[keywords][0]": term})
            searches.append(self.listing_links(self.root + "/jobs?" + query, pattern))
        for batch in zip_longest(*searches):
            yield from filter(None, batch)
        yield from self.listing_links(self.root + "/jobs", pattern)

    def jobvision_links(self, terms, pattern):
        for term in dict.fromkeys(normalized(term) for term in terms):
            url = self.root + "/jobs/keyword/" + quote(term, safe="")
            yield from self.listing_links(url, pattern)
        if not self.stopped:
            yield from self.jobvision_sitemap_links(terms)

    def jobvision_sitemap_links(self, terms):
        direct = keyword_pattern(tuple(title_words(term) for term in terms)) if terms else None
        related_terms = tuple(
            dict.fromkeys(
                hint
                for term in terms
                for key in keywords(term)
                for hint in RELATED_TITLES.get(key, ())
            )
        )
        related = keyword_pattern(related_terms) if related_terms else None
        software = keyword_pattern(SOFTWARE_HINTS) if related else None
        response = self.get(self.root + JOBVISION_SITEMAP)
        if response is None:
            self.warn("job sitemap unavailable")
            return
        candidates = [[], [], [], []]
        try:
            with response, SpooledTemporaryFile(max_size=2 * 1024 * 1024) as sitemap:
                for chunk in response.iter_content(65_536):
                    if self.time_left() <= 0:
                        return
                    if sitemap.tell() + len(chunk) > SITEMAP_LIMIT:
                        self.warn("job sitemap exceeded the download limit")
                        return
                    sitemap.write(chunk)
                sitemap.seek(0)
                entries = etree.iterparse(
                    sitemap, tag="{*}url", resolve_entities=False, no_network=True
                )
                for _, node in entries:
                    raw_url = node.findtext("{*}loc", "").strip()
                    slug = normalized(title_words(raw_url.rsplit("/", 1)[-1]))
                    url = source_url(self.source, self.root, raw_url)
                    if identifier := job_id(self.source, url):
                        if direct and direct.search(slug):
                            priority = 0
                        elif related and related.search(slug):
                            priority = 1
                        elif software and software.search(slug):
                            priority = 2
                        else:
                            priority = 3
                        candidates[priority].append(
                            (node.findtext("{*}lastmod", ""), int(identifier), url)
                        )
                    node.clear()
                    while node.getprevious() is not None:
                        del node.getparent()[0]
        except (requests.RequestException, etree.XMLSyntaxError, OSError) as error:
            logging.debug("%s: %s", JOBVISION_SITEMAP, error)
            self.warn("job sitemap could not be read")
            return
        if not any(candidates):
            self.warn("job sitemap contained no usable links")
            return
        direct_ads, related_ads, software_ads, recent_ads = (
            iter(sorted(group, reverse=True)) for group in candidates
        )
        # Keep some recent ads with unrelated titles in every batch.
        for batch in zip_longest(
            direct_ads,
            related_ads,
            related_ads,
            software_ads,
            software_ads,
            recent_ads,
        ):
            yield from (entry[2] for entry in batch if entry is not None)

    def crawl(self, terms, *, seeds=()):
        if not self.setup():
            return
        pattern = keyword_pattern(terms) if terms else None
        links = (
            self.jobinja_links(terms, pattern)
            if self.source == "jobinja"
            else self.jobvision_links(terms, pattern)
        )
        seen_ads = set()
        companies = set()
        queued_ads = set()
        pending = deque()

        def queue_ads(page, depth):
            added = 0
            for url in page_job_links(self.source, page, pattern):
                identifier = job_id(self.source, url)
                if identifier in seen_ads or identifier in queued_ads:
                    continue
                pending.append((url, depth))
                queued_ads.add(identifier)
                added += 1
                if added == MAX_LINKS_PER_PAGE:
                    break

        def scan(url, depth, *, supplied=False):
            if self.stopped:
                return
            identifier = job_id(self.source, url)
            if not identifier:  # A publisher's job listings.
                page = self.html(url)
                if page is not None:
                    queue_ads(page, depth + 1)
                return
            if identifier in seen_ads:
                return
            seen_ads.add(identifier)
            page = self.html(url)
            if page is None or job_id(self.source, page.url) != identifier:
                if supplied:
                    self.warn("one or more supplied ads could not be read")
                return
            job = parse_job(page.soup, self.source, page.url)
            if job is None:
                if supplied:
                    self.warn("one or more supplied ads could not be read")
                return
            matched = pattern is None or matches_job(job, pattern)
            if depth < MAX_INTERNAL_DEPTH:
                queue_ads(page, depth + 1)
                if (
                    matched
                    and self.source == "jobinja"
                    and depth + 1 < MAX_INTERNAL_DEPTH
                    and len(companies) < MAX_COMPANY_LISTINGS
                ):
                    self.queue_company_jobs(page, depth, companies, pending)
            if matched:
                self.report.matched += 1
                yield job

        for url in seeds:
            yield from scan(url, 0, supplied=True)
        while not self.stopped:
            primary = next(links, None)
            if primary:
                yield from scan(primary, 0)
            if pending:
                yield from scan(*pending.popleft())
            elif primary is None:
                break

    def queue_company_jobs(self, page, depth, companies, pending):
        company_path = urlsplit(page.url).path.split("/")[2]
        if company_path in companies:
            return
        base = page.base(self.source)
        for anchor in page.soup.find_all("a", href=True):
            href = source_url(self.source, base, anchor["href"])
            company = JOBINJA_COMPANY_JOBS.fullmatch(urlsplit(href).path)
            if company and company[1] == company_path:
                pending.append((href, depth + 1))
                companies.add(company_path)
                break


def crawl_jobs(
    topic="",
    *,
    sites=tuple(SITES),
    terms=None,
    seed_links=None,
    limit=None,
    max_pages=250,
    delay=3,
    timeout=15,
    contact="",
    max_seconds=570,
) -> tuple[list[Job], dict[str, SourceReport]]:
    if (
        (limit is not None and limit < 1)
        or max_pages < 1
        or timeout <= 0
        or delay < 0
        or max_seconds <= 0
    ):
        raise ValueError(
            "Limit, max pages and timeout must be positive, and delay cannot be negative"
        )
    search_terms = tuple(dict.fromkeys(terms)) if terms is not None else keywords(topic)
    deadline = time.monotonic() + max_seconds

    def collect(site):
        with requests.Session() as session:
            session.headers.update(
                {
                    "User-Agent": AGENT + (f" (+mailto:{contact})" if contact else ""),
                    "Accept": "text/html,application/xml,text/xml;q=0.9",
                }
            )
            crawler = SiteCrawler(
                site,
                session,
                delay=max(delay, 1),
                timeout=timeout,
                max_pages=max_pages,
                deadline=deadline,
            )
            seeds = seed_links.get(site, ()) if seed_links else ()
            return list(islice(crawler.crawl(search_terms, seeds=seeds), limit)), crawler.report

    sources = tuple(dict.fromkeys(sites))
    with ThreadPoolExecutor(max_workers=max(1, len(sources))) as executor:
        results = dict(zip(sources, executor.map(collect, sources), strict=True))
    batches = zip_longest(*(ads for ads, _ in results.values()))
    jobs = (ad for batch in batches for ad in batch if ad is not None)
    return list(islice(jobs, limit)), {source: report for source, (_, report) in results.items()}
