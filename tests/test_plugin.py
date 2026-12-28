import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from saddle.codebuddy import export_plugin, settings


class PluginTest(unittest.TestCase):
    def test_export_without_overwrite(self):
        with TemporaryDirectory() as base:
            dest = export_plugin(Path(base) / "local plugin")
            manifest = json.loads((dest / ".codebuddy-plugin/plugin.json").read_text("utf8"))
            self.assertEqual(manifest["name"], "saddle")
            hooks = dest / "hooks/hooks.json"
            self.assertEqual(json.loads(hooks.read_text("utf8")), settings())
            hooks.write_text("user edit", encoding="utf8")
            with self.assertRaises(FileExistsError):
                export_plugin(dest)
            self.assertEqual(hooks.read_text("utf8"), "user edit")
