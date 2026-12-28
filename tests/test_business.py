import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from saddle.agent_runtime import invoke, AgentContractError
from saddle.store import connect, run


SOURCE = """def node(state: dict) -> str:
    return state.get("data", {}).get("text", "")
AGENTS = [("node","Demo",node)]
raise RuntimeError("scanner must never import me")
"""


class Business(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ,SADDLE_HOME=str(tmp/"store")))
        self.root = tmp/"demo"
        self.root.mkdir()
        self.file = self.root/"agents.py"
        self.file.write_text(SOURCE)
        self.key = "agents.py#node"
        self.db = connect()
        self.addCleanup(self.db.close)
        self.call("scan")

    def call(self, action, value=None, tech=""):
        return run(self.db,action,str(self.root),tech,value)

    def test_opt_in_and_isolation(self):
        calls = []
        def node(state):
            calls.append(1)
            state["data"]["changed"]=True
            return state["data"]["text"]
        def execute(s):
            return invoke(self.root,self.file,"node",node,s)
        item = self.call("agent-draft",[self.key])["business"][self.key]
        self.assertEqual(item["objects"],["data"])
        self.assertEqual(execute({"data":{"text":""}}),"")
        policy = item["draft"]
        self.call("agent-approve",{self.key:policy})
        state = {"data":{"text":"ok"}}
        self.assertEqual(execute(state),"ok")
        self.assertNotIn("changed",state["data"])
        with self.assertRaises(AgentContractError):
            execute({"data":None})
        with self.assertRaises(AgentContractError):
            execute({"data":{"text":" "}})
        self.assertEqual(len(calls),3)
        self.call("agent-switch",dict(id=policy["id"],enabled=False),self.key)
        execute(state)
        self.assertTrue(state["data"]["changed"])
        self.call("agent-remove",policy,self.key)
        self.assertIsNone(self.call("show")["business"][self.key]["approved"])

    def test_stale_and_repeated(self):
        draft = self.call("agent-draft",[self.key])["business"][self.key]["draft"]
        with self.assertRaises(ValueError):
            self.call("agent-draft",[self.key])
        with self.assertRaises(ValueError):
            self.call("agent-approve",{self.key:dict(draft,limit=-1)})
        self.file.write_text(SOURCE.replace("data","other"))
        with self.assertRaises(ValueError):
            self.call("agent-approve",{self.key:draft})
        self.assertIsNone(self.call("scan")["business"][self.key]["draft"])

    def test_duplicate_test_and_batch(self):
        (self.root/"test_nodes.py").write_text(SOURCE)
        self.file.write_text(SOURCE.replace("node)]","node), ('node','2',node)]"))
        s = self.call("scan")
        self.assertFalse(s["business"])
        self.assertTrue(s["warnings"])
        s = self.call("local-batch",["Python"])
        self.assertIn("Python",s["drafts"])
        with self.assertRaises(ValueError):
            self.call("local-batch",["Python"])
