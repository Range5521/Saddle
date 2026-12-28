import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from saddle import evolution, store
from saddle.harness import draft


class Evolution(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, SADDLE_HOME=str(base / "db")))
        self.db = store.connect()
        self.addCleanup(self.db.close)
        self.root = base / "demo"
        self.root.mkdir()
        (self.root / "App.java").write_text("class App {}")
        self.call("scan")
        self.call("local")
        self.original = draft("Java")
        self.original.update(on=False, protect=["private"], rules=["保留人工约定"])
        self.call("approve", self.original)
        self.good = json.dumps(dict(module=".", versions=[], decision="revise", risk="编译兼容性"))
        self.bad = self.good.replace("revise", "approve")

    def call(self, action, value=None):
        return store.run(self.db, action, str(self.root), "Java", value)

    def trial(self, a, b, compare=False):
        args = dict(task="project", group="model", compare=compare)
        initial = self.call("benchmark", args)
        args.update(revision=initial["revision"])
        report = self.call("benchmark-run", dict(args, baseline=a, treatment=b))
        return report, dict(args, latest=report["history"][0]["id"])

    def test_full_cycle(self):
        report, request = self.trial(self.good, self.bad)
        self.assertEqual(report["issues"][0]["regressions"], 1)
        state = self.call("evolve", request)
        self.assertEqual(state["active"]["Java"], self.original)
        candidate = state["drafts"]["Java"]
        self.assertEqual(candidate["rules"][0], "保留人工约定")
        self.assertEqual(candidate["protect"], ["private"])
        self.assertFalse(candidate["on"])
        self.assertEqual(state["pending"]["Java"]["source"], "evolve")
        with self.assertRaises(ValueError):
            self.call("evolve", request)
        comparison, _ = self.trial(self.bad, self.good, True)
        self.assertNotEqual(comparison["baseline"], comparison["context"])
        self.assertEqual(len(comparison["history"]), 1)
        self.assertTrue(comparison["history"][0]["treatment"]["success"])
        self.assertEqual(self.call("approve", candidate)["active"]["Java"], candidate)
        restored = self.call("rollback")
        self.assertEqual(restored["active"]["Java"], self.original)
        self.assertNotEqual(restored["origins"]["Java"]["source"], "evolve")

    def test_bad_samples_and_stale_input(self):
        report, request = self.trial(self.good, "{")
        self.assertEqual(report["invalid"], 1)
        with self.assertRaises(ValueError):
            self.call("evolve", request)
        _, older = self.trial(self.good, self.bad)
        _, latest = self.trial(self.good, self.bad)
        with self.assertRaises(ValueError):
            self.call("evolve", older)
        self.call("toggle", "on")
        with self.assertRaises(ValueError):
            self.call("evolve", latest)

    def test_reject_and_no_extra_permissions(self):
        _, args = self.trial(self.good, self.bad)
        self.call("evolve", args)
        state = self.call("reject")
        self.assertNotIn("Java", state.get("dismissed", {}))
        self.assertEqual(state["active"]["Java"], self.original)
        self.call("toggle", "rules")
        _, args = self.trial(self.good, self.bad)
        candidate = self.call("evolve", args)["drafts"]["Java"]
        self.assertFalse(candidate["flags"]["rules"])
        self.assertNotEqual(candidate["guide"], self.original["guide"])

    def test_catalog_and_scope(self):
        for tech in evolution.SCENARIOS:
            spec = evolution.project_task(tech, {"modules": {
                "unused": {"used": False, "versions": []},
                "web": {"used": True, "versions": ["2.0"]}}})
            self.assertEqual(spec["expected"]["module"], "web")
            self.assertIn("2.0", spec["prompt"])
        spec = evolution.project_task("Java", {"modules": {".": {"used": False, "versions": []}}})
        self.assertEqual(spec["expected"]["risk"], "依赖适用性")

    def test_control_requires_different_decision(self):
        request = dict(task="control")
        report = self.call("benchmark", request)
        answer = json.dumps(dict(module=".", versions=[], decision="approve", risk="无新增风险"))
        result = self.call("benchmark-run", dict(request, revision=report["revision"],
                                                baseline=self.good, treatment=answer))
        self.assertTrue(result["history"][0]["treatment"]["success"])
        self.assertFalse(result["history"][0]["baseline"]["success"])

    def test_sql_improvement(self):
        args = dict(task="buyers")
        args["revision"] = self.call("benchmark", args)["revision"]
        sql = ("SELECT buyer, SUM(cents) AS total_cents FROM orders "
               "WHERE tenant=:tenant AND status='paid' GROUP BY buyer ORDER BY total_cents DESC,buyer")
        report = self.call("benchmark-run", dict(args, baseline=sql, treatment=sql.replace("total_cents","cost")))
        state = self.call("evolve", dict(args, latest=report["history"][0]["id"]))
        self.assertIn("total_cents", state["drafts"]["Java"]["rules"][-1])
