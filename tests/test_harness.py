import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os

from saddle.harness import draft, normalize, apply_proposal
from saddle.runtime import evaluate
from saddle.store import connect, run, snapshot


class DefinitionTest(unittest.TestCase):
    def test_legacy_upgrade_and_rollback(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ,SADDLE_HOME=tmp+"/data"):
            root=Path(tmp).resolve()/"repo"
            root.mkdir()
            db=connect()
            try:
                old=dict(guide="old",protect=["locked"],on=True,
                         flags=dict(guide=True,protect=True,feedback=False))
                state=dict(active={"Java":old},drafts={},history={"Java":[dict(old,guide="older")]},facts={})
                with db:
                    db.execute("INSERT INTO projects VALUES(?,?)",(str(root),json.dumps(state)))
                item=snapshot(db)[str(root)][0]
                self.assertEqual(item["schema"],1)
                self.assertFalse(item["flags"]["rules"])
                self.assertTrue(item["flags"]["protect"])
                self.assertEqual(json.loads(db.execute("SELECT body FROM projects").fetchone()[0]),state)
                result=run(db,"rollback",str(root),"Java")
                self.assertEqual(result["active"]["Java"]["guide"],"older")
            finally:
                db.close()

    def test_reject_executable_fields_and_bad_versions(self):
        item=draft("Redis")
        skill=dict(name="check",keywords=["cache"],steps=["inspect"])
        for update in (dict(schema=True),dict(schema=2),dict(command="bad"),
                       dict(skills=[dict(skill,command="bad")]),dict(skills=[skill,skill]),
                       dict(skills=[dict(skill,keywords=[""])]),dict(protect=["../outside"])):
            with self.assertRaises(ValueError):
                normalize({**item,**update})
        with self.assertRaises(ValueError):
            apply_proposal(item,dict(guide="x",protect=[],flags=item["flags"]))

    def test_procedures(self):
        item=apply_proposal(draft("Redis"),dict(guide="Guide",rules=["Rule"],protect=[],
                            skills=[dict(name="Review",keywords=["Redis"],steps=["Check TTL"])]))
        root=str(Path.cwd())
        def notes(prompt):
            output=evaluate({root:[item]},"codebuddy",dict(cwd=root,hook_event_name="UserPromptSubmit",prompt=prompt))
            return output.get("hookSpecificOutput",{}).get("additionalContext","")
        self.assertEqual(notes("other"),"Rule\nGuide")
        self.assertIn("Check TTL",notes("REDIS"))
        item["flags"]["skills"]=False
        self.assertNotIn("Check TTL",notes("Redis"))
        item["on"]=False
        self.assertFalse(notes("Redis"))
