import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from saddle import store
from tests.test_architecture import GRAPH, REGISTRY


class IntegrationTest(unittest.TestCase):
    def setUp(self):
        base=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ,SADDLE_HOME=str(base/"db")))
        self.root=base/"project"
        self.engine=self.root/"engine"
        self.engine.mkdir(parents=True)
        self.graph=self.engine/"graph.py"
        self.registry=self.engine/"agents.py"
        self.sdk=self.engine/"saddle_runtime.py"
        self.graph.write_bytes(b"\xef\xbb\xbf"+GRAPH.replace("fn(state)","state['结果'] = fn(state)").replace("\n","\r\n").encode())
        self.registry.write_text(REGISTRY)
        self.db=store.connect()
        self.addCleanup(self.db.close)
        self.op("scan")

    def op(self, action, value=None):
        return store.run(self.db,action,str(self.root),value=value)

    def preview(self):
        return self.op("integration-preview")

    def test_preview_apply_trace_undo(self):
        original=self.graph.read_bytes()
        review=self.preview()
        self.assertIn("invoke_agent",review["diff"])
        self.assertFalse(self.sdk.exists())
        self.op("integration-install",review["review"])
        self.assertTrue(self.op("show")["integrationManaged"])
        self.assertTrue(self.graph.read_bytes().startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n",self.graph.read_bytes().replace(b"\r\n",b""))
        self.op("trace-enable", True)
        subprocess.run([sys.executable,"-B","-c",
                        "from engine.graph import run; s={}; run(s); assert list(s.values())==['x']"],
                       cwd=self.root,check=True)
        self.assertEqual(self.op("traces")["totals"]["calls"],1)
        with self.assertRaises(ValueError):
            self.op("integration-install",review["review"])
        self.op("integration-undo",self.preview()["review"])
        self.assertEqual(original,self.graph.read_bytes())
        self.assertFalse(self.sdk.exists())
        self.assertFalse(self.op("show").get("integrationManaged"))

    def test_dict_and_candidates(self):
        self.registry.write_text(REGISTRY.replace("[('p','Plan',node),('t','Trend',node)]","{'p':node,'t':node}")+
             "\nasync def help_agent(state):\n    state['answer']=state.get('query')\n")
        self.graph.write_text(GRAPH.replace("code, title, fn in a.AGENTS","code, fn in a.AGENTS.items()"))
        data=self.op("scan")
        self.assertEqual(len(data["business"]),2)
        profile=next(p for p in data["architecture"]["profiles"] if not p["registered"])
        self.assertEqual((profile["reads"],profile["writes"]),(["query"],["answer"]))
        self.op("integration-install",self.preview()["review"])
        self.assertEqual(len(self.op("scan")["architecture"]["flows"]),1)
        self.op("integration-undo",self.preview()["review"])

    def test_stale_and_existing(self):
        review=self.preview()
        self.graph.write_bytes(self.graph.read_bytes()+b"\r\n# local edit")
        with self.assertRaises(ValueError):
            self.op("integration-install",review["review"])
        self.sdk.write_text("manual")
        with self.assertRaises(ValueError):
            self.preview()
        self.assertEqual(self.sdk.read_text(),"manual")

    def test_partial_registry(self):
        self.registry.write_text(REGISTRY.replace("('t','Trend',node)]","('t','Trend',node),external]"))
        self.op("scan")
        with self.assertRaisesRegex(ValueError,"未知或重复"):
            self.preview()

    def test_preserve_edits(self):
        self.op("integration-install",self.preview()["review"])
        undo=self.preview()
        self.graph.write_bytes(self.graph.read_bytes()+b"\r\n# local edit")
        with self.assertRaises(ValueError):
            self.op("integration-undo",undo["review"])
        self.assertIn(b"local edit",self.graph.read_bytes())
        self.assertTrue(self.sdk.exists())

    def test_install_failure(self):
        original=self.graph.read_bytes()
        review=self.preview()
        with patch("saddle.integration.os.replace",side_effect=OSError("locked")):
            with self.assertRaises(OSError):
                self.op("integration-install",review["review"])
        self.assertEqual(original,self.graph.read_bytes())
        self.assertFalse(self.sdk.exists())
        self.assertEqual(self.preview()["mode"],"install")

    def test_recovery_after_interruption(self):
        original=self.graph.read_bytes()
        self.op("integration-install",self.preview()["review"])
        self.graph.write_bytes(original)
        self.op("integration-undo",self.preview()["review"])
        self.assertFalse(self.sdk.exists())
        self.assertEqual(self.graph.read_bytes(),original)
