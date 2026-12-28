from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

from saddle import store
from saddle.scanner import report

REGISTRY = """
def node(state) -> str: return 'x'
AGENTS = [('p','Plan',node),('t','Trend',node)]
def choose(intent):
    if intent in ('read','followup'): return ['t','p']
    if intent == 'skip': return []
    return ['p']
"""

GRAPH = """
from . import agents as a
def prepare(state):
    route = a.choose(state)
    for code, title, fn in a.AGENTS:
        if code not in route: continue
        fn(state)
def run(state): return prepare(state)
"""

API = """
from fastapi import FastAPI as HTTP
from engine import graph
app = HTTP()
@app.post('/private_url')
async def stream():
    def gen(): return graph.run({})
    return gen()
@app.get('/health')
def health():
    def unused(): return graph.run({})
    return 'private_value'
raise RuntimeError('must never execute')
"""


class ArchitectureTest(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ,SADDLE_HOME=str(base/"db"),SADDLE_EXCLUDE="ignored"))
        self.root = base/"app"
        self.engine = self.root/"engine"
        self.engine.mkdir(parents=True)
        self.registry = self.engine/"agents.py"
        self.registry.write_text(REGISTRY)
        (self.engine/"graph.py").write_text(GRAPH)
        (self.root/"main.py").write_text(API)

    def scan(self):
        return report(self.root)["architecture"]

    def test_selection_and_execution(self):
        result = self.scan()
        self.assertEqual(len(result["entries"]),2)
        self.assertNotIn("private_",str(result))
        flow, = result["flows"]
        self.assertEqual([e["chain"] for e in flow["entries"]],[["stream","run","prepare"]])
        read,skip,default = flow["routes"]
        self.assertEqual(read["selected"],["t","p"])
        self.assertEqual(read["order"],["p","t"])
        self.assertEqual(skip["order"],[])
        self.assertEqual(default["cases"],[])

    def test_ambiguous_and_excluded(self):
        for folder in ("ignored","tests","alternate/engine"):
            path = self.root/folder
            path.mkdir(parents=True)
            (path/"graph.py").write_text(API if folder!="alternate/engine" else "def run(): pass")
        result = self.scan()
        self.assertEqual(len(result["entries"]),2)
        self.assertFalse(result["flows"][0]["entries"])

    def test_unknown_branches(self):
        for value in ("dynamic()", "['missing']", "['p', other]", "['p', 't'] if flag else []"):
            self.registry.write_text(REGISTRY.replace("['t','p']",value))
            self.assertFalse(self.scan()["flows"])

    def test_check_does_not_refresh(self):
        db = store.connect()
        self.addCleanup(db.close)
        def op(action):
            return store.run(db,action,str(self.root))
        first = op("scan")
        self.registry.write_text(REGISTRY.replace("'skip'","'bypass'"))
        self.assertIn("项目架构",op("check"))
        self.assertIn("项目架构",op("scan")["changed"])
        self.assertNotIn("项目架构",op("check"))
        self.assertIn("skip",str(first["architecture"]))
