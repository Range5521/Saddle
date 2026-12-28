"""Persistent per-project opt-in. Only check evidence; never approve or call a model."""
from contextlib import closing
import json
import logging
from pathlib import Path
import sqlite3
from threading import Event, Thread
import time

from .scanner import report
from .business import changes as agent_changes


def configure(db, root, enabled):
    if type(enabled) is not bool or not db.execute("SELECT 1 FROM projects WHERE root=?", (root,)).fetchone():
        raise ValueError("请选择已注册项目")
    with db:
        if enabled:
            db.execute("INSERT OR IGNORE INTO watches(root) VALUES(?)", (root,))
        else:
            db.execute("DELETE FROM watches WHERE root=?", (root,))


def status(db):
    return {root:dict(checked=checked, changes=json.loads(changes), problem=problem)
            for root,checked,changes,problem in db.execute("SELECT root,checked,changes,problem FROM watches")}


def poll(db, now=None):
    now=int(time.time()) if now is None else now
    rows=db.execute("""SELECT w.root,p.body FROM watches w JOIN projects p ON w.root=p.root
                       WHERE w.checked IS NULL OR w.checked<=?""",(now-60,)).fetchall()
    for root,body in rows:
        changes=[]
        problem=""
        try:
            path=Path(root)
            if not path.is_dir() or path.resolve()!=path:
                raise OSError()
            before=json.loads(body)["facts"]
            result=report(path)
            after=result["facts"]
            changes=sorted(t for t in set(before)|set(after) if before.get(t)!=after.get(t))
            changes.extend(agent_changes(json.loads(body),result["agents"]))
            if result["warnings"]:
                problem=f"有 {len(result['warnings'])} 项读取异常，请复核"
        except (ValueError,OSError,RuntimeError):
            problem="项目目录不可用或无法扫描"
        with db:
            db.execute("""UPDATE watches SET checked=?,changes=?,problem=? WHERE root=?
                          AND EXISTS (SELECT 1 FROM projects WHERE root=? AND body=?)""",
                       (now,json.dumps(changes),problem,root,root,body))


def start(connect):
    stop=Event()
    def worker():
        with closing(connect()) as db:
            while not stop.is_set():
                try:
                    poll(db)
                except sqlite3.Error:
                    logging.exception("Saddle monitor: database busy")
                stop.wait(5)
    thread=Thread(target=worker,daemon=True,name="saddle-monitor")
    thread.start()
    return stop
