from __future__ import annotations

import json
import os
from pathlib import Path
from datetime import datetime
import uuid

from .catalog import DEFAULT_CATEGORIES
from .i18n import DEFAULT_LANGUAGE, normalize_language, tr
from .rules import DATABASES, DEFAULT_DATABASES
from .appearance import DEFAULT_ACCENT, LEGACY_ACCENT, normalize_accent, normalize_theme
from .safety import has_link_ancestor, within


APP_FOLDER = "GetClean"
LEGACY_FOLDER = "SCleaner"  # The app's former name.


def data_directory() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    return Path(base) / APP_FOLDER if base else Path.home() / ".getclean"


def migrate_legacy_data(root: Path) -> Path:
    """Move settings, history and registry backups from the SCleaner folder once.

    Returns the folder to use: the legacy one if it cannot be moved yet (e.g. an
    old SCleaner window still holds its lock), so no history is lost.
    """
    legacy = root.with_name(LEGACY_FOLDER)
    try:
        if root.exists() or not legacy.is_dir() or has_link_ancestor(legacy):
            return root
        legacy.rename(root)
        return root
    except OSError:
        return legacy


class Storage:
    def __init__(self, root: Path | None = None):
        self.root = root or data_directory()

    def read_settings(self) -> dict:
        defaults = {"age_hours": 24, "exclusions": [], "categories": DEFAULT_CATEGORIES, "large_mb": 500, "accent_color": DEFAULT_ACCENT,
                    "theme": "system", "translucency": True, "language": DEFAULT_LANGUAGE, "databases": list(DEFAULT_DATABASES)}
        try:
            raw = json.loads((self.root / "settings.json").read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return defaults
            defaults["accent_color"] = normalize_accent(raw.get("accent_color"))
            if "theme" not in raw and defaults["accent_color"] == LEGACY_ACCENT:
                defaults["accent_color"] = DEFAULT_ACCENT  # Saved by 1.3.0 as its default, not chosen.
            defaults["theme"] = normalize_theme(raw.get("theme"))
            defaults["translucency"] = raw.get("translucency", True) is not False
            defaults["language"] = normalize_language(raw.get("language"))
            defaults["age_hours"] = max(1, min(720, int(raw.get("age_hours", 24))))
            defaults["large_mb"] = max(10, min(100000, int(raw.get("large_mb", 500))))
            exclusions = raw.get("exclusions", [])
            if isinstance(exclusions, list):
                defaults["exclusions"] = [p for p in exclusions if isinstance(p, str) and Path(p).is_absolute()]
            categories = raw.get("categories", DEFAULT_CATEGORIES)
            if isinstance(categories, list):
                defaults["categories"] = [x for x in categories if x in DEFAULT_CATEGORIES]
            databases = raw.get("databases", DEFAULT_DATABASES)
            if isinstance(databases, list):
                defaults["databases"] = [x for x in DATABASES if x in databases]
        except (OSError, ValueError, TypeError):
            pass
        return defaults

    def write_json(self, path: Path, value):
        self.write_bytes(path, json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8"))

    def write_bytes(self, path: Path, data: bytes):
        path.parent.mkdir(parents=True, exist_ok=True)
        # The elevated app writes into a folder the unelevated user owns: never through a planted junction.
        if within(path, self.root) and has_link_ancestor(path.parent, stop=self.root):
            raise OSError(tr("Папка данных содержит ссылку или точку подключения: {0}", path.parent))
        temp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
        try:
            temp.write_bytes(data)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)

    def save_settings(self, settings):
        self.write_json(self.root / "settings.json", settings)

    def history(self) -> list[dict]:
        records = []
        for path in sorted((self.root / "history").glob("*.json"), reverse=True):
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(value, dict):
                    records.append(value)
            except (OSError, ValueError):
                continue
        return records

    def backup_path(self, recorded: str) -> Path:
        """History stores absolute backup paths; rebase ones written before a data-folder move."""
        path = Path(recorded)
        if within(path, self.root):
            return path
        parts = [part.casefold() for part in path.parts]
        if "backups" in parts:
            index = len(parts) - 1 - parts[::-1].index("backups")
            return self.root.joinpath(*path.parts[index:])
        return path

    def new_session(self) -> tuple[str, Path]:
        identifier = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        return identifier, self.root / "history" / f"{identifier}.json"
