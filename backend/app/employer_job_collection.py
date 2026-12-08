"""Start the local employer-browser collector and report its current state."""

import subprocess
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock, Thread
from typing import Literal

CollectionState = Literal["starting", "waiting_for_login", "collecting", "saving", "finished", "failed"]
RUNNING = {"starting", "waiting_for_login", "collecting", "saving"}
BACKEND = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class CollectionProgress:
    downloaded: int
    total: int


@dataclass(frozen=True)
class CollectionRun:
    state: CollectionState
    progress: CollectionProgress | None = None


_runs: dict[tuple[Path, str], CollectionRun] = {}
_lock = Lock()


def collection_runs(owner: Path) -> dict[str, CollectionRun]:
    with _lock:
        return {job_id: run for (path, job_id), run in _runs.items() if path == owner}


def start_collection(owner: Path, job_id: str, uv: str) -> bool:
    key = (owner, job_id)
    with _lock:
        if any(path == owner and run.state in RUNNING for (path, _), run in _runs.items()):
            return False
        _runs[key] = CollectionRun("starting")
        Thread(target=_collect, args=(owner, job_id, uv), daemon=True).start()
    return True


def _collect(owner: Path, job_id: str, uv: str) -> None:
    key = (owner, job_id)
    status: CollectionState = "failed"
    run = CollectionRun("starting")
    try:
        with subprocess.Popen(
            [uv, "run", "--with", "playwright", "python", "-m", "scripts.collect_jobvision",
             "--owner-directory", str(owner), "--job-id", job_id],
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
