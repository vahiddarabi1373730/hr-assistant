"""Rate-limited résumé analysis retries and resumes from its saved scores."""

from types import SimpleNamespace

import httpx
import pytest
from openai import RateLimitError

from app import employer_jobs, employer_resume_ranking
from app.employer_job_requirements import AdRequirements
from app.parsing.llm import ExtractorError

from .factories import extraction_payload
from .test_extract_text import make_pdf


def rate_limit(delay: str | None = None) -> RateLimitError:
    return RateLimitError(
        "too many requests",
        response=httpx.Response(
            429,
            request=httpx.Request("POST", "https://example.com/chat"),
            headers={"retry-after": delay} if delay else {},
        ),
        body={"error": {"message": "Please try again in 12.5s."}},
    )


async def test_extraction_respects_groq_retry_delay(monkeypatch, tmp_path):
    attempts = 0
    waits = []
    delays = []

    class Extractor:
        async def extract(self, text, **kwargs):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise ExtractorError("provider_rate_limited") from rate_limit()
            return extraction_payload()

    async def sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(employer_resume_ranking.asyncio, "sleep", sleep)
    pdf = tmp_path / "resume.pdf"
    pdf.write_bytes(make_pdf(["Test candidate with over five years of software development."]))
    profile = await employer_resume_ranking._resume_profile(pdf, Extractor(), waits.append)
    assert profile["skills"] == extraction_payload()["skills"]
    assert attempts == 2
    assert delays == [12.5]
    assert waits == [True, False]


async def test_ranking_keeps_partial_results_and_resumes(monkeypatch, tmp_path):
    first, second = "1" * 64, "2" * 64
    job = employer_jobs.StoredEmployerJob(
        source="jobvision", id="1", title="Engineer", status="active",
        resumes=[{"id": first, "name": "one.pdf"}, {"id": second, "name": "two.pdf"}],
    )
    criteria = AdRequirements("https://jobvision.ir/jobs/1", "Apply Angular and TypeScript")
    attempts = []

    async def score(directory, ids, *args):
        attempts.append(ids)
        if len(attempts) == 1:
            yield {first: None}
            raise rate_limit("3600")
        yield {second: 0.9}

    monkeypatch.setattr(employer_jobs, "_ranking_progress", {})
    monkeypatch.setattr(employer_jobs, "fetch_public_requirements", lambda *args: criteria)
    monkeypatch.setattr(employer_jobs, "score_resumes", score)
    matcher = SimpleNamespace(configured=True)
    await employer_jobs.run_ranking(tmp_path, job, None, None, None, matcher)
    progress = employer_jobs._ranking_progress[tmp_path]
    assert (progress.state, progress.error, progress.processed, progress.total) == (
        "failed", "rate_limited", 1, 2,
    )
    assert employer_jobs.read_ranking(tmp_path).scores == {first: None}

    await employer_jobs.run_ranking(tmp_path, job, None, None, None, matcher)
    assert attempts == [[first, second], [second]]
    assert employer_jobs.read_ranking(tmp_path).scores == {first: None, second: 0.9}
    assert tmp_path not in employer_jobs._ranking_progress


async def test_long_rate_limit_does_not_schedule_a_short_retry():
    paused = []

    async def call():
        raise rate_limit("3600")

    with pytest.raises(RateLimitError):
        await employer_resume_ranking._retry_rate_limit(call, paused.append)
    assert paused == []
