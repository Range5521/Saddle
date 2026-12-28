"""Local opt-in Hook output counters. No event payloads or generated text are persisted."""
from collections import Counter
from hashlib import sha256
import json
import secrets
import sqlite3
import time

from .runtime import evaluate, route
from .evaluation import assess
from .harness import normalize

LIMIT = 1000
DAY = 86400
EVENTS = {"UserPromptSubmit", "SessionStart", "PreToolUse", "PostToolUse"}


def install(db):
    db.execute("CREATE TABLE IF NOT EXISTS tracking(root TEXT PRIMARY KEY, token TEXT)")
    db.execute("""CREATE TABLE IF NOT EXISTS observations(
        id INTEGER PRIMARY KEY, root TEXT, created INTEGER, agent TEXT, event TEXT, body TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS observation_history ON observations(root,id)")


def version(item):
    return sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()[:16]


def token(db, root):
    row = db.execute("SELECT token FROM tracking WHERE root=?", (root,)).fetchone()
    return row[0] if row else None


def record(db, root, key, agent, event, active, trace, tool=None):
    rows = []
    indices = {}
    for index, (tech, item) in enumerate(active.items()):
        if item["on"]:
            indices[index] = len(rows)
            rows.append([tech, version(item), []])
    for index, part, status in trace:
        rows[indices[index]][2].append([part, status])
    if event in ("PreToolUse","PostToolUse") and tool in ("Write","Edit","MultiEdit","apply_patch"):
        event += "/" + tool
    now = int(time.time())
    with db:
        written = db.execute("""INSERT INTO observations(root,created,agent,event,body)
            SELECT root,?,?,?,? FROM tracking WHERE root=? AND token=?""",
            (now,agent,event,json.dumps(rows),root,key))
        if written.rowcount:
            db.execute("""DELETE FROM observations WHERE root=? AND id <= (
                SELECT id FROM observations WHERE root=? ORDER BY id DESC LIMIT 1 OFFSET ?)""",
                (root,root,LIMIT))
            db.execute("DELETE FROM observations WHERE root=? AND created<?", (root,now-30*DAY))


def hook(db, agent, event):
    roots = [root for root, in db.execute("SELECT root FROM projects")]
    root = route(roots, event.get("cwd"))
    if not root:
        return {}
    raw = db.execute("SELECT body FROM projects WHERE root=?", (root,)).fetchone()
    if not raw:
        return {}
    active = {tech: normalize(item) for tech,item in json.loads(raw[0])["active"].items()}
    name = event.get("hook_event_name")
    key = None
    if agent in ("claude","codebuddy","codex") and name in EVENTS:
        try:
            key = token(db, root)
        except sqlite3.Error:
            pass
    trace = [] if key else None
    result = evaluate({root:list(active.values())}, agent, event, trace)
    if key:
        try:
            db.execute("PRAGMA busy_timeout=50")
            record(db, root, key, agent, name, active, trace, event.get("tool_name"))
        except sqlite3.Error:
            # Losing a sample must never change a Hook decision or pollute stdout.
            pass
    return result


def count_parts(item):
    return {key:0 for key in ["guide","protect","feedback",
            *(f"rule:{i}" for i in range(len(item["rules"]))),
            *(f"skill:{i}" for i in range(len(item["skills"])))]}


def run(db, action, root, state, value):
    now = int(time.time())
    if action == "tracking":
        if type(value) is not bool:
            raise ValueError("请明确选择是否记录")
        with db:
            if value:
                db.execute("INSERT OR IGNORE INTO tracking VALUES(?,?)", (root,secrets.token_hex(12)))
            else:
                db.execute("DELETE FROM tracking WHERE root=?", (root,))
    if action == "clear-observations":
        if value is not True:
            raise ValueError("需要确认清空项目记录")
        with db:
            db.execute("DELETE FROM observations WHERE root=?", (root,))
            db.execute("UPDATE tracking SET token=? WHERE root=?", (secrets.token_hex(12),root))
    with db:
        db.execute("DELETE FROM observations WHERE root=? AND created<?", (root, now-30*DAY))
    active = state["active"]
    stats = {}
    owners = {}
    for tech,item in active.items():
        issues = []
        if item["on"]:
            issues = [w for w in assess(active,tech,item,state["facts"].get(tech),state.get("links",{}))["warnings"]
                      if any(word in w for word in ("重叠","重复","相同触发词","上下文","截断"))]
            if item["flags"]["rules"]:
                for rule in set(item["rules"]):
                    owners.setdefault(rule, []).append(tech)
        stats[tech] = dict(revision=version(item), seen=0, first=None, last=None, hits=0,
                           parts=count_parts(item), skipped=0, duplicate=0, issues=issues)
    for names in owners.values():
        if len(names)>1:
            for tech in names:
                stats[tech]["issues"].append("存在相同常驻规则 · " + " / ".join(n for n in names if n!=tech))
    totals = Counter(events=0, injected=0, denied=0, feedback=0)
    recent = []
    for created,agent,event,body in db.execute(
            "SELECT created,agent,event,body FROM observations WHERE root=? ORDER BY id DESC LIMIT ?",
            (root,LIMIT)):
        totals["events"] += 1
        outcomes = set()
        actions = []
        for tech,rev,parts in json.loads(body):
            current = stats.get(tech)
            if current and current["revision"]!=rev:
                current = None
            if current:
                current["seen"] += 1
                if agent=="codebuddy" and event=="UserPromptSubmit":
                    current["prompts"] = current.get("prompts", 0) + 1
                current["first"] = created
            hit = False
            for part,status in parts:
                if status in ("sent","deny","partial"):
                    hit = True
                    outcomes.add({"protect":"denied","feedback":"feedback"}.get(part,"injected"))
                actions.append(dict(tech=tech,part=part,status=status,current=bool(current)))
                if current:
                    if status in ("sent","deny"):
                        current["parts"][part] += 1
                    elif status=="duplicate":
                        current["duplicate"] += 1
                    else:
                        current["skipped"] += 1
            if current and hit:
                current["hits"] += 1
                current["last"] = current["last"] or created
        totals.update(outcomes)
        if len(recent)<30:
            recent.append(dict(created=created,agent=agent,event=event,actions=actions))
    for tech,entry in stats.items():
        issues = entry["issues"]
        item = active[tech]
        if item["on"] and item["flags"]["skills"] and item["skills"] and entry["seen"]:
            prompts = entry.get("prompts", 0)
            unused = [str(i+1) for i in range(len(item["skills"])) if not entry["parts"][f"skill:{i}"]]
            if prompts >= 10 and unused:
                issues.append(f"在 {prompts} 次 CodeBuddy 提问中，流程 {', '.join(unused)} 未完整返回，请核对触发词及上下文预算。")
        if entry["skipped"]:
            issues.append("存在预算截断或跳过，建议精简常驻提示并重新评估。")
        if entry["duplicate"]:
            issues.append("有内容被去重，建议检查重复的提示、规则或流程。")
        if entry["seen"] and (entry["last"] or entry["first"]) <= now-7*DAY:
            issues.append("近 7 天未观察到输出，请核对调用频率、适配器和触发条件。")
        entry["issues"] = list(dict.fromkeys(issues))
    return dict(enabled=bool(token(db,root)), totals=dict(totals), items=stats, recent=recent)
