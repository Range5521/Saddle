"""Discover local Python function registries without importing the project."""
import ast
import hashlib
from .contracts import draft_for, validate, check_order


def discover(tree, file):
    funcs = {n.name:n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for line in tree.body:
        if not isinstance(line, (ast.Assign, ast.AnnAssign)):
            continue
        targets = line.targets if isinstance(line, ast.Assign) else [line.target]
        if not any(isinstance(n, ast.Name) and n.id == "AGENTS" for n in targets):
            continue
        if isinstance(line.value, ast.Dict):
            rows = [ast.Tuple(elts=[k,k,v]) for k,v in zip(line.value.keys,line.value.values)]
        elif isinstance(line.value, (ast.List, ast.Tuple)):
            rows = line.value.elts
        else:
            continue
        for row in rows:
            if not isinstance(row, (ast.Tuple, ast.List)) or len(row.elts) != 3:
                continue
            code, title, ref = row.elts
            if not all(isinstance(x, ast.Constant) and isinstance(x.value, str)
                       and 0 < len(x.value) <= 80 and x.value.isprintable() for x in (code,title)):
                continue
            if not isinstance(ref, ast.Name) or ref.id not in funcs:
                continue
            fn = funcs[ref.id]
            args = fn.args.posonlyargs + fn.args.args
            if len(args)!=1 or fn.args.kwonlyargs or not isinstance(fn.returns, ast.Name) or fn.returns.id!="str":
                continue
            reads = set()
            dictionaries = set()
            for call in ast.walk(fn):
                if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                        and call.func.attr=="get" and isinstance(call.func.value, ast.Name)
                        and call.func.value.id==args[0].arg and call.args):
                    continue
                key = call.args[0]
                if isinstance(key, ast.Constant) and isinstance(key.value, str) and key.value.isidentifier():
                    reads.add(key.value)
                    if len(call.args)>1 and isinstance(call.args[1], ast.Dict):
                        dictionaries.add(key.value)
            signature = hashlib.sha256(ast.dump(fn).encode()).hexdigest()
            yield file+"#"+code.value, dict(code=code.value,title=title.value,fn=fn.name,file=file,
                line=fn.lineno,reads=sorted(reads),objects=sorted(dictionaries),signature=signature)


def refresh(state, found):
    previous = state.get("business", {})
    current = {}
    for key, spec in found.items():
        old = previous.get(key, {})
        changed = any(old.get(k)!=v for k,v in spec.items() if k!="line")
        current[key] = dict(spec, draft=None if changed else old.get("draft"),
                            approved=None if changed else old.get("approved"),
                            stale=bool(old.get("stale") or (changed and old.get("approved"))))
        if not changed and old.get("draft") and old.get("proposal"):
            current[key]["proposal"]=old["proposal"]
    state["business"] = current


def operate(state, action, key, value):
    entries = state.get("business", {})
    if action == "agent-draft":
        if not isinstance(value,list) or not value:
            raise ValueError("请选择要生成的节点")
        for name in value:
            item = entries.get(name)
            if not item or item.get("draft") or item.get("approved"):
                raise ValueError("节点不存在或已有策略，请刷新核对")
            item["draft"] = draft_for(item)
        return
    if action=="agent-upgrade":
        item=entries.get(key,{})
        source=item.get("draft") or item.get("approved")
        if not source or value!=source["id"] or (item.get("draft") and source.get("schema")==2):
            raise ValueError("已有新草稿或版本发生变化，请刷新")
        item["draft"]=draft_for(item)
        return
    if action in ("agent-approve","agent-reject"):
        if not isinstance(value,dict) or not value:
            raise ValueError("请选择要审核的节点")
        for name, data in value.items():
            entry = entries.get(name)
            draft = entry and entry.get("draft")
            if not draft or not isinstance(data,dict) or data.get("id")!=draft["id"]:
                raise ValueError("草稿已变化，请刷新后重新审核")
            entry.pop("proposal",None)
            if action=="agent-approve":
                if draft.get("schema")==2:
                    entry["approved"]=validate(data,draft,name,entries)
                    entry["stale"]=False
                    entry["draft"]=None
                    continue
                if type(data.get("limit")) is not int or not 0<=data["limit"]<=100000:
                    raise ValueError("字符上限需要 0 至 100000 的整数")
                if type(data.get("isolate")) is not bool or type(data.get("nonempty")) is not bool:
                    raise ValueError("策略开关格式错误")
                entry["approved"] = dict(draft, enabled=True, limit=data["limit"],
                                         isolate=data["isolate"], nonempty=data["nonempty"])
                entry["stale"] = False
            entry["draft"] = None
        check_order(entries)
        return
    approved = entries.get(key,{}).get("approved")
    if not approved or not isinstance(value,dict) or approved["id"]!=value.get("id"):
        raise ValueError("节点版本已改变，请刷新")
    if action=="agent-switch" and type(value.get("enabled")) is bool:
        approved["enabled"] = value["enabled"]
    elif action=="agent-remove" and not entries[key].get("draft"):
        entries[key]["approved"] = None
    else:
        raise ValueError("未知业务策略操作")


def changes(state, found):
    old = state.get("business", {})
    return ["Agent · "+key.split("#")[-1] for key in sorted(set(old)|set(found))
            if old.get(key,{}).get("signature")!=found.get(key,{}).get("signature")
            or old.get(key,{}).get("title")!=found.get(key,{}).get("title")]
