"""Review-time diagnostics and three-way merging. No model calls or execution."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import PurePosixPath

from .harness import guidance, normalize
from .knowledge import plan


def fingerprint(fact):
    if not fact:
        return None
    # Moving a source line alone should not invalidate a reviewed version.
    parts = {**fact, "evidence":[{k:v for k,v in e.items() if k!="line"}
                                for e in fact.get("evidence",[])]}
    return sha256(json.dumps(parts,sort_keys=True).encode()).hexdigest()


def merge(base, current, proposal):
    result=deepcopy(proposal)
    conflicts=[]
    if current is None:
        return result, conflicts
    for key,old in current.items():
        if old==base.get(key):
            continue
        if proposal[key]!=old and proposal[key]!=base.get(key):
            conflicts.append(key)
        result[key]=deepcopy(old)
    return result,conflicts


def assess(active, tech, item, fact, links):
    item=normalize(item)
    warnings=[]
    if not fact or not fact["used"]:
        warnings.append("缺少生产使用证据，请确认适用范围。")
    if not item["guide"].strip() and not item["rules"] and not item["skills"]:
        warnings.append("没有项目提示、规则或流程。")
    if len(set(item["rules"]))<len(item["rules"]):
        warnings.append("存在重复规则。")
    if item["flags"]["protect"] and not item["protect"]:
        warnings.append("保护已开启但没有目标路径。")
    if not item["flags"]["protect"] and item["protect"]:
        warnings.append("路径保护未开启，所列路径不会被拦截。")
    if any(PurePosixPath(p)==PurePosixPath(".") for p in item["protect"]):
        warnings.append("保护路径覆盖整个项目，请确认是否必要。")
    names={kw.strip().casefold() for skill in item["skills"] for kw in skill["keywords"]}
    candidate={**active,tech:item}
    common=[]
    for name,other in candidate.items():
        if not other["on"]:
            continue
        common.extend(guidance(other,None)[0])
        if name==tech or not item["on"]:
            continue
        if item["flags"]["skills"] and other["flags"]["skills"] and any(
                kw.strip().casefold() in names for s in other["skills"] for kw in s["keywords"]):
            warnings.append(f"与 {name} 有相同触发词，可能同时加载流程。")
        if item["flags"]["protect"] and other["flags"]["protect"] and any(
                PurePosixPath(a).is_relative_to(b) or PurePosixPath(b).is_relative_to(a)
                for a in item["protect"] for b in other["protect"]):
            warnings.append(f"与 {name} 的保护范围重叠，停用单方可能仍会拦截。")
    length=len("\n".join(dict.fromkeys(common)))
    if length>3500:
        warnings.append("常驻内容超过 3500 字符，运行时会截断。")
    if item["on"] and item["flags"]["skills"] and any(
            length+len(s["name"])+1+sum(len(step)+4 for step in s["steps"])>3500
            for s in item["skills"]):
        warnings.append("部分流程可能超出上下文预算而跳过。")
    for peer in links.get(tech,{}).get("cooperates",[]):
        if not candidate.get(peer,{}).get("on"):
            warnings.append(f"协同项 {peer} 尚未启用。")
    return dict(warnings=warnings,characters=length)


def enrich(state, revisions, check_links):
    facts=state["facts"]
    active=state["active"]
    meta=state.get("origins",{})
    updates={}
    for tech in active:
        if state.get("dismissed",{}).get(tech)==[fingerprint(facts.get(tech)),revisions.get(tech)]:
            continue
        old=meta.get(tech)
        if not old:
            updates[tech]=["旧版记录，缺少生成依据"]
            continue
        reasons=[]
        if old["signature"]!=fingerprint(facts.get(tech)):
            reasons.append("项目证据有变化" if tech in facts else "技术未再检出，请核对后决定是否卸载")
        if old["template"]!=revisions.get(tech):
            reasons.append("通用模板已有新版本")
        if reasons:
            updates[tech]=reasons
    checks={}
    for tech,item in state["drafts"].items():
        checks[tech]=assess(active,tech,item,facts.get(tech),state.get("links",{}))
        try:
            check_links({**state,"active":{**active,tech:item}})
        except ValueError as exc:
            checks[tech]["warnings"].append(str(exc))
        pending=state.get("pending",{}).get(tech)
        if pending and pending["signature"]!=fingerprint(facts.get(tech)):
            checks[tech]["warnings"].append("生成后技术证据已变化，请核对草稿。")
    return dict(state,plans={t:plan(t,facts) for t in facts},quality=checks,updates=updates)
