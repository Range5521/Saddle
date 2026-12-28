import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from saddle.runtime import evaluate


class RuntimeTest(unittest.TestCase):
    def test_three_clients(self):
        with TemporaryDirectory() as tmp:
            a = Path(tmp).resolve()
            b = a / "nested"
            b.mkdir()
            flags = dict(guide=True, protect=True, feedback=True)
            item = dict(on=True, flags=flags, guide="A", protect=["locked"])
            projects = {str(a): [item], str(b): [dict(item, guide="B")]}
            for agent, tool, data in [
                ("claude", "Edit", dict(file_path="locked/x")),
                ("codebuddy", "Write", dict(file_path="locked/x")),
                ("codebuddy", "Edit", dict(path="locked/x")),
                ("codex", "apply_patch", dict(command="*** Add File: locked/x\n+x"))
            ]:
                def run(event, path=a):
                    return evaluate(projects, agent, dict(cwd=str(path), hook_event_name=event,
                                    tool_name=tool, tool_input=data)).get("hookSpecificOutput", {})
                self.assertEqual(run("SessionStart")["additionalContext"], "A")
                if agent=="codebuddy":
                    self.assertEqual(run("UserPromptSubmit")["additionalContext"], "A")
                self.assertEqual(run("SessionStart", b)["additionalContext"], "B")
                self.assertFalse(run("SessionStart", a.parent))
                self.assertEqual(run("PreToolUse")["permissionDecision"], "deny")
                flags["protect"] = False
                self.assertFalse(run("PreToolUse"))
                flags["protect"] = True
                item["on"] = False
                self.assertFalse(run("PreToolUse"))
                item["on"] = True
            self.assertEqual(list(a.rglob("*")), [b])
