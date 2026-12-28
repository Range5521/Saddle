"""Absolute path hook entry; works even when cwd is a different project."""
from pathlib import Path
import os
import json
import base64
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from saddle.__main__ import main
    agent = "codebuddy"
    if len(sys.argv) == 3:
        agent = sys.argv[1]
        if agent not in ("claude","codex","codebuddy"):
            raise SystemExit("Unknown adapter")
        os.environ["SADDLE_HOME"] = base64.urlsafe_b64decode(sys.argv[2]).decode("utf8")
        # Clients may still call a cached command after disable/uninstall.
        from saddle.adapters import managed_enabled
        if not managed_enabled(agent):
            event=json.loads(sys.stdin.buffer.read())
            if event.get("hook_event_name")!="UserPromptSubmit":
                print("{}")
            raise SystemExit(0)
    sys.argv[1:] = ["hook", agent]
    main()
