"""Approval boundary for v2 synchronous business nodes."""
from copy import deepcopy
import secrets


def draft_for(entry):
    previous = entry.get("draft") or entry.get("approved") or {}
    fields = dict(schema=2,role=entry["title"],required=[],read=None,write=[],after=[],
                  tools=None,timeoutMs=0,retries=0,idempotent=False,tokens=0,costMicros=0,
                  fallback="",nonempty=True,limit=0)
    for key in fields:
        if key in previous:
            fields[key] = deepcopy(previous[key])
    return dict(fields, id=secrets.token_hex(12), isolate=True, objects=entry["objects"])


def validate(data, draft, key, entries):
    if set(data)!=set(draft) or any(data[k]!=draft[k] for k in ("id","objects","schema")):
        raise ValueError("契约版本或字段不匹配，请刷新")
    if type(data["schema"]) is not int or data["isolate"] is not True:
        raise ValueError("v2 要求使用隔离副本")
    if type(data["nonempty"]) is not bool or type(data["idempotent"]) is not bool:
        raise ValueError("开关必须为布尔值")
    for field,limit in (("limit",100000),("timeoutMs",600000),("retries",3),
                        ("tokens",100000000),("costMicros",1000000000000)):
        if type(data[field]) is not int or not 0<=data[field]<=limit:
            raise ValueError(f"{field} 需要 0 至 {limit} 的整数")
    for field in ("required","read","write","tools","after"):
        names = data[field]
        if names is None and field in ("read","tools"):
            continue
        if not isinstance(names,list) or len(names)>128 or any(
                not isinstance(n,str) or not n.isprintable() or not n.strip() or n!=n.strip()
                or len(n)>(1024 if field=="after" else 128) for n in names) or len(names)!=len(set(names)):
            raise ValueError(f"{field} 必须为不重复的名称列表")
    if data["read"] is not None and not set(data["required"])<=set(data["read"]):
        raise ValueError("必填字段必须可读")
    if data["retries"] and not data["idempotent"]:
        raise ValueError("重试前须确认节点可安全重复调用")
    for field,maximum in (("role",300),("fallback",2000)):
        text=data[field]
        if not isinstance(text,str) or len(text)>maximum or (field=="role" or text) and not text.strip():
            raise ValueError(f"{field} 文本无效，最多 {maximum} 字符")
    if data["limit"] and len(data["fallback"])>data["limit"]:
        raise ValueError("降级文本超过输出上限")
    if any(name not in entries or name==key for name in data["after"]):
        raise ValueError("前置节点无效")
    return dict(deepcopy(data),enabled=True)


def check_order(entries):
    pending=set()
    done=set()
    def visit(key):
        if key in pending:
            raise ValueError("前置节点存在循环依赖")
        if key in done:
            return
        pending.add(key)
        for other in (entries.get(key,{}).get("approved") or {}).get("after",[]):
            visit(other)
        pending.remove(key)
        done.add(key)
    for key in entries:
        visit(key)
