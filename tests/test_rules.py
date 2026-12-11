"""Rule databases in the winapp2.ini format: parsing, safety policy and cleanup."""
import hashlib
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from getclean.catalog import Catalog
from getclean.engine import Engine
from getclean.rules import (BUNDLED_FOLDER, BUNDLED_SHA256, DATABASES, DEFAULT_DATABASES, Resolver, RuleLibrary,
                            os_matches, parse, read_database)
from getclean.storage import Storage

WORKSPACE = Path(__file__).resolve().parents[1]
FIXTURES = WORKSPACE / "artifacts" / "test-fixtures"

SAMPLE = r"""; Version: 260101
; # of entries: 3

[Vendor App *]
LangSecRef=3021
DetectFile=%LocalAppData%\Vendor\App
FileKey1=%LocalAppData%\Vendor\App\Cache|*.*|RECURSE
FileKey2=%LocalAppData%\Vendor\App|*.log;*.dmp
ExcludeKey1=FILE|%LocalAppData%\Vendor\App\Cache\|keep.dat
ExcludeKey2=PATH|%LocalAppData%\Vendor\App\Cache\pinned\|*
RegKey1=HKCU\Software\Vendor\App|MRU

[Missing App *]
Section=Games
DetectFile=%LocalAppData%\Missing
FileKey1=%LocalAppData%\Missing|*|REMOVESELF

[Registry Detected *]
Detect=HKCU\Software\Registry Detected
FileKey1=%AppData%\Registry Detected\logs|*.log
"""


class RulesTest(unittest.TestCase):
    def setUp(self):
        FIXTURES.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=FIXTURES)
        self.root = Path(self.temp.name)
        self.profile = self.root / "Users" / "person"
        self.local = self.profile / "AppData" / "Local"
        self.roaming = self.profile / "AppData" / "Roaming"
        self.windows = self.root / "Windows"
        self.programdata = self.root / "ProgramData"
        for directory in (self.local, self.roaming, self.windows, self.programdata):
            directory.mkdir(parents=True)
        self.registry_keys = set()
        self.catalog = Catalog({"USERPROFILE": str(self.profile), "LOCALAPPDATA": str(self.local), "APPDATA": str(self.roaming),
                                "SystemRoot": str(self.windows), "ProgramData": str(self.programdata)},
                               rule_options={"registry_exists": lambda key: key in self.registry_keys})
        self.storage = Storage(self.root / "GetClean")
        self.engine = Engine(self.catalog, self.storage, lambda: set())
        self.settings = {"age_hours": 24, "exclusions": [], "databases": ["winsys2"]}

    def tearDown(self):
        self.assertTrue(self.root.resolve().is_relative_to(FIXTURES.resolve()))
        self.temp.cleanup()

    def file(self, path, data=b"cache", old=True):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if old:
            stamp = time.time() - 3 * 86400
            os.utime(path, (stamp, stamp))
        return path

    def database(self, text, key="winsys2"):
        self.file(self.storage.root / "databases" / DATABASES[key].filename, text.encode("utf-8"))

    def scan(self):
        return self.engine.scan(["databases"], self.settings)

    # Parsing -----------------------------------------------------------------

    def test_parser_reads_files_exclusions_and_detection(self):
        entries, version = parse(SAMPLE, "winsys2")
        self.assertEqual(version, "260101")
        self.assertEqual([e.title for e in entries], ["Vendor App", "Missing App", "Registry Detected"])
        app = entries[0]
        self.assertEqual(app.section, "Приложения")
        self.assertEqual(entries[1].section, "Games")
        self.assertEqual([(r.patterns, r.recursive) for r in app.files], [(("*",), True), (("*.log", "*.dmp"), False)])
        self.assertEqual([(x.kind, x.patterns) for x in app.exclusions], [("FILE", ("keep.dat",)), ("PATH", ("*",))])
        self.assertEqual(app.registry_rules, 1)
        self.assertTrue(entries[1].files[0].recursive)  # REMOVESELF removes the folder's files below it.

    def test_entries_without_file_rules_and_text_without_sections_are_ignored(self):
        self.assertEqual(parse("[Registry only *]\nRegKey1=HKCU\\Software\\X\n", "winsys")[0], [])
        self.assertEqual(parse("just some text\nFileKey1=%AppData%|*\n", "winsys")[0], [])

    def test_os_ranges(self):
        self.assertTrue(os_matches("6.2|", (10, 0)))
        self.assertFalse(os_matches("|6.3", (10, 0)))
        self.assertTrue(os_matches("6.1|10.0", (10, 0)))
        self.assertFalse(os_matches("6.1", (10, 0)))

    def test_bundled_winapp2_is_complete_and_trusted(self):
        path = BUNDLED_FOLDER / "winapp2.ini"
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), BUNDLED_SHA256["winapp2"],
                         "Run tools/update_winapp2.py after replacing the bundled database.")
        database = read_database(DATABASES["winapp2"], path, bundled=True)
        self.assertTrue(database.trusted)
        self.assertEqual(database.error, "")
        self.assertGreater(len(database.entries), 3500)
        self.assertIn("winapp2", DEFAULT_DATABASES)
        self.assertNotIn("winapp3", DEFAULT_DATABASES)

    def test_modified_bundled_file_loses_trust(self):
        copy = self.file(self.root / "bundle" / "winapp2.ini", (BUNDLED_FOLDER / "winapp2.ini").read_bytes() + b"\r\n")
        self.assertFalse(read_database(DATABASES["winapp2"], copy, bundled=True).trusted)

    # Scanning and cleanup ----------------------------------------------------

    def test_scan_finds_rule_files_unselected_and_respects_exclusions(self):
        self.database(SAMPLE)
        app = self.local / "Vendor" / "App"
        cache = self.file(app / "Cache" / "nested" / "data.bin")
        log = self.file(app / "trace.log")
        keep = self.file(app / "Cache" / "keep.dat")
        pinned = self.file(app / "Cache" / "pinned" / "deep" / "x.bin")
        not_recursive = self.file(app / "sub" / "other.log")
        settings_file = self.file(app / "settings.json")
        recent = self.file(app / "Cache" / "fresh.bin", old=False)
        result = self.scan()
        found = {f.path for f in result.findings}
        self.assertEqual(found, {str(cache), str(log)})
        self.assertTrue(all(not f.selected and f.category == "databases" and f.label == "Vendor App" for f in result.findings))
        self.assertTrue(any("RegKey" in note for note in result.notes))
        for path in (keep, pinned, not_recursive, settings_file, recent):
            self.assertNotIn(str(path), found)

    def test_detection_by_file_and_registry(self):
        self.database(SAMPLE)
        self.file(self.local / "Missing" / "x.tmp")  # Detected by its own folder.
        logs = self.file(self.roaming / "Registry Detected" / "logs" / "a.log")
        found = {f.path for f in self.scan().findings}
        self.assertNotIn(str(logs), found)
        self.registry_keys.add(r"HKCU\Software\Registry Detected")
        found = {f.path for f in self.scan().findings}
        self.assertIn(str(logs), found)
        self.assertIn(str(self.local / "Missing" / "x.tmp"), found)

    def test_wildcards_in_folders(self):
        self.database("[Wild *]\nFileKey1=%LocalAppData%\\Vendor*\\*\\Cache|*.tmp\n")
        first = self.file(self.local / "VendorOne" / "App" / "Cache" / "a.tmp")
        second = self.file(self.local / "VendorTwo" / "Other" / "Cache" / "b.tmp")
        skipped = self.file(self.local / "Elsewhere" / "App" / "Cache" / "c.tmp")
        found = {f.path for f in self.scan().findings}
        self.assertEqual(found, {str(first), str(second)})
        self.assertNotIn(str(skipped), found)

    def test_selected_rule_files_are_cleaned_after_the_usual_checks(self):
        self.database(SAMPLE)
        cache = self.file(self.local / "Vendor" / "App" / "Cache" / "data.bin", b"12345")
        log = self.file(self.local / "Vendor" / "App" / "trace.log")
        findings = self.scan().findings
        for finding in findings:
            finding.selected = finding.path == str(cache)
        with patch("getclean.engine.delete_file", lambda path, root, stamp: path.unlink()):
            result = self.engine.clean(findings, self.settings)
        self.assertEqual((result.removed, result.freed, result.skipped), (1, 5, 0))
        self.assertFalse(cache.exists())
        self.assertTrue(log.exists())

    def test_cleanup_refuses_files_of_disabled_or_changed_rules(self):
        self.database(SAMPLE)
        cache = self.file(self.local / "Vendor" / "App" / "Cache" / "data.bin")
        findings = self.scan().findings
        for finding in findings:
            finding.selected = True
        with patch("getclean.engine.delete_file", lambda path, root, stamp: path.unlink()):
            result = self.engine.clean(findings, {**self.settings, "databases": []})
        self.assertEqual(result.removed, 0)
        self.assertTrue(cache.exists())
        self.database(SAMPLE.replace("|*.*|RECURSE", "|*.tmp|RECURSE"))
        with patch("getclean.engine.delete_file", lambda path, root, stamp: path.unlink()):
            result = self.engine.clean([f for f in findings if f.path == str(cache)], self.settings)
        self.assertEqual(result.removed, 0)
        self.assertTrue(cache.exists())

    # Safety policy -----------------------------------------------------------

    def test_passwords_cookies_bookmarks_and_sessions_are_never_offered(self):
        self.database("[Browser data *]\nFileKey1=%LocalAppData%\\Browser\\User Data\\Default|*|RECURSE\n")
        profile = self.local / "Browser" / "User Data" / "Default"
        protected = [self.file(profile / name) for name in ("Login Data", "Login Data For Account", "Cookies", "Extension Cookies",
                                                             "Bookmarks", "Web Data", "Account Web Data", "Current Session",
                                                             "Preferences", "logins.json", "key4.db", "places.sqlite")]
        cache = self.file(profile / "Cache" / "data_1")
        found = {f.path for f in self.scan().findings}
        self.assertEqual(found, {str(cache)})
        self.assertTrue(all(str(path) not in found for path in protected))

    def test_whole_user_folders_and_secrets_are_refused(self):
        rules = ["%LocalAppData%|*|RECURSE", "%AppData%|*.*", "%UserProfile%\\Documents|*|RECURSE", "%UserProfile%|*|RECURSE",
                 "%AppData%\\Microsoft\\Protect\\S-1|*|RECURSE", "%UserProfile%\\.ssh|*"]
        self.database("[Greedy *]\n" + "\n".join(f"FileKey{i}={rule}" for i, rule in enumerate(rules, 1)) + "\n")
        for path in (self.local / "a.txt", self.roaming / "b.txt", self.profile / "Documents" / "c.docx",
                     self.roaming / "Microsoft" / "Protect" / "S-1" / "key", self.profile / ".ssh" / "id_ed25519"):
            self.file(path)
        result = self.scan()
        self.assertEqual(result.findings, [])
        self.assertTrue(any("вне профиля" in note or "пропущено" in note for note in result.notes))

    def test_specific_patterns_may_use_a_user_folder(self):
        self.database("[Logs *]\nFileKey1=%LocalAppData%|*.log\n")
        log = self.file(self.local / "setup.log")
        self.file(self.local / "notes.txt")
        self.assertEqual([f.path for f in self.scan().findings], [str(log)])

    def test_imported_databases_stay_inside_the_profile(self):
        text = "[System *]\nFileKey1=%ProgramData%\\Vendor\\Logs|*.log\nFileKey2=%WinDir%\\Vendor\\Logs|*.log\n"
        self.database(text)
        self.file(self.programdata / "Vendor" / "Logs" / "a.log")
        self.file(self.windows / "Vendor" / "Logs" / "b.log")
        result = self.scan()
        self.assertEqual(result.findings, [])
        self.assertTrue(any("вне профиля пользователя" in note for note in result.notes))
        # The same rules from a trusted (bundled) database reach system folders, but never their roots.
        database = read_database(DATABASES["winsys2"], self.storage.root / "databases" / "winsys2.ini")
        database.trusted = True
        resolver = Resolver(self.catalog)
        roots = {str(t.root) for t in resolver.targets(database, [])}
        self.assertEqual(roots, {str(self.programdata / "Vendor" / "Logs"), str(self.windows / "Vendor" / "Logs")})
        self.assertFalse(resolver.allowed_root(self.windows / "System32", True))
        self.assertFalse(resolver.allowed_root(self.windows / "WinSxS" / "x86_component", True))
        self.assertFalse(resolver.allowed_root(self.windows / "System32" / "config", True))
        self.assertTrue(resolver.allowed_root(self.windows / "System32" / "config" / "systemprofile" / "AppData" / "Local" / "Temp", True))
        self.assertFalse(resolver.allowed_root(self.programdata, True))

    def test_winapp3_findings_carry_a_warning(self):
        self.settings["databases"] = ["winapp3"]
        self.database("[Aggressive *]\nWarning=Breaks things.\nFileKey1=%LocalAppData%\\Vendor\\Data|*\n", key="winapp3")
        self.file(self.local / "Vendor" / "Data" / "a.bin")
        finding = self.scan().findings[0]
        self.assertFalse(finding.selected)
        self.assertIn("Winapp3", finding.details)
        self.assertIn("Breaks things.", finding.details)

    # Library -----------------------------------------------------------------

    def test_import_validates_and_replaces_the_bundled_copy(self):
        library = RuleLibrary(self.storage.root / "databases")
        self.assertEqual(library.file("winapp2"), (BUNDLED_FOLDER / "winapp2.ini", True))
        self.assertIsNone(library.file("winapp3"))
        junk = self.file(self.root / "junk.ini", b"[Settings]\nTheme=dark\n")
        with self.assertRaises(ValueError):
            library.install("winapp3", junk, self.storage_write)
        source = self.file(self.root / "Downloads" / "my rules.ini", b"\xef\xbb\xbf" + SAMPLE.encode("utf-8"))
        database = library.install("winapp2", source, self.storage_write)
        self.assertEqual(len(database.entries), 3)
        self.assertEqual(library.file("winapp2"), (self.storage.root / "databases" / "winapp2.ini", False))
        loaded = library.load(["winapp2"])[0]
        self.assertFalse(loaded.trusted)
        library.remove("winapp2")
        self.assertEqual(library.file("winapp2"), (BUNDLED_FOLDER / "winapp2.ini", True))

    def storage_write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def test_settings_keep_only_known_databases(self):
        self.storage.save_settings({"databases": ["winapp3", "unknown", "winapp2"]})
        self.assertEqual(self.storage.read_settings()["databases"], ["winapp2", "winapp3"])
        self.storage.save_settings({})
        self.assertEqual(self.storage.read_settings()["databases"], list(DEFAULT_DATABASES))

    def test_unreadable_database_is_reported(self):
        self.database("not a database")
        result = self.scan()
        self.assertTrue(any("winsys2.ini: база не загружена" in note for note in result.notes))


if __name__ == "__main__":
    unittest.main()
