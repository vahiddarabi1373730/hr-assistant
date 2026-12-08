"""Configured AI resume-review transport and output contract."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.ai import resume_review
from app.ai.resume_review import ResumeReviewer, ResumeReviewError
from app.config import settings


@pytest.fixture
def review_transport(monkeypatch):
    monkeypatch.setattr(settings, "resume_ai_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-groq-only")
    monkeypatch.setattr(settings, "groq_base_url", "https://api.groq.test")
    monkeypatch.setattr(settings, "resume_extract_model", "configured-groq-model")
    completion = AsyncMock()
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=completion)))

    class ClientContext:
        async def __aenter__(self):
            return client

        async def __aexit__(self, *args):
            return False

    constructor = lambda **kwargs: ClientContext()  # noqa: E731
    monkeypatch.setattr(resume_review, "AsyncOpenAI", constructor)
    return completion


def response(section_index: int = 2):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=json.dumps(
                        {
                            "strengths": [
                                {
                                    "section_index": section_index,
                                    "title": "کاربرد Python در پروژه",
                                    "evidence": "پروژهٔ گزارش‌گیری با Python پیاده شده است.",
                                    "value": "کاربرد عملی مهارت برنامه‌نویسی را نشان می‌دهد.",
                                }
                            ],
                            "weaknesses": [
                                {
                                    "section_index": section_index,
                                    "title": "اثر نامشخص پروژه",
                                    "issue": "برای پروژهٔ گزارش‌گیری نتیجه‌ای ذکر نشده است.",
                                    "action": "بازهٔ اندازه‌گیری و تغییر زمان گزارش‌گیری را بنویسید.",
                                }
                            ],
                        }
                    )
                )
            )
        ]
    )


async def test_uses_configured_groq_model_and_sanitizes_contact(review_transport):
    review_transport.return_value = response()
    report = await ResumeReviewer().review(
        "Email: private@example.com, phone: 09123456789 "
        "Portfolio: www.example.com/profile Resume facts",
        [{"name": f"section-{index}", "score": 60} for index in range(7)],
    )

    assert report.strengths[0].evidence == "پروژهٔ گزارش‌گیری با Python پیاده شده است."
    assert report.weaknesses[0].action == "بازهٔ اندازه‌گیری و تغییر زمان گزارش‌گیری را بنویسید."
    call = review_transport.call_args.kwargs
    assert call["model"] == "configured-groq-model"
    assert call["max_completion_tokens"] == 900
    assert call["response_format"]["json_schema"]["strict"] is True
    payload = json.loads(call["messages"][1]["content"])
    assert payload["section_scores"][2]["section_index"] == 2
    assert "[ایمیل حذف شد]" in payload["resume_text"]
    assert "[شماره حذف شد]" in payload["resume_text"]
    assert "[لینک حذف شد]" in payload["resume_text"]
    assert "private@example.com" not in call["messages"][1]["content"]


async def test_rejects_feedback_for_an_unknown_section(review_transport):
    review_transport.return_value = response(section_index=7)
    with pytest.raises(ResumeReviewError, match="JOB_SEEKER_AI_INVALID_RESPONSE"):
        await ResumeReviewer().review("resume content", [{"name": "skills", "score": 50}] * 7)


async def test_reports_missing_provider_configuration(monkeypatch):
    monkeypatch.setattr(settings, "resume_ai_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "")
    with pytest.raises(ResumeReviewError, match="JOB_SEEKER_AI_NOT_CONFIGURED"):
        await ResumeReviewer().review("resume content", [])


async def test_switches_to_openai_responses_transport(monkeypatch):
    monkeypatch.setattr(settings, "resume_ai_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "test-openai-only")
    monkeypatch.setattr(settings, "resume_extract_model", "configured-openai-model")
    create = AsyncMock(
        return_value=SimpleNamespace(output_text=response().choices[0].message.content)
    )
    client = SimpleNamespace(responses=SimpleNamespace(create=create))

    class ClientContext:
        async def __aenter__(self):
            return client

        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr(resume_review, "AsyncOpenAI", lambda **kwargs: ClientContext())
    result = await ResumeReviewer().review("resume evidence", [{"name": "Skills", "score": 30}] * 7)

    assert result.strengths[0].section_index == result.weaknesses[0].section_index == 2
    assert create.call_args.kwargs["model"] == "configured-openai-model"
    assert create.call_args.kwargs["text"]["format"]["strict"] is True


@pytest.mark.parametrize(
    ("status_code", "error_code"),
    [
        (400, "JOB_SEEKER_AI_REQUEST_REJECTED"),
        (401, "JOB_SEEKER_AI_AUTH_FAILED"),
        (404, "JOB_SEEKER_AI_MODEL_NOT_FOUND"),
        (429, "JOB_SEEKER_AI_RATE_LIMITED"),
        (503, "JOB_SEEKER_AI_UNAVAILABLE"),
    ],
)
async def test_returns_safe_actionable_provider_error(review_transport, status_code, error_code):
    class ProviderError(Exception):
        pass

    error = ProviderError("provider error details are not shown to users")
    error.status_code = status_code
    review_transport.side_effect = error

    with pytest.raises(ResumeReviewError, match=error_code):
        await ResumeReviewer().review("resume content", [{"name": "skills", "score": 50}])
