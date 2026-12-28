"""Read-only runtime. One snapshot per invocation."""
from pathlib import Path
import re
from .harness import guidance_parts, normalize


def route(projects, cwd):
    if not cwd or not Path(cwd).is_absolute():
        return None
    here = Path(cwd).resolve(strict=True)
    return max((root for root in projects if here.is_relative_to(Path(root))),
               key=len, default=None)


def evaluate(projects, agent, event, trace=None):
    root = route(projects, event.get("cwd"))
    if not root:
        return {}
    name = event.get("hook_event_name")
    tool = event.get("tool_name")
    data = event.get("tool_input") or {}
    targets = []
    if agent in ("claude","codebuddy") and tool in ("Write", "Edit", "MultiEdit"):
        target = data.get("file_path")
        if agent == "codebuddy":
            target = target or data.get("path")
        if target:
            targets = [target]
    elif agent == "codex" and tool == "apply_patch":
        targets = re.findall(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$",
                             data.get("command", ""), re.M)
    paths = [(Path(event["cwd"]) / p.strip()).resolve() for p in targets]
    output = {"hookEventName": name}
    notes, procedures = {}, {}
    def mark(index, part, status):
        if trace is not None:
            trace.append((index, part, status))

    for index, raw in enumerate(projects[root]):
        item = normalize(raw)
        if not item["on"]:
            continue
        flags = item["flags"]
        if name == "SessionStart" or (agent == "codebuddy" and name == "UserPromptSubmit"):
            common, selected = guidance_parts(item, event.get("prompt") if name=="UserPromptSubmit" else None)
            for dest, parts in ((notes, common), (procedures, selected)):
                for part, text in parts:
                    if text in dest:
                        mark(index, part, "duplicate")
                    else:
                        dest[text] = (index, part)
        if name == "PreToolUse" and flags["protect"]:
            for p in paths:
                if any(p.is_relative_to((Path(root) / d).resolve()) for d in item["protect"]):
                    mark(index, "protect", "deny")
                    output.update(permissionDecision="deny",
                                  permissionDecisionReason="Saddle: protected path")
                    return {"hookSpecificOutput": output}
        if name == "PostToolUse" and flags["feedback"]:
            for p in paths:
                if p.is_relative_to(root) and p.is_file() and p.stat().st_size == 0:
                    message = "Saddle: 检测到空文件，请确认写入结果。"
                    if message not in notes:
                        notes[message] = (index, "feedback")
                    break
    if notes or procedures:
        context = "\n".join(notes)
        offset = 0
        for text, (index, part) in notes.items():
            status = "sent" if offset + len(text) <= 3500 else ("partial" if offset < 3500 else "skipped")
            mark(index, part, status)
            offset += len(text) + 1
        for procedure, (index, part) in procedures.items():
            if len(context) + len(procedure) + 1 <= 3500:
                context = (context + "\n" + procedure).lstrip("\n")
                mark(index, part, "sent")
            else:
                mark(index, part, "skipped")
        if not context:
            return {}
        output["additionalContext"] = context[:3500]
        return {"hookSpecificOutput": output}
    return {}
