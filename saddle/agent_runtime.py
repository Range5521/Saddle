"""Standalone Saddle adapter for Python AGENTS registries. No service or network required."""
from contextlib import closing
from contextvars import ContextVar
from copy import deepcopy
import json
import os
from pathlib import Path
import sqlite3
import time


class AgentContractError(ValueError):
    """A node violated an approved input/output contract."""


def _database():
    home = Path(os.environ.get("SADDLE_HOME", Path.home()/".saddle"))
    return (home/"state.db").resolve()


def _policy(root, registry, code, fn):
    dbfile = _database()
    if not dbfile.is_file():
        return None
    with closing(sqlite3.connect(dbfile.resolve().as_uri()+"?mode=ro", uri=True, timeout=0.05)) as db:
        row = db.execute("SELECT body FROM projects WHERE root=?", (str(root),)).fetchone()
    if not row:
        return None
    key = registry.relative_to(root).as_posix()+"#"+code
    found = json.loads(row[0]).get("business", {}).get(key)
    if found and found["fn"]==getattr(fn,"__name__",None):
        return found.get("approved")


class Trace:
    """One instance per orchestration. Flush only at the end of node dispatch."""
    def __init__(self, root):
        self.token = None
        self.nodes = []
        self.completed = set()
        self.team = None
        self.calls = 0
        self.visits = {}
        self.spent = {"tokens":0,"costMicros":0}
        self.outputs = {}
        self.failed = False
        self.running = set()
        try:
            self.root = str(Path(root).resolve())
            self.uri = _database().as_uri()
            with closing(sqlite3.connect(self.uri+"?mode=ro",uri=True,timeout=0.05)) as db:
                project = db.execute("SELECT body FROM projects WHERE root=?", (self.root,)).fetchone()
                if project:
                    active = json.loads(project[0]).get("team",{}).get("active")
                    if active and active["enabled"]:
                        self.team = active
                row = db.execute("SELECT token FROM trace_settings WHERE root=?", (self.root,)).fetchone()
                if row:
                    self.token = row[0]
        except (OSError,sqlite3.Error,ValueError):
            pass
        self.started = time.perf_counter_ns()

    def finish(self):
        token, self.token = self.token, None
        if not token:
            return
        elapsed = (time.perf_counter_ns()-self.started)//1000
        now = int(time.time())
        try:
            with closing(sqlite3.connect(self.uri+"?mode=rw",uri=True,timeout=0.05)) as db, db:
                saved = db.execute("""INSERT INTO agent_traces(root,created,elapsed,nodes)
                    SELECT root,?,?,? FROM trace_settings WHERE root=? AND token=?""",
                    (now,elapsed,json.dumps(self.nodes),self.root,token))
                if saved.rowcount:
                    db.execute("""DELETE FROM agent_traces WHERE root=? AND (created<? OR id<=(
                        SELECT id FROM agent_traces WHERE root=? ORDER BY id DESC LIMIT 1 OFFSET 1000))""",
                        (self.root,now-2592000,self.root))
        except (sqlite3.Error,OSError):
            pass


_scope = ContextVar("saddle_business_scope", default=None)


def _block(info, reason):
    info["status"] = reason
    info["denied"] = reason
    raise AgentContractError("Saddle: " + reason)


def guarded_tool(name, operation, *, tokens=None, cost_micros=None):
    """Reserve a declared upper bound before dispatch. No accounting outside v2."""
    ctx = _scope.get()
    if ctx is None:
        return operation()
    policy, info, deadline, trace = ctx
    deadline()
    if info.get("denied"):
        _block(info,info["denied"])
    if policy["tools"] is not None and name not in policy["tools"]:
        _block(info,"tool")
    for field, amount in (("tokens",tokens),("costMicros",cost_micros)):
        cap = policy[field]
        if trace and trace.team and trace.team[field]:
            if type(amount) is not int or amount<0 or trace.spent[field]+amount>trace.team[field]:
                _block(info,"team_"+field)
        if amount is None and not cap:
            continue
        if type(amount) is not int or amount < 0 or (cap and info[field]+amount > cap):
            _block(info,field)
    info["tokens"] += tokens or 0
    info["costMicros"] += cost_micros or 0
    if trace and trace.team:
        trace.spent["tokens"] += tokens or 0
        trace.spent["costMicros"] += cost_micros or 0
    info["tools"] += 1
    return operation()


def _v2(policy, state, fn, trace, info, started):
    team = trace.team if trace else None
    def deadline():
        if team and team["timeoutMs"] and time.perf_counter_ns()-trace.started > team["timeoutMs"]*1000000:
            _block(info,"team_timeout")
        if policy["timeoutMs"] and time.perf_counter_ns()-started > policy["timeoutMs"]*1000000:
            _block(info,"timeout")

    if not isinstance(state,dict) or any(k not in state for k in policy["required"]):
        _block(info,"input")
    if any(k in state and not isinstance(state[k],dict) for k in policy["objects"]):
        _block(info,"input")
    if policy["after"] and (trace is None or not set(policy["after"])<=trace.completed):
        _block(info,"order")
    readable = policy["read"]
    visible = state if readable is None else {k:state[k] for k in readable if k in state}
    for attempt in range(policy["retries"]+1):
        deadline()
        info["status"]="isolation"
        local = deepcopy(visible)
        deadline()
        if team:
            if team["maxCalls"] and trace.calls>=team["maxCalls"]:
                _block(info,"team_calls")
            trace.calls += 1
        info["attempts"] += 1
        info["status"]="exception"
        scope = _scope.set((policy,info,deadline,trace))
        try:
            result = fn(local)
        except AgentContractError:
            raise
        except Exception:
            if info.get("denied"):
                _block(info,info["denied"])
            deadline()
            if attempt < policy["retries"]:
                continue
            if not policy["fallback"]:
                raise
            info["status"]="fallback"
            return policy["fallback"]
        finally:
            _scope.reset(scope)
        if info.get("denied"):
            _block(info,info["denied"])
        deadline()
        if not isinstance(result,str):
            _block(info,"type")
        if policy["nonempty"] and not result.strip():
            _block(info,"empty")
        if policy["limit"] and len(result)>policy["limit"]:
            _block(info,"length")
        info["status"]="isolation"
        updates = deepcopy({k:local[k] for k in policy["write"] if k in local})
        deadline()
        if team:
            info["_updates"]=updates
        else:
            state.update(updates)
        info["status"]="ok"
        return result


def _govern(trace, key, policy, mode, state, fn, info, started):
    team = trace.team
    info["team"] = team["id"]
    if key not in team["signatures"]:
        _block(info,"team_unknown")
    if team["stopOnFailure"] and trace.failed:
        _block(info,"team_stop")
    count = trace.visits.get(key,0)
    if key in trace.running:
        _block(info,"team_repeat")
    trace.completed.discard(key)
    trace.outputs.pop(key,None)
    if team["maxPerNode"] and count>=team["maxPerNode"]:
        _block(info,"team_repeat")
    trace.visits[key]=count+1
    if not isinstance(state,dict):
        _block(info,"input")
    # Project ceilings apply even when the individual contract is disabled.
    effective=dict(objects=[],required=[],read=None,write=[],after=[],tools=None,
                   timeoutMs=0,retries=0,tokens=0,costMicros=0,fallback="",nonempty=False,limit=0)
    if mode=="enabled":
        if policy.get("schema",1) not in (1,2):
            _block(info,"schema")
        effective.update(policy)
    parents = set(team["after"][key]) | set(effective["after"])
    if not parents<=trace.completed:
        _block(info,"team_order")
    visible = {k:v for k,v in state.items() if k not in team["hidden"]}
    if team["restrictResults"] and "agents" in visible:
        visible["agents"]={k.rsplit("#",1)[1]:trace.outputs[k] for k in sorted(parents)}
    effective["write"]=[k for k in effective["write"] if k in team["writable"]]
    trace.running.add(key)
    try:
        result = _v2(effective,visible,fn,trace,info,started)
        if info["status"]=="ok":
            state.update(info.pop("_updates"))
            trace.outputs[key]=result
        return result
    finally:
        trace.running.remove(key)


def invoke(root, registry, code, fn, state, trace=None):
    """Retries are explicit in v2. Telemetry contains no arguments or node outputs."""
    try:
        root = Path(root).resolve()
        registry = Path(registry).resolve()
        key = registry.relative_to(root).as_posix()+"#"+code
        policy = _policy(root,registry,code,fn)
        mode = "unconfigured" if not policy else ("enabled" if policy.get("enabled") else "disabled")
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
        key, mode, policy = "unknown", "unavailable", None
    started = time.perf_counter_ns()
    status = "exception"
    if trace is not None and trace.root!=str(root):
        raise AgentContractError("Saddle: 调度项目不匹配")
    info = {}
    try:
        if trace and trace.team:
            info=dict(status="exception",attempts=0,tokens=0,costMicros=0,tools=0)
            return _govern(trace,key,policy,mode,state,fn,info,started)
        if mode=="enabled" and policy.get("schema")==2:
            info=dict(status="exception",attempts=0,tokens=0,costMicros=0,tools=0)
            return _v2(policy,state,fn,trace,info,started)
        if mode=="enabled" and policy.get("schema",1)!=1:
            status="schema"
            raise AgentContractError("Saddle: 未知契约版本")
        if mode=="enabled":
            status = "input"
            if not isinstance(state, dict):
                raise AgentContractError("Saddle: State 必须为字典")
            for field in policy["objects"]:
                if field in state and not isinstance(state[field], dict):
                    raise AgentContractError("Saddle: 输入字段类型不符 " + field)
            status = "isolation"
            if policy["isolate"]:
                state = deepcopy(state)
        status = "exception"
        result = fn(state)
        if mode=="enabled":
            if not isinstance(result, str):
                status = "type"
                raise AgentContractError("Saddle: 节点返回值必须为字符串")
            if policy["nonempty"] and not result.strip():
                status = "empty"
                raise AgentContractError("Saddle: 节点输出为空")
            if policy["limit"] and len(result)>policy["limit"]:
                status = "length"
                raise AgentContractError("Saddle: 节点输出超过字符上限")
        status = "ok"
        return result
    finally:
        status = info.pop("status",status)
        info.pop("denied",None)
        info.pop("_updates",None)
        if trace is not None:
            if status=="ok":
                trace.completed.add(key)
            elif trace.team:
                trace.failed=True
            if trace.token:
                trace.nodes.append(dict(key=key, mode=mode, status=status,
                                        elapsed=(time.perf_counter_ns()-started)//1000, **info))
