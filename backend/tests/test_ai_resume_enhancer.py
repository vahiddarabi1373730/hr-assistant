"""Configured AI resume-enhancement transport and output contract."""

import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from starlette.datastructures import UploadFile

from app.ai import resume_enhancer
from app.ai.resume_enhancer import ResumeEnhancementContent, ResumeEnhancementError, ResumeEnhancer
from app.ai.resume_review import ResumeWeakness
from app.config import settings
from app.job_seeker_matches import improve_resume as improve_resume_endpoint


@pytest.fixture
def enhancement_transport(monkeypatch):
    monkeypatch.setattr(settings, "resume_ai_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-groq-only")
    monkeypatch.setattr(settings, "groq_base_url", "https://api.groq.test")
    monkeypatch.setattr(settings, "resume_summary_model", "configured-groq-model")
    completion = AsyncMock()
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=completion)))

    class ClientContext:
        async def __aenter__(self):
            return client

        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr(resume_enhancer, "AsyncOpenAI", lambda **kwargs: ClientContext())
    return completion


def response(language: str = "fa"):
    content = {
        "language": language,
        "full_name": "آوا رضایی",
        "headline": "طراح محصول",
        "location": "تهران",
        "summary": "طراح محصول با تجربهٔ طراحی داشبورد و مسیر ثبت‌نام.",
        "skills": ["طراحی تعامل", "Figma"],
        "work": [{
            "title": "طراح محصول",
            "company": "گروه مسیر",
            "start": "۱۴۰۱",
            "end": "۱۴۰۳",
            "current": False,
            "description": "طراحی داشبورد فروش و بهبود تجربهٔ جست‌وجو.",
        }],
        "education": [{
            "degree": "کارشناسی",
            "field": "طراحی صنعتی",
            "institution": "دانشگاه هنر",
            "year": "۱۳۹۷",
        }],
    }
    message = SimpleNamespace(content=json.dumps(content, ensure_ascii=False))
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


async def test_uses_configured_model_sanitizes_contact_and_passes_review_points(
    enhancement_transport,
):
    enhancement_transport.return_value = response()
    weakness = ResumeWeakness(
        section_index=2,
        title="اثر نامشخص",
        issue="نتیجهٔ داشبورد گفته نشده است.",
        action="فقط اگر در متن هست، نتیجه را روشن کنید.",
    )

    result = await ResumeEnhancer().enhance(
        "آوا رضایی Email: private@example.com phone: 09123456789 "
        "Portfolio: www.example.com/dashboard",
        [weakness],
    )

    assert result.full_name == "آوا رضایی"
    call = enhancement_transport.call_args.kwargs
    assert call["model"] == "configured-groq-model"
    assert call["response_format"]["json_schema"]["strict"] is True
    payload = json.loads(call["messages"][1]["content"])
    assert payload["improvement_points"][0]["title"] == "اثر نامشخص"
    assert "[ایمیل حذف شد]" in payload["resume_text"]
    assert "[شماره حذف شد]" in payload["resume_text"]
    assert "[لینک حذف شد]" in payload["resume_text"]
    assert "private@example.com" not in call["messages"][1]["content"]


async def test_rejects_unsupported_language(enhancement_transport):
    enhancement_transport.return_value = response(language="fr")
    with pytest.raises(ResumeEnhancementError, match="JOB_SEEKER_AI_INVALID_RESPONSE"):
        await ResumeEnhancer().enhance("resume text", [])


async def test_reports_missing_provider_configuration(monkeypatch):
    monkeypatch.setattr(settings, "resume_ai_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "")
    with pytest.raises(ResumeEnhancementError, match="JOB_SEEKER_AI_NOT_CONFIGURED"):
        await ResumeEnhancer().enhance("resume text", [])


async def test_improvement_endpoint_reuses_source_contacts_and_guidance():
    received = {}

    class FakeEnhancer:
        async def enhance(self, text, weaknesses):
            received["weaknesses"] = weaknesses
            return ResumeEnhancementContent(
                language="en",
                full_name="Ada Example",
                headline="Frontend Developer",
                location="Tehran",
                summary="Frontend developer with experience building interfaces.",
                skills=["React"],
                work=[],
                education=[],
            )

    weakness = {
        "section_index": 2,
        "title": "Impact unclear",
        "issue": "A result is not stated.",
        "action": "Clarify the result only if supported by the resume.",
    }
    result = await improve_resume_endpoint(
        _user=object(),
        file=UploadFile(
            filename="resume.txt",
            file=BytesIO(b"Ada Example\nEmail: ada@example.com\nPhone: 09123456789\nWebsite: https://ada.example.com"),
        ),
        enhancer=FakeEnhancer(),
        weaknesses=json.dumps([weakness]),
    )

    assert result.email == "ada@example.com"
    assert result.phone == "09123456789"
    assert result.website == "https://ada.example.com"
    assert received["weaknesses"][0].title == "Impact unclear"