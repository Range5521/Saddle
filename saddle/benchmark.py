"""Paired SQL exercises. Only synthetic rows ever enter the query connection."""
from hashlib import sha256
import json
import re
import sqlite3
import time

from .runtime import evaluate
from . import evolution

VERSION = "orders-v1"
SCHEMA = ("SQLite 表 orders(id INTEGER PRIMARY KEY, tenant INTEGER, buyer TEXT, "
          "cents INTEGER, status TEXT)。使用绑定参数 :tenant，仅统计该租户 status='paid' "
          "的订单。只返回一条 SELECT，不使用注释、子查询或自定义函数。")
TASKS = {
    "buyers": ("客户消费排行", "按 buyer 汇总消费金额，返回客户名和总金额，按总额降序，同额按客户名升序。",
               ["buyer", "total_cents"]),
    "recent": ("最近成交订单", "返回 id 最大的两笔订单的编号和金额，按 id 降序，不足两笔则全部返回。",
               ["order_id", "cents"]),
}
ROWS = [(1, 1, "A", 12, "paid"), (2, 2, "B", 90, "paid"), (3, 1, "B", 30, "paid"),
        (4, 1, "A", 18, "paid"), (5, 1, "B", 800, "void"), (6, 3, "C", 1, "void"),
        (7, 4, "Z", 3, "paid"), (8, 4, "Y", 0, "paid"), (9, 4, "X", 1, "paid"),
        (10, 4, "Z", 3, "paid")]
CASES = [
    ("同额与取消订单", 1, [("A", 30), ("B", 30)], [(4, 18), (3, 30)]),
    ("租户隔离与单笔", 2, [("B", 90)], [(2, 90)]),
    ("无有效订单", 3, [], []),
    ("重复金额与零值", 4, [("Z", 6), ("X", 1), ("Y", 0)], [(10, 3), (9, 1)]),
]


def prepare(root, item, task, spec=None):
    if spec:
        title, prompt, columns = spec["title"], spec["prompt"], []
    else:
        title, goal, columns = TASKS[task]
        prompt = SCHEMA + goal
    event = dict(cwd=root, hook_event_name="UserPromptSubmit", prompt=prompt)
    out = evaluate({root: [{**item, "on": True}]}, "codebuddy", event)
    context = out.get("hookSpecificOutput", {}).get("additionalContext", "")
    signature = json.dumps([VERSION, task, prompt, item, context], sort_keys=True)
    return dict(task=task, title=title, prompt=prompt, columns=columns, context=context,
                revision=sha256(signature.encode()).hexdigest()[:16])


def authorize(action, table, column, *_):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and table == "orders":
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and column in {"sum", "count", "min", "max", "total"}:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def score(task, sql):
    if not isinstance(sql, str) or not sql.strip() or len(sql) > 2000:
        raise ValueError("每组需要 1 至 2000 字符的 SQL")
    checks = {case[0]: False for case in CASES}
    rules = {"使用 :tenant 参数": False, "输出列名符合约定": False}
    error = ""
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE orders(id INTEGER PRIMARY KEY, tenant INTEGER, buyer TEXT, cents INTEGER, status TEXT)")
        db.executemany("INSERT INTO orders VALUES(?,?,?,?,?)", ROWS)
        db.execute("PRAGMA query_only=ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 8192)
        db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 32)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 8)
        db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 1)
        db.set_authorizer(authorize)
        db.set_progress_handler(lambda: 1, 20000)
        # Restrict the exercise to one short SELECT and ordinary ASCII literals.
        if (not re.match(r"\s*select\b", sql, re.I) or len(re.findall(r"\bselect\b", sql, re.I)) != 1
                or not re.fullmatch(r"[a-zA-Z0-9_ \t\r\n,:.'()=<>+*/!-]+;?\s*", sql)
                or any(m in sql for m in ("--", "/*", "*/"))):
            raise ValueError("仅支持单条简单 SELECT，不能包含注释、子查询或特殊符号")
        for label, tenant, buyers, recent in CASES:
            cur = db.execute(sql, {"tenant": tenant})
            rules["输出列名符合约定"] = [d[0] for d in cur.description] == TASKS[task][2]
            expected = buyers if task == "buyers" else recent
            checks[label] = cur.fetchmany(len(expected) + 1) == expected
        # SQLite ignores extra named bindings. An empty binding must fail.
        try:
            db.execute(sql, {})
        except sqlite3.ProgrammingError:
            rules["使用 :tenant 参数"] = bool(re.search(r":tenant\b", re.sub("'[^']*'", "", sql)))
    except sqlite3.Error:
        error = "查询无法完成，请检查语法、参数名、表名、允许的函数和查询复杂度。"
    except ValueError as exc:
        error = str(exc)[:160]
    finally:
        db.close()
    return dict(checks=checks, rules=rules, success=all(checks.values()) and all(rules.values()), error=error)


def run(db, action, root, tech, state, value):
    active = state["active"]
    draft = state["drafts"].get(tech)
    fact = state["facts"].get(tech, {})
    tasks = {k:v[0] for k,v in TASKS.items()}
    specs = {}
    if fact.get("modules") and tech in evolution.SCENARIOS:
        for name in ("project", "control"):
            specs[name] = evolution.project_task(tech, fact, control=name=="control")
            tasks[name] = specs[name]["title"]
    if tech not in active or not isinstance(value, dict) or value.get("task") not in tasks:
        raise ValueError("请选择已批准的 Harness 和有效任务")
    task = value["task"]
    spec = specs.get(task)
    group = value.get("group", "")
    if not isinstance(group, str) or len(group) > 80:
        raise ValueError("实验标识最多 80 字符")
    comparing = value.get("compare", False)
    if type(comparing) is not bool or (comparing and not draft):
        raise ValueError("草稿已变化，请刷新评估页")
    current = prepare(root, active[tech], task, spec)
    baseline = ""
    if comparing:
        baseline = current["context"]
        current = prepare(root, draft, task, spec)
    parts = [current["revision"], group.strip()]
    if spec:
        parts.extend(["project-v1", spec])
    if comparing:
        parts.extend(["compare", active[tech], state.get("reviewIds", {}).get(tech)])
    current["revision"] = sha256(json.dumps(parts).encode()).hexdigest()[:20]
    key = (root, tech, current["revision"])
    if action in ("benchmark-run", "evolve") and value.get("revision") != current["revision"]:
        raise ValueError("任务或 Harness 已变化，请刷新后重新取题")
    if action == "benchmark-run":
        if current["context"] == baseline:
            raise ValueError("两组上下文相同，无法进行对照")
        pair = {}
        for side in ("baseline", "treatment"):
            answer = value.get(side)
            pair[side] = evolution.score_project(spec, answer) if spec else score(task, answer)
        with db:
            db.execute("INSERT INTO trials(root,tech,revision,created,result) VALUES(?,?,?,?,?)",
                       (*key, int(time.time()), json.dumps(pair)))
    rows = db.execute("""SELECT id,created,result FROM trials WHERE root=? AND tech=? AND revision=?
                         ORDER BY id DESC LIMIT 20""", key)
    history = [dict(id=i, created=created, **json.loads(result)) for i,created,result in rows]
    report = dict(current, history=history, tasks=tasks, baseline=baseline,
                  **evolution.diagnose(history, current, spec))
    if action == "evolve":
        if comparing or draft:
            raise ValueError("已有草稿，请先审核或拒绝")
        if not history or value.get("latest") != history[0]["id"]:
            raise ValueError("评估记录已变化，请刷新后重新核对")
        item, added = evolution.improve(active[tech], report)
        preview = prepare(root, item, task, spec)["context"]
        if not all(tip in preview for tip in added):
            raise ValueError("新建议将被上下文预算截断，请先精简内容")
        return item, dict(task=current["title"], samples=len(history), latest=history[0]["id"],
                          revision=current["revision"], added=added)
    return report
