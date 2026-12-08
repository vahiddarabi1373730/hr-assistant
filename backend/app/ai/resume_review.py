"""Grounded resume feedback using the configured resume AI provider."""

import asyncio
import json
import logging
import re
from pathlib import Path
from typing import Annotated

from openai import AsyncOpenAI, omit
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.config import settings

logger = logging.getLogger(__name__)
_PROMPT = Path(__file__).parent / "prompts" / "resume_review_v1.md"
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_PHONE = re.compile(r"(?<!\w)(?:\+?98|0098|0)?9[\d۰-۹\s().-]{9,}(?!\w)")
_URL = re.compile(
    r"(?:https?://|www\.)\S+|\b(?:[a-z0-9-]+\.)+(?:com|net|org|io|ir|dev|co|me)(?:/\S*)?",
    re.IGNORECASE,
)

def _feedback_array(*fields: str) -> dict:
    return {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "section_index": {"type": "integer"},
                **{field: {"type": "string"} for field in fields},
            },
            "required": ["section_index", *fields],
            "additionalProperties": False,
        },
    }


REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "strengths": _feedback_array("title", "evidence", "value"),
        "weaknesses": _feedback_array("title", "issue", "action"),
    },
    "required": ["strengths", "weaknesses"],
    "additionalProperties": False,
}

ReviewText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ResumeStrength(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    section_index: int = Field(ge=0)
    title: ReviewText
    evidence: ReviewText
    value: ReviewText


class ResumeWeakness(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    section_index: int = Field(ge=0)
    title: ReviewText
    issue: ReviewText
    action: ReviewText


class ResumeReviewOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    strengths: list[ResumeStrength] = Field(max_length=5)
    weaknesses: list[ResumeWeakness] = Field(max_length=5)


class ResumeReviewError(Exception):
    """The configured AI provider could not produce a valid resume review."""


def sanitize_resume_text(text: str) -> str:
    return _URL.sub(
        "[لینک حذف شد]", _PHONE.sub("[شماره حذف شد]", _EMAIL.sub("[ایمیل حذف شد]", text))
    )


def provider_error_code(exc: Exception) -> str:
    status_code = getattr(exc, "status_code", None)
    if status_code == 400:
        return "JOB_SEEKER_AI_REQUEST_REJECTED"
    if status_code == 401:
        return "JOB_SEEKER_AI_AUTH_FAILED"
    if status_code == 404:
        return "JOB_SEEKER_AI_MODEL_NOT_FOUND"
    if status_code == 429:
        return "JOB_SEEKER_AI_RATE_LIMITED"
    return "JOB_SEEKER_AI_UNAVAILABLE"


class ResumeReviewer:
    async def review(self, text: str, section_scores: list[dict]) -> ResumeReviewOutput:
        provider = settings.resume_ai_provider
        if provider == "groq":
            api_key, base_url = settings.groq_api_key, settings.groq_base_url
        elif provider == "ollama":
            api_key, base_url = "ollama", settings.ollama_base_url
        else:
            api_key, base_url = settings.openai_api_key, settings.openai_base_url
        if not api_key:
            raise ResumeReviewError("JOB_SEEKER_AI_NOT_CONFIGURED")

        model = settings.resume_summary_model or settings.resume_extract_model
        payload = {
            "resume_text": sanitize_resume_text(text[: settings.resume_text_cap_chars]),
            "section_scores": [
                {**section, "section_index": index} for index, section in enumerate(section_scores)
            ],
        }
        try:
            async with (
                asyncio.timeout(90),
                AsyncOpenAI(
                    api_key=api_key,
                    base_url=base_url,
                    timeout=75,
                    max_retries=0,
                ) as client,
            ):
                if provider == "openai":
                    response = await client.responses.create(
                        model=model,
                        instructions=_PROMPT.read_text(encoding="utf-8"),
                        input=json.dumps(payload, ensure_ascii=False),
                        text={
                            "format": {
                                "type": "json_schema",
                                "name": "resume_review",
                                "strict": True,
                                "schema": REVIEW_SCHEMA,
                            }
                        },
                    )
                    content = response.output_text
                else:
                    response = await client.chat.completions.create(
                        model=model,
                        messages=[
                            {"role": "system", "content": _PROMPT.read_text(encoding="utf-8")},
                            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
                        ],
                        response_format={
                            "type": "json_schema",
                            "json_schema": {
                                "name": "resume_review",
                                "strict": True,
                                "schema": REVIEW_SCHEMA,
                            },
                        },
                        temperature=0,
                        # Leave headroom under Groq's 1,000 output tokens/minute tier.
                        max_completion_tokens=900 if provider == "groq" else omit,
                    )
                    content = response.choices[0].message.content or ""
            result = ResumeReviewOutput.model_validate_json(content)
            if any(
                item.section_index >= len(section_scores)
                for item in (*result.strengths, *result.weaknesses)
            ):
                raise ValueError("invalid_resume_review_sections")
            return result
        except ResumeReviewError:
            raise
        except (ValidationError, ValueError) as exc:
            logger.warning("Resume AI review returned invalid structured output")
            raise ResumeReviewError("JOB_SEEKER_AI_INVALID_RESPONSE") from exc
        except Exception as exc:
            error_code = provider_error_code(exc)
            logger.warning(
                "Resume AI review failed: provider=%s model=%s status=%s error=%s",
                provider,
                model,
                getattr(exc, "status_code", "network-or-client"),
                error_code,
            )
            raise ResumeReviewError(error_code) from exc


def get_resume_reviewer() -> ResumeReviewer:
    return ResumeReviewer()
