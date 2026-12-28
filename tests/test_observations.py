import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from saddle import observations, store
from saddle.harness import draft
from saddle.runtime import evaluate


class Observations(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, SADDLE_HOME=str(base / "store")))
        self.db = store.connect()
        self.addCleanup(self.db.close)
        self.root = base / "project"
        self.root.mkdir()
        self.item = draft("Java")
        self.item.update(guide="internal-guide", rules=["rule-secret"],
                         skills=[dict(name="private-skill", keywords=["cache"], steps=["private-step"])],
                         protect=["restricted.txt"])
        self.item["flags"]["protect"] = True
        self.install("Java", self.item)

    def call(self, action="observations", value=None):
        return store.run(self.db, action, str(self.root), value=value)

    def install(self, name, item):
        store.run(self.db, "local", str(self.root), name)
        store.run(self.db, "approve", str(self.root), name, item)

    def event(self, name="UserPromptSubmit", agent="codebuddy", root=None):
        event = dict(cwd=str(root or self.root), hook_event_name=name, prompt="cache private-input",
                     tool_name="Write", tool_input=dict(file_path="restricted.txt", content="private-code"))
        expected = evaluate(store.snapshot(self.db), agent, event)
        result = observations.hook(self.db, agent, event)
        self.assertEqual(result, expected)
        return result

    def test_privacy_counts_and_clear(self):
        self.event()
        self.assertFalse(self.call()["recent"])
        self.call("tracking", True)
        self.event()
        self.event("PreToolUse")
        (self.root / "restricted.txt").touch()
        self.event("PostToolUse", "claude")
        self.event("SessionStart", "codex")
        self.event("unknown")
        self.call("tracking", False)
        self.event()
        report = self.call()
        self.assertIn("PreToolUse/Write", [r["event"] for r in report["recent"]])
        self.assertEqual(report["totals"], dict(events=4, injected=2, denied=1, feedback=1))
        self.assertEqual(report["items"]["Java"]["parts"],
                         {"guide":2, "rule:0":2, "skill:0":1, "protect":1, "feedback":1})
        raw = str(self.db.execute("SELECT * FROM observations").fetchall())
        for secret in ["private-", "internal-guide", "cache", "rule-secret", "restricted.txt"]:
            self.assertNotIn(secret, raw)
        with self.assertRaises(ValueError):
            self.call("clear-observations", "true")
        self.assertFalse(self.call("clear-observations", True)["recent"])

    def test_cold_skill_requires_matching_hook_type(self):
        self.call("tracking", True)
        for _ in range(10):
            self.event("SessionStart","claude")
        self.assertFalse(self.call()["items"]["Java"]["issues"])
        for _ in range(10):
            observations.hook(self.db,"codebuddy",dict(cwd=str(self.root),hook_event_name="UserPromptSubmit",
                                                       prompt="other",tool_name="sensitive-name"))
        report = self.call()
        self.assertNotIn("sensitive-name", str(report))
        self.assertTrue(any("流程 1" in s for s in report["items"]["Java"]["issues"]))

    def test_shadow_and_versions(self):
        self.call("tracking", True)
        nested = self.root / "nested"
        nested.mkdir()
        store.run(self.db, "scan", str(nested))
        self.event(root=nested)
        self.assertEqual(self.call()["totals"]["events"], 0)
        self.event()
        store.run(self.db, "toggle", str(self.root), "Java", "skills")
        self.assertEqual(self.call()["items"]["Java"]["seen"], 0)
        self.assertFalse(self.call()["recent"][0]["actions"][0]["current"])
        self.event()
        self.assertEqual(self.call()["items"]["Java"]["parts"]["skill:0"], 0)

    def test_budget_and_duplicates(self):
        other = dict(self.item, rules=["rule-secret", "x"*300, "y"*300], guide="z"*3000,
                     skills=[dict(name="second", keywords=["cache"], steps=["u"*200])])
        self.install("Redis", other)
        self.call("tracking", True)
        result = self.event()
        self.assertEqual(len(result["hookSpecificOutput"]["additionalContext"]), 3500)
        report = self.call()
        self.assertEqual(report["items"]["Redis"]["duplicate"], 1)
        self.assertEqual(report["items"]["Redis"]["skipped"], 2)
        self.assertEqual(report["items"]["Java"]["parts"]["skill:0"], 0)
        self.assertTrue(any("相同常驻规则" in s for s in report["items"]["Java"]["issues"]))

    def test_write_error_preserves_deny(self):
        self.call("tracking", True)
        with patch.object(observations, "record", side_effect=sqlite3.OperationalError("busy")):
            result = self.event("PreToolUse")
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_window_and_retention(self):
        self.call("tracking", True)
        with patch.object(observations, "LIMIT", 2):
            for _ in range(3):
                self.event("PreToolUse", "codex")
        self.assertEqual(self.db.execute("SELECT count(*) FROM observations").fetchone()[0], 2)
        self.db.execute("UPDATE observations SET created=created-?", (8*86400,))
        self.assertTrue(any("7 天" in s for s in self.call()["items"]["Java"]["issues"]))
        self.db.execute("UPDATE observations SET created=0")
        self.assertFalse(self.call()["recent"])

    def test_stale_writer_does_not_undo_clear(self):
        self.call("tracking", True)
        key = observations.token(self.db, str(self.root))
        self.call("clear-observations", True)
        observations.record(self.db, str(self.root), key, "codebuddy", "SessionStart", {}, [])
        self.assertFalse(self.call()["recent"])
