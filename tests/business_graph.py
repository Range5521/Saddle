"""Explicitly run a trusted local xiaoman-clone graph in a temporary project, with synthetic dependencies."""
import importlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import ModuleType
from unittest.mock import Mock

from saddle.store import connect, run


def verify(project):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "demo"
        folder = root / "backend/engine"
        folder.mkdir(parents=True)
        for name in ("agents.py","graph.py","saddle_runtime.py","corpus.py","corpus_extra.py"):
            shutil.copyfile(project / "backend/engine" / name, folder / name)
        (folder / "__init__.py").write_text("")
        os.environ["SADDLE_HOME"] = tmp + "/store"
        sys.path.insert(0, str(folder.parent))
        for name in "syndrome rag memory store llm kg triage safety observe followup family".split():
            sys.modules["engine."+name] = ModuleType("engine."+name)
        sys.modules["engine.safety"].DISCLAIMER="test"
        graph = importlib.import_module("engine.graph")
        graph.memory.get_short = lambda _: []
        graph.memory.get_long = lambda _: {}
        graph.memory.recall = lambda _: {"summary":"test"}
        graph.memory.save_checkpoint = Mock()
        graph.memory.append_short = Mock()
        graph.syndrome.run_syndrome = lambda *_: dict(syndrome="test", normalized={"standard":[]},
            decision={"status":"test","main":None}, elements=[], constitution={"confidence":0.9})
        graph.kg.graphrag_search = lambda _: dict(seeds=[],triples=[],docs=[])
        graph.safety.check_question = lambda _: {}

        def call(intent="test"):
            graph.syndrome.classify_intent = lambda _: dict(code=intent, name="test", model="test", confidence=1.0, rag=False)
            return graph.prepare("synthetic")["state"]["agents"]

        db = connect()
        try:
            def op(action, value=None, key=""):
                return run(db, action, str(root), key, value)
            keys = list(op("scan")["business"])
            assert len(keys)==3
            original = call()
            assert len(original)==3
            assert not op("traces")["recent"]
            op("trace-enable", True)
            drafts = op("agent-draft", keys)["business"]
            assert call()==original
            batch = {key:node["draft"] for key,node in drafts.items()}
            plan = next(k for k in keys if k.endswith("#plan_agent"))
            batch[plan]["limit"] = 1
            op("agent-approve", batch)
            checked = call()
            assert "Saddle:" in checked["plan_agent"]
            for key in ("trend_agent","action_agent"):
                assert checked[key]==original[key]
            assert not call("chitchat")
            assert set(call("data_interpret"))=={"trend_agent","plan_agent"}
            op("agent-switch",dict(id=batch[plan]["id"],enabled=False),plan)
            assert call()==original
            report=op("traces")
            assert report["totals"]==dict(routes=5,calls=11,blocked=2,failed=0,empty=1,fallback=0,retries=0,tokens=0,costMicros=0),report["totals"]
            assert [n["key"].split("#")[-1] for n in report["recent"][1]["nodes"]]==["plan_agent","trend_agent"]
            assert report["recent"][0]["nodes"][0]["mode"]=="disabled"
            assert report["recent"][1]["nodes"][0]["status"]=="length"
            assert report["recent"][0]["nodes"][0]["status"]=="ok"
            assert report["recent"][3]["nodes"][0]["status"]=="length"
            assert "synthetic" not in str(report)
            draft=op("team-draft")["team"]["draft"]
            draft["maxCalls"]=2
            op("team-approve",draft)
            limited=call()
            assert "Saddle: team_calls" in limited["trend_agent"], limited
            for key in ("plan_agent","action_agent"):
                assert limited[key]==original[key]
            assert set(call("data_interpret"))=={"trend_agent","plan_agent"}
            op("team-switch",dict(id=draft["id"],enabled=False))
            assert call()==original
            print("Verified team call limit and disable")
            print("Verified 3 nodes, opt-in, scoped failure, 0/2/3 routes and live disable")
        finally:
            db.close()


if __name__=="__main__":
    verify(Path(sys.argv[1]).resolve())
