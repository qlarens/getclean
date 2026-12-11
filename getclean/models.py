from __future__ import annotations

from dataclasses import dataclass, field
import fnmatch
import os
from datetime import datetime, timezone
from pathlib import Path
import uuid

from .i18n import language


UNITS = {"ru": ("Б", "КБ", "МБ", "ГБ", "ТБ"), "en": ("B", "KB", "MB", "GB", "TB")}
# English plurals for the Russian forms used in the interface: (one, other).
PLURALS_EN = {
    ("файл", "файла", "файлов"): ("file", "files"),
    ("объект", "объекта", "объектов"): ("item", "items"),
    ("очистка", "очистки", "очисток"): ("cleanup", "cleanups"),
    ("правило", "правила", "правил"): ("rule", "rules"),
    ("папка", "папки", "папок"): ("folder", "folders"),
}


def size_text(size: int | float) -> str:
    english = language() == "en"
    units = UNITS[language()]
    for unit in units:
        # Like Explorer: 1000 MB and more is shown in GB, so a value never has four digits.
        if abs(size) < 1000 or unit == units[-1]:
            if unit == units[0]:
                return f"{int(size)} {unit}"
            text = f"{size:.0f}" if abs(size) >= 100 else f"{size:.1f}".removesuffix(".0")
            return f"{text if english else text.replace('.', ',')} {unit}"
        size /= 1024
    return f"0 {units[0]}"


def number_text(value: int) -> str:
    """1234567 → '1 234 567' (no-break spaces) in Russian, '1,234,567' in English."""
    return f"{value:,}" if language() == "en" else f"{value:,}".replace(",", "\u00a0")


def plural(count: int, forms: tuple[str, str, str]) -> str:
    """Russian plural: (1 файл, 2 файла, 5 файлов); in English, 1 file and 2 files."""
    if language() == "en":
        one, other = PLURALS_EN[tuple(forms)]
        return one if count == 1 else other
    tail = count % 100
    if 11 <= tail <= 14:
        return forms[2]
    return forms[0] if tail % 10 == 1 else forms[1] if 2 <= tail % 10 <= 4 else forms[2]


def count_text(count: int, forms: tuple[str, str, str]) -> str:
    return f"{number_text(count)} {plural(count, forms)}"


@dataclass(frozen=True)
class Target:
    category: str
    label: str
    root: Path
    processes: tuple[str, ...] = ()
    pattern: str = "*"
    selected: bool = True
    details: str = ""  # Empty: "a cache or temporary file", in the interface language (see Engine).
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
