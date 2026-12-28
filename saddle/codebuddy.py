"""Generate a standalone settings fragment. Never modify user settings."""
import os
import base64
import json
from pathlib import Path
import shlex
import sys


def settings(agent="codebuddy", data_dir=None):
    paths = [Path(sys.executable), Path(__file__).with_name("entry.py").resolve()]
    def quoted(p):
        if os.name != "nt":
            return shlex.quote(str(p))
        if any(c in str(p) for c in '"%!$`\r\n'):
            raise ValueError("Unsupported shell characters in installation path")
        return '"' + p.as_posix() + '"'

    command = " ".join(map(quoted, paths))
    if data_dir is not None:
        if agent not in {"codebuddy", "claude", "codex"}:
            raise ValueError("未知适配器")
        location=base64.urlsafe_b64encode(str(data_dir).encode("utf8")).decode("ascii")
        command += " " + agent + " " + location
    prompt = "UserPromptSubmit" if agent=="codebuddy" else "SessionStart"
    tools = "apply_patch" if agent=="codex" else "Write|Edit|MultiEdit"
    return {"hooks": {
        event: [{"matcher": matcher, "hooks": [
            {"type": "command", "command": command, "timeout": 10}]}]
        for event, matcher in ((prompt, ".*"), ("PreToolUse", tools), ("PostToolUse", tools))
    }}


def export_plugin(destination):
    """Generate an installation-specific plugin without touching existing files."""
    dest = Path(destination).expanduser().resolve()
    manifest = {
        "name": "saddle",
        "version": "0.1.0",
        "description": "Saddle local project guidance, write checks and feedback",
    }
    files = {".codebuddy-plugin/plugin.json": manifest, "hooks/hooks.json": settings()}
    dest.mkdir(parents=True, exist_ok=False)
    for relative, data in files.items():
        path = dest / relative
        path.parent.mkdir()
        path.write_text(json.dumps(data, indent=2), encoding="utf8")
    return dest
