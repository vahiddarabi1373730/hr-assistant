"""Start the local employer-browser collector and report its current state."""

import logging
import shutil
import subprocess
import time
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock, Thread
from typing import Literal

CollectionState = Literal[
    "starting", "waiting_for_login", "collecting", "saving", "finished", "failed"
]
RUNNING = {"starting", "waiting_for_login", "collecting", "saving"}
BACKEND = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)
ADS_INTERVAL = 24 * 60 * 60
RETRY_INTERVAL = 60 * 60


@dataclass(frozen=True)
class CollectionProgress:
    downloaded: int
    total: int


@dataclass(frozen=True)
class CollectionRun:
    state: CollectionState
    progress: CollectionProgress | None = None


_runs: dict[tuple[Path, str], CollectionRun] = {}
_refreshing: set[Path] = set()
_lock = Lock()


def collection_runs(owner: Path) -> dict[str, CollectionRun]:
    with _lock:
        return {job_id: run for (path, job_id), run in _runs.items() if path == owner}


def _busy(owner: Path) -> bool:
    return owner in _refreshing or any(
        path == owner and run.state in RUNNING for (path, _), run in _runs.items()
    )


def start_collection(owner: Path, job_id: str, uv: str) -> bool:
    key = (owner, job_id)
    with _lock:
        if _busy(owner):
            return False
        _runs[key] = CollectionRun("starting")
        Thread(target=_collect, args=(owner, job_id, uv), daemon=True).start()
    return True


def refresh_employer_ads(owner: Path) -> None:
    """Use only the owner's persistent Chrome session. Never export applications here."""
    if not (owner / ".jobvision-browser").is_dir():
        return
    success = owner / ".jobvision-ads-refreshed"
    attempt = owner / ".jobvision-ads-attempt"
    with _lock:
        if _busy(owner):
            return
        now = time.time()
        if success.exists() and now - success.stat().st_mtime < ADS_INTERVAL:
            return
        if attempt.exists() and now - attempt.stat().st_mtime < RETRY_INTERVAL:
            return
        attempt.touch()
        _refreshing.add(owner)
    try:
        uv = shutil.which("uv")
        if not uv:
            raise RuntimeError("Jobvision requires uv in the backend PATH")
        subprocess.run(
            [
                uv,
                "run",
                "--with",
                "playwright",
                "python",
                "-m",
                "scripts.collect_jobvision",
                "--owner-directory",
                str(owner),
                "--ads-only",
                "--headless",
            ],
            cwd=BACKEND,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=1800,
            check=True,
        )
        success.touch()
        logger.info("Jobvision employer ads refreshed for %s", owner.name)
    except subprocess.CalledProcessError:
        logger.warning("Jobvision refresh failed for %s; check the saved Chrome login", owner.name)
    finally:
        with _lock:
            _refreshing.discard(owner)


def _collect(owner: Path, job_id: str, uv: str) -> None:
    key = (owner, job_id)
    status: CollectionState = "failed"
    run = CollectionRun("starting")
    try:
        with subprocess.Popen(
            [
                uv,
                "run",
                "--with",
                "playwright",
                "python",
                "-m",
                "scripts.collect_jobvision",
                "--owner-directory",
                str(owner),
                "--job-id",
                job_id,
            ],
            cwd=BACKEND,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as process:
            assert process.stdout is not None
            for line in process.stdout:
                parts = line.split()
                if len(parts) == 1 and parts[0] in ("waiting_for_login", "collecting", "saving"):
                    run = replace(run, state=parts[0])
                elif len(parts) == 3 and parts[0] == "progress":
                    downloaded, total = map(int, parts[1:])
                    run = CollectionRun("collecting", CollectionProgress(downloaded, total))
                else:
                    continue
                with _lock:
                    _runs[key] = run
            if process.wait() == 0:
                status = "finished"
    except OSError:
        pass
    finally:
        with _lock:
            _runs[key] = replace(run, state=status)
