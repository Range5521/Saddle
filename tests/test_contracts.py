import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from saddle import store
from saddle.agent_runtime import invoke, Trace, AgentContractError, guarded_tool


class Contracts(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ,SADDLE_HOME=str(base/"db")))
        self.root = base/"app"
        self.root.mkdir()
        self.file = self.root/"agents.py"
        self.file.write_text("def node(state)->str: return 'ok'\nAGENTS=[('a','A',node),('b','B',node)]")
        self.db = store.connect()
        self.addCleanup(self.db.close)
        self.a,self.b = self.op("scan")["business"]
        self.op("trace-enable",True)
        draft = self.op("agent-draft",[self.a,self.b])["business"]
        self.batch = {k:v["draft"] for k,v in draft.items()}

    def op(self,action,value=None,key=""):
        return store.run(self.db,action,str(self.root),key,value)

    def approve(self,**opts):
        self.batch[self.a].update(opts)
        return self.op("agent-approve",self.batch)

    def call(self,fn,state=None,code="a",trace=None):
        def node(data):
            return fn(data)
        return invoke(self.root,self.file,code,node,{} if state is None else state,trace)

    def test_fields_commit_only_on_success(self):
        self.approve(required=["in"],read=["in"],write=["out"])
        state={"secret":"private","in":[]}
        def fn(data):
            self.assertNotIn("secret",data)
            data["in"].append(1)
            data.update(out=123,other="private")
            return "ok"
        self.call(fn,state)
        self.assertEqual(state,{"secret":"private","in":[],"out":123})
        with self.assertRaises(AgentContractError):
            self.call(lambda d:d.update(out=99),state)
        self.assertEqual(state["out"],123)
        with self.assertRaises(AgentContractError):
            self.call(fn)

    def test_predecessor_and_cycle(self):
        self.batch[self.b]["after"]=[self.a]
        with self.assertRaises(ValueError):
            self.approve(after=[self.b])
        self.approve(after=[])
        self.op("trace-enable",False)
        trace = Trace(self.root)
        with self.assertRaises(AgentContractError):
            self.call(lambda d:"b",code="b",trace=trace)
        self.call(lambda d:"a",trace=trace)
        self.assertEqual(self.call(lambda d:"b",code="b",trace=trace),"b")
        with self.assertRaises(AgentContractError):
            self.call(lambda d:"b",code="b",trace=Trace(self.root))

    def test_retry_budget_cumulative(self):
        self.approve(tools=["search"],tokens=10,costMicros=20,idempotent=True,retries=1,fallback="fallback")
        calls = []
        def fn(data):
            guarded_tool("search",lambda:calls.append(1),tokens=6,cost_micros=8)
            raise RuntimeError()
        t=Trace(self.root)
        with self.assertRaisesRegex(AgentContractError,"tokens"):
            self.call(fn,trace=t)
        t.finish()
        self.assertEqual(calls,[1])
        totals=self.op("traces")["totals"]
        self.assertEqual((totals["tokens"],totals["retries"],totals["blocked"]),(6,1,1))

    def test_tools_and_cost(self):
        self.approve(tools=["lookup"],costMicros=25)
        for name,amount in [("other",0),("lookup",26),("lookup",None)]:
            with self.assertRaises(AgentContractError):
                self.call(lambda d:guarded_tool(name,lambda:"oops",cost_micros=amount))
        self.assertEqual(self.call(lambda d:guarded_tool("lookup",lambda:"ok",cost_micros=25)),"ok")

    def test_late_result_discarded(self):
        self.approve(timeoutMs=1,write=["out"],fallback="ignored")
        state={}
        def fn(d):
            d["out"]=True
            return "late"
        with patch("saddle.agent_runtime.time.perf_counter_ns",side_effect=[0,0,0,2000000]):
            with self.assertRaisesRegex(AgentContractError,"timeout"):
                self.call(fn,state)
        self.assertEqual(state,{})

    def test_fallback_and_validation(self):
        with self.assertRaises(ValueError):
            self.approve(retries=1)
        self.approve(idempotent=True,fallback="offline")
        t=Trace(self.root)
        self.assertEqual(self.call(lambda d:1/0,trace=t),"offline")
        self.assertNotIn(self.a,t.completed)
        t.finish()
        self.assertEqual(self.op("traces")["totals"]["fallback"],1)

    def test_legacy_upgrade_and_rejection(self):
        import json
        old=dict(id="old",enabled=True,limit=3,objects=[],nonempty=True,isolate=False)
        raw=json.loads(self.db.execute("SELECT body FROM projects").fetchone()[0])
        raw["business"][self.a].update(draft=None,approved=old)
        with self.db:
            self.db.execute("UPDATE projects SET body=?", (json.dumps(raw),))
        value={}
        self.call(lambda d:d.update(legacy=True) or "ok",value)
        self.assertTrue(value["legacy"])
        s=self.op("agent-upgrade","old",self.a)
        self.assertEqual(s["business"][self.a]["approved"],old)
        draft=s["business"][self.a]["draft"]
        self.assertEqual(draft["schema"],2)
        self.assertTrue(draft["isolate"])
        self.assertEqual(draft["limit"],3)
        self.op("agent-reject",{self.a:draft})
        self.assertEqual(self.op("show")["business"][self.a]["approved"],old)

    def test_edit_keeps_live(self):
        s=self.approve(limit=4)
        new=self.op("agent-upgrade",s["business"][self.a]["approved"]["id"],self.a)
        policy=new["business"][self.a]["draft"]
        with self.assertRaises(AgentContractError):
            self.call(lambda d:"12345")
        self.op("agent-approve",{self.a:dict(policy,limit=6)})
        self.assertEqual(self.call(lambda d:"12345"),"12345")
