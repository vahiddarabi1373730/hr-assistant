"""Collect an employer's received applications through Jobvision's download UI.

Run from backend with `uv run --with playwright python -m scripts.collect_jobvision
--owner-email EMAIL`. Sign in to the employer panel in the separate Chrome window.
"""

import argparse
import asyncio
import re
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from playwright.sync_api import Locator, Page, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import settings
from app.employer_jobs import EmployerJobInfo, atomic_write, get_job, import_job, owner_directory

ORIGIN = "https://employer.jobvision.ir"
JOBS_PER_PAGE = 10
RESUMES_PER_PAGE = 10
RESUME_BUTTON = re.compile(r"مدیریت\s+رزومه")
DISPLAY_COUNT = r"([0-9۰-۹٠-٩][0-9۰-۹٠-٩,٬]*)"
APPLICATION_COUNT = re.compile(rf"\(\s*{DISPLAY_COUNT}\s+رزومه\s*\)")
TOTAL_JOBS = re.compile(rf"همه\s*\(\s*{DISPLAY_COUNT}\s*\)")
JOB_ROUTE = re.compile(r"/jobs/(\d+)/applications(?:\?|$)")
APPLICATION_LINK = re.compile(r"/applications/(\d+)/(?:true|false)(?:\?|$)")
PANEL_ROUTE = re.compile(r"^https://employer\.jobvision\.ir/(?:$|(?:jobs|dashboard)(?:[/?]|$))")


async def find_owner(email: str, org_slug: str | None) -> Path:
    engine = create_async_engine(settings.migration_database_url, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SET TRANSACTION READ ONLY"))
            statement = text("""
                SELECT users.id, memberships.org_id
                FROM users JOIN memberships ON memberships.user_id = users.id
                JOIN orgs ON orgs.id = memberships.org_id
                WHERE lower(users.email) = lower(:email) AND users.is_active
                  AND (CAST(:slug AS text) IS NULL OR orgs.slug = :slug)
            """)
            owners = (await connection.execute(statement, {"email": email, "slug": org_slug})).all()
    finally:
        await engine.dispose()
    if len(owners) != 1:
        raise ValueError("Specify one active HR Assist account and its workspace slug")
    user_id, org_id = owners[0]
    return owner_directory(org_id, user_id)


def listings_url(page: int) -> str:
    return f"{ORIGIN}/jobs?statusId=-1&keyword=&pageNumber={page}&pageSize={JOBS_PER_PAGE}"


def applications_url(job_id: str, page: int) -> str:
    return f"{ORIGIN}/jobs/{job_id}/applications?status=0&page={page}&sortBy=1"


def parse_count(value: str) -> int:
    return int(value.replace(",", "").replace("٬", ""))


def read_job_info(page: Page) -> EmployerJobInfo:
    # The panel can render before slow images and other resources finish loading.
    page.wait_for_url(
        re.compile(r"^https://employer\.jobvision\.ir/jobs/\d+/applications"),
        wait_until="domcontentloaded",
    )
    heading = page.get_by_text(APPLICATION_COUNT).first
    heading.wait_for()
    count = APPLICATION_COUNT.search(heading.inner_text())
    parent = heading.locator("..").inner_text().strip()
    title = APPLICATION_COUNT.split(parent, maxsplit=1)[0].strip()
    if not title:
        title = APPLICATION_COUNT.split(heading.inner_text(), maxsplit=1)[0].strip()
    if not title or count is None:
        raise ValueError("Jobvision did not display the ad title and résumé count")
    status = "unknown"
    if page.get_by_text(re.compile(r"تا بسته شدن")).first.is_visible():
        status = "active"
    elif page.get_by_text(re.compile(r"بسته شده|بسته‌شده")).first.is_visible():
        status = "closed"
    return EmployerJobInfo(
        source="jobvision", id=JOB_ROUTE.search(page.url)[1], title=title,
        expected=parse_count(count[1]), status=status,
    )


def collect_ads(page: Page, owner: Path, *, headless: bool = False) -> list[EmployerJobInfo]:
    page.goto(listings_url(1), wait_until="domcontentloaded")
    print("Waiting for the employer jobs list in Chrome", flush=True)
    # The panel renders the total as a navigation tab without a link role.
    all_jobs = page.get_by_text(TOTAL_JOBS).first
    all_jobs.wait_for(timeout=30_000 if headless else 240_000)
    expected = parse_count(TOTAL_JOBS.search(all_jobs.inner_text())[1])
    if expected and not page.url.startswith(listings_url(1)):
        page.goto(listings_url(1), wait_until="domcontentloaded")
    ads = {}
    for number in range(1, (expected + JOBS_PER_PAGE - 1) // JOBS_PER_PAGE + 1):
        if number != 1:
            page.goto(listings_url(number), wait_until="domcontentloaded")
        buttons = page.get_by_role("button", name=RESUME_BUTTON)
        page_size = min(JOBS_PER_PAGE, expected - (number - 1) * JOBS_PER_PAGE)
        buttons.nth(page_size - 1).wait_for()
        for index in range(page_size):
            with page.expect_popup() as popup:
                buttons.nth(index).click()
            job_page = popup.value
            try:
                job = read_job_info(job_page)
                import_job(owner, job, [])
                ads[job.id] = job
                print(
                    f"Ad {len(ads)}/{expected}: {job.id}, {job.expected} applications", flush=True
                )
            finally:
                job_page.close()
            time.sleep(1)
    if len(ads) != expected:
        raise ValueError(f"Jobvision showed {expected} ads but returned {len(ads)} unique ads")
    return list(ads.values())


def open_application_page(page: Page, job_id: str, number: int) -> Locator:
    url = applications_url(job_id, number)
    if page.url != url:
        page.goto(url, wait_until="domcontentloaded")
    page.wait_for_url(url, wait_until="domcontentloaded")
    links = page.locator(
        f'a[href*="/jobs/{job_id}/applications/"]:is([href$="/true"], [href$="/false"])'
    )
    links.first.wait_for()
    return links


def archive_file_count(archive: Path) -> int:
    with ZipFile(archive) as zip_file:
        return sum(not member.is_dir() for member in zip_file.infolist())


def application_ids(links: Locator, page_size: int) -> set[str]:
    links.nth(page_size - 1).wait_for()
    ids = {
        match[1] for href in links.evaluate_all("(links) => links.map(link => link.href)")
        if (match := APPLICATION_LINK.search(href))
    }
    if len(ids) != page_size:
        raise ValueError("Jobvision returned an unexpected application page")
    return ids


def select_applications(page: Page, links: Locator, wanted: set[str], page_ids: set[str]) -> None:
    select_all = page.get_by_role("checkbox", name="عملیات گروهی رزومه")
    if wanted == page_ids:
        if not select_all.is_checked():
            page.locator("label").filter(has=select_all).click()
        return
    if select_all.is_checked():
        page.locator("label").filter(has=select_all).click()
    # Find each application's checkbox in the nearest container that holds only that row.
    selected = links.evaluate_all(
        r"""(links, { wanted, pageSize }) => {
            const applicationId = link => link.href.match(/\/applications\/(\d+)\//)?.[1];
            const controls = new Map();
            for (const link of links) {
                const id = applicationId(link);
                let row = link.parentElement;
                while (row && !links.some(other => row.contains(other) &&
                        applicationId(other) !== id)) {
                    const boxes = row.querySelectorAll('input[type=checkbox]:enabled');
                    if (boxes.length === 1) {
                        controls.set(id, boxes[0]);
                        break;
                    }
                    if (boxes.length > 1) break;
                    row = row.parentElement;
                }
            }
            const unique = new Set(controls.values());
            if (controls.size !== pageSize || unique.size !== pageSize) {
                return false;
            }
            for (const [id, checkbox] of controls) {
                if (checkbox.checked !== wanted.includes(id)) {
                    (checkbox.labels?.[0] ?? checkbox).click();
                }
            }
            return [...controls].every(([id, checkbox]) =>
                checkbox.checked === wanted.includes(id));
        }""",
        {"wanted": sorted(wanted), "pageSize": len(page_ids)},
    )
    if not selected:
        raise ValueError("Jobvision did not allow selection of the new applications")


def download_application_page(
    page: Page, links: Locator, page_ids: set[str], wanted: set[str], archive: Path
) -> None:
    if not wanted:
        return

    checkpoint = archive.with_suffix(".ids")
    download_ids = "\n".join(sorted(wanted)).encode()
    try:
        if checkpoint.read_bytes() == download_ids and archive_file_count(archive) == len(wanted):
            return
    except (FileNotFoundError, BadZipFile):
        pass
    checkpoint.unlink(missing_ok=True)

    tour = page.locator(".shepherd-element.shepherd-enabled").get_by_role(
        "button", name="متوجه شدم", exact=True
    )
    if tour.is_visible():
        tour.click()
    select_applications(page, links, wanted, page_ids)
    download_action = page.get_by_text("دانلود", exact=True)
    download_action.wait_for()
    if tour.is_visible():
        tour.click()
    with page.expect_download(timeout=60_000) as download:
        # The floating support button can overlap the selected-applications toolbar.
        download_action.evaluate("action => action.click()")
    download.value.save_as(archive)
    count = archive_file_count(archive)
    if count != len(wanted):
        raise ValueError(f"Jobvision exported {count} files for {len(wanted)} applications")
    atomic_write(checkpoint, download_ids)


def collect_resumes(page: Page, owner: Path, job: EmployerJobInfo, work: Path) -> None:
    if not job.expected:
        import_job(owner, job, [], application_ids=set())
        print("progress 0 0", flush=True)
        return

    # The heading can report a different total from the downloadable rows.
    open_application_page(page, job.id, 1)
    pagination = page.locator("ul.pagination > li > a").all_text_contents()
    last_page = max(
        (int(match[1]) for label in pagination if (match := re.match(r"\s*(\d+)", label))),
        default=1,
    )
    last_links = open_application_page(page, job.id, last_page)
    last_size = last_links.count()
    if not 1 <= last_size <= RESUMES_PER_PAGE:
        raise ValueError("Jobvision returned an unexpected final application page")
    expected = (last_page - 1) * RESUMES_PER_PAGE + last_size
    last_ids = application_ids(last_links, last_size)
    job = job.model_copy(update={"expected": expected})

    existing = import_job(owner, job, [])
    known = set(existing.application_ids or [])
    print(f"progress 0 {expected}", flush=True)
    seen: set[str] = set()
    archives = []
    for number in range(1, last_page + 1):
        page_size = last_size if number == last_page else RESUMES_PER_PAGE
        archive = work / f"{job.id}-{number}.zip"
        for attempt in range(2):
            try:
                links = open_application_page(page, job.id, number)
                ids = application_ids(links, page_size)
                if ids & seen:
                    raise ValueError("Jobvision repeated an application on multiple pages")
                wanted = ids - known
                download_application_page(page, links, ids, wanted, archive)
                break
            except PlaywrightTimeoutError:
                if attempt:
                    raise
                print(f"Retrying résumé page {number} after a timeout", flush=True)
                if page.url == applications_url(job.id, number):
                    page.reload(wait_until="domcontentloaded")
        seen.update(ids)
        if wanted:
            archives.append(archive)
        if ids & known and len(current := known | seen) == expected:
            # The newest-first listing can stop at a known page when its scanned prefix,
            # last page, and total all match the IDs in the local collection.
            ordered = sorted(current, key=int, reverse=True)
            if seen == set(ordered[:len(seen)]) and last_ids == set(ordered[-last_size:]):
                seen = current
                print(f"progress {expected} {expected}", flush=True)
                break
        print(f"progress {len(seen)} {expected}", flush=True)
        if number < last_page:
            time.sleep(1)
    print("saving", flush=True)
    try:
        manifest = import_job(
            owner, job, archives, application_ids=seen,
            replace_resumes=existing.application_ids is None,
        )
    except (BadZipFile, ValueError):
        for archive in archives:
            archive.with_suffix(".ids").unlink(missing_ok=True)
        raise
    print(f"Ad {job.id}: {manifest.collected}/{expected} PDF files", flush=True)


def collect_one(owner: Path, job_id: str) -> None:
    if not job_id.isascii() or not job_id.isdecimal():
        raise ValueError("Jobvision ad IDs must be numeric")
    directory, existing = get_job(owner, "jobvision", job_id)
    work = directory / ".collection"
    url = applications_url(job_id, 1)
    with sync_playwright() as playwright, playwright.chromium.launch_persistent_context(
        owner / ".jobvision-browser",
        channel="chrome",
        chromium_sandbox=True,
        headless=False,
        accept_downloads=True,
    ) as browser:
        page = browser.pages[0]
        page.goto(url, wait_until="domcontentloaded")
        # The panel briefly renders at the requested URL before redirecting to sign-in.
        needs_login = page.wait_for_function(
            """pattern => {
                if (location.origin === "https://account.jobvision.ir") return { login: true };
                if (location.origin === "https://employer.jobvision.ir" &&
                    new RegExp(pattern).test(document.body?.innerText ?? "")) {
                    return { login: false };
                }
            }""",
            arg=APPLICATION_COUNT.pattern,
        ).json_value()["login"]
        if needs_login:
            print("waiting_for_login", flush=True)
            page.wait_for_url(PANEL_ROUTE, wait_until="domcontentloaded", timeout=300_000)
        if page.url != url:
            page.goto(url, wait_until="domcontentloaded")
        print("collecting", flush=True)
        job = read_job_info(page)
        if job.id != job_id:
            raise ValueError("Jobvision opened a different ad")
        if job.status == "unknown":
            job.status = existing.status
        work.mkdir(exist_ok=True)
        collect_resumes(page, owner, job, work)
        for path in work.iterdir():
            if re.fullmatch(rf"{job_id}-\d+\.(?:ids|zip)", path.name):
                path.unlink()
        work.rmdir()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    owner_args = parser.add_mutually_exclusive_group(required=True)
    owner_args.add_argument("--owner-email")
    owner_args.add_argument("--owner-directory", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--org-slug")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--ads-only", action="store_true")
    scope.add_argument("--job-id")
    parser.add_argument(
        "--headless", action="store_true", help="Refresh ads with an existing login"
    )
    options = parser.parse_args()
    if options.headless and not options.ads_only:
        parser.error("--headless requires --ads-only")
    owner = options.owner_directory or asyncio.run(
        find_owner(options.owner_email, options.org_slug)
    )
    if options.job_id:
        collect_one(owner, options.job_id)
        return
    if options.ads_only:
        profile = owner / ".jobvision-browser"
        if options.headless and not profile.is_dir():
            raise SystemExit("Jobvision requires an initial interactive sign-in")
        with sync_playwright() as playwright, playwright.chromium.launch_persistent_context(
            profile, channel="chrome", chromium_sandbox=True, headless=options.headless
        ) as browser:
            ads = collect_ads(browser.pages[0], owner, headless=options.headless)
        print(f"Verified {len(ads)} employer ads", flush=True)
        return
    failures = []
    with sync_playwright() as playwright, TemporaryDirectory() as work:
        browser = playwright.chromium.launch(channel="chrome", headless=False)
        try:
            page = browser.new_page(accept_downloads=True)
            ads = collect_ads(page, owner)
            for job in ads:
                try:
                    collect_resumes(page, owner, job, Path(work))
                except Exception as error:
                    failures.append(job.id)
                    print(
                        f"Ad {job.id}: incomplete export ({type(error).__name__})", flush=True
                    )
        finally:
            browser.close()
    if failures:
        raise SystemExit(f"Incomplete résumé collection for ads: {', '.join(failures)}")
    print(f"Verified {len(ads)} employer ads", flush=True)


if __name__ == "__main__":
    main()
