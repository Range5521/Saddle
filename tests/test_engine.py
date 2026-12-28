"""Synthetic mixed projects. No real model, home directory or external tools."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from saddle.store import connect, run, snapshot


class EngineTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,SADDLE_HOME=tmp.name+"/storage")
        env.start()
        self.addCleanup(env.stop)
        self.path=Path(tmp.name).resolve()/"src"
        self.path.mkdir()
        (self.path/"requirements.txt").write_text("fastapi==0.112\nredis==5.0\ndjango")
        (self.path/"app.py").write_text("from fastapi import FastAPI\napp=FastAPI()\nimport redis")
        (self.path/"test_db.py").write_text("import psycopg")
        self.db=connect()
        self.addCleanup(self.db.close)
        self.state=self.op("scan")

    def op(self,action,tech="FastAPI",value=None,**kwargs):
        return run(self.db,action,str(self.path),tech,value,**kwargs)

    def enable(self,tech):
        item=self.op("local",tech)["drafts"][tech]
        return self.op("approve",tech,item)

    def test_recommendations(self):
        plans=self.state["plans"]
        self.assertEqual(plans["Django"]["status"],"待确认")
        self.assertEqual(plans["PostgreSQL"]["status"],"仅测试")
        self.assertEqual(plans["FastAPI"]["status"],"推荐")
        self.assertIn("Redis",plans["FastAPI"]["peers"])
        self.assertNotIn("Django",plans["Python"]["peers"])
        self.assertFalse(self.op("local","Django")["drafts"]["Django"]["skills"])
        with patch("saddle.store.model",return_value={"unknown":"not present"}):
            with self.assertRaises(ValueError):
                self.op("recommend")
        with patch("saddle.store.model",return_value={"FastAPI":"check routes"}):
            self.assertEqual(self.op("recommend")["recommendations"]["FastAPI"],"check routes")

    def test_provenance_and_merge(self):
        self.op("publish",value="base")
        item=self.op("local")["drafts"]["FastAPI"]
        self.op("approve",value=dict(item,guide="custom"))
        self.op("publish",value="next")
        self.assertIn("FastAPI",self.op("show")["updates"])
        with patch("saddle.store.model",return_value=dict(guide="latest",rules=["changed"],skills=[],protect=[])) as mock:
            state=self.op("generate")
            self.assertIn("plan",mock.call_args.args[1])
        updated=state["drafts"]["FastAPI"]
        self.assertEqual(updated["guide"],"custom")
        self.assertEqual(updated["rules"],["changed"])
        self.assertEqual(state["conflicts"]["FastAPI"],["guide"])
        self.assertEqual(state["pending"]["FastAPI"]["template"],2)
        self.assertNotEqual(snapshot(self.db)[str(self.path)][0]["rules"],["changed"])
        self.assertFalse(self.op("approve",value=updated)["updates"])
        rolled=self.op("rollback")
        self.assertEqual(rolled["origins"]["FastAPI"]["template"],1)
        self.assertEqual(rolled["baseline"]["FastAPI"]["guide"],"base")

    def test_incremental_and_dismiss(self):
        self.enable("FastAPI")
        self.enable("Redis")
        path=self.path/"requirements.txt"
        path.write_text("fastapi==0.115\nredis==5.0\ndjango")
        self.assertEqual(list(self.op("scan")["updates"]),["FastAPI"])
        self.op("local")
        self.op("reject")
        self.assertFalse(self.op("scan")["updates"])
        path.write_text("fastapi==0.116\nredis==5.0\ndjango")
        self.assertIn("FastAPI",self.op("scan")["updates"])

    def test_relations(self):
        self.enable("Python")
        self.enable("FastAPI")
        self.op("links",value={"requires":["Python"]})
        with self.assertRaises(ValueError):
            self.op("toggle","Python","on")
        with self.assertRaises(ValueError):
            self.op("links","Python",{"requires":["FastAPI"]})
        self.assertTrue(self.op("show")["active"]["Python"]["on"])
        self.op("links",value={"conflicts":["Redis"]})
        draft=self.op("local","Redis")
        self.assertIn("冲突 Redis",draft["quality"]["Redis"]["warnings"])
        with self.assertRaises(ValueError):
            self.op("approve","Redis",draft["drafts"]["Redis"])
        self.assertIn("Redis",self.op("show")["drafts"])

    def test_stale_review(self):
        self.enable("FastAPI")
        a=self.op("edit")
        self.op("local")
        with self.assertRaises(ValueError):
            self.op("approve",value=a["drafts"]["FastAPI"],review=a["reviewIds"]["FastAPI"])
        self.op("toggle",value="on")
        with self.assertRaises(ValueError):
            self.op("approve",value=a["drafts"]["FastAPI"])
        self.assertFalse(self.op("show")["active"]["FastAPI"]["on"])

    def test_review_warnings(self):
        item=self.op("local")["drafts"]["FastAPI"]
        item["rules"]=["x"*200]*7
        item["protect"]=["."]
        item["flags"]["protect"]=True
        item["guide"]="y"*3000
        result=self.op("assess",value=item)
        self.assertEqual(result["characters"],3201)
        self.assertGreaterEqual(len(result["warnings"]),2)
        item["rules"]=["a"*300,"b"*300]
        self.assertGreater(self.op("assess",value=item)["characters"],3500)
