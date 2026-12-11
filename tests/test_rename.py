"""GetClean was called SCleaner: data, backups and test licenses of the old name keep working."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from getclean.registry import LEGACY_SEALS, SEALS, RegistryCleaner, seal_digest
from getclean.storage import Storage, migrate_legacy_data


class Key:
    def __init__(self, location):
        self.location = location

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class SealRegistry:
    HKEY_LOCAL_MACHINE = 2
    KEY_READ, KEY_WRITE = 1, 2
    KEY_WOW64_64KEY = 256
    REG_SZ = 1

    def __init__(self, seals):
        self.seals = seals  # {location: {name: value}}

    def OpenKey(self, hive, location, reserved=0, access=1):
        if location not in self.seals:
            raise FileNotFoundError(location)
        return Key(location)

    def QueryValueEx(self, key, name):
        if name not in self.seals[key.location]:
            raise FileNotFoundError(name)
        return self.seals[key.location][name], self.REG_SZ


class RenameTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.local = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_legacy_folder_moves_once_with_its_contents(self):
        legacy = self.local / "SCleaner"
        (legacy / "history").mkdir(parents=True)
        (legacy / "settings.json").write_text('{"age_hours": 48}', encoding="utf-8")
        root = migrate_legacy_data(self.local / "GetClean")
        self.assertEqual(root, self.local / "GetClean")
        self.assertFalse(legacy.exists())
        self.assertEqual(Storage(root).read_settings()["age_hours"], 48)

    def test_existing_getclean_folder_is_never_replaced(self):
        (self.local / "SCleaner").mkdir()
        (self.local / "GetClean").mkdir()
        self.assertEqual(migrate_legacy_data(self.local / "GetClean"), self.local / "GetClean")
        self.assertTrue((self.local / "SCleaner").is_dir())

    def test_locked_legacy_folder_stays_in_use(self):
        (self.local / "SCleaner").mkdir()
        with patch.object(Path, "rename", side_effect=PermissionError("in use")):
            self.assertEqual(migrate_legacy_data(self.local / "GetClean"), self.local / "SCleaner")

    def test_without_legacy_folder_nothing_happens(self):
        self.assertEqual(migrate_legacy_data(self.local / "GetClean"), self.local / "GetClean")
        self.assertFalse((self.local / "GetClean").exists())

    def test_recorded_backup_paths_follow_the_moved_folder(self):
        storage = Storage(self.local / "GetClean")
        old = str(self.local / "SCleaner" / "backups" / "20260101-000000-abcd" / "item.json")
        self.assertEqual(storage.backup_path(old), storage.root / "backups" / "20260101-000000-abcd" / "item.json")
        current = storage.root / "backups" / "s" / "item.json"
        self.assertEqual(storage.backup_path(str(current)), current)

    def test_backups_sealed_by_scleaner_are_still_trusted(self):
        storage = Storage(self.local / "GetClean")
        cleaner = RegistryCleaner(storage)
        backup = {"hive": "HKEY_CURRENT_USER", "values": []}
        path = storage.root / "backups" / "session" / "item.json"
        storage.write_json(path, backup)
        cleaner.api = SealRegistry({LEGACY_SEALS: {"session/item.json": seal_digest(backup)}})
        self.assertEqual(cleaner.sealed(path), seal_digest(backup))
        cleaner.api = SealRegistry({SEALS: {"session/item.json": "new"}, LEGACY_SEALS: {"session/item.json": "old"}})
        self.assertEqual(cleaner.sealed(path), "new")
        cleaner.api = SealRegistry({})
        self.assertIsNone(cleaner.sealed(path))
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), backup)


if __name__ == "__main__":
    unittest.main()
