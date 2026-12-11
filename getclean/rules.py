"""Cleaning rules in the winapp2.ini format.

GetClean reads four databases written in this format:

* winapp2.ini - the community Winapp2 database (bundled, CC BY-SA 4.0);
* winsys.ini and winsys2.ini - system rules under the names CCleaner uses;
* winapp3.ini - Winapp2's aggressive entries, which its authors mark as dangerous.

Only winapp2.ini ships with GetClean; the others are imported by the user.
A rule never deletes anything by itself: it becomes a scan target whose
findings start unselected, and every path then passes the same checks as the
built-in catalog (age, links, exclusions, fingerprint before deletion).

GetClean runs elevated while its data folder belongs to the unelevated user.
A database there could be replaced by any program of that user, so such files
may only reach folders inside the user's own profile. Rules that touch
Program Files, ProgramData or Windows come only from the bundled file, whose
hash is part of the program itself.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import fnmatch
import hashlib
import os
from pathlib import Path
import re
import sys

from .i18n import tr
from .models import Target

BUNDLED_FOLDER = Path(__file__).resolve().parent / "databases"
# Update with tools/update_winapp2.py together with the bundled file.
BUNDLED_SHA256 = {"winapp2": "0f0004013b7ae30c2dc1a592099b75f2c06c1e1d025e158bb04c3d4b8ad2b8f2"}
MAX_DATABASE_BYTES = 16 * 1024 * 1024
MAX_ENTRIES = 50_000
MAX_EXPANSIONS = 256


@dataclass(frozen=True)
class DatabaseInfo:
    key: str
    filename: str
    title: str
    description: str
    dangerous: bool = False


DATABASES = {
    "winapp2": DatabaseInfo("winapp2", "winapp2.ini", "Winapp2",
                            "Кэши, журналы и временные файлы тысяч программ от сообщества Winapp2. Встроена в GetClean."),
    "winsys": DatabaseInfo("winsys", "winsys.ini", "Winsys",
                           "Системные правила в формате winapp2 (имя файла как в CCleaner). Добавляется вами."),
    "winsys2": DatabaseInfo("winsys2", "winsys2.ini", "Winsys2",
                            "Ваши дополнительные системные правила в формате winapp2. Добавляется вами."),
    "winapp3": DatabaseInfo("winapp3", "winapp3.ini", "Winapp3",
                            "Агрессивные правила Winapp2: авторы предупреждают, что они могут повредить систему. Добавляется вами.",
                            dangerous=True),
}
DEFAULT_DATABASES = ("winapp2", "winsys", "winsys2")

# CCleaner section numbers used by LangSecRef.
SECTIONS = {
    "3001": "Internet Explorer", "3005": "Microsoft Edge", "3006": "Microsoft Edge", "3021": "Приложения",
    "3022": "Интернет", "3023": "Мультимедиа", "3024": "Утилиты", "3025": "Windows", "3026": "Firefox",
    "3027": "Opera", "3028": "Safari", "3029": "Google Chrome", "3030": "Thunderbird", "3031": "Microsoft Store",
    "3033": "Vivaldi", "3034": "Brave", "3035": "Opera GX", "3036": "Spotify",
}
SPECIAL_DETECT = {
    "det_chrome": r"%LocalAppData%\Google\Chrome*\User Data",
    "det_mozilla": r"%AppData%\Mozilla\Firefox",
    "det_thunderbird": r"%AppData%\Thunderbird",
    "det_opera": r"%AppData%\Opera Software",
}
# Never deleted by a database rule, whatever it says: passwords, keys, cookies,
# bookmarks and open sessions stay where they are.
PROTECTED_FILES = (
    "*login data*", "*web data*", "*cookies*", "network persistent state", "trust tokens*", "bookmarks*", "current session",
    "current tabs", "last session", "last tabs", "session_*", "tabs_*", "local state", "preferences",
    "secure preferences", "key3.db", "key4.db", "logins.json", "logins-backup.json", "cookies.sqlite*",
    "places.sqlite*", "sessionstore*", "recovery.jsonlz4", "recovery.baklz4", "cert8.db", "cert9.db",
    "*.kdbx", "*.pgd", "wallet.dat", "ntuser.dat*", "usrclass.dat*",
)
# Profile folders that hold the user's own files or other programs' data:
# a rule must name something inside them, never the folder itself.
PROFILE_CONTAINERS = ("", "AppData", "AppData/Local", "AppData/Roaming", "AppData/LocalLow", "Documents", "Desktop",
                      "Downloads", "Pictures", "Music", "Videos", "OneDrive", "Favorites", "Contacts", "Links",
                      "Saved Games", "Searches", "3D Objects", "Documents/My Games")
# Never reached by any rule.
PROFILE_SECRETS = ("AppData/Roaming/Microsoft/Protect", "AppData/Roaming/Microsoft/Crypto",
                   "AppData/Roaming/Microsoft/Credentials", "AppData/Roaming/Microsoft/SystemCertificates",
                   "AppData/Roaming/Microsoft/Vault", "AppData/Local/Microsoft/Credentials", "AppData/Local/Microsoft/Vault",
                   ".ssh", ".gnupg")
WINDOWS_CONTAINERS = ("", "System32", "SysWOW64", "System32/config", "assembly", "Microsoft.NET", "ServiceProfiles",
                      "Logs", "Temp", "Prefetch", "SoftwareDistribution", "System32/LogFiles")
WINDOWS_FORBIDDEN = ("WinSxS", "servicing", "Installer", "Boot", "Fonts", "System32/drivers", "System32/DriverStore",
                     "System32/CatRoot", "System32/CatRoot2", "SysWOW64/drivers", "System32/Microsoft/Protect",
                     "System32/config/RegBack", "System32/config/TxR", "System32/config/Journal")
DRIVE_CONTAINERS = ("", "Users", "Users/Public", "Users/Default", "Users/All Users", "Documents and Settings",
                    "$Recycle.Bin", "System Volume Information", "Recovery", "Boot", "EFI")


@dataclass(frozen=True)
class FileRule:
    path: str
    patterns: tuple[str, ...]
    recursive: bool


@dataclass(frozen=True)
class Exclusion:
    kind: str  # FILE: files in exactly this folder; PATH: files anywhere below it.
    path: str
    patterns: tuple[str, ...]


@dataclass(frozen=True)
class Entry:
    name: str
    database: str
    section: str = ""
    warning: str = ""
    detect: tuple[str, ...] = ()
    detect_files: tuple[str, ...] = ()
    special: tuple[str, ...] = ()
    detect_os: str = ""
    files: tuple[FileRule, ...] = ()
    exclusions: tuple[Exclusion, ...] = ()
    registry_rules: int = 0

    @property
    def title(self) -> str:
        return re.sub(r"\s*\*$", "", self.name).strip() or self.name


@dataclass
class Database:
    info: DatabaseInfo
    path: str
    trusted: bool
    bundled: bool
    version: str = ""
    entries: list[Entry] = field(default_factory=list)
    error: str = ""


def patterns(text: str) -> tuple[str, ...]:
    result = []
    for part in text.split(";"):
        part = part.strip()
        if part in ("*.*", ""):
            part = "*" if part else ""
        if part and "/" not in part and "\\" not in part:
            result.append(part)
    return tuple(dict.fromkeys(result))


def decode(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def parse(text: str, database: str) -> tuple[list[Entry], str]:
    """Return the entries and the version from the header comment."""
    version, entries, current = "", [], None

    def finish():
        if current is not None and current["files"] and len(entries) < MAX_ENTRIES:
            entries.append(Entry(
                current["name"], database, current["section"] or tr(SECTIONS.get(current["langsecref"], "")), current["warning"],
                tuple(current["detect"]), tuple(current["detectfile"]), tuple(current["special"]), current["detectos"],
                tuple(current["files"]), tuple(current["exclusions"]), current["registry"]))

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith(";"):
            match = re.match(r";\s*version:\s*(\S+)", line, re.I)
            if match and not version:
                version = match.group(1)
            continue
        if line.startswith("[") and line.endswith("]"):
            finish()
            current = {"name": line[1:-1].strip(), "section": "", "langsecref": "", "warning": "", "detect": [],
                       "detectfile": [], "special": [], "detectos": "", "files": [], "exclusions": [], "registry": 0}
            continue
        if current is None or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = re.sub(r"\d+$", "", key.strip()).casefold(), value.strip()
        if key == "filekey":
            parts = value.split("|")
            flags = {part.strip().casefold() for part in parts[2:]}
            names = patterns(parts[1]) if len(parts) > 1 else ("*",)
            if parts[0].strip() and names:
                current["files"].append(FileRule(parts[0].strip(), names, bool(flags & {"recurse", "removeself"})))
        elif key == "excludekey":
            parts = value.split("|")
            kind = parts[0].strip().upper()
            if kind in ("FILE", "PATH") and len(parts) >= 2 and parts[1].strip():
                current["exclusions"].append(Exclusion(kind, parts[1].strip().rstrip("\\/"), patterns(parts[2]) if len(parts) > 2 else ("*",)))
        elif key == "regkey":
            current["registry"] += 1
        elif key == "detect":
            current["detect"].append(value)
        elif key == "detectfile":
            current["detectfile"].append(value)
        elif key == "specialdetect":
            current["special"].append(value.casefold())
        elif key in ("section", "langsecref", "warning", "detectos"):
            current[key] = value
    finish()
    return entries, version


def read_database(info: DatabaseInfo, path: Path, *, bundled: bool = False) -> Database:
    database = Database(info, str(path), trusted=False, bundled=bundled)
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_DATABASE_BYTES + 1)
        if len(raw) > MAX_DATABASE_BYTES:
            raise ValueError(tr("файл больше 16 МБ"))
        # The bytes that are verified are the bytes that are parsed.
        database.trusted = bundled and hashlib.sha256(raw).hexdigest() == BUNDLED_SHA256.get(info.key)
        database.entries, database.version = parse(decode(raw), info.key)
        if not database.entries:
            raise ValueError(tr("в файле нет правил в формате winapp2"))
    except (OSError, ValueError) as error:
        database.entries, database.error = [], str(getattr(error, "strerror", None) or error)
    return database


class RuleLibrary:
    """The bundled database plus files the user imported into the data folder."""

    def __init__(self, folder: Path, bundled: Path = BUNDLED_FOLDER):
        self.folder = folder
        self.bundled = bundled
        self._cache: dict[tuple, Database] = {}

    def file(self, key: str) -> tuple[Path, bool] | None:
        info = DATABASES[key]
        user = self.folder / info.filename
        if user.is_file():
            return user, False  # An imported file replaces the bundled one.
        bundled = self.bundled / info.filename
        return (bundled, True) if bundled.is_file() else None

    def load(self, keys) -> list[Database]:
        result = []
        for key in keys:
            if key not in DATABASES:
                continue
            found = self.file(key)
            if found is None:
                continue
            path, bundled = found
            try:
                info = path.stat()
                stamp = (key, str(path), info.st_size, info.st_mtime_ns)
            except OSError:
                continue
            if stamp not in self._cache:
                self._cache[stamp] = read_database(DATABASES[key], path, bundled=bundled)
            result.append(self._cache[stamp])
        return result

    def install(self, key: str, source: Path, write) -> Database:
        """Validate a user file, then store it under the database's own name."""
        info = DATABASES[key]
        database = read_database(info, source)
        if database.error:
            raise ValueError(f"{source.name}: {database.error}")
        write(self.folder / info.filename, source.read_bytes())
        return database

    def remove(self, key: str):
        (self.folder / DATABASES[key].filename).unlink(missing_ok=True)


def protected_file(name: str) -> bool:
    name = name.casefold()
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in PROTECTED_FILES)


def windows_version() -> tuple[int, int]:
    if os.name == "nt":
        version = sys.getwindowsversion()
        return version.major, version.minor
    return 10, 0


def os_matches(rule: str, version: tuple[int, int]) -> bool:
    def parse_version(text):
        parts = re.findall(r"\d+", text)
        return (int(parts[0]), int(parts[1]) if len(parts) > 1 else 0) if parts else None
    if "|" not in rule:
        exact = parse_version(rule)
        return exact is None or exact == version
    low, high = (parse_version(part) for part in rule.split("|", 1))
    return (low is None or version >= low) and (high is None or version <= high)


def registry_key_exists(path: str) -> bool:
    if os.name != "nt":
        return False
    import winreg
    hives = {"hkcu": winreg.HKEY_CURRENT_USER, "hkey_current_user": winreg.HKEY_CURRENT_USER,
             "hklm": winreg.HKEY_LOCAL_MACHINE, "hkey_local_machine": winreg.HKEY_LOCAL_MACHINE,
             "hkcr": winreg.HKEY_CLASSES_ROOT, "hkey_classes_root": winreg.HKEY_CLASSES_ROOT,
             "hku": winreg.HKEY_USERS, "hkey_users": winreg.HKEY_USERS}
    hive, _, key = path.partition("\\")
    hive = hives.get(hive.casefold())
    if hive is None or not key:
        return False
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view):
                return True
        except OSError:
            continue
    return False


class Resolver:
    """Turns rules into concrete targets inside folders the policy allows."""

    def __init__(self, catalog, registry_exists=registry_key_exists, version=None):
        self.catalog = catalog
        self.registry_exists = registry_exists
        self.version = version or windows_version()
        self.listings: dict[str, list[Path]] = {}
        profile, windows = catalog.profile, catalog.windows
        drive = Path(windows.anchor) if windows is not None and windows.anchor else None
        user = lambda *parts: [profile.joinpath(*parts)] if profile is not None else []
        program_files = [path for path in (catalog.programfiles, catalog.programfiles86) if path is not None]
        temp = catalog.temp_root()
        self.variables = {
            "appdata": [catalog.roaming] if catalog.roaming else [],
            "localappdata": [catalog.local] if catalog.local else [],
            "locallowappdata": [catalog.locallow] if catalog.locallow else [],
            "userprofile": user(), "documents": user("Documents"), "music": user("Music"),
            "pictures": user("Pictures"), "video": user("Videos"), "videos": user("Videos"),
            "temp": [temp] if temp else [], "tmp": [temp] if temp else [],
            "programdata": [catalog.programdata] if catalog.programdata else [],
            "commonappdata": [catalog.programdata] if catalog.programdata else [],
            # As in CCleaner, %ProgramFiles% covers both the 64-bit and the 32-bit folder.
            "programfiles": program_files, "commonprogramfiles": [path / "Common Files" for path in program_files],
            "windir": [windows] if windows else [], "systemroot": [windows] if windows else [],
            "systemdrive": [drive] if drive else [],
            "public": [drive / "Users" / "Public"] if drive else [],
        }
        self.drive = drive

    # Paths -----------------------------------------------------------------

    def listing(self, folder: Path) -> list[Path]:
        key = os.path.normcase(str(folder))
        if key not in self.listings:
            self.listings[key] = self.catalog.children(folder)
        return self.listings[key]

    def expand(self, text: str, *, files: bool = False) -> list[Path]:
        """Expand variables and wildcards; only plain folders are followed."""
        match = re.match(r"^%([A-Za-z0-9_]+)%(.*)$", text.strip())
        if not match:
            return []
        bases = self.variables.get(match.group(1).casefold())
        if not bases:
            return []
        parts = [part for part in re.split(r"[\\/]+", match.group(2)) if part]
        if any(part in (".", "..") or "%" in part or ":" in part for part in parts):
            return []
        current = list(bases)
        for index, part in enumerate(parts):
            last = index == len(parts) - 1
            following = []
            for folder in current:
                if "*" in part or "?" in part:
                    candidates = [child for child in self.listing(folder)
                                  if fnmatch.fnmatch(child.name.casefold(), part.casefold())]
                    if last and files:
                        try:
                            candidates += [child for child in folder.iterdir()
                                           if child.is_file() and fnmatch.fnmatch(child.name.casefold(), part.casefold())]
                        except OSError:
                            pass
                    following.extend(candidates)
                else:
                    following.append(folder / part)
                if len(following) > MAX_EXPANSIONS:
                    following = following[:MAX_EXPANSIONS]
                    break
            current = following
        return current

    @staticmethod
    def _relative(path: Path, base: Path | None) -> str | None:
        if base is None:
            return None
        try:
            relative = Path(os.path.abspath(path)).relative_to(Path(os.path.abspath(base)))
        except ValueError:
            return None
        return relative.as_posix().casefold() if relative != Path(".") else ""

    def allowed_root(self, root: Path, trusted: bool, broad: bool = True) -> bool:
        """`broad`: the rule recurses or matches every file, so it may not take a whole container folder."""
        def check(base, containers, forbidden=()):
            relative = self._relative(root, base)
            if relative is None:
                return None
            if broad and relative in {c.casefold() for c in containers}:
                return False
            return not any(relative == f.casefold() or relative.startswith(f.casefold() + "/") for f in forbidden)

        verdict = check(self.catalog.profile, PROFILE_CONTAINERS, PROFILE_SECRETS)
        if verdict is not None:
            return verdict
        if not trusted:
            return False
        for base, containers, forbidden in ((self.catalog.windows, WINDOWS_CONTAINERS, WINDOWS_FORBIDDEN),
                                            (self.catalog.programfiles, ("", "Common Files", "WindowsApps", "ModifiableWindowsApps"), ("WindowsApps",)),
                                            (self.catalog.programfiles86, ("", "Common Files"), ()),
                                            (self.catalog.programdata, ("", "Microsoft", "Packages"), ("Microsoft/Crypto", "Microsoft/Protect"))):
            verdict = check(base, containers, forbidden)
            if verdict is not None:
                return verdict
        if self.drive is not None:
            relative = self._relative(root, self.drive)
            if relative is not None:
                for name in (self.catalog.windows, self.catalog.programfiles, self.catalog.programfiles86, self.catalog.programdata):
                    if name is not None and self._relative(root, name) is not None:
                        return False
                if relative.startswith(("users/", "documents and settings/")):
                    return False  # Other people's profiles.
                return not (broad and relative in {c.casefold() for c in DRIVE_CONTAINERS})
        return False

    # Entries ---------------------------------------------------------------

    def detected(self, entry: Entry) -> bool:
        if entry.detect_os and not os_matches(entry.detect_os, self.version):
            return False
        checks = [*entry.detect_files, *(SPECIAL_DETECT.get(name, "") for name in entry.special)]
        if not checks and not entry.detect:
            return True
        for text in checks:
            if text and any(path.exists() for path in self.expand(text, files=True)):
                return True
        return any(self.registry_exists(key) for key in entry.detect)

    def targets(self, database: Database, notes: list[str]) -> list[Target]:
        result, seen, refused, registry = [], set(), 0, 0
        for entry in database.entries:
            if not self.detected(entry):
                continue
            registry += entry.registry_rules
            excludes = tuple((rule.kind, folder, rule.patterns) for rule in entry.exclusions
                             for folder in self.expand(rule.path))
            details = tr("{0} · {1} · выбирается вручную", database.info.filename, entry.section or tr("без раздела"))
            if database.info.dangerous:
                details = tr("Агрессивное правило Winapp3: может повредить программы или Windows. ") + details
            if entry.warning:
                details += tr("\nПредупреждение базы: {0}", entry.warning)
            for rule in entry.files:
                for root in self.expand(rule.path):
                    if not root.is_dir():
                        continue
                    if not self.allowed_root(root, database.trusted, rule.recursive or "*" in rule.patterns):
                        refused += 1
                        continue
                    key = (os.path.normcase(str(root)), rule.patterns, rule.recursive, entry.name)
                    if key in seen:
                        continue
                    seen.add(key)
                    result.append(Target("databases", entry.title, root, (), rule.patterns[0], selected=False, details=details,
                                         patterns=rule.patterns, recursive=rule.recursive, excludes=excludes, source=database.info.key))
        if refused:
            where = tr("вне профиля пользователя") if not database.trusted else tr("в защищённых папках")
            notes.append(tr("{0}: пропущено папок {1}: {2}.", database.info.filename, where, refused))
        if registry:
            notes.append(tr("{0}: правила реестра (RegKey) не применяются: {1}.", database.info.filename, registry))
        return result
