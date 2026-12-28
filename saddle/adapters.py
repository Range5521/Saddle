"""Manage only registered Saddle hook groups. No arbitrary paths from HTTP."""
import base64
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .codebuddy import settings, export_plugin
from .discovery import TOOLS, config_path, detect
from .store import home

ACTIONS = {"install","enable","disable","uninstall","restore"}


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else "absent"


def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise ValueError("配置存在重复键，已停止")
        result[k]=v
    return result


def read(path):
    if path.is_symlink() or path.parent.is_symlink() or path.parent.is_junction():
        raise ValueError("不自动修改链接配置")
    if not path.exists():
        return None
    limit=40_000_000 if path.parent==home()/"adapters" else 4_000_000
    if not path.is_file() or path.stat().st_size>limit:
        raise ValueError("配置不是普通文件或超过 4 MB")
    return path.read_bytes()


def parse(raw):
    if raw is None:
        return {}
    doc=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique)
    if not isinstance(doc,dict) or not isinstance(doc.get("hooks",{}),dict):
        raise ValueError("配置或 hooks 结构不兼容")
    return doc


def replace(path, before, after):
    if read(path)!=before:
        raise ValueError("配置已变化，请刷新")
    if before==after:
        return
    if after is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=".saddle-")
    tmp=Path(name)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(after)
            f.flush()
            os.fsync(f.fileno())
        if read(path)!=before:
            raise ValueError("配置已变化，请刷新")
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def inspect_groups(doc, groups, enabled):
    hooks=doc.get("hooks",{})
    for event,owned in groups.items():
        entries=hooks.get(event,[])
        if not isinstance(entries,list):
            raise ValueError(event+" 需要数组")
        if entries.count(owned[0])!=int(enabled):
            raise ValueError("Hook 已被手动修改、重复或移除，未自动覆盖")
        other=[g for g in entries if g!=owned[0]]
        if "saddle/entry.py" in json.dumps(other).replace("\\","/").replace("//","/").lower():
            raise ValueError("发现其他 Saddle 入口，请勿重复接入")


def encode(raw):
    if raw is None:
        return None
    if os.name=="nt":
        try:
            import win32crypt
            raw=win32crypt.CryptProtectData(raw,"Saddle settings",None,None,None,1)
        except Exception as exc:
            raise ValueError("Windows 备份加密失败，请检查 pywin32 和用户凭据") from exc
        return "dpapi:"+base64.b64encode(raw).decode("ascii")
    return base64.b64encode(raw).decode("ascii")


def decode(value):
    if value and value.startswith("dpapi:"):
        try:
            import win32crypt
            data=base64.b64decode(value[6:],validate=True)
            return win32crypt.CryptUnprotectData(data,None,None,None,1)[1]
        except Exception as exc:
            raise ValueError("无法解密备份，请使用原 Windows 用户") from exc
    return None if value is None else base64.b64decode(value,validate=True)


def change(agent,raw,doc,record,action):
    managed=record.get("managed")
    if action=="restore":
        undo=record.get("undo")
        if not undo or digest(raw)!=undo["after"]:
            raise ValueError("没有可用备份，或配置已被外部修改")
        return decode(undo["before"]),undo["managed"]
    enabled=bool(managed and managed["enabled"])
    if not managed and action!="install":
        raise ValueError("尚未安装")
    if managed and action=="install":
        raise ValueError("已安装，请勿重复接入")
    if action=="enable" and enabled or action=="disable" and not enabled:
        raise ValueError("开关状态未变化")
    if not managed:
        managed=dict(groups=settings(agent,home())["hooks"],enabled=False)
    else:
        managed=deepcopy(managed)
    groups=managed["groups"]
    inspect_groups(doc,groups,enabled)
    if action in ("install","enable"):
        if groups!=settings(agent,home())["hooks"]:
            raise ValueError("安装位置已改变，请卸载后重新安装")
        managed["original"]=encode(raw)
        hooks=doc.setdefault("hooks",{})
        for event,items in groups.items():
            hooks.setdefault(event,[]).extend(items)
        after=(json.dumps(doc,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()
        managed.update(enabled=True,installed=digest(after))
        return after,managed
    after=raw
    if enabled:
        original=decode(managed["original"])
        if digest(raw)==managed["installed"]:
            after=original
        else:
            initial=parse(original)
            for event,items in groups.items():
                doc["hooks"][event].remove(items[0])
                if not doc["hooks"][event] and event not in initial.get("hooks",{}):
                    del doc["hooks"][event]
            if not doc["hooks"] and "hooks" not in initial:
                del doc["hooks"]
            after=(json.dumps(doc,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()
        managed["enabled"]=False
    return after,None if action=="uninstall" else managed


def reconcile(record,raw):
    if "pending" in record:
        pending=record.pop("pending")
        if digest(raw)==pending["undo"]["after"]:
            return pending
        if digest(raw)!=pending["prior"]:
            raise ValueError("上次操作中断且文件已变化，需手动核对")
    return record


def manage(db,agent,action="status",expected=None):
    if agent not in TOOLS:
        raise ValueError("不支持管理此工具")
    path=config_path(agent)
    root=home()/"adapters"
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    journal=root/(agent+".json")
    with db:
        db.execute("BEGIN IMMEDIATE")
        raw=read(path)
        saved=read(journal)
        record=json.loads(saved) if saved else {}
        if record and record["path"]!=str(path):
            raise ValueError("配置目录与安装记录不同，已停止")
        record=reconcile(record,raw)
        token=digest(json.dumps([str(path),digest(raw),digest(saved)]).encode())
        doc=parse(raw)
        managed=record.get("managed")
        groups=managed["groups"] if managed else settings(agent,home())["hooks"]
        enabled=bool(managed and managed["enabled"])
        inspect_groups(doc,groups,enabled)
        if action=="status":
            return dict(config=str(path),token=token,events=list(groups),
                        command=groups["PreToolUse"][0]["hooks"][0]["command"],
                        state="enabled" if enabled else "disabled" if managed else "absent",
                        restore=bool(record.get("undo") and record["undo"]["after"]==digest(raw)),
                        outdated=groups!=settings(agent,home())["hooks"])
        if action not in ACTIONS or expected!=token:
            raise ValueError("操作无效或配置已变化，请刷新后重试")
        for (project,) in db.execute("SELECT root FROM projects"):
            if path.resolve().is_relative_to(Path(project)):
                raise ValueError("配置在已注册项目内，已停止")
        after,new=change(agent,raw,doc,record,action)
        if after is not None and len(after)>4_000_000:
            raise ValueError("写入后配置将超过 4 MB，已停止")
        next_record=dict(path=str(path),managed=new,prior=digest(raw),
                         undo=dict(before=encode(raw),after=digest(after),managed=managed))
        pending=json.dumps(dict(record,path=str(path),pending=next_record)).encode()
        if len(pending)>40_000_000:
            raise ValueError("恢复记录过大，已停止")
        replace(journal,saved,pending)
        replace(path,raw,after)
        replace(journal,pending,json.dumps(next_record).encode())
    return manage(db,agent)


def managed_enabled(agent):
    saved=read(home()/"adapters"/(agent+".json"))
    if not saved:
        return False
    record=json.loads(saved)
    if "pending" in record:
        record=reconcile(record,read(Path(record["path"])))
    return bool((record.get("managed") or {}).get("enabled"))


def health(agent, extended=False):
    plugin = agent=="workbuddy"
    if agent not in TOOLS and not plugin:
        raise ValueError("不支持本地自检")
    with tempfile.TemporaryDirectory() as folder:
        base=Path(folder).resolve()
        project=base/"project"
        project.mkdir()
        data=base/"data"
        env=dict(os.environ,SADDLE_HOME=str(data),PYTHONIOENCODING="utf-8")
        # Create fixture through the CLI, leaving the server's environment untouched.
        entry=Path(__file__).with_name("entry.py").resolve()
        def call(args,payload=None):
            result=subprocess.run([sys.executable,*args],env=env,timeout=10,
                                  cwd=entry.parents[1],input=json.dumps(payload).encode(),
                                  capture_output=True,check=True)
            return result.stdout
        args=["-m","saddle","local",str(project),"Probe"]
        item=json.loads(call(args))["drafts"]["Probe"]
        item.update(guide="SADDLE_PROBE",protect=["protected"])
        item["flags"]["protect"]=True
        call(["-m","saddle","approve",str(project),"Probe",json.dumps(item)])
        # Use the same install path as a real adapter, only against the fixture.
        for key,(_,variable,_,_) in TOOLS.items():
            env[variable]=str(base/key)
        if plugin:
            dest=export_plugin(base/"plugin")
            manifest=json.loads((dest/".codebuddy-plugin/plugin.json").read_text("utf8"))
            hooks=json.loads((dest/"hooks/hooks.json").read_text("utf8"))
            cmd=[str(entry)]
            agent="codebuddy"
        else:
            rows=json.loads(call(["-m","saddle","adapters"]))
            token=next(row["token"] for row in rows if row["agent"]==agent)
            call(["-m","saddle","adapter",agent,"install",token])
            cmd=[str(entry),agent,base64.urlsafe_b64encode(str(data).encode()).decode()]
        start="UserPromptSubmit" if agent=="codebuddy" else "SessionStart"
        note=call(cmd,dict(cwd=str(project),hook_event_name=start))
        def event(name,target,tool="Write",operation="Add File"):
            patch=agent=="codex"
            command="*** Begin Patch\n*** "+operation+": "+target+"\n*** End Patch"
            return json.loads(call(cmd,dict(cwd=str(project),hook_event_name=name,
                tool_name="apply_patch" if patch else tool,
                tool_input={"command":command} if patch else {"file_path":target})))
        def denied(result):
            return result.get("hookSpecificOutput",{}).get("permissionDecision")=="deny"
        blocked=event("PreToolUse","protected/test")
        (project/"empty").touch()
        feedback=event("PostToolUse","empty")
        checks=dict(context=b"SADDLE_PROBE" in note,deny=denied(blocked),
                    feedback=bool(feedback.get("hookSpecificOutput",{}).get("additionalContext")))
        if plugin:
            checks.update(manifest=manifest.get("name")=="saddle",hooks=hooks==settings())
        if extended:
            checks["outside"]=call(cmd,dict(cwd=str(base),hook_event_name=start)).strip() in (b"",b"{}")
            checks["ordinary"]=not event("PreToolUse","ordinary.txt")
            if agent=="codex":
                for label,verb in (("update","Update File"),("delete","Delete File"),("move","Move to")):
                    checks[label]=denied(event("PreToolUse","protected/test",operation=verb))
            else:
                for tool in ("Edit","MultiEdit"):
                    checks[tool]=denied(event("PreToolUse","protected/test",tool))
            def toggle():
                call(["-m","saddle","toggle",str(project),"Probe",json.dumps("protect")])
            toggle()
            checks["off"]=not event("PreToolUse","protected/test")
            toggle()
            checks["on"]=denied(event("PreToolUse","protected/test"))
            if plugin:
                return checks
            row=next(r for r in json.loads(call(["-m","saddle","adapters"])) if r["agent"]==agent)
            call(["-m","saddle","adapter",agent,"uninstall",row["token"]])
            checks["cached"]=not event("PreToolUse","protected/test")
        return checks


def dispatch(db,action,tech="",value=None,**kwargs):
    if action=="adapters":
        rows=[]
        for agent in [*TOOLS,"workbuddy"]:
            info=detect(agent)
            if agent in TOOLS:
                try:
                    info.update(manage(db,agent))
                except (ValueError,OSError,KeyError,TypeError) as exc:
                    info.update(state="conflict",issue=str(exc))
                info["capabilities"]=capabilities(agent,info)
            rows.append(dict(agent=agent,extendedReplay=True,**info))
        return rows
    if action=="adapter-check":
        return health(tech,extended=value=="extended")
    if action=="adapter" and isinstance(value,dict):
        return manage(db,tech,value.get("operation"),value.get("token"))
    raise ValueError("未知适配器操作")


def capabilities(agent,info):
    """Configuration coverage, never a claim that a particular session loaded it."""
    active=info["state"]=="enabled" and not info.get("outdated")
    status="配置待客户端确认" if active else "未通过本配置启用"
    return {
        "提示与规则": ("提交提示" if agent=="codebuddy" else "会话开始")+" · "+status,
        "按需流程": status if agent=="codebuddy" else "降级 · 仅基础提示和规则，无关键词流程",
        "文件保护": ("apply_patch" if agent=="codex" else "Write / Edit / MultiEdit")+" · "+status,
        "执行后检查": "空文件反馈 · "+status,
        "终端和 MCP": "未覆盖",
    }
