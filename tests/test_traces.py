import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from saddle import store
from saddle.agent_runtime import Trace, invoke, AgentContractError


class TraceTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, SADDLE_HOME=str(base/"db")))
        self.root = base/"app"
        self.root.mkdir()
        self.file = self.root/"agents.py"
        self.file.write_text("def node(state)->str: return state.get('data', {})['text']\n"
                             "AGENTS=[('node','Test',node)]")
        self.db = store.connect()
        self.addCleanup(self.db.close)
        self.key = "agents.py#node"
        self.op("scan")
        draft = self.op("agent-draft",[self.key])["business"][self.key]["draft"]
        self.op("agent-approve",{self.key:draft})

    def op(self, action="traces", value=None):
        return store.run(self.db, action, str(self.root), value=value)

    def test_off_and_stale(self):
        self.assertFalse(self.op()["enabled"])
        self.op("tracking", True)
        Trace(self.root).finish()
        self.assertFalse(self.op()["recent"])
        self.op("trace-enable", True)
        old = Trace(self.root)
        self.op("trace-clear", True)
        old.finish()
        newer = Trace(self.root)
        self.op("trace-enable", False)
        self.op("trace-enable", True)
        newer.finish()
        self.assertFalse(self.op()["recent"])
        self.assertTrue(self.op("observations")["enabled"])

    def test_classification_and_minimization(self):
        self.op("trace-enable", True)
        t = Trace(self.root)
        def node(state):
            return state["data"]["text"]
        for data in [None, {"text":None}, {"text":" "}]:
            with self.assertRaises(AgentContractError):
                invoke(self.root,self.file,"node",node,{"data":data},t)
        secret = "not-for-telemetry"
        with self.assertRaisesRegex(RuntimeError,secret):
            def node(state):
                raise RuntimeError(secret)
            invoke(self.root,self.file,"node",node,{"question":secret},t)
        t.finish()
        t.finish()
        report = self.op()
        self.assertEqual(report["totals"],dict(routes=1,calls=4,blocked=3,failed=1,empty=0,fallback=0,retries=0,tokens=0,costMicros=0))
        self.assertEqual([n["status"] for n in report["recent"][0]["nodes"]],
                         ["input","type","empty","exception"])
        self.assertNotIn(secret,str(report))
        self.assertNotIn(secret,str(self.db.execute("SELECT * FROM agent_traces").fetchall()))
        self.op("trace-enable",False)
        self.assertEqual(self.op()["totals"]["routes"],1)
        self.assertFalse(self.op("trace-clear",True)["recent"])

    def test_retention_and_write_failure(self):
        self.op("trace-enable",True)
        for _ in range(2):
            Trace(self.root).finish()
        self.db.execute("UPDATE agent_traces SET created=0")
        self.assertFalse(self.op()["recent"])
        t = Trace(self.root)
        self.db.execute("DROP TABLE agent_traces")
        t.finish()

    def test_isolated_projects(self):
        self.op("trace-enable",True)
        other = self.root/"other"
        other.mkdir()
        store.run(self.db,"scan",str(other))
        Trace(other).finish()
        Trace(self.root).finish()
        self.assertEqual(self.op()["totals"]["empty"],1)
        self.assertFalse(store.run(self.db,"traces",str(other))["recent"])
