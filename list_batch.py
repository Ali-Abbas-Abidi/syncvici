"""Batch list creation from multiple Excel file paths."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from vicidial_api import add_list

XLSX_SUFFIXES = {".xlsx", ".xlsm"}


@dataclass(frozen=True)
class ListJob:
    list_id: str
    list_name: str
    list_description: str
    campaign_id: str
    active: str
    source_path: Path


@dataclass(frozen=True)
class BatchItemResult:
    job: ListJob
    status_code: int | None
    body: str
    success: bool


@dataclass(frozen=True)
class BatchResult:
    results: list[BatchItemResult]

    @property
    def succeeded(self) -> int:
        return sum(1 for r in self.results if r.success)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if not r.success)


def _is_xlsx(path: Path) -> bool:
    return path.suffix.lower() in XLSX_SUFFIXES


def description_from_filename(path: Path) -> str:
    """List description from file name without extension (e.g. CPA_Alaska)."""
    return path.stem


def collect_from_folder(folder: str | Path) -> list[Path]:
    root = Path(folder)
    if not root.is_dir():
        return []
    files = [p for p in root.iterdir() if p.is_file() and _is_xlsx(p)]
    return _sort_unique(files)


def collect_from_paths(paths: list[str | Path]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_file() and _is_xlsx(path):
            files.append(path)
    return _sort_unique(files)


def normalize_dropped_path(raw: str) -> str:
    """Normalize a path from drag-and-drop (handles Windows brace-wrapped paths)."""
    path = raw.strip()
    if path.startswith("{") and path.endswith("}"):
        path = path[1:-1]
    return path


def collect_from_drop(paths: list[str | Path]) -> list[Path]:
    """Collect xlsx files from dropped paths (files or folders)."""
    collected: list[Path] = []
    for raw in paths:
        path = Path(normalize_dropped_path(str(raw)))
        if path.is_dir():
            collected.extend(collect_from_folder(path))
        elif path.is_file() and _is_xlsx(path):
            collected.append(path)
    return _sort_unique(collected)


def merge_file_lists(existing: list[Path], new_files: list[Path]) -> list[Path]:
    return _sort_unique([*existing, *new_files])


def _sort_unique(files: list[Path]) -> list[Path]:
    seen: set[str] = set()
    unique: list[Path] = []
    for path in sorted(files, key=lambda p: p.name.lower()):
        key = str(path.resolve())
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def build_list_jobs(
    *,
    start_id: int,
    list_name: str,
    campaign_id: str,
    files: list[Path],
    active: str = "Y",
) -> list[ListJob]:
    jobs: list[ListJob] = []
    for index, path in enumerate(files):
        jobs.append(
            ListJob(
                list_id=str(start_id + index),
                list_name=list_name,
                list_description=description_from_filename(path),
                campaign_id=campaign_id,
                active=active,
                source_path=path,
            )
        )
    return jobs


def format_id_range(start_id: int, count: int) -> str:
    if count == 0:
        return "No lists"
    if count == 1:
        return f"{start_id} (1 list)"
    end_id = start_id + count - 1
    return f"{start_id} → {end_id} ({count} lists)"


def api_success(status_code: int, body: str) -> bool:
    if not (200 <= status_code < 300):
        return False
    return not body.strip().upper().startswith("ERROR:")


ProgressCallback = Callable[[int, int, ListJob, int | None, str, bool], None]


def run_batch(
    session: dict[str, str],
    jobs: list[ListJob],
    *,
    on_progress: ProgressCallback | None = None,
) -> BatchResult:
    results: list[BatchItemResult] = []
    total = len(jobs)

    for index, job in enumerate(jobs):
        try:
            status_code, body = add_list(
                base_url=session["base_url"],
                user=session["user"],
                password=session["password"],
                list_id=job.list_id,
                list_name=job.list_name,
                list_description=job.list_description,
                campaign_id=job.campaign_id,
                active=job.active,
            )
            success = api_success(status_code, body)
        except Exception as exc:
            status_code = None
            body = str(exc)
            success = False

        item = BatchItemResult(
            job=job,
            status_code=status_code,
            body=body.strip(),
            success=success,
        )
        results.append(item)

        if on_progress is not None:
            on_progress(index + 1, total, job, status_code, body.strip(), success)

    return BatchResult(results=results)
