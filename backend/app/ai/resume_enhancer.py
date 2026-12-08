"""Create a fact-grounded, structured resume draft from uploaded resume text."""

import asyncio
import json
import logging
from pathlib import Path
from typing import Annotated, Literal

from openai import AsyncOpenAI, omit
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.ai.resume_review import ResumeWeakness, provider_error_code, sanitize_resume_text
from app.config import settings

logger = logging.getLogger(__name__)
_PROMPT = Path(__file__).parent / "prompts" / "resume_enhancement_v1.md"
ResumeText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


class ResumeExperience(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    title: ResumeText
    company: ResumeText
    start: ResumeText
    end: ResumeText
    current: bool
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=7000)]


class ResumeEducation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    degree: ResumeText
    field: ResumeText
    institution: ResumeText
    year: ResumeText


class ResumeEnhancementContent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    language: Literal["fa", "en"]
    full_name: ResumeText
    headline: ResumeText
    location: ResumeText
    summary: Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
    skills: list[ResumeText] = Field(max_length=30)
    work: list[ResumeExperience] = Field(max_length=15)
    education: list[ResumeEducation] = Field(max_length=12)


class ResumeEnhancementError(Exception):
    """The configured provider could not produce a valid resume draft."""


_EXPERIENCE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "company": {"type": "string"},
        "start": {"type": "string"},
        "end": {"type": "string"},
        "current": {"type": "boolean"},
        "description": {"type": "string"},
    },
    "required": ["title", "company", "start", "end", "current", "description"],
    "additionalProperties": False,
}
_EDUCATION_SCHEMA = {
    "type": "object",
    "properties": {
        "degree": {"type": "string"},
        "field": {"type": "string"},
        "institution": {"type": "string"},
        "year": {"type": "string"},
    },
    "required": ["degree", "field", "institution", "year"],
    "additionalProperties": False,
}
ENHANCEMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "language": {"type": "string", "enum": ["fa", "en"]},
        "full_name": {"type": "string"},
        "headline": {"type": "string"},
        "location": {"type": "string"},
        "summary": {"type": "string"},
        "skills": {"type": "array", "items": {"type": "string"}},
        "work": {"type": "array", "items": _EXPERIENCE_SCHEMA},
        "education": {"type": "array", "items": _EDUCATION_SCHEMA},
    },
    "required": [
        "language", "full_name", "headline", "location", "summary", "skills", "work", "education"
    ],
    "additionalProperties": False,
}


class ResumeEnhancer:
    async def enhance(
        self, text: str, weaknesses: list[ResumeWeakness]
    ) -> ResumeEnhancementContent:
        provider = settings.resume_ai_provider
        if provider == "groq":
            api_key, base_url = settings.groq_api_key, settings.groq_base_url
        elif provider == "ollama":
            api_key, base_url = "ollama", settings.ollama_base_url
        else:
            api_key, base_url = settings.openai_api_key, settings.openai_base_url
        if not api_key:
            raise ResumeEnhancementError("JOB_SEEKER_AI_NOT_CONFIGURED")

        model = settings.resume_summary_model or settings.resume_extract_model
        payload = {
            "resume_text": sanitize_resume_text(text[: settings.resume_text_cap_chars]),
            "improvement_points": [
                item.model_dump(include={"title", "issue", "action"}) for item in weaknesses
            ],
        }
        try:
            async with (
                asyncio.timeout(90),
                AsyncOpenAI(
                    api_key=api_key, base_url=base_url, timeout=75, max_retries=0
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
                                "name": "resume_enhancement",
                                "strict": True,
                                "schema": ENHANCEMENT_SCHEMA,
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
                                "name": "resume_enhancement",
                                "strict": True,
                                "schema": ENHANCEMENT_SCHEMA,
                            },
                        },
                        temperature=0,
                        max_completion_tokens=2400 if provider == "groq" else omit,
                    )
                    content = response.choices[0].message.content or ""
            result = ResumeEnhancementContent.model_validate_json(content)
            return result
        except ResumeEnhancementError:
            raise
        except (ValidationError, ValueError) as exc:
            logger.warning("Resume AI enhancement returned invalid structured output")
            raise ResumeEnhancementError("JOB_SEEKER_AI_INVALID_RESPONSE") from exc
        except Exception as exc:
            error_code = provider_error_code(exc)
            logger.warning(
                "Resume AI enhancement failed: provider=%s model=%s status=%s error=%s",
                provider,
                model,
                getattr(exc, "status_code", "network-or-client"),
                error_code,
            )
            raise ResumeEnhancementError(error_code) from exc


def get_resume_enhancer() -> ResumeEnhancer:
    return ResumeEnhancer()