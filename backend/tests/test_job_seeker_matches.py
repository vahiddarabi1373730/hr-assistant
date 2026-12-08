"""Both account types can match a resume against public ads."""

import json
from uuid import UUID

import pytest
from fastapi_users.password import PasswordHelper
from sqlalchemy import func, select

from app.ai.resume_enhancer import ResumeEnhancementContent, get_resume_enhancer
from app.ai.resume_review import (
    ResumeReviewOutput,
    ResumeStrength,
    ResumeWeakness,
    get_resume_reviewer,
)
from app.main import app as fastapi_app
from app.market_jobs import store_job_ads
from app.models import ResumeFile, User
from app.parsing import documents
from app.rls import set_current_org

from .test_extract_text import make_pdf
from .test_ingest_api import PASSWORD, signup

PATH = "/api/job-seeker/job-matches"
IMPROVE_PATH = "/api/job-seeker/improve-resume"


@pytest.fixture(autouse=True)
def mock_resume_reviewer():
    class FakeReviewer:
        async def review(self, text, section_scores):
            return ResumeReviewOutput(
                strengths=[
                    ResumeStrength(
                        section_index=2,
                        title="مهارت‌های توسعه",
                        evidence="React و Python در رزومه آمده‌اند.",
                        value="حوزهٔ فنی داوطلب را مشخص می‌کند.",
                    )
                ],
                weaknesses=[
                    ResumeWeakness(
                        section_index=2,
                        title="نبود شواهد کاربرد مهارت",
                        issue="مثالی از کاربرد مهارت‌ها در پروژه دیده نمی‌شود.",
                        action="نقش React را در یکی از پروژه‌ها توضیح دهید.",
                    )
                ],
            )

    previous = fastapi_app.dependency_overrides.get(get_resume_reviewer)
    fastapi_app.dependency_overrides[get_resume_reviewer] = FakeReviewer
    yield
    if previous is None:
        fastapi_app.dependency_overrides.pop(get_resume_reviewer, None)
    else:
        fastapi_app.dependency_overrides[get_resume_reviewer] = previous


def ad(identifier, title, skills):
    return {
        "source": "jobvision",
        "source_id": identifier,
        "title": title,
        "company": "آزمون",
        "location": "تهران",
        "salary": "",
        "description": "Python, React and frontend experience" if identifier == "123" else "",
        "skills": skills,
        "date_posted": "2026-10-25",
        "url": f"https://jobvision.ir/jobs/{identifier}",
    }


async def test_job_seeker_login_and_private_resume_matching(
    api_client, app_session_factory, monkeypatch
):
    resume = {"file": ("resume.txt", "توسعه‌دهنده فرانت‌اند با ری‌اکت و پایتون".encode())}
    assert (await api_client.post(PATH, files=resume)).status_code == 401

    await signup(api_client, "hr@example.com", "Example Recruiting")
    hr = (await api_client.get("/api/me")).json()
    assert hr["user_type"] == "hr"
    assert hr["role"] == "admin"
    second_org = await api_client.post("/api/organizations", json={"name": "Second workspace"})
    assert second_org.status_code == 201
    email = "seeker@example.com"
    async with app_session_factory.begin() as session:
        session.add(User(email=email, hashed_password=PasswordHelper().hash(PASSWORD)))
        await set_current_org(session, UUID(hr["org"]["id"]))
        await store_job_ads(
            session, UUID(hr["org"]["id"]), [ad("123", "Frontend Developer", "React، Python")]
        )
        other = UUID(second_org.json()["id"])
        await set_current_org(session, other)
        await store_job_ads(
            session,
            other,
            [
                ad("123", "Frontend Developer", "React، Python"),
                ad("124", "Python Developer", "Django"),
                ad("125", "Accountant", "Excel"),
            ],
        )

    hr_matches = await api_client.post(PATH, files=resume)
    assert hr_matches.status_code == 200, hr_matches.text

    login = await api_client.post("/auth/login", data={"username": email, "password": PASSWORD})
    assert login.status_code == 204
    headers = {"X-Organization-ID": hr["org"]["id"]}
    me = (await api_client.get("/api/me", headers=headers)).json()
    assert me["user_type"] == "job_seeker"
    assert (me["org"], me["role"], me["organizations"]) == (None, None, [])
    assert (await api_client.get("/api/market-jobs", headers=headers)).status_code == 403

    matched = await api_client.post(PATH, files=resume, headers=headers)
    assert matched.status_code == 200, matched.text
    body = matched.json()
    assert body == hr_matches.json()
    assert body["catalog_empty"] is False
    assert [item["source_id"] for item in body["items"]] == ["123"]
    assert body["items"][0]["matched_skills"] == ["React", "Python"]
    assert body["items"][0]["score"] >= 80
    assert "org_id" not in body["items"][0]
    assert body["report"]["overall_score"] >= 0
    assert len(body["report"]["sections"]) == 7
    assert {"strengths", "weaknesses", "sections"} <= body["report"].keys()
    strength = body["report"]["strength_details"][0]
    weakness = body["report"]["weakness_details"][0]
    assert strength["title"] == "مهارت‌های توسعه"
    assert body["report"]["strengths"] == [f"{strength['evidence']} {strength['value']}"]
    assert body["report"]["sections"][2]["feedback"] == weakness["action"]
    assert body["report"]["sections"][0]["feedback"].startswith("ایمیل و شمارهٔ تماس")

    empty = await api_client.post(PATH, files={"file": ("blank.txt", b"")})
    assert empty.status_code == 422
    invalid = await api_client.post(PATH, files={"file": ("broken.pdf", b"%PDF-1.7")})
    assert invalid.status_code == 422

    def ocr(arguments, *, input_data=None, timeout=None):
        if arguments == ["tesseract", "--list-langs"]:
            return b"eng\nfas\n"
        assert arguments[:5] == ["tesseract", "stdin", "stdout", "-l", "fas+eng"]
        assert input_data.startswith(b"\x89PNG")
        assert timeout > 0
        return b"Frontend Developer with React and Python"

    scanned = {"file": ("scan.pdf", make_pdf([]))}
    monkeypatch.setattr(documents.settings, "ocr_enabled", True)
    monkeypatch.setattr(documents, "_find_tesseract", lambda: "tesseract")
    monkeypatch.setattr(documents, "run_command", ocr)
    recognized = await api_client.post(PATH, files=scanned)
    assert recognized.status_code == 200, recognized.text
    scanned_body = recognized.json()
    assert scanned_body["catalog_empty"] is False
    assert scanned_body["items"][0]["source_id"] == "123"
    assert scanned_body["report"]["overall_score"] >= 0

    monkeypatch.setattr(documents, "_find_tesseract", lambda: None)
    unavailable = await api_client.post(PATH, files=scanned)
    assert unavailable.status_code == 503
    assert unavailable.json() == {"detail": "JOB_SEEKER_OCR_UNAVAILABLE"}

    async with app_session_factory() as session:
        await set_current_org(session, UUID(hr["org"]["id"]))
        assert await session.scalar(select(func.count()).select_from(ResumeFile)) == 0


async def test_matching_includes_related_fields_after_all_direct_matches(
    api_client, app_session_factory
):
    await signup(api_client, "frontend@example.com", "Frontend recruiting")
    me = (await api_client.get("/api/me")).json()
    org = UUID(me["org"]["id"])
    direct_ids = [str(ident) for ident in range(200, 221)]
    async with app_session_factory.begin() as session:
        await set_current_org(session, org)
        await store_job_ads(
            session,
            org,
            [
                *(ad(ident, "برنامه نویس Angular", "Angular") for ident in direct_ids),
                ad("221", "توسعه‌دهنده فرانت‌اند", ""),
                ad("222", "برنامه‌نویس نرم‌افزار", "Vue.js"),
                ad("223", "حسابدار", "Excel"),
                ad("224", "Backend Developer", "Django"),
            ],
        )

    matched = await api_client.post(PATH, files={"file": ("resume.txt", b"Angular experience")})
    assert matched.status_code == 200, matched.text
    items = matched.json()["items"]
    assert len(items) == 21
    assert {item["source_id"] for item in items} == set(direct_ids)
    assert all(item["title_matched"] and not item["related_fields"] for item in items)
    assert all(item["score"] >= 80 for item in items)


async def test_improve_resume_uses_feedback_and_preserves_original_contact(api_client):
    await signup(api_client, "improve@example.com", "Resume improvement")
    captured = {}

    class FakeEnhancer:
        async def enhance(self, text, weaknesses):
            captured["text"] = text
            captured["weaknesses"] = weaknesses
            return ResumeEnhancementContent(
                language="en",
                full_name="Ada Example",
                headline="Frontend Developer",
                location="Tehran",
                summary="Frontend developer with experience building interfaces.",
                skills=["React", "Python"],
                work=[{
                    "title": "Frontend Developer",
                    "company": "Example Co.",
                    "start": "2022",
                    "end": "2025",
                    "current": False,
                    "description": "Built React interfaces for internal reporting.",
                }],
                education=[],
            )

    previous = fastapi_app.dependency_overrides.get(get_resume_enhancer)
    fastapi_app.dependency_overrides[get_resume_enhancer] = FakeEnhancer
    try:
        points = [{
            "section_index": 2,
            "title": "Impact unclear",
            "issue": "The reporting project has no stated result.",
            "action": "Clarify the result only if it appears in the source.",
        }]
        response = await api_client.post(
            IMPROVE_PATH,
            data={"weaknesses": json.dumps(points)},
            files={
                "file": (
                    "resume.txt",
                    b"Ada Example\nEmail: ada@example.com\nPhone: 09123456789\n"
                    b"Portfolio: https://ada.example.com\nReact developer",
                )
            },
        )
    finally:
        if previous is None:
            fastapi_app.dependency_overrides.pop(get_resume_enhancer, None)
        else:
            fastapi_app.dependency_overrides[get_resume_enhancer] = previous

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["email"] == "ada@example.com"
    assert result["phone"] == "09123456789"
    assert result["website"] == "https://ada.example.com"
    assert result["skills"] == ["React", "Python"]
    assert result["work"][0]["company"] == "Example Co."
    assert captured["weaknesses"][0].title == "Impact unclear"


async def test_improve_resume_requires_authentication(api_client):
    response = await api_client.post(
        IMPROVE_PATH,
        data={"weaknesses": "[]"},
        files={"file": ("resume.txt", b"resume text")},
    )
    assert response.status_code == 401
