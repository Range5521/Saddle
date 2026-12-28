"""Boundary of the dashboard summary and the production UI bundle."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from saddle.__main__ import overview
from saddle.store import connect, run


class ConsoleTests(unittest.TestCase):
    def test_counts_and_redaction(self):
        with TemporaryDirectory() as folder, patch.dict(
            os.environ, SADDLE_HOME=folder+"/state",
            SADDLE_API_URL="https://user:private@localhost:8000/models?key=private",
            SADDLE_API_KEY="private",
        ):
            db=connect()
            try:
                root=Path(folder).resolve()/"demo"
                root.mkdir()
                path=str(root)
                self.assertEqual(overview(db)["projects"],[])
                draft=run(db,"local",path,"Java")["drafts"]["Java"]
                draft["guide"]="private"
                run(db,"approve",path,"Java",draft)
                run(db,"local",path,"React")
                data=overview(db)
                self.assertEqual(data["provider"],"localhost")
                self.assertNotIn("private",json.dumps(data))
                self.assertEqual(data["projects"][0]["drafts"],["React"])
                self.assertEqual(data["projects"][0]["active"],1)
                run(db,"toggle",path,"Java","on")
                self.assertEqual(overview(db)["projects"][0]["active"],0)
                self.assertEqual(run(db,"canonical",path),path)
                root.rmdir()
                self.assertFalse(overview(db)["projects"][0]["available"])
            finally:
                db.close()

    def test_release_assets(self):
        public=Path(__file__).resolve().parents[1]/"saddle"/"static"
        index=(public/"index.html").read_text("utf8")
        for name in ("app.css","app.js","logo.svg"):
            self.assertIn("/"+name,index)
            self.assertGreater((public/name).stat().st_size,0)
