"""Match an uploaded resume against the collected public ads."""

import asyncio
import json
import re
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.resume_enhancer import (
    ResumeEnhancementContent,
    ResumeEnhancementError,
    ResumeEnhancer,
    get_resume_enhancer,
)
from app.ai.resume_review import (
    ResumeReviewer,
    ResumeReviewError,
    ResumeStrength,
    ResumeWeakness,
    get_resume_reviewer,
)
from app.config import settings
from app.db import get_session
from app.job_crawler import (
    FRONTEND_HINTS,
    SITES,
    TOPICS,
    job_id,
    keyword_pattern,
    normalized,
    source_url,
)
from app.market_jobs import Source
from app.parsing.documents import extract_text_with_ocr
from app.parsing.extract_text import ExtractionError
from app.users import CurrentUserDep

router = APIRouter(prefix="/api/job-seeker", tags=["job seeker"])

_WORD = re.compile(r"\.?[^\W_]+(?:\.[^\W_]+)*[+#]*")
_RESUME_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_RESUME_PHONE = re.compile(r"(?<!\w)(?:\+?98|0098|0)?9[\d۰-۹\s().-]{9,}(?!\w)")
_RESUME_URL = re.compile(
    r"(?:https?://|www\.)\S+|\b(?:[a-z0-9-]+\.)+(?:com|net|org|io|ir|dev|co|me)(?:/\S*)?",
    re.IGNORECASE,
)
_SKILL_SEPARATOR = re.compile(r"[,،;؛\n|/]+")
_PROGRAMMER_TITLE = re.compile(r"\bبرنامه\s+نویس\b")
_TITLE_STOP_WORDS = set(
    """
    استخدام کارشناس کارآموز همکار ارشد جونیور سینیور متخصص توسعه دهنده مدیر مهندس
    senior junior lead intern specialist developer programmer engineer manager the of and for
    و در به از با برای یک
""".split()
)
_ALIASES = {
    normalized(alias): normalized(name) for name, aliases in TOPICS.items() for alias in aliases
}
_ALIAS_PATTERN = re.compile(
    r"(?<![\w+#])(?:"
    + "|".join(map(re.escape, sorted(_ALIASES, key=len, reverse=True)))
    + r")(?![\w+#])"
)
_KNOWN_SKILLS = {normalized(name): name for name in TOPICS}


class JobMatch(BaseModel):
    source: Source
    source_id: str
    title: str
    company: str
    location: str
    salary: str
    published_on: date | None
    url: str
    score: int
    matched_skills: list[str]
    title_matched: bool
    related_fields: list[str]


class ResumeSectionScore(BaseModel):
    name: str
    score: int
    status: str
    feedback: str


class ResumeReport(BaseModel):
    overall_score: int
    strengths: list[str]
    weaknesses: list[str]
    sections: list[ResumeSectionScore]
    strength_details: list[ResumeStrength] = Field(default_factory=list)
    weakness_details: list[ResumeWeakness] = Field(default_factory=list)


class JobMatches(BaseModel):
    items: list[JobMatch]
    catalog_empty: bool
    report: ResumeReport


class EnhancedResume(ResumeEnhancementContent):
    email: str = ""
    phone: str = ""
    website: str = ""


def _section(text: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)


def resume_report(text: str) -> ResumeReport:
    normalized_text = normalized(text)
    compact = f" {normalized_text} "
    sections: list[ResumeSectionScore] = []
    strengths: list[str] = []
    weaknesses: list[str] = []

    def add_section(name: str, score: int, feedback: str) -> None:
        status = "strong" if score >= 80 else "needs_work" if score >= 50 else "missing"
        sections.append(
            ResumeSectionScore(
                name=name, score=max(0, min(100, score)), status=status, feedback=feedback
            )
        )
        if status == "strong":
            strengths.append(feedback)
        elif status != "strong":
            weaknesses.append(feedback)

    has_email = bool(re.search(r"[^\s@]+@[^\s@]+\.[^\s@]+", text))
    has_phone = bool(re.search(r"(?:\+98|0098|0)?9\d{9}|(?:۰|۰?۹)[\d۰-۹\s-]{9,}", text))
    contact_score = (50 if has_email else 0) + (50 if has_phone else 0)
    add_section(
        "اطلاعات تماس",
        contact_score,
        "اطلاعات تماس کامل و قابل دسترس است."
        if contact_score == 100
        else "ایمیل و شمارهٔ تماس قابل مشاهده را در بخش اطلاعات تماس اضافه کنید.",
    )

    summary_present = _section(
        compact,
        (r"\b(summary|profile|about|objective)\b", r"(خلاصه|معرفی|درباره\s*خود|هدف\s*شغلی)"),
    )
    summary_score = 80 if summary_present and len(text) >= 500 else 55 if summary_present else 25
    add_section(
        "خلاصه و معرفی",
        summary_score,
        "معرفی کوتاه و مشخصی در ابتدای رزومه وجود دارد."
        if summary_score >= 80
        else "یک معرفی حرفه‌ای ۳ تا ۵ جمله‌ای شامل تخصص، تجربه و هدف شغلی اضافه کنید.",
    )

    skill_count = len(set(_ALIAS_PATTERN.findall(normalized_text)))
    separator_count = len(re.findall(r"[,،|؛;/]", text))
    skills_present = _section(
        compact, (r"\bskills\b", r"(مهارت ها|مهارتهای|مهارت های|توانایی ها|تکنولوژی ها)")
    )
    skills_score = min(
        100,
        35 + skill_count * 4 + (20 if skills_present else 0) + (10 if separator_count >= 3 else 0),
    )
    add_section(
        "مهارت‌ها",
        skills_score,
        "مهارت‌های کلیدی به‌وضوح در رزومه قابل تشخیص هستند."
        if skills_score >= 80
        else "مهارت‌ها را در بخش جداگانه، با نام‌های دقیق و مرتبط با موقعیت هدف دسته‌بندی کنید.",
    )

    experience_present = _section(
        compact,
        (
            r"\b(experience|employment|work history|projects)\b",
            r"(سوابق کاری|تجربه کاری|تجربیات شغلی|پروژه)",
        ),
    )
    quantifiers = len(
        re.findall(
            r"(?:\d+(?:[.,]\d+)?\s*(?:%|درصد|سال|ماه|نفر|پروژه)|افزایش|کاهش)", text, re.IGNORECASE
        )
    )
    experience_score = (55 if experience_present else 20) + min(35, quantifiers * 8)
    add_section(
        "سوابق کاری",
        experience_score,
        "سوابق کاری با جزئیات یا نتایج قابل اندازه‌گیری پشتیبانی شده‌اند."
        if experience_score >= 80
        else "هر نقش را با عنوان، شرکت، بازهٔ زمانی و دستاوردهای اندازه‌پذیر شرح دهید.",
    )

    education_present = _section(
        compact,
        (
            r"\b(education|degree|university|college)\b",
            r"(تحصیلات|دانشگاه|دانشکده|کارشناسی|کارشناسی ارشد|دکتری)",
        ),
    )
    education_score = 85 if education_present else 35
    add_section(
        "تحصیلات",
        education_score,
        "اطلاعات تحصیلی به‌روشنی آمده است."
        if education_present
        else "مقطع، رشته و نام مؤسسهٔ تحصیلی را در بخش آموزش ثبت کنید.",
    )

    languages_present = _section(compact, (r"\blanguages\b", r"(زبان ها|زبانهای|زبان خارجی)"))
    cert_present = _section(compact, (r"\b(certifications?|courses?)\b", r"(گواهی|مدرک| دوره)"))
    extra_score = (55 if languages_present else 25) + (30 if cert_present else 0)
    add_section(
        "زبان‌ها و گواهی‌ها",
        min(100, extra_score),
        "زبان‌ها یا گواهی‌های حرفه‌ای رزومه تقویت کرده‌اند."
        if extra_score >= 80
        else "سطح زبان‌ها و گواهی‌های مرتبط را در بخش‌های مجزا ذکر کنید.",
    )

    achievements_present = quantifiers > 0
    achievement_score = min(100, 40 + quantifiers * 15)
    add_section(
        "دستاوردها و نتایج",
        achievement_score,
        "دستاوردهای عددی و نتایج قابل سنجش از رزومه برجسته شده‌اند."
        if achievements_present
        else "دستاوردها را با عدد، درصد، زمان، بودجه یا تعداد پروژه نشان دهید.",
    )

    overall = round(sum(section.score for section in sections) / len(sections))
    return ResumeReport(
        overall_score=overall,
        strengths=list(dict.fromkeys(strengths))[:5],
        weaknesses=list(dict.fromkeys(weaknesses))[:5],
        sections=sections,
    )


def _words(value: str) -> list[str]:
    canonical = _ALIAS_PATTERN.sub(lambda match: _ALIASES[match[0]], normalized(value))
    return _WORD.findall(canonical)


_FIELD_PATTERNS = {
    label: keyword_pattern(tuple(" ".join(_words(hint)) for hint in hints))
    for label, hints in {
        "فرانت‌اند": (
            *FRONTEND_HINTS,
            "Angular",
            "React",
            "Vue.js",
            "TypeScript",
            "JavaScript",
            "جاوااسکریپت",
            "HTML",
            "CSS",
            "Next.js",
            "Nuxt.js",
            "Svelte",
        ),
        "بک‌اند": (
            "Backend",
            "Back-End",
            "بک‌اند",
            "بکند",
            "Django",
            "FastAPI",
            ".NET",
            "Node.js",
            "Laravel",
            "Spring Boot",
        ),
    }.items()
}


def _match(
    ad: RowMapping,
    resume_words: set[str],
    resume_text: str,
    resume_fields: dict[str, re.Pattern[str]],
) -> JobMatch | None:
    title_text = " ".join(_words(ad.title))
    title = set(_PROGRAMMER_TITLE.sub(" ", title_text).split()) - _TITLE_STOP_WORDS
    shared_title = title & resume_words
    title_matched = bool(shared_title) and (
        shared_title == title or len(shared_title) >= 2 or bool(shared_title & _KNOWN_SKILLS.keys())
    )

    skills: dict[str, str] = {}
    for label in _SKILL_SEPARATOR.split(ad.skills):
        phrase = " ".join(_words(label))
        if phrase and len(phrase) <= 80 and phrase not in _TITLE_STOP_WORDS:
            skills.setdefault(phrase, label.strip())
    shared_skills = [label for phrase, label in skills.items() if f" {phrase} " in resume_text]

    description = set(_words(ad.description))
    shared_known = description & resume_words & _KNOWN_SKILLS.keys()
    direct_match = title_matched or shared_skills or len(shared_known) >= 2
    related_fields = []
    if not direct_match:
        related_fields = [
            label
            for label, pattern in resume_fields.items()
            if pattern.search(title_text) or any(pattern.search(phrase) for phrase in skills)
        ]
        if not related_fields:
            return None

    url = source_url(ad.source, SITES[ad.source], ad.url)
    if not url or job_id(ad.source, url) != ad.source_id:
        return None

    # Prefer evidence in the title and skill tags, then use the description.
    title_score = len(shared_title) / max(len(title), 1) if title_matched else 0
    skill_score = len(shared_skills) / max(len(skills), 1)
    description_score = min(len(shared_known) / 3, 1)
    score = round(45 * title_score + 45 * skill_score + 10 * description_score)
    matched_skills = shared_skills or [_KNOWN_SKILLS[word] for word in sorted(shared_known)]
    return JobMatch.model_validate(
        {
            **ad,
            "url": url,
            "score": max(score, 1),
            "matched_skills": matched_skills[:8],
            "title_matched": title_matched,
            "related_fields": related_fields,
        }
    )


@router.post("/job-matches")
async def match_jobs(
    _user: CurrentUserDep,
    file: UploadFile,
    session: Annotated[AsyncSession, Depends(get_session)],
    reviewer: Annotated[ResumeReviewer, Depends(get_resume_reviewer)],
) -> JobMatches:
    data = await file.read(settings.resume_max_bytes + 1)
    if len(data) > settings.resume_max_bytes:
        raise HTTPException(status_code=413, detail="FILE_TOO_LARGE")
    if not data:
        raise HTTPException(status_code=422, detail="EMPTY_FILE")
    try:
        extracted = await asyncio.to_thread(extract_text_with_ocr, data, file.filename or "")
    except ExtractionError as exc:
        if exc.reason == "ocr_unavailable":
            raise HTTPException(status_code=503, detail="JOB_SEEKER_OCR_UNAVAILABLE") from exc
        raise HTTPException(status_code=422, detail="JOB_SEEKER_RESUME_UNREADABLE") from exc

    words = _words(extracted.text)
    resume_words, resume_text = set(words), f" {' '.join(words)} "
    resume_fields = {
        label: pattern for label, pattern in _FIELD_PATTERNS.items() if pattern.search(resume_text)
    }
    catalog_empty = True
    matches: list[JobMatch] = []
    rows = await session.stream(text("select * from public.market_job_catalog"))
    async for batch in rows.mappings().partitions(128):
        catalog_empty = False
        matches.extend(
            match for ad in batch if (match := _match(ad, resume_words, resume_text, resume_fields))
        )
    matches.sort(
        key=lambda item: (
            not item.related_fields,
            item.score,
            item.published_on or date.min,
            item.source,
            item.source_id,
        ),
        reverse=True,
    )
    close_matches = [match for match in matches if not match.related_fields and match.score >= 80]
    report = resume_report(extracted.text)
    try:
        ai_review = await reviewer.review(
            extracted.text,
            [section.model_dump(exclude={"feedback"}) for section in report.sections],
        )
    except ResumeReviewError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    section_feedback: dict[int, str] = {}
    for item in ai_review.weaknesses:
        section_feedback.setdefault(item.section_index, item.action)
    for item in ai_review.strengths:
        section_feedback.setdefault(item.section_index, item.evidence)

    report = report.model_copy(
        update={
            "strengths": [f"{item.evidence} {item.value}" for item in ai_review.strengths],
            "weaknesses": [f"{item.issue} {item.action}" for item in ai_review.weaknesses],
            "strength_details": ai_review.strengths,
            "weakness_details": ai_review.weaknesses,
            "sections": [
                section.model_copy(
                    update={"feedback": section_feedback.get(index, section.feedback)}
                )
                for index, section in enumerate(report.sections)
            ],
        }
    )
    return JobMatches(
        items=close_matches,
        catalog_empty=catalog_empty,
        report=report,
    )


@router.post("/improve-resume")
async def improve_resume(
    _user: CurrentUserDep,
    file: UploadFile,
    enhancer: Annotated[ResumeEnhancer, Depends(get_resume_enhancer)],
    weaknesses: Annotated[str, Form()] = "[]",
) -> EnhancedResume:
    data = await file.read(settings.resume_max_bytes + 1)
    if len(data) > settings.resume_max_bytes:
        raise HTTPException(status_code=413, detail="FILE_TOO_LARGE")
    if not data:
        raise HTTPException(status_code=422, detail="EMPTY_FILE")
    try:
        extracted = await asyncio.to_thread(extract_text_with_ocr, data, file.filename or "")
    except ExtractionError as exc:
        if exc.reason == "ocr_unavailable":
            raise HTTPException(status_code=503, detail="JOB_SEEKER_OCR_UNAVAILABLE") from exc
        raise HTTPException(status_code=422, detail="JOB_SEEKER_RESUME_UNREADABLE") from exc

    try:
        raw_weaknesses = json.loads(weaknesses)
        if not isinstance(raw_weaknesses, list) or len(raw_weaknesses) > 5:
            raise ValueError("invalid_improvement_points")
        improvement_points = [ResumeWeakness.model_validate(item) for item in raw_weaknesses]
        if any(
            len(value) > 500
            for item in improvement_points
            for value in (item.title, item.issue, item.action)
        ):
            raise ValueError("invalid_improvement_points")
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="INVALID_RESUME_IMPROVEMENT_POINTS") from exc

    try:
        enhanced = await enhancer.enhance(extracted.text, improvement_points)
    except ResumeEnhancementError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    email_match = _RESUME_EMAIL.search(extracted.text)
    phone_match = _RESUME_PHONE.search(extracted.text)
    contact_text = _RESUME_EMAIL.sub("", _RESUME_PHONE.sub("", extracted.text))
    website_match = _RESUME_URL.search(contact_text)
    return EnhancedResume(
        **enhanced.model_dump(),
        email=email_match.group(0) if email_match else "",
        phone=phone_match.group(0).strip() if phone_match else "",
        website=website_match.group(0).rstrip(".,;،؛") if website_match else "",
    )
