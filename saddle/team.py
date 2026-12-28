"""Project-level orchestration policy. No implicit activation on scan."""
from copy import deepcopy
import secrets

from .contracts import check_order


def signatures(nodes):
    return {k:n["signature"] for k,n in nodes.items()}


def validate(policy, nodes):
    if policy["signatures"] != signatures(nodes):
        raise ValueError("节点清单变化，请重新创建协同草稿")
    for key, maximum in (("maxCalls",10000),("maxPerNode",1000),("timeoutMs",3600000),
                         ("tokens",1000000000),("costMicros",1000000000000)):
        if type(policy[key]) is not int or not 0<=policy[key]<=maximum:
            raise ValueError(f"{key} 必须是 0 到 {maximum} 的整数")
    for field in ("stopOnFailure","restrictResults"):
        if type(policy[field]) is not bool:
            raise ValueError("协同开关无效")
    for field in ("hidden","writable"):
        values = policy[field]
        if not isinstance(values,list) or len(values)>128 or any(
                not isinstance(v,str) or not v.isidentifier() or len(v)>128 for v in values):
            raise ValueError("状态字段必须是有效标识符")
    if set(policy["hidden"]) & set(policy["writable"]) or "agents" in policy["writable"]:
        raise ValueError("隐藏字段和 agents 结果区不能写回")
    if type(policy["after"]) is not dict or set(policy["after"])!=set(nodes):
        raise ValueError("调度关系与项目节点不匹配")
    combined = {}
    for name, entry in nodes.items():
        peers = policy["after"][name]
        if not isinstance(peers,list) or any(not isinstance(p,str) or p not in nodes for p in peers):
            raise ValueError("前置节点不存在")
        local = entry.get("approved") or {}
        combined[name] = {"approved":{"after":peers+local.get("after",[])}}
        if local.get("enabled") and set(local.get("required",[])) & set(policy["hidden"]):
            raise ValueError("项目隐藏字段与节点必填项冲突 · "+name)
    check_order(combined)


def operate(state, action, value):
    nodes = state.get("business",{})
    group = state.setdefault("team",{})
    draft = group.get("draft")
    active = group.get("active")
    if action=="team-draft":
        if draft or not nodes:
            raise ValueError("请先识别业务节点或处理已有草稿")
        base = deepcopy(active) if active else dict(maxCalls=0,maxPerNode=1,timeoutMs=0,tokens=0,
                costMicros=0,stopOnFailure=False,restrictResults=False,hidden=[],writable=[],after={})
        base.pop("enabled",None)
        base.update(id=secrets.token_hex(12),signatures=signatures(nodes),
                    after={k:[p for p in base["after"].get(k,[]) if p in nodes] for k in nodes})
        group["draft"]=base
        return
    if action in ("team-approve","team-reject"):
        if not draft or not isinstance(value,dict) or draft["id"]!=value.get("id"):
            raise ValueError("草稿发生变化，请刷新")
        if action=="team-approve":
            if set(value)!=set(draft) or value["signatures"]!=draft["signatures"]:
                raise ValueError("协同契约字段不匹配")
            validate(value,nodes)
            group["previous"]=active
            group["active"]=dict(value,enabled=True)
        group.pop("draft")
        return
    if not active or not isinstance(value,dict) or value.get("id")!=active["id"]:
        raise ValueError("版本已变化，请刷新")
    if action=="team-switch" and type(value.get("enabled")) is bool:
        if value["enabled"]:
            validate(active,nodes)
        active["enabled"]=value["enabled"]
    elif action=="team-rollback" and group.get("previous") and not draft:
        prior=group["previous"]
        validate(prior,nodes)
        group["active"]=dict(prior,id=secrets.token_hex(12))
        group.pop("previous")
    else:
        raise ValueError("请核对历史版本或先处理草稿")
