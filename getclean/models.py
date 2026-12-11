from __future__ import annotations

from dataclasses import dataclass, field
import fnmatch
import os
from datetime import datetime, timezone
from pathlib import Path
import uuid


def size_text(size: int | float) -> str:
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if abs(size) < 1024 or unit == "ТБ":
            return f"{size:.1f} {unit}" if unit != "Б" else f"{int(size)} Б"
        size /= 1024
    return "0 Б"


@dataclass(frozen=True)
class Target:
    category: str
    label: str
    root: Path
    processes: tuple[str, ...] = ()
    pattern: str = "*"
    selected: bool = True
    details: str = "Кэш или временный файл · без восстановления"
    # Rules from winapp2.ini-style databases: several patterns, optional recursion, exclusions.
    patterns: tuple[str, ...] = ()
    recursive: bool = True
    excludes: tuple[tuple[str, Path, tuple[str, ...]], ...] = ()
    source: str = ""

    def matches(self, path: str) -> bool:
        """Whether a file found below `root` belongs to this target."""
        name, folder = os.path.basename(path), os.path.normcase(os.path.dirname(path))
        if not any(fnmatch.fnmatch(name, pattern) for pattern in self.patterns or (self.pattern,)):
            return False
        if not self.recursive and folder != os.path.normcase(str(self.root)):
            return False
        for kind, base, patterns in self.excludes:
            base = os.path.normcase(str(base))
            inside = folder == base if kind == "FILE" else folder == base or folder.startswith(base.rstrip("\\/") + os.sep)
            if inside and any(fnmatch.fnmatch(name, pattern) for pattern in patterns):
                return False
        if self.source:
            from .rules import protected_file
            if protected_file(name):
                return False
        return True


@dataclass
class Finding:
    category: str
    label: str
    path: str
    size: int = 0
    kind: str = "file"
    root: str = ""
    stamp: tuple[int, int, int, int] | None = None
    processes: tuple[str, ...] = ()
    details: str = ""
    registry: dict = field(default_factory=dict)
    selected: bool = True
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    @property
    def needs_review(self) -> bool:
        """Never bulk-selected; cleanup requires the user's explicit confirmation."""
        return self.kind == "tree" or bool(self.registry.get("review_required"))


@dataclass
class ScanResult:
    findings: list[Finding] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    cancelled: bool = False
    started: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def total_size(self) -> int:
        return sum(item.size for item in self.findings)


@dataclass
class CleanResult:
    removed: int = 0
    freed: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    backups: list[str] = field(default_factory=list)
    cancelled: bool = False
    history_path: str = ""
