"""Compare the professional evidence in an employer ad's collected PDFs."""

import asyncio
import json
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from functools import partial
from itertools import batched
from math import hypot, isfinite, sumprod
from pathlib import Path

from openai import RateLimitError

from app.ai.actions import EmbeddingProvider
from app.ai.role_matching import GroqRoleMatcher, professional_evidence
from app.parsing.documents import prepare_document
from app.parsing.extract_text import ExtractionError
from app.parsing.llm import ResumeExtractor, VisionResumeExtractor, run_extraction_ladder
from app.parsing.schema import build_profile
from app.search_documents import document

_RETRY_DELAY = re.compile(
    r"\btry again in (?:(?P<hours>\d+)h)?(?:(?P<minutes>\d+)m)?(?P<seconds>\d+(?:\.\d+)?)s\b",
    re.IGNORECASE,
)


def _retry_delay(error: RateLimitError) -> float:
    try:
        return float(error.response.headers.get("retry-after", ""))
    except ValueError:
        # Some Groq responses provide the delay only in the error message.
        detail = error.body if isinstance(error.body, dict) else {}
        detail = detail.get("error", detail)
        message = detail.get("message", "") if isinstance(detail, dict) else ""
        if match := _RETRY_DELAY.search(str(message)):
            return sum(
                float(match[unit] or 0) * seconds
                for unit, seconds in (("hours", 3600), ("minutes", 60), ("seconds", 1))
            )
        return 60


async def _retry_rate_limit[T](
    operation: Callable[[], Awaitable[T]], on_wait: Callable[[bool], None],
) -> T:
    retries = 2
    while True:
        try:
            return await operation()
        except RateLimitError as exc:
            delay = _retry_delay(exc)
            if not retries or not isfinite(delay) or delay > 120:
                raise
            retries -= 1
            on_wait(True)
            await asyncio.sleep(max(1, delay))
            on_wait(False)


async def _resume_profile(
    pdf: Path, extractor: ResumeExtractor, on_wait: Callable[[bool], None],
) -> dict:
    def prepare():
        return prepare_document(pdf.read_bytes(), pdf.name)

    try:
        extracted = await asyncio.to_thread(prepare)
    except OSError, ExtractionError:
        return {}
    transport = (
        VisionResumeExtractor(extractor, extracted.images) if extracted.images else extractor
    )
    async def parse():
        outcome = await run_extraction_ladder(transport, extracted.text)
        if outcome.rate_limit is not None:
            raise outcome.rate_limit
        return outcome

    outcome = await _retry_rate_limit(parse, on_wait)
    if outcome.kind == "api_error" and not extracted.images:
        raise RuntimeError("resume_extraction_unavailable")
    if outcome.extraction is None or not outcome.extraction.is_resume:
        return {}
    return build_profile(outcome.extraction)


async def score_resumes(
    directory: Path,
    resume_ids: list[str],
    title: str,
    description: str,
    extractor: ResumeExtractor,
    provider: EmbeddingProvider,
    matcher: GroqRoleMatcher | None,
    on_wait: Callable[[bool], None],
) -> AsyncIterator[dict[str, float | None]]:
    if matcher is None:
        job_vector = json.loads(await _retry_rate_limit(
            lambda: provider.embed(f"{title}\n{description}"), on_wait,
        ))
        job_norm = hypot(*job_vector)
        for resume_id in resume_ids:
            profile = await _resume_profile(directory / f"{resume_id}.pdf", extractor, on_wait)
            evidence = document(professional_evidence(profile), None)
            similarity = None
            if evidence:
                raw_vector = await _retry_rate_limit(partial(provider.embed, evidence), on_wait)
                vector = json.loads(raw_vector)
                similarity = sumprod(job_vector, vector) / (job_norm * hypot(*vector))
                similarity = max(-1.0, min(1.0, similarity))
            yield {resume_id: similarity}
        return

    role = {"title": title, "description": description}
    for batch in batched(resume_ids, 5, strict=False):
        profiles = {
            resume_id: await _resume_profile(directory / f"{resume_id}.pdf", extractor, on_wait)
            for resume_id in batch
        }
        yield await _retry_rate_limit(partial(matcher.compare, role, profiles), on_wait)
