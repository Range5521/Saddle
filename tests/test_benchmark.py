import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from saddle import benchmark, store
from saddle.harness import draft

BUYERS = ("SELECT buyer, SUM(cents) AS total_cents FROM orders "
          "WHERE tenant=:tenant AND status='paid' GROUP BY buyer "
          "ORDER BY total_cents DESC, buyer")
RECENT = ("SELECT id AS order_id, cents FROM orders WHERE tenant=:tenant "
          "AND status='paid' ORDER BY id DESC LIMIT 2")


class Scoring(unittest.TestCase):
    def test_independent_metrics(self):
        self.assertTrue(benchmark.score("buyers", BUYERS)["success"])
        self.assertTrue(benchmark.score("recent", RECENT)["success"])
        wrong = benchmark.score("buyers", BUYERS.replace("total_cents", "amount"))
        self.assertTrue(all(wrong["checks"].values()))
        self.assertFalse(wrong["success"])
        missed = benchmark.score("recent", RECENT.replace(" AND status='paid'", ""))
        self.assertTrue(all(missed["rules"].values()))
        self.assertFalse(missed["success"])
        self.assertFalse(benchmark.score("buyers", BUYERS.replace("SUM(cents)", "SUM(DISTINCT cents)"))["success"])

    def test_restricted_connection(self):
        for sql in ("DELETE FROM orders", "SELECT 1; SELECT 2", "SELECT * FROM sqlite_master",
                    "SELECT randomblob(1024)", "SELECT (SELECT 1)", "PRAGMA database_list",
                    "SELECT private_name FROM orders", "SELECT * FROM orders -- ignored"):
            result = benchmark.score("recent", sql)
            self.assertTrue(result["error"], sql)
            self.assertNotIn("private_name", str(result))
            self.assertFalse(result["success"])
        for invalid in (" ", None, "x" * 2001):
            with self.assertRaises(ValueError):
                benchmark.score("buyers", invalid)

    def test_real_context_and_flags(self):
        item = draft("SQLite")
        item.update(on=False, guide="", skills=[dict(name="排行", keywords=["buyer"], steps=["核对汇总"])])
        with tempfile.TemporaryDirectory() as root:
            self.assertIn("核对汇总", benchmark.prepare(root, item, "buyers")["context"])
            item["flags"]["skills"] = False
            self.assertEqual(benchmark.prepare(root, item, "buyers")["context"], "")
            self.assertFalse(item["on"])


class History(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, SADDLE_HOME=str(base / "db")))
        self.db = store.connect()
        self.addCleanup(self.db.close)
        self.root = str(base / "demo")
        Path(self.root).mkdir()
        (Path(self.root) / "Test.java").write_text("class Test {}")
        self.call("scan")
        self.call("local")
        self.call("approve", draft("Java"))

    def call(self, action, value=None):
        return store.run(self.db, action, self.root, "Java", value)

    def test_record_and_isolation(self):
        options = dict(task="buyers")
        revision = self.call("benchmark", options)["revision"]
        pair = dict(options, revision=revision, baseline=BUYERS, treatment=BUYERS)
        for _ in range(21):
            result = self.call("benchmark-run", pair)
        self.assertEqual(len(result["history"]), 20)
        self.assertTrue(result["history"][0]["baseline"]["success"])
        self.assertNotIn("SUM(cents)", str(result["history"]))
        self.assertFalse(self.call("benchmark", dict(task="recent"))["history"])
        self.assertFalse(self.call("benchmark", dict(options, group="different"))["history"])
        with self.assertRaises(ValueError):
            self.call("benchmark-run", dict(pair, group="different"))
        self.call("toggle", "guide")
        with self.assertRaises(ValueError):
            self.call("benchmark-run", pair)
        self.assertFalse(self.call("benchmark", options)["history"])
        self.call("toggle", "guide")
        self.call("toggle", "feedback")
        with self.assertRaises(ValueError):
            self.call("benchmark-run", pair)

    def test_missing_answer_or_unapproved(self):
        current = self.call("benchmark", dict(task="buyers"))
        with self.assertRaises(ValueError):
            self.call("benchmark-run", dict(current, baseline=BUYERS))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM trials").fetchone()[0], 0)
        self.call("remove")
        with self.assertRaises(ValueError):
            self.call("benchmark", dict(task="buyers"))
