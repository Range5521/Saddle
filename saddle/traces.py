"""Project-local business traces. No user payloads, prompts or exception messages."""
import json
import secrets
import time


def install(db):
    db.execute("CREATE TABLE IF NOT EXISTS trace_settings(root TEXT PRIMARY KEY, token TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS agent_traces(
        id INTEGER PRIMARY KEY, root TEXT NOT NULL, created INTEGER, elapsed INTEGER, nodes TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS trace_history ON agent_traces(root,id)")


def run(db, action, root, value):
    with db:
        if action == "trace-enable":
            if type(value) is not bool:
                raise ValueError("需要布尔开关")
            if value:
                db.execute("INSERT OR IGNORE INTO trace_settings VALUES(?,?)", (root,secrets.token_hex(16)))
            else:
                db.execute("DELETE FROM trace_settings WHERE root=?", (root,))
        if action == "trace-clear":
            if value is not True:
                raise ValueError("请确认清空业务链路")
            db.execute("DELETE FROM agent_traces WHERE root=?", (root,))
            db.execute("UPDATE trace_settings SET token=? WHERE root=?", (secrets.token_hex(16),root))
        db.execute("DELETE FROM agent_traces WHERE root=? AND created<?", (root,int(time.time())-2592000))

    enabled = db.execute("SELECT 1 FROM trace_settings WHERE root=?", (root,)).fetchone()
    recent, stats = [], {}
    totals = dict(routes=0, calls=0, blocked=0, failed=0, empty=0, fallback=0, retries=0, tokens=0, costMicros=0)
    for ident, created, elapsed, data in db.execute(
            "SELECT id,created,elapsed,nodes FROM agent_traces WHERE root=? ORDER BY id DESC LIMIT 1000", (root,)):
        nodes = json.loads(data)
        totals["routes"] += 1
        totals["empty"] += int(not nodes)
        if len(recent)<30:
            recent.append(dict(id=ident, created=created, elapsed=elapsed, nodes=nodes))
        for node in nodes:
            item = stats.setdefault(node["key"], dict(calls=0, blocked=0, failed=0, protected=0, elapsed=0, fallback=0, retries=0, tokens=0, costMicros=0))
            item["elapsed"] += node["elapsed"]
            item["protected"] += int(node["mode"]=="enabled")
            for dest in (item,totals):
                dest["calls"] += 1
                dest["retries"] += max(0,node.get("attempts",1)-1)
                for metric in ("tokens","costMicros"):
                    dest[metric] += node.get(metric,0)
                if node["status"]=="fallback":
                    dest["fallback"] += 1
                elif node["status"] != "ok":
                    dest["failed" if node["status"] in ("exception","isolation") else "blocked"] += 1
    return dict(enabled=bool(enabled),recent=recent,stats=stats,totals=totals)
