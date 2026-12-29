from zipfile import ZipFile

import pytest

from app.config import settings
from app.employer_jobs import EmployerJobInfo, import_job, owner_directory
from app.main import app
from app.parsing.llm import get_extractor

from .factories import extraction_payload
from .test_extract_text import make_pdf
from .test_ingest_api import install_extractor, signup


@pytest.fixture(autouse=True)
def clear_extractor():
    yield
    app.dependency_overrides.pop(get_extractor, None)


async def test_employer_pdfs_use_the_existing_resume_workspace(api_client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "employer_jobs_storage_dir", str(tmp_path / "jobs"))
    await signup(api_client, "employer-pdf@example.com", "Employer")
    me = (await api_client.get("/api/me")).json()
    archive = tmp_path / "resumes.zip"
    filenames = [
        "accepted.pdf",
        "review.pdf",
        "unselected.pdf",
        "Sara_JobVision_Persian_Resume.pdf",
        "other.pdf",
    ]
    with ZipFile(archive, "w") as bundle:
        for name in filenames:
            bundle.writestr(name, make_pdf([name, "Software engineer with Python experience."]))
    job = import_job(
        owner_directory(me["org"]["id"], me["id"]),
        EmployerJobInfo(source="jobvision", id="123", title="Engineer", status="active"),
        [archive],
    )
    path = "/api/employer-jobs/jobvision/123"
    ids = {resume.name: resume.id for resume in job.resumes}

    def ingest_path(filename):
        return f"{path}/resumes/{ids[filename]}/ingest"

    fake = install_extractor(
        [
            extraction_payload(),
            extraction_payload(
                contact={
                    "full_name": "Review Person",
                    "email": "review@example.com",
                    "phone": None,
                },
                needs_review=True,
            ),
            extraction_payload(contact={"full_name": None, "email": None, "phone": None}),
            extraction_payload(is_resume=False),
        ]
    )
    assert (await api_client.post(f"{path}/resumes/{'0' * 64}/ingest")).status_code == 404
    accepted = await api_client.post(ingest_path("accepted.pdf"))
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["job"]["status"] == "extracted"
    review = await api_client.post(ingest_path("review.pdf"))
    assert review.status_code == 201, review.text
    assert review.json()["job"]["status"] == "needs_review"
    duplicate = await api_client.post(ingest_path("accepted.pdf"))
    assert duplicate.json()["duplicate"] is True
    assert duplicate.json()["job"]["id"] == accepted.json()["job"]["id"]

    workspace = (await api_client.get("/api/resumes")).json()["items"]
    assert {item["filename"]: item["status"] for item in workspace} == {
        "accepted.pdf": "extracted",
        "review.pdf": "needs_review",
    }
    detail = (await api_client.get(path)).json()
    statuses = {
        row["name"]: row["registration"]["status"] if row["registration"] else None
        for row in detail["resumes"]
    }
    assert statuses == {
        "accepted.pdf": "extracted",
        "review.pdf": "needs_review",
        "unselected.pdf": None,
        "Sara_JobVision_Persian_Resume.pdf": None,
        "other.pdf": None,
    }

    board_path = ingest_path("accepted.pdf").removesuffix("/ingest") + "/board"
    added = await api_client.post(board_path)
    assert added.status_code == 200, added.text
    assert added.json()["candidate_id"] == accepted.json()["candidate"]["id"]
    assert (await api_client.post(board_path)).json()["id"] == added.json()["id"]
    board = (await api_client.get("/api/pipeline/board")).json()
    assert len(board["applications"]) == 1
    assert board["applications"][0]["role_title"] == "Engineer"
    unselected = await api_client.post(f"{path}/resumes/{ids['unselected.pdf']}/board")
    assert unselected.status_code == 422

    missing = ingest_path("Sara_JobVision_Persian_Resume.pdf")
    parsed = (await api_client.post(missing)).json()
    assert parsed["candidate"] is None
    assert parsed["job"]["status"] == "needs_review"
    fallback_path = missing.removesuffix("/ingest") + "/board"
    fallback = await api_client.post(fallback_path)
    assert fallback.status_code == 200, fallback.text
    assert (await api_client.post(fallback_path)).json()["id"] == fallback.json()["id"]
    cards = (await api_client.get("/api/pipeline/board")).json()["applications"]
    assert len(cards) == 2
    assert (
        next(card for card in cards if card["id"] == fallback.json()["id"])["full_name"] == "Sara"
    )
    detail = await api_client.get(f"/api/review/{parsed['job']['id']}")
    assert detail.json()["status"] == "needs_review"

    rejected = ingest_path("other.pdf")
    assert (await api_client.post(rejected)).json()["job"]["status"] == "not_a_resume"
    assert (await api_client.post(rejected.removesuffix("/ingest") + "/board")).status_code == 422
    assert fake.script == []

    await api_client.post("/auth/logout")
    await signup(api_client, "other-employer@example.com", "Other employer")
    assert (await api_client.post(ingest_path("unselected.pdf"))).status_code == 404
    assert (await api_client.get("/api/resumes")).json()["items"] == []
    assert (await api_client.post(board_path)).status_code == 404
