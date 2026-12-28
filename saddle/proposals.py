"""Constrained model suggestions for business nodes. Model output is never an approval."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from urllib.parse import urlsplit

from . import contracts, team, traces

PROMPT = """为指定业务 Agent 建议 v2 契约。只返回 JSON 对象，恰好六个字段。
role 是不超过 300 字的中文职责，why 是不超过 600 字的证据说明并指出不确定性。
required 为新增必填字段数组，仅从 allowedRequired 选择。读取不代表必填，缺少依据时返回 []。
after 为新增前置节点代号数组，仅从 allowedAfter 选择。相邻不代表依赖，不确定时返回 []。
limit 为输出字符上限整数 0 到 100000，timeoutMs 为毫秒上限整数 0 到 600000。
缺少依据时沿用 current 中的上限，0 表示不限制。不得放宽已有上限。
历史统计未区分旧版本、失败与成功耗时，不能据此断言 SLA 或输出长度。
不得输出其他字段、命令或脚本。"""


def preview(db, root, state, key, history):
    nodes = state.get("business",{})
    entry = nodes.get(key)
    if not entry or entry.get("draft"):
        raise ValueError("请选择已注册且没有待审草稿的节点")
    if type(history) is not bool:
        raise ValueError("请确认是否包含运行汇总")
    arch = state.get("architecture",{})
    if "profiles" not in arch:
        raise ValueError("请重新扫描以获取节点证据")
    profile = next((p for p in arch["profiles"] if p["file"]==entry["file"]
                    and p["name"]==entry["fn"] and p["registered"]),None)
    if not profile:
        raise ValueError("未找到完整节点证据，请使用本地草稿")
    draft = contracts.draft_for(entry)
    group = state.get("team",{}).get("active") or {}
    if not group.get("enabled"):
        group = {}
    reads = set(profile["reads"]) | set(entry["reads"])
    allowed = reads - set(group.get("hidden",[])) - set(draft["required"])
    if draft["read"] is not None:
        allowed.intersection_update(draft["read"])
    routes = []
    parents = None
    for flow in arch["flows"]:
        if flow["registry"]!=entry["file"]:
            continue
        for route in flow["routes"]:
            order = route["order"]
            if entry["code"] not in order:
                continue
            prior = set(order[:order.index(entry["code"])])
            parents = prior if parents is None else parents & prior
            routes.append(dict(cases=route["cases"],order=order,dispatcher=flow["name"],
                               endpoints=[e["method"] for e in flow["entries"]]))
    prior_keys = set(draft["after"]) | set(group.get("after",{}).get(key,[]))
    after = sorted(n["code"] for k,n in nodes.items() if n["file"]==entry["file"]
                   and n["code"] in (parents or set()) and k not in prior_keys)
    stats = None
    if history:
        item = traces.run(db,"traces",root,None)["stats"].get(key)
        if item:
            stats = {k:item[k] for k in ("calls","failed","blocked","fallback","retries")}
            stats["meanMs"] = round(item["elapsed"]/item["calls"]/1000,2)
    facts = dict(node=entry["code"],title=entry["title"],function=entry["fn"],
                 stack=sorted(t for t,f in state["facts"].items() if f.get("used")),
                 reads=sorted(reads),writes=profile["writes"],objects=entry["objects"],
                 allowedRequired=sorted(allowed),allowedAfter=after,routes=routes,
                 current=dict(required=draft["required"],after=sorted(nodes[k]["code"] for k in prior_keys if k in nodes),
                              limit=draft["limit"],timeoutMs=draft["timeoutMs"]),history=stats)
    endpoint = os.getenv("SADDLE_API_URL","https://api.deepseek.com/chat/completions")
    name = os.getenv("SADDLE_MODEL","deepseek-flash")
    encoded = json.dumps(facts,sort_keys=True,ensure_ascii=False)
    if len(encoded)>16000:
        raise ValueError("节点证据过长，请使用本地草稿")
    token = sha256(repr((root,key,entry["signature"],(entry.get("approved") or {}).get("id"),
                         group.get("id"),history,encoded,name,endpoint,PROMPT)).encode()).hexdigest()
    return dict(facts=facts,provider=urlsplit(endpoint).hostname,model=name,review=token)


def apply(state,key,plan,answer):
    nodes = state["business"]
    entry = nodes[key]
    facts = plan["facts"]
    if not isinstance(answer,dict) or set(answer)!={"role","why","required","after","limit","timeoutMs"}:
        raise ValueError("模型响应字段不符合契约，请使用本地草稿或重试")
    why = answer["why"]
    if not isinstance(why,str) or not why.strip() or len(why)>600:
        raise ValueError("模型未提供有效证据说明")
    draft = contracts.draft_for(entry)
    for field,allowed in (("required","allowedRequired"),("after","allowedAfter")):
        values = answer[field]
        if not isinstance(values,list) or any(not isinstance(v,str) or v not in facts[allowed] for v in values):
            raise ValueError("模型建议超出证据范围 · "+field)
    draft["required"].extend(answer["required"])
    draft["after"].extend(entry["file"]+"#"+code for code in answer["after"])
    for field in ("limit","timeoutMs"):
        cap = answer[field]
        if type(cap) is not int or (draft[field] and not 0<cap<=draft[field]):
            raise ValueError("模型建议放宽现有上限或格式无效")
        draft[field] = cap
    draft["role"] = answer["role"]
    trial = deepcopy(nodes)
    trial[key]["approved"] = contracts.validate(draft,draft,key,nodes)
    contracts.check_order(trial)
    group = state.get("team",{}).get("active")
    if group and group.get("enabled"):
        team.validate(group,trial)
    entry["draft"] = draft
    entry["proposal"] = dict(why=why,model=plan["model"],provider=plan["provider"],
                             version=draft["id"],usedHistory=bool(facts["history"]),routes=len(facts["routes"]))
