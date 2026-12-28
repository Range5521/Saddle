import json, os, sqlite3, secrets
from pathlib import Path
from .analysis import report, model
from .harness import GENERATION, apply_proposal, normalize, normalize_state
from .knowledge import local, plan
from .evaluation import enrich, fingerprint, merge, assess
from . import benchmark, monitor, transfer, observations, business, traces, team


def home():
    return Path(os.getenv("SADDLE_HOME", Path.home()/".saddle")).resolve()


def connect():
    home().mkdir(mode=0o700,parents=True,exist_ok=True)
    db=sqlite3.connect(home()/"state.db",timeout=3)
    db.execute("CREATE TABLE IF NOT EXISTS projects(root TEXT PRIMARY KEY, body TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS templates(tech TEXT, rev INTEGER, guide TEXT, PRIMARY KEY(tech,rev))")
    db.execute("""CREATE TABLE IF NOT EXISTS watches(root TEXT PRIMARY KEY, checked INTEGER,
               changes TEXT DEFAULT '[]', problem TEXT DEFAULT '')""")
    db.execute("""CREATE TABLE IF NOT EXISTS trials(id INTEGER PRIMARY KEY, root TEXT, tech TEXT,
               revision TEXT, created INTEGER, result TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS trial_history ON trials(root,tech,revision,id)")
    db.execute("""CREATE TABLE IF NOT EXISTS integrations(
        root TEXT PRIMARY KEY, file TEXT, original BLOB, patched BLOB, sdk BLOB)""")
    observations.install(db)
    traces.install(db)
    return db


def snapshot(db):
    return {root:[normalize(i) for i in json.loads(body)["active"].values()]
            for root,body in db.execute("SELECT root,body FROM projects")}


def check_links(state):
    active=state["active"]
    visiting=set()
    done=set()

    def visit(t):
        if t in visiting:
            raise ValueError("循环依赖 "+t)
        if t in done:
            return
        if not active.get(t,{}).get("on"):
            raise ValueError("依赖未启用 "+t)
        visiting.add(t)
        link=state.get("links",{}).get(t,{})
        for conflict in link.get("conflicts",[]):
            if active.get(conflict,{}).get("on"):
                raise ValueError("冲突 "+conflict)
        for required in link.get("requires",[]):
            visit(required)
        visiting.remove(t)
        done.add(t)

    for t,item in active.items():
        if item["on"]:
            visit(t)


def run(db,action,root="",tech="",value=None,review=None):
    if action=="watches":
        return monitor.status(db)
    if action=="watch":
        monitor.configure(db,root,value)
        return monitor.status(db)
    if action=="library":
        return db.execute("SELECT tech,rev,guide FROM templates ORDER BY tech,rev DESC").fetchall()
    if action=="publish":
        if not tech or not isinstance(value,str) or not 0<len(value)<=3000:
            raise ValueError("仅接受人工确认的通用文本")
        with db:
            db.execute("INSERT INTO templates SELECT ?,COALESCE(MAX(rev),0)+1,? FROM templates WHERE tech=?",(tech,value,tech))
        return run(db,"library")
    if action=="list":
        return list(snapshot(db))
    if not root or not Path(root).is_absolute() or not Path(root).is_dir():
        raise ValueError("需要已存在的项目绝对路径")
    path=Path(root).resolve()
    if home().is_relative_to(path) or path.is_relative_to(home()):
        raise ValueError("数据目录与项目目录必须分离")
    root=str(path)
    if action=="canonical":
        return root
    row=db.execute("SELECT body FROM projects WHERE root=?",(root,)).fetchone()
    state=normalize_state(json.loads(row[0])) if row else dict(facts={},active={},drafts={},history={})
    active,drafts,facts=state["active"],state["drafts"],state["facts"]
    def view():
        revisions=dict(db.execute("SELECT tech,MAX(rev) FROM templates GROUP BY tech"))
        result=enrich(state,revisions,check_links)
        if db.execute("SELECT 1 FROM integrations WHERE root=?",(root,)).fetchone():
            result["integrationManaged"]=True
        return result

    if action in ("integration-preview","integration-install","integration-undo"):
        from . import integration
        if not row:
            raise ValueError("请先扫描项目")
        return integration.run(db,action,path,state,value)
    if action in ("traces","trace-enable","trace-clear"):
        if not row:
            raise ValueError("请选择已接入项目")
        return traces.run(db,action,root,value)
    if action in ("tracking","observations","clear-observations"):
        if not row:
            raise ValueError("请选择已接入项目")
        return observations.run(db,action,root,state,value)
    if action in ("benchmark","benchmark-run"):
        return benchmark.run(db,action,root,tech,state,value)
    if action=="show":
        return view()
    if action=="validate-package":
        transfer.unpack(tech,value)
        return True
    if action=="export":
        return transfer.package(tech,active[tech])
    if action in ("approve","reject") and review is not None:
        if review!=state.get("reviewIds",{}).get(tech,"legacy"):
            raise ValueError("草稿已被替换，请刷新并重新核对")
    if action in ("edit","local","generate","import","evolve"):
        state.setdefault("reviewIds",{})[tech]=secrets.token_hex(12)
        state.setdefault("reviewBase",{})[tech]=active.get(tech)
    if action in ("approve","reject"):
        base=state.get("reviewBase",{}).pop(tech,active.get(tech))
        if action=="approve" and base!=active.get(tech):
            raise ValueError("已批准的内容或开关已改变，请先核对新状态并重新生成或编辑草稿")
        state.get("reviewIds",{}).pop(tech,None)
    def generate_one(tech):
        template=db.execute("SELECT guide,rev FROM templates WHERE tech=? ORDER BY rev DESC LIMIT 1",(tech,)).fetchone()
        item=local(tech,facts,template[0] if template else None)
        if action=="generate":
            reply=model(GENERATION,dict(tech=tech,facts=facts[tech],template=item["guide"],
                                        plan=plan(tech,facts),rules=item["rules"],skills=item["skills"]))
            item=apply_proposal(item,reply)
        previous=state.get("baseline",{}).get(tech,{})
        state.setdefault("suggested",{})[tech]=item
        evidence=facts.get(tech,{}).get("evidence",[])
        refs=plan(tech,facts)["refs"]
        state.setdefault("pending",{})[tech]=dict(signature=fingerprint(facts.get(tech)),
            template=template[1] if template else None,source=action,
            evidence=[evidence[i] for i in refs] or evidence[:4])
        drafts[tech],conflict=merge(previous,active.get(tech),item)
        state.setdefault("conflicts",{})[tech]=conflict

    if action=="assess":
        result=assess(active,tech,value,facts.get(tech),state.get("links",{}))
        try:
            check_links({**state,"active":{**active,tech:value}})
        except ValueError as exc:
            result["warnings"].append(str(exc))
        return result
    if action in ("team-draft","team-approve","team-reject","team-switch","team-rollback"):
        if not row:
            raise ValueError("请先接入项目")
        if action not in ("team-reject",) and not (action=="team-switch" and isinstance(value,dict) and value.get("enabled") is False):
            if team.signatures(report(path)["agents"])!=team.signatures(state.get("business",{})):
                raise ValueError("节点发生变化，请重新扫描")
        team.operate(state,action,value)
    elif action in ("agent-evidence","agent-generate"):
        from . import proposals
        if not row or not isinstance(value,dict):
            raise ValueError("请先扫描项目并预览证据")
        def verify_source():
            fresh=report(path)
            if (team.signatures(fresh["agents"])!=team.signatures(state.get("business",{}))
                    or fresh["architecture"]!=state.get("architecture")
                    or fresh["facts"]!=facts or business.changes(state,fresh["agents"])):
                raise ValueError("项目证据已变化，请重新扫描并预览")
        verify_source()
        proposal_preview=proposals.preview(db,root,state,tech,value.get("history"))
        if action=="agent-evidence":
            return proposal_preview
        if value.get("review")!=proposal_preview["review"]:
            raise ValueError("预览已变化，请重新核对后再发送")
        answer=model(proposals.PROMPT,proposal_preview["facts"])
        verify_source()
        proposals.apply(state,tech,proposal_preview,answer)
    elif action in ("agent-upgrade","agent-draft","agent-approve","agent-reject","agent-switch","agent-remove"):
        if not row:
            raise ValueError("请先接入项目")
        if action in ("agent-draft","agent-approve"):
            fresh=report(path)["agents"]
            for key in value:
                if key not in fresh or state.get("business",{}).get(key,{}).get("signature")!=fresh[key]["signature"]:
                    raise ValueError("业务节点已变化，请重新扫描并核对")
        business.operate(state,action,tech,value)
        current = state.get("team",{}).get("active")
        if current and current["enabled"]:
            team.validate(current,state["business"])
    elif action in ("scan","check"):
        result=report(path)
        latest=result["facts"]
        changed=sorted(t for t in set(latest)|set(facts) if latest.get(t)!=facts.get(t))
        changed.extend(business.changes(state,result["agents"]))
        if "architecture" in state and state["architecture"]!=result["architecture"]:
            changed.append("项目架构")
        if action=="check":
            return changed
        state["changed"]=changed
        state["warnings"]=result["warnings"]
        state["architecture"]=result["architecture"]
        business.refresh(state,result["agents"])
        current = state.get("team",{}).get("active")
        if current and current["signatures"]!=team.signatures(state["business"]):
            current["enabled"]=False
        state["facts"]=latest
        if latest!=facts:
            state.pop("recommendations",None)
    elif action=="links":
        if not isinstance(value,dict) or set(value)-{"requires","conflicts","cooperates"} or any(
                not isinstance(v,list) or any(not isinstance(t,str) for t in v) for v in value.values()):
            raise ValueError("关系需要技术名称列表")
        if any(tech in peers for peers in value.values()):
            raise ValueError("不能关联自身")
        if set(value.get("requires",[])) & set(value.get("conflicts",[])):
            raise ValueError("同一项不能同时依赖和冲突")
        state.setdefault("links",{})[tech]=value
    elif action=="evolve":
        item, experiment=benchmark.run(db,action,root,tech,state,value)
        drafts[tech]=item
        # Keep the pre-existing generation baseline so later merges retain human changes.
        state.setdefault("suggested",{})[tech]=state.get("baseline",{}).get(tech,active[tech])
        origin=state.get("origins",{}).get(tech) or {}
        state.setdefault("pending",{})[tech]=dict(signature=origin.get("signature",fingerprint(facts.get(tech))),
            template=origin.get("template"),source="evolve",experiment=experiment,
            evidence=facts.get(tech,{}).get("evidence",[])[:4])
        state.setdefault("conflicts",{}).pop(tech,None)
    elif action=="import":
        if tech in drafts:
            raise ValueError("已有同名草稿，请先审核或拒绝")
        item=transfer.unpack(tech,value)
        drafts[tech]=item
        state.setdefault("suggested",{})[tech]=item
        state.setdefault("conflicts",{})[tech]=[k for k in item if tech in active and item[k]!=active[tech][k]]
        state.setdefault("pending",{})[tech]=dict(signature=fingerprint(facts.get(tech)),
            source="import",template=None,evidence=[])
    elif action=="edit":
        drafts[tech]=active[tech]
        state.setdefault("suggested",{})[tech]=state.get("baseline",{}).get(tech,active[tech])
        state.setdefault("pending",{})[tech]=state.get("origins",{}).get(tech)
        state.setdefault("conflicts",{}).pop(tech,None)
    elif action=="recommend":
        advice=model("仅对已扫描的技术按技术名返回推荐理由字符串映射，说明模块和证据局限。仅声明、锁定或测试依赖需明确区分。clientVersion 是客户端版本，不推断服务端版本。",
                     {t:dict(f,plan=plan(t,facts)) for t,f in facts.items()})
        if not isinstance(advice,dict) or any(t not in facts or not isinstance(v,str) or len(v)>1500
                                             for t,v in advice.items()):
            raise ValueError("推荐包含未知技术或格式错误，请重新生成")
        state["recommendations"]=advice
    elif action in ("generate","local"):
        generate_one(tech)
    elif action=="local-batch":
        if not isinstance(value,list) or not value:
            raise ValueError("请选择要生成的技术项")
        for name in value:
            if not facts.get(name,{}).get("used") or name in drafts or name in active:
                raise ValueError("技术已配置或不在推荐范围内，请刷新")
            state.setdefault("reviewIds",{})[name]=secrets.token_hex(12)
            state.setdefault("reviewBase",{})[name]=None
            generate_one(name)
    elif action=="reject":
        drafts.pop(tech)
        pending=state.get("pending",{}).get(tech)
        if pending and pending.get("source")!="evolve" and pending!=state.get("origins",{}).get(tech):
            state.setdefault("dismissed",{})[tech]=[pending["signature"],pending["template"]]
        for field in ("suggested","pending","conflicts"):
            state.get(field,{}).pop(tech,None)
    elif action in ("approve","toggle","rollback","remove"):
        history=state["history"].setdefault(tech,[])
        old=active.get(tech)
        origins=state.setdefault("origins",{})
        baseline=state.setdefault("baseline",{})
        revisions=state.setdefault("revisionInfo",{}).setdefault(tech,[])
        if old and action in ("approve","remove"):
            revisions.append([origins.get(tech),baseline.get(tech)])
        if action=="approve":
            state.get("dismissed",{}).pop(tech,None)
            proposed=drafts.pop(tech)
            baseline[tech]=state.get("suggested",{}).pop(tech,proposed)
            origins[tech]=state.get("pending",{}).pop(tech,None)
            state.get("conflicts",{}).pop(tech,None)
            item=normalize(value)
        elif action=="rollback":
            item=history.pop()
            origin,base=revisions.pop() if revisions else (None,None)
            origins[tech]=origin
            if base:
                baseline[tech]=base
            else:
                baseline.pop(tech,None)
        elif action=="toggle":
            item=active[tech]
            if value=="on":
                item["on"]=not item["on"]
            else:
                item["flags"][value]=not item["flags"][value]
        else:
            item=None
            origins.pop(tech,None)
            baseline.pop(tech,None)
        if old and action not in ("toggle","rollback"):
            history.append(old)
        if item is None:
            active.pop(tech,None)
        else:
            active[tech]=normalize(item)
    else:
        raise ValueError("未知操作")
    check_links(state)
    with db:
        if action=="scan":
            db.execute("UPDATE watches SET checked=NULL,changes='[]',problem='' WHERE root=?",(root,))
        if row:
            written=db.execute("UPDATE projects SET body=? WHERE root=? AND body=?",(json.dumps(state),root,row[0]))
            if not written.rowcount:
                raise ValueError("项目已更新，请刷新重试")
        else:
            db.execute("INSERT INTO projects VALUES(?,?)",(root,json.dumps(state)))
    return view()
