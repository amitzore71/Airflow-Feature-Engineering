import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def ensure_dirs(paths: Iterable[Path]) -> None:
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)


def timestamp_slug(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True, default=str)


def read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def latest_file(directory: Path, suffix: str = ".json", prefix: Optional[str] = None) -> Optional[Path]:
    if not directory.exists():
        return None
    candidates = []
    for item in directory.glob(f"*{suffix}"):
        if prefix and not item.name.startswith(prefix):
            continue
        candidates.append(item)
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)

