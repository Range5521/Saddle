from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

from saddle import store
from saddle.agent_runtime import Trace,invoke,guarded_tool,AgentContractError


class TeamTest(unittest.TestCase):
    def setUp(self):
        base=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ,SADDLE_HOME=str(base/"db")))
        self.root=base/"demo"
        self.root.mkdir()
        self.file=self.root/"agents.py"
        self.file.write_text("def node(state)->str: return 'result'\nAGENTS=[('a','A',node),('b','B',node)]")
        self.db=store.connect()
        self.addCleanup(self.db.close)
        self.a,self.b=self.op("scan")["business"]
        self.draft=self.op("team-draft")["team"]["draft"]

    def op(self,action,value=None):
        return store.run(self.db,action,str(self.root),value=value)

    def run_node(self,t,code="a",op=lambda d:"ok",state=None):
        def node(state):
            return op(state)
        return invoke(self.root,self.file,code,node,{} if state is None else state,t)

    def approve(self,**options):
        return self.op("team-approve",dict(self.draft,**options))["team"]["active"]

    def individual(self,**options):
        item=self.op("agent-draft",[self.a])["business"][self.a]["draft"]
        self.op("agent-approve",{self.a:dict(item,**options)})

    def test_snapshot_without_capture(self):
        before=Trace(self.root)
        policy=self.approve()
        t=Trace(self.root)
        self.op("team-switch",dict(id=policy["id"],enabled=False))
        for trace in (before,Trace(self.root)):
            self.run_node(trace)
            self.run_node(trace)
        self.run_node(t)
        with self.assertRaisesRegex(AgentContractError,"team_repeat"):
            self.run_node(t)
        self.assertFalse(t.token)
        self.assertFalse(self.op("traces")["recent"])

    def test_order_and_filtered_state(self):
        self.individual(write=["out","secret"])
        self.draft["after"][self.b]=[self.a]
        self.approve(hidden=["secret"],writable=["out"],restrictResults=True)
        state={"secret":123,"agents":{"fake":"noise"}}
        with self.assertRaisesRegex(AgentContractError,"team_order"):
            self.run_node(Trace(self.root),"b")
        def mutate(d):
            self.assertNotIn("secret",d)
            self.assertEqual(d["agents"],{})
            d.update(out="shared",secret=None)
            return "success"
        t=Trace(self.root)
        self.run_node(t,"a",mutate,state)
        self.assertEqual(state["out"],"shared")
        self.assertEqual(state["secret"],123)
        self.assertEqual(self.run_node(t,"b",lambda d:str(d["agents"]),state),"{'a': 'success'}")
        self.assertEqual(state["agents"],{"fake":"noise"})

    def test_cycle_and_collision(self):
        self.individual(after=[self.b],required=["in"])
        with self.assertRaisesRegex(ValueError,"隐藏"):
            self.approve(hidden=["in"])
        self.draft["after"][self.b]=[self.a]
        with self.assertRaisesRegex(ValueError,"循环"):
            self.approve()
        self.assertNotIn("active",self.op("show")["team"])

    def test_budgets_and_privacy(self):
        self.op("trace-enable",True)
        self.approve(tokens=10,costMicros=20)
        for label,tokens,cost in [("tokens",5,1),("costMicros",1,15)]:
            trace=Trace(self.root)
            self.run_node(trace,op=lambda d:guarded_tool("lookup",lambda:"private",tokens=6,cost_micros=7))
            with self.assertRaisesRegex(AgentContractError,"team_"+label):
                self.run_node(trace,"b",lambda d:guarded_tool("lookup",lambda:"ok",tokens=tokens,cost_micros=cost))
            trace.finish()
        report=self.op("traces")
        self.assertEqual(report["totals"]["blocked"],2)
        self.assertNotIn("private",str(report))

    def test_calls_and_failure(self):
        self.individual(idempotent=True,retries=1)
        self.approve(maxCalls=1,stopOnFailure=True)
        trace=Trace(self.root)
        with self.assertRaisesRegex(AgentContractError,"team_calls"):
            self.run_node(trace,op=lambda d:1/0)
        with self.assertRaisesRegex(AgentContractError,"team_stop"):
            self.run_node(trace,"b")

    def test_rollback_and_stale(self):
        first=self.approve(maxCalls=5)
        self.draft=self.op("team-draft")["team"]["draft"]
        second=self.approve(maxCalls=2)
        with self.assertRaises(ValueError):
            self.op("team-switch",dict(id=first["id"],enabled=False))
        restored=self.op("team-rollback",second)["team"]["active"]
        self.assertEqual(restored["maxCalls"],5)
        self.file.write_text(self.file.read_text().replace("result","changed"))
        self.assertFalse(self.op("scan")["team"]["active"]["enabled"])

    def test_deadline_and_recursion(self):
        self.approve(maxPerNode=0,timeoutMs=1000)
        trace=Trace(self.root)
        with self.assertRaisesRegex(AgentContractError,"team_repeat"):
            self.run_node(trace,op=lambda d:self.run_node(trace))
        trace.started-=2000000000
        with self.assertRaisesRegex(AgentContractError,"team_timeout"):
            self.run_node(trace,"b")
