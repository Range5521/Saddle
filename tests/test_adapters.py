import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from saddle.adapters import manage, health, dispatch, replace, managed_enabled
from saddle.discovery import config_path, TOOLS
from saddle.store import connect, run


class AdapterTest(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name).resolve()
        env=patch.dict(os.environ,SADDLE_HOME=str(self.root/"store"),
                       CODEBUDDY_CONFIG_DIR=str(self.root/"codebuddy"),
                       CODEX_HOME=str(self.root/"codex"),
                       CLAUDE_CONFIG_DIR=str(self.root/"claude"))
        env.start()
        self.addCleanup(env.stop)
        self.db=connect()
        self.addCleanup(self.db.close)

    def apply(self,agent,op):
        current=manage(self.db,agent)
        return manage(self.db,agent,op,current["token"])

    def test_round_trip_all(self):
        for agent in TOOLS:
            with self.subTest(agent=agent):
                path=config_path(agent)
                self.assertFalse(path.exists())
                self.assertEqual(self.apply(agent,"install")["state"],"enabled")
                with self.assertRaises(ValueError):
                    self.apply(agent,"install")
                self.assertEqual(self.apply(agent,"disable")["state"],"disabled")
                self.assertFalse(managed_enabled(agent))
                self.assertFalse(path.exists())
                self.assertEqual(self.apply(agent,"enable")["state"],"enabled")
                self.assertTrue(managed_enabled(agent))
                saved=path.read_bytes()
                self.assertEqual(self.apply(agent,"uninstall")["state"],"absent")
                self.assertFalse(managed_enabled(agent))
                self.assertFalse(path.exists())
                self.assertEqual(self.apply(agent,"restore")["state"],"enabled")
                self.assertEqual(path.read_bytes(),saved)

    def test_preserve_user_edits_and_redact(self):
        path=config_path("claude")
        path.parent.mkdir()
        initial=b'{ "key":"demo-secret", "hooks":{"PreToolUse":[{"matcher":"my-other-hook"}]}}'
        path.write_bytes(initial)
        self.apply("claude","install")
        self.assertNotIn("demo-secret",json.dumps(dispatch(self.db,"adapters")))
        self.apply("claude","disable")
        self.assertEqual(path.read_bytes(),initial)
        self.apply("claude","enable")
        external=json.loads(path.read_bytes())
        external.update(user="changed")
        path.write_text(json.dumps(external))
        with self.assertRaises(ValueError):
            self.apply("claude","restore")
        self.apply("claude","uninstall")
        self.assertEqual(json.loads(path.read_bytes()),dict(json.loads(initial),user="changed"))

    def test_no_overwrite_on_conflict(self):
        path=config_path("codex")
        token=manage(self.db,"codex")["token"]
        path.parent.mkdir()
        path.write_text('{"hooks":{}}')
        with self.assertRaises(ValueError):
            manage(self.db,"codex","install",token)
        self.apply("codex","install")
        changed=json.loads(path.read_bytes())
        changed["hooks"]["PreToolUse"][0]["matcher"]="Edited"
        path.write_text(json.dumps(changed))
        with self.assertRaises(ValueError):
            self.apply("codex","disable")
        self.assertEqual(json.loads(path.read_bytes()),changed)

    def test_bad_file_and_project_guard(self):
        path=config_path("codebuddy")
        path.parent.mkdir()
        for raw in ('{"broken":','{"a":1,"a":2}','{"hooks":{"PreToolUse":{}}}'):
            path.write_text(raw)
            with self.assertRaises(ValueError):
                self.apply("codebuddy","install")
            self.assertEqual(path.read_text(),raw)
        path.write_text("{}")
        run(self.db,"scan",str(path.parent))
        with self.assertRaises(ValueError):
            self.apply("codebuddy","install")
        with self.assertRaises(ValueError):
            manage(self.db,"workbuddy")

    def test_probe_isolation(self):
        for agent in TOOLS:
            self.assertEqual(health(agent),dict(context=True,deny=True,feedback=True))
            self.assertFalse(config_path(agent).exists())
        self.assertEqual(run(self.db,"list"),[])

    def test_extended_protocol_replay(self):
        for agent in [*TOOLS,"workbuddy"]:
            result=dispatch(self.db,"adapter-check",agent,"extended")
            self.assertTrue(all(result.values()),(agent,result))
            self.assertTrue({"context","deny","feedback","outside","ordinary","off","on"}<=set(result))
            if agent=="workbuddy":
                self.assertTrue({"manifest","hooks"}<=set(result))
            else:
                self.assertIn("cached",result)
                self.assertFalse(config_path(agent).exists())
        self.assertEqual(run(self.db,"list"),[])

    def test_interrupted_commit_and_disabled_client(self):
        agent="codebuddy"
        def interrupt(path,before,after):
            if path.name=="codebuddy.json" and before is not None:
                raise OSError("simulated interruption")
            replace(path,before,after)
        with patch("saddle.adapters.replace",side_effect=interrupt):
            with self.assertRaises(OSError):
                self.apply(agent,"install")
        self.assertEqual(manage(self.db,agent)["state"],"enabled")
        self.assertTrue(managed_enabled(agent))
        self.apply(agent,"uninstall")
        self.assertFalse(config_path(agent).exists())
