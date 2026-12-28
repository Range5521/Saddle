import os, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from saddle.store import connect, run, snapshot


class StoreTest(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,SADDLE_HOME=tmp.name+"/data")
        env.start()
        self.addCleanup(env.stop)
        self.db=connect()
        self.addCleanup(self.db.close)
        self.path=Path(tmp.name).resolve()/"repo"
        self.path.mkdir()
        (self.path/"pom.xml").write_text("<project><properties><java.version>17</java.version></properties><dependencies><dependency><artifactId>spring-rabbit</artifactId></dependency></dependencies></project>")
        (self.path/"Cache.java").write_text("class Cache { RedisTemplate cache; }")
        self.op=lambda action,value=None: run(self.db,action,str(self.path),"Redis",value)

    def test_approval(self):
        facts=self.op("scan")["facts"]
        self.assertEqual(facts["Java"]["versions"],["17"])
        self.assertFalse(facts["RabbitMQ"]["used"])
        self.assertTrue(facts["Redis"]["used"])
        with patch("saddle.store.model",return_value=dict(guide="cache",protect=[])):
            item=self.op("generate")["drafts"]["Redis"]
        self.assertEqual(snapshot(self.db)[str(self.path)],[])
        with self.assertRaises(ValueError):
            self.op("approve",dict(item,command="bad"))
        self.op("approve",item)
        self.op("local")
        self.op("approve",dict(item,guide="new"))
        self.assertEqual(self.op("rollback")["active"]["Redis"]["guide"],"cache")
        self.assertFalse(self.op("toggle","on")["active"]["Redis"]["on"])

    def test_reuse_and_update(self):
        self.op("scan")
        self.op("publish","generic")
        item=self.op("local")["drafts"]["Redis"]
        self.assertEqual(item["guide"],"generic")
        self.op("approve",dict(item,guide="private"))
        self.op("publish","generic v2")
        state=self.op("local")
        self.assertEqual(state["drafts"]["Redis"]["guide"],"private")
        other=self.path.parent/"other"
        other.mkdir()
        self.assertEqual(run(self.db,"local",str(other),"Redis")["drafts"]["Redis"]["guide"],"generic v2")
        (self.path/"Cache.java").unlink()
        self.assertIn("Redis",self.op("check"))
        with self.assertRaises(ValueError):
            self.op("links",{"requires":["Redis"]})
        self.assertNotIn("links",self.op("show"))
