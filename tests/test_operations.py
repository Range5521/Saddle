import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from saddle import monitor, store


class Operations(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, SADDLE_HOME=str(root / "state")))
        self.db = store.connect()
        self.addCleanup(self.db.close)
        self.a, self.b = root / "a", root / "b"
        for folder in (self.a, self.b):
            folder.mkdir()
            (folder / "Demo.java").write_text("class Demo {}")
            self.action("scan", folder)

    def action(self, op, path, value=None):
        return store.run(self.db, op, str(path), "Java", value)

    def exported(self):
        item = self.action("local", self.a)["drafts"]["Java"]
        item.update(on=True, protect=["private.txt"])
        self.action("approve", self.a, item)
        return self.action("export", self.a)

    def test_transfer(self):
        package = self.exported()
        self.assertEqual(set(package), {"format", "tech", "definition"})
        self.assertFalse(package["definition"]["protect"])
        self.assertEqual(self.action("show", self.a)["active"]["Java"]["protect"], ["private.txt"])
        package["definition"]["on"] = True
        state = self.action("import", self.b, package)
        self.assertFalse(state["active"])
        item = state["drafts"]["Java"]
        self.assertFalse(item["on"])
        with self.assertRaises(ValueError):
            self.action("import", self.b, package)
        self.action("approve", self.b, item)
        state = self.action("import", self.a, package)
        self.assertTrue(state["active"]["Java"]["on"])
        self.assertIn("protect", state["conflicts"]["Java"])

    def test_bad_files(self):
        package = self.exported()
        for extra in (dict(command="invalid"), dict(protect=["private.txt"]), dict(schema=9)):
            with self.assertRaises(ValueError):
                self.action("import", self.b, dict(package, definition={**package["definition"], **extra}))
        with self.assertRaises(ValueError):
            self.action("validate-package", self.b, dict(package, tech="Other"))
        self.assertFalse(self.action("show", self.b)["drafts"])

    def test_polling(self):
        def watch():
            return monitor.status(self.db)[str(self.a)]
        self.action("watch", self.a, True)
        monitor.poll(self.db, 100)
        self.assertEqual(watch()["changes"], [])
        (self.a / "app.py").write_text("pass")
        monitor.poll(self.db, 159)
        self.assertEqual(watch()["checked"], 100)
        monitor.poll(self.db, 160)
        self.assertIn("Python", watch()["changes"])
        self.assertNotIn("Python", self.action("show", self.a)["facts"])
        self.action("scan", self.a)
        self.assertIsNone(watch()["checked"])
        self.a.rename(self.a.with_name("moved"))
        monitor.poll(self.db, 161)
        self.assertTrue(watch()["problem"])
        self.action("watch", self.a, False)
        self.assertFalse(monitor.status(self.db))
