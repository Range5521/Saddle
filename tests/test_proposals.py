import json
import time
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from saddle import store
from tests.test_architecture import GRAPH,REGISTRY


class ProposalTest(unittest.TestCase):
    def setUp(self):
        base=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ,SADDLE_HOME=str(base/"db")))
        self.root=base/"secret-dir"
        self.root.mkdir()
        self.file=self.root/"agents.py"
        self.file.write_text(REGISTRY.replace("return 'x'","return state.get('query','private-text')"))
        (self.root/"graph.py").write_text(GRAPH)
        self.db=store.connect()
        self.addCleanup(self.db.close)
        self.key="agents.py#t"
        self.op("scan")
        self.mock=self.enterContext(patch("saddle.store.model"))
        self.mock.return_value=dict(role="Trend",why="reads query",after=["p"],required=["query"],limit=250,timeoutMs=300)

    def op(self,action,value=None):
        return store.run(self.db,action,str(self.root),self.key,value)

    def preview(self,history=False):
        return self.op("agent-evidence",dict(history=history))

    def generate(self,history=False):
        return self.op("agent-generate",dict(history=history,review=self.preview(history)["review"]))["business"][self.key]

    def test_evidence_and_review(self):
        facts=self.preview()["facts"]
        self.mock.assert_not_called()
        self.assertEqual(facts["allowedAfter"],["p"])
        self.assertEqual(facts["allowedRequired"],["query"])
        self.assertNotIn("secret-dir",str(facts))
        self.assertNotIn("agents.py",str(facts))
        self.assertNotIn("private-text",str(facts))
        node=self.generate()
        self.assertEqual(self.mock.call_args.args[1],facts)
        self.assertIsNone(node["approved"])
        self.assertEqual(node["draft"]["after"],["agents.py#p"])
        self.assertEqual(node["draft"]["write"],[])
        self.assertEqual(self.op("scan")["business"][self.key]["proposal"]["why"],"reads query")
        result=self.op("agent-reject",{self.key:node["draft"]})
        self.assertNotIn("proposal",result["business"][self.key])

    def test_history_opt_in(self):
        sample=dict(key=self.key,mode="enabled",elapsed=3500,status="exception",raw="hidden-secret")
        with self.db:
            self.db.execute("INSERT INTO agent_traces(root,created,elapsed,nodes) VALUES(?,?,?,?)",
                            (str(self.root),int(time.time()),3500,json.dumps([sample])))
        self.assertIsNone(self.preview()["facts"]["history"])
        facts=self.preview(True)["facts"]
        self.assertEqual(facts["history"]["failed"],1)
        self.assertEqual(facts["history"]["meanMs"],3.5)
        self.assertNotIn("hidden-secret",str(facts))
        self.assertTrue(self.generate(True)["proposal"]["usedHistory"])

    def test_stale(self):
        review=self.preview()["review"]
        with self.assertRaises(ValueError):
            self.op("agent-generate",dict(history=True,review=review))
        self.file.write_text(self.file.read_text()+"\n# more\ndef x_agent(s): return s\n")
        with self.assertRaises(ValueError):
            self.op("agent-generate",dict(history=False,review=review))
        self.mock.assert_not_called()

    def test_bad_outputs(self):
        source=self.mock.return_value
        for patch_value in (dict(write=["private"]),dict(retries=1),dict(limit=True),dict(timeoutMs=-5),
                            dict(after=["t"]),dict(required=["unknown"]),dict(why=" "),dict(after=["p","p"])):
            self.mock.return_value={**source,**patch_value}
            with self.assertRaises(ValueError):
                self.generate()
        self.assertFalse(self.op("show")["business"][self.key]["draft"])

    def test_existing_caps(self):
        draft=self.op("agent-draft",[self.key])["business"][self.key]["draft"]
        draft.update(limit=100,write=["query"],tools=[])
        old=self.op("agent-approve",{self.key:draft})["business"][self.key]["approved"]
        with self.assertRaises(ValueError):
            self.generate()
        self.mock.return_value["limit"]=80
        node=self.generate()
        self.assertEqual(node["approved"],old)
        self.assertEqual(node["draft"]["tools"],[])
        self.assertEqual(node["draft"]["write"],["query"])
        with self.assertRaises(ValueError):
            self.preview()

    def test_hidden(self):
        draft=self.op("team-draft")["team"]["draft"]
        draft["hidden"]=["query"]
        self.op("team-approve",draft)
        self.assertEqual(self.preview()["facts"]["allowedRequired"],[])
        with self.assertRaises(ValueError):
            self.generate()
