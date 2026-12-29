"""Private job ads and received résumés collected from an employer account."""

import asyncio
import logging
import os
import re
import shutil
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid5
from zipfile import ZipFile

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from openai import RateLimitError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.actions import EmbeddingProvider, get_embedding_provider
from app.ai.role_matching import GroqRoleMatcher, get_role_matcher
from app.config import settings
from app.employer_job_collection import (
    CollectionProgress,
    CollectionRun,
    CollectionState,
    collection_runs,
    start_collection,
)
from app.employer_job_requirements import (
    AdRequirements,
    fetch_public_requirements,
    requirements_text,
)
from app.employer_resume_ranking import score_resumes
from app.market_job_models import MarketJobAd
from app.models import OrgActivity, ParseJobStatus, ResumeFile, Role
from app.parsing.llm import ResumeExtractor, get_extractor
from app.pipeline import AddApplication, place_application
from app.profiles import attach_profile, lock_org
from app.resumes import SessionDep, latest_resume_jobs
from app.review import blocked
from app.routes import UploadOutcome, ingest_resume
from app.tenancy import TenantContextDep

router = APIRouter(prefix="/api/employer-jobs", tags=["employer jobs"])
logger = logging.getLogger(__name__)
NO_STORE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
JOB_ID = re.compile(r"[A-Za-z0-9_-]{1,80}\Z")
PDF_LIMIT = 30 * 1024 * 1024
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


class EmployerResume(BaseModel):
    id: str = Field(pattern=r"^[0-9a-f]{64}$")
    name: str


class EmployerJobInfo(BaseModel):
    source: Literal["jobvision", "jobinja"]
    id: str = Field(pattern=JOB_ID)
    title: str
    status: Literal["active", "closed", "pending", "draft", "unknown"]
    expected: int | None = Field(default=None, ge=0)
    collected: int = Field(default=0, ge=0)


class EmployerJob(EmployerJobInfo):
    resumes: list[EmployerResume] = Field(default_factory=list)


class StoredEmployerJob(EmployerJob):
    application_ids: list[str] | None = None


class EmployerJobView(EmployerJobInfo):
    collection_available: bool
    collection_state: CollectionState | None
    collection_progress: CollectionProgress | None = None


class ResumeRegistration(BaseModel):
    status: ParseJobStatus
    reason: str | None = None


class RankedEmployerResume(EmployerResume):
    similarity: float | None = None
    registration: ResumeRegistration | None = None


class EmployerRankingResult(BaseModel):
    title: str
    description: str
    source_url: str | None = None
    analysis_model: str | None = None
    scores: dict[str, float | None]


class EmployerRankingProgress(BaseModel):
    state: Literal[
        "loading_requirements", "running", "waiting_for_provider", "paused", "finished", "failed"
    ]
    processed: int
    total: int
    error: Literal["requirements_unavailable", "rate_limited"] | None = None


class EmployerJobDetail(EmployerJobView):
    resumes: list[RankedEmployerResume]
    ranking_progress: EmployerRankingProgress | None = None


_ranking_tasks: dict[Path, asyncio.Task[None]] = {}
_ranking_progress: dict[Path, EmployerRankingProgress] = {}


def owner_directory(organization_id: UUID, user_id: UUID) -> Path:
    return Path(settings.employer_jobs_storage_dir).resolve() / str(organization_id) / str(user_id)


def read_job(path: Path) -> StoredEmployerJob | None:
    try:
        return StoredEmployerJob.model_validate_json(path.read_bytes())
    except FileNotFoundError:
        return None


def atomic_write(path: Path, data: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(data)
            handle.close()
            os.replace(temporary, path)
        finally:
            handle.close()
            temporary.unlink(missing_ok=True)


def import_job(
    owner: Path,
    job: EmployerJobInfo,
    archives: list[Path],
    *,
    application_ids: set[str] | None = None,
    replace_resumes: bool = False,
) -> StoredEmployerJob:
    """Publish validated PDF files and their collection's application IDs together."""
    directory = owner / job.source / job.id
    directory.mkdir(parents=True, exist_ok=True)
    previous = read_job(directory / "job.json")
    resumes = {}
    if previous and not replace_resumes:
        resumes = {resume.id: resume for resume in previous.resumes}
    for archive in archives:
        with ZipFile(archive) as bundle:
            for member in bundle.infolist():
                if member.is_dir():
                    continue
                name = member.filename.replace("\\", "/").rsplit("/", 1)[-1]
                if not name.lower().endswith(".pdf") or member.file_size > PDF_LIMIT:
                    raise ValueError("Employer export contains an unsupported file")
                content = bundle.read(member)
                if not content.startswith(b"%PDF-"):
                    raise ValueError("Employer export contains an invalid PDF")
                identifier = sha256(content).hexdigest()
                pdf = directory / f"{identifier}.pdf"
                if not pdf.exists():
                    atomic_write(pdf, content)
                resumes[identifier] = EmployerResume(id=identifier, name=name)
    stored_ids = previous.application_ids if previous else None
    if application_ids is not None:
        stored_ids = sorted(application_ids, key=int, reverse=True)
    values = job.model_dump(exclude={"collected", "resumes", "application_ids"})
    manifest = StoredEmployerJob(
        **values, collected=len(resumes), resumes=list(resumes.values()),
        application_ids=stored_ids,
    )
    atomic_write(directory / "job.json", manifest.model_dump_json().encode())
    return manifest


def get_job(owner: Path, source: str, job_id: str) -> tuple[Path, StoredEmployerJob]:
    if source not in {"jobvision", "jobinja"} or not JOB_ID.fullmatch(job_id):
        raise HTTPException(404, "EMPLOYER_JOB_NOT_FOUND")
    directory = owner / source / job_id
    job = read_job(directory / "job.json")
    if job is None:
        raise HTTPException(404, "EMPLOYER_JOB_NOT_FOUND")
    return directory, job


def read_ranking(directory: Path) -> EmployerRankingResult | None:
    try:
        return EmployerRankingResult.model_validate_json((directory / "ranking.json").read_bytes())
    except FileNotFoundError:
        return None


async def run_ranking(
    directory: Path,
    job: StoredEmployerJob,
    catalog: AdRequirements | None,
    extractor: ResumeExtractor,
    provider: EmbeddingProvider,
    matcher: GroqRoleMatcher | None,
) -> None:
    resume_ids = [resume.id for resume in job.resumes]
    total = len(resume_ids)
    processed = 0

    def report_wait(waiting: bool) -> None:
        _ranking_progress[directory] = EmployerRankingProgress(
            state="waiting_for_provider" if waiting else "running",
            processed=processed,
            total=total,
        )

    try:
        previous = await asyncio.to_thread(read_ranking, directory)
        requirements = await asyncio.to_thread(
            fetch_public_requirements, job.source, job.id, catalog.url if catalog else None,
        )
        if requirements is None and catalog and catalog.text:
            requirements = catalog
        if (
            requirements is None
            and previous
            and previous.source_url
            and previous.title == job.title
        ):
            requirements = AdRequirements(previous.source_url, previous.description)
        if requirements is None:
            _ranking_progress[directory] = EmployerRankingProgress(
                state="failed", processed=0, total=total, error="requirements_unavailable",
            )
            return

        analysis_model = f"{settings.resume_ai_provider}/{settings.resume_extract_model}"
        if matcher is None:
            analysis_model += f"/{provider.model}/{provider.dimensions}"
        scores: dict[str, float | None] = {}
        if (
            previous is not None
            and previous.title == job.title
            and previous.source_url == requirements.url
            and previous.description == requirements.text
            and previous.analysis_model == analysis_model
        ):
            scores = {
                resume_id: previous.scores[resume_id]
                for resume_id in resume_ids
                if resume_id in previous.scores
            }
        processed = len(scores)
        report_wait(False)
        remaining = [resume_id for resume_id in resume_ids if resume_id not in scores]
        if not remaining:
            _ranking_progress.pop(directory, None)
            return
        batches = score_resumes(
            directory,
            remaining,
            job.title,
            requirements.text,
            extractor,
            provider,
            matcher,
            report_wait,
        )
        async for batch in batches:
            scores.update(batch)
            ranking = EmployerRankingResult(
                title=job.title,
                description=requirements.text,
                source_url=requirements.url,
                analysis_model=analysis_model,
                scores=scores,
            )
            await asyncio.to_thread(
                atomic_write,
                directory / "ranking.json",
                ranking.model_dump_json().encode(),
            )
            processed = len(scores)
            report_wait(False)
    except asyncio.CancelledError:
        _ranking_progress.pop(directory, None)
        raise
    except Exception as exc:
        # Provider error bodies can include résumé content.
        logger.warning("Employer résumé ranking failed (%s)", type(exc).__name__)
        _ranking_progress[directory] = EmployerRankingProgress(
            state="failed",
            processed=processed,
            total=total,
            error="rate_limited" if isinstance(exc, RateLimitError) else None,
        )
    else:
        _ranking_progress.pop(directory, None)
    finally:
        _ranking_tasks.pop(directory, None)


def local_browser(request: Request) -> bool:
    if request.client is None or request.client.host not in LOOPBACK:
        return False
    if request.url.hostname not in LOOPBACK:
        return False
    origin = request.headers.get("origin")
    if not origin:
        return request.method == "GET"
    if origin == str(request.base_url).rstrip("/"):
        return True
    # Vite can forward the frontend Origin with the backend's Host.
    if request.headers.get("sec-fetch-site") != "same-origin":
        return False
    try:
        url = urlsplit(origin)
        return url.scheme in {"http", "https"} and url.hostname in LOOPBACK
    except ValueError:
        return False


def supports_collection(job: EmployerJob) -> bool:
    return job.source == "jobvision" and job.id.isascii() and job.id.isdecimal()


def view_fields(job: EmployerJob, runs: dict[str, CollectionRun], local: bool) -> dict:
    supported = supports_collection(job)
    run = runs.get(job.id) if supported else None
    return {
        "collection_available": local and supported,
        "collection_state": run.state if run else None,
        "collection_progress": run.progress if run else None,
    }


@router.get("")
def list_employer_jobs(
    ctx: TenantContextDep, request: Request, response: Response
) -> list[EmployerJobView]:
    response.headers.update(NO_STORE)
    owner = owner_directory(ctx.org.id, ctx.user.id)
    runs = collection_runs(owner)
    jobs = [job for path in owner.glob("*/*/job.json") if (job := read_job(path)) is not None]
    local = local_browser(request)
    return [
        EmployerJobView(
            **job.model_dump(exclude={"resumes", "application_ids"}),
            **view_fields(job, runs, local),
        )
        for job in sorted(jobs, key=lambda job: (job.status != "active", job.title))
    ]


async def resume_registrations(
    session: AsyncSession, org_id: UUID, resumes: list[EmployerResume]
) -> dict[str, ResumeRegistration]:
    if not resumes:
        return {}
    files = (
        await session.execute(
            select(ResumeFile.id, ResumeFile.sha256).where(
                ResumeFile.org_id == org_id,
                ResumeFile.sha256.in_([resume.id for resume in resumes]),
            )
        )
    ).all()
    jobs = await latest_resume_jobs(session, [file.id for file in files])
    return {
        file.sha256: ResumeRegistration(status=job.status, reason=job.reason)
        if (job := jobs.get(file.id))
        else ResumeRegistration(status=ParseJobStatus.PENDING)
        for file in files
    }


@router.get("/{source}/{job_id}")
async def employer_job(
    source: str,
    job_id: str,
    ctx: TenantContextDep,
    session: SessionDep,
    request: Request,
    response: Response,
) -> EmployerJobDetail:
    response.headers.update(NO_STORE)
    owner = owner_directory(ctx.org.id, ctx.user.id)
    directory, job = await asyncio.to_thread(get_job, owner, source, job_id)
    runs = await asyncio.to_thread(collection_runs, owner)
    registrations = await resume_registrations(session, ctx.org.id, job.resumes)
    ranking = await asyncio.to_thread(read_ranking, directory)
    progress = _ranking_progress.get(directory)
    scores = ranking.scores if ranking and ranking.source_url and ranking.title == job.title else {}
    if progress is None and scores:
        total = len(job.resumes)
        processed = sum(resume.id in scores for resume in job.resumes)
        if processed:
            progress = EmployerRankingProgress(
                state="finished" if processed == total else "paused",
                processed=processed,
                total=total,
            )
    resumes = [
        RankedEmployerResume(
            id=resume.id,
            name=resume.name,
            similarity=scores.get(resume.id),
            registration=registrations.get(resume.id),
        )
        for resume in job.resumes
    ]
    resumes.sort(key=lambda resume: (resume.similarity is None, -(resume.similarity or 0)))
    return EmployerJobDetail(
        **job.model_dump(exclude={"resumes", "application_ids"}),
        **view_fields(job, runs, local_browser(request)),
        resumes=resumes,
        ranking_progress=progress,
    )


@router.post("/{source}/{job_id}/ranking", status_code=202)
async def rank_employer_resumes(
    source: str,
    job_id: str,
    ctx: TenantContextDep,
    session: SessionDep,
    response: Response,
    extractor: Annotated[ResumeExtractor, Depends(get_extractor)],
    provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    matcher: Annotated[GroqRoleMatcher, Depends(get_role_matcher)],
) -> EmployerRankingProgress:
    response.headers.update(NO_STORE)
    owner = owner_directory(ctx.org.id, ctx.user.id)
    directory, job = await asyncio.to_thread(get_job, owner, source, job_id)
    if directory in _ranking_tasks:
        raise HTTPException(409, "EMPLOYER_RANKING_IN_PROGRESS")
    if not job.resumes:
        raise HTTPException(422, "EMPLOYER_NO_RESUMES")
    use_groq = settings.resume_ai_provider == "groq"
    configured = (
        matcher.configured
        if use_groq
        else bool(
            provider.model
            and settings.search_embedding_api_key
            and (settings.resume_ai_provider != "openai" or settings.openai_api_key)
        )
    )
    if not configured:
        raise HTTPException(503, "ROLE_MATCHING_NOT_CONFIGURED")
    ad = MarketJobAd
    result = await session.execute(
        select(ad.url, ad.description, ad.skills, ad.details).where(
            ad.org_id == ctx.org.id, ad.source == job.source, ad.source_id == job.id,
        )
    )
    cached = result.one_or_none()
    catalog = (
        AdRequirements(
            cached.url, requirements_text(cached.description, cached.skills, cached.details),
        )
        if cached
        else None
    )
    if directory in _ranking_tasks:
        raise HTTPException(409, "EMPLOYER_RANKING_IN_PROGRESS")
    progress = EmployerRankingProgress(
        state="loading_requirements", processed=0, total=len(job.resumes),
    )
    _ranking_progress[directory] = progress
    _ranking_tasks[directory] = asyncio.create_task(
        run_ranking(
            directory,
            job,
            catalog,
            extractor,
            provider,
            matcher if use_groq else None,
        )
    )
    return progress


@router.post("/{source}/{job_id}/collection", status_code=202)
def collect_employer_job(
    source: str, job_id: str, ctx: TenantContextDep, request: Request, response: Response
) -> EmployerJobView:
    response.headers.update(NO_STORE)
    owner = owner_directory(ctx.org.id, ctx.user.id)
    _, job = get_job(owner, source, job_id)
    if not local_browser(request):
        raise HTTPException(403, "EMPLOYER_COLLECTION_LOCAL_ONLY")
    if not supports_collection(job):
        raise HTTPException(422, "EMPLOYER_COLLECTION_UNSUPPORTED_SOURCE")
    uv = shutil.which("uv")
    if uv is None:
        raise HTTPException(503, "EMPLOYER_COLLECTION_UNAVAILABLE")
    if not start_collection(owner, job.id, uv):
        raise HTTPException(409, "EMPLOYER_COLLECTION_BUSY")
    return EmployerJobView(
        **job.model_dump(exclude={"resumes", "application_ids"}),
        collection_available=True,
        collection_state="starting",
    )


@router.get("/{source}/{job_id}/resumes/{resume_id}")
def employer_resume(
    source: str, job_id: str, resume_id: str, ctx: TenantContextDep
) -> FileResponse:
    owner = owner_directory(ctx.org.id, ctx.user.id)
    resume, pdf = find_employer_resume(owner, source, job_id, resume_id)
    return FileResponse(pdf, media_type="application/pdf", filename=resume.name, headers=NO_STORE)


def find_employer_resume(
    owner: Path, source: str, job_id: str, resume_id: str
) -> tuple[EmployerResume, Path]:
    directory, job = get_job(owner, source, job_id)
    resume = next((item for item in job.resumes if item.id == resume_id), None)
    if resume is None or not (pdf := directory / f"{resume.id}.pdf").is_file():
        raise HTTPException(404, "EMPLOYER_RESUME_NOT_FOUND")
    return resume, pdf


def read_employer_pdf(owner: Path, source: str, job_id: str, resume_id: str) -> tuple[str, bytes]:
    resume, pdf = find_employer_resume(owner, source, job_id, resume_id)
    try:
        with pdf.open("rb") as handle:
            return resume.name, handle.read(PDF_LIMIT + 1)
    except FileNotFoundError as exc:
        raise HTTPException(404, "EMPLOYER_RESUME_NOT_FOUND") from exc


@router.post("/{source}/{job_id}/resumes/{resume_id}/ingest", status_code=201)
async def ingest_employer_resume(
    source: str,
    job_id: str,
    resume_id: str,
    ctx: TenantContextDep,
    session: SessionDep,
    response: Response,
    extractor: Annotated[ResumeExtractor, Depends(get_extractor)],
) -> UploadOutcome:
    response.headers.update(NO_STORE)
    owner = owner_directory(ctx.org.id, ctx.user.id)
    name, data = await asyncio.to_thread(read_employer_pdf, owner, source, job_id, resume_id)
    return await ingest_resume(ctx, session, extractor, data, name, max_bytes=PDF_LIMIT)


@router.post("/{source}/{job_id}/resumes/{resume_id}/board")
async def add_employer_resume_to_board(
    source: str,
    job_id: str,
    resume_id: str,
    ctx: TenantContextDep,
    session: SessionDep,
    response: Response,
) -> dict:
    response.headers.update(NO_STORE)
    owner = owner_directory(ctx.org.id, ctx.user.id)
    _, job = await asyncio.to_thread(get_job, owner, source, job_id)
    selected = next((resume for resume in job.resumes if resume.id == resume_id), None)
    if selected is None:
        raise HTTPException(404, "EMPLOYER_RESUME_NOT_FOUND")

    # The resume id is the SHA-256 of the file registered in this organization.
    await lock_org(session, ctx.org.id)
    file = await session.scalar(
        select(ResumeFile).where(
            ResumeFile.org_id == ctx.org.id, ResumeFile.sha256 == resume_id
        )
    )
    if file is None:
        raise HTTPException(422, "EMPLOYER_RESUME_NEEDS_REVIEW")
    latest = (await latest_resume_jobs(session, [file.id])).get(file.id)
    if latest and blocked(latest):
        raise HTTPException(409, "DOCUMENT_QUARANTINED")
    if (
        latest is None
        or latest.status in {ParseJobStatus.PENDING, ParseJobStatus.NOT_A_RESUME}
        or (latest.reason or "").startswith("human_dismissed")
    ):
        raise HTTPException(422, "EMPLOYER_RESUME_NEEDS_REVIEW")

    candidate_id = file.candidate_id
    if candidate_id is None:
        # A manual selection needs a card even when parsing didn't yield a name.
        # Leave the parse job in review; never match candidates by filename.
        label = re.sub(
            r"(?:^|[_ -])jobvision[_ -](?:persian[_ -]|english[_ -])?resume$",
            "",
            Path(selected.name).stem,
            flags=re.IGNORECASE,
        ).strip()
        profile = {"contact": {"full_name": label or selected.name}}
        candidate = await attach_profile(session, file, profile, ctx.user.id)
        candidate_id = candidate.id

    # One board destination per source ad, including ads with identical titles.
    role_id = uuid5(ctx.org.id, f"employer-jobs/{source}/{job_id}")
    role = await session.scalar(select(Role).where(Role.org_id == ctx.org.id, Role.id == role_id))
    if role is None:
        role = Role(id=role_id, org_id=ctx.org.id, title=job.title, status="open")
        session.add(role)
        await session.flush()
        session.add(
            OrgActivity(
                org_id=ctx.org.id,
                actor_user_id=ctx.user.id,
                event_type="role_created",
                data={"role_id": str(role.id)},
            )
        )
    return await place_application(
        role, AddApplication(candidate_id=candidate_id), ctx, session, reopen=False
    )
