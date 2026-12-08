"""Ranking criteria follow the exact source ad, including expired ads."""

import json

from bs4 import BeautifulSoup

from app.employer_job_requirements import fetch_public_requirements
from app.job_crawler import HtmlPage, SiteCrawler, parse_job


def test_expired_jobvision_ad_is_available_for_employer_ranking(monkeypatch):
    url = "https://jobvision.ir/jobs/456"
    details = {
        "id": 456,
        "title": "Developer",
        "description": "<p>Build database integrations.</p>",
        "skills": ["Python"],
        "requiredRelatedExperienceYears": 3,
        "requiredAgeMin": 27,
        "isExpired": True,
    }
    state = json.dumps({"/JobPost/Detail?id=456": {"b": details}})
    markup = f'<script id="ng-state" type="application/json">{state}</script>'
    soup = BeautifulSoup(markup, "html.parser")
    assert parse_job(soup, "jobvision", url) is None

    def html_for_url(self, requested):
        assert requested == url
        return HtmlPage(url, soup)

    monkeypatch.setattr(SiteCrawler, "setup", lambda self: True)
    monkeypatch.setattr(SiteCrawler, "html", html_for_url)
    result = fetch_public_requirements("jobvision", "456", None)
    assert result is not None and result.url == url
    assert "Build database integrations." in result.text
    assert "Python" in result.text
    assert "3 سال" in result.text
    assert "27" not in result.text


def test_mismatched_job_ad_metadata_is_ignored(monkeypatch):
    url = "https://jobvision.ir/jobs/456"
    soup = BeautifulSoup(
        '<link rel="canonical" href="https://jobvision.ir/jobs/789">'
        '<script type="application/ld+json">'
        '{"@type":"JobPosting","title":"Developer","description":"Other ad"}'
        "</script>",
        "html.parser",
    )
    monkeypatch.setattr(SiteCrawler, "setup", lambda self: True)
    monkeypatch.setattr(SiteCrawler, "html", lambda self, requested: HtmlPage(url, soup))
    assert fetch_public_requirements("jobvision", "456", None) is None
