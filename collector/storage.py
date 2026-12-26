"""JSON storage for daily repository snapshots and generated reports."""
from __future__ import annotations

import json
from datetime import date, datetime, time
from pathlib import Path
from typing import Iterable

from .models import Report, Snapshot


class DataStore:
    def __init__(self, root: str | Path = "data") -> None:
        self.root = Path(root)
        self.snapshots_dir = self.root / "snapshots"
        self.reports_dir = self.root / "reports"
        self.summaries_dir = self.root / "summaries"

    def ensure_dirs(self) -> None:
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.summaries_dir.mkdir(parents=True, exist_ok=True)

    def save_snapshot(self, snapshot: Snapshot, key: str | None = None) -> Path:
        self.ensure_dirs()
        if key is None:
            key = snapshot.captured_at[:10]
        path = self.snapshots_dir / f"{key}.json"
        self._write_json(path, snapshot.to_dict())
        return path

    def load_snapshot(self, key: str) -> Snapshot | None:
        path = self.snapshots_dir / f"{key}.json"
        if not path.exists():
            return None
        return Snapshot.from_dict(self._read_json(path))

    def list_snapshot_paths(self) -> list[Path]:
        if not self.snapshots_dir.exists():
            return []
        return sorted(self.snapshots_dir.glob("*.json"))

    def load_snapshots(self) -> list[Snapshot]:
        return [Snapshot.from_dict(self._read_json(path)) for path in self.list_snapshot_paths()]

    def load_latest_before(self, when: datetime | date) -> Snapshot | None:
        if isinstance(when, datetime):
            boundary = when if when.tzinfo is not None else when.astimezone()
        else:
            boundary = datetime.combine(when, time.min, datetime.now().astimezone().tzinfo)
        candidates: list[tuple[datetime, Path]] = []
        for path in self.list_snapshot_paths():
            try:
                snapshot = Snapshot.from_dict(self._read_json(path))
            except (OSError, ValueError, json.JSONDecodeError):
                continue
            try:
                captured = datetime.fromisoformat(snapshot.captured_at.replace("Z", "+00:00"))
                if captured.tzinfo is None:
                    captured = captured.replace(tzinfo=boundary.tzinfo)
                captured = captured.astimezone(boundary.tzinfo)
            except ValueError:
                continue
            if captured < boundary:
                candidates.append((captured, path))
        if not candidates:
            return None
        _, path = max(candidates, key=lambda item: item[0])
        return Snapshot.from_dict(self._read_json(path))

    def save_report(self, report: Report) -> Path:
        self.ensure_dirs()
        path = self.reports_dir / report.period / f"{report.board}.json"
        self._write_json(path, report.to_dict())
        return path

    def save_index(self, payload: dict) -> Path:
        self.ensure_dirs()
        path = self.root / "index.json"
        self._write_json(path, payload)
        return path

    def save_summary(self, cache_key: str, payload: dict) -> Path:
        self.ensure_dirs()
        path = self.summaries_dir / f"{cache_key}.json"
        self._write_json(path, payload)
        return path

    def load_summary(self, cache_key: str) -> dict | None:
        path = self.summaries_dir / f"{cache_key}.json"
        if not path.exists():
            return None
        return self._read_json(path)

    @staticmethod
    def _read_json(path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _write_json(path: Path, payload: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temp.replace(path)
