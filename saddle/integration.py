"""Local, review-bound installation for a single statically resolved dispatch loop."""
import ast
import difflib
from hashlib import sha256
import os
from pathlib import Path
import stat
import tempfile

from .scanner import report
from .architecture import dispatch
from .business import discover
from .team import signatures


def digest(data):
    return sha256(data).hexdigest()


def checked(root, rel):
    path = root / rel
    if (not path.is_relative_to(root) or path.resolve()!=path or path.is_symlink()
            or any(p.is_junction() or p.is_symlink() for p in path.parents if p!=root and p.is_relative_to(root))):
        raise ValueError("路径发生变化或包含链接")
    if path.exists() and (not path.is_file() or path.stat().st_nlink!=1):
        raise ValueError("目标必须为独立的普通文件")
    return path


def rewrite(data, flow):
    text = data.decode("utf-8-sig")
    tree = ast.parse(text)
    path = Path(flow["file"])
    reg = Path(flow["registry"])
    if path.parent!=reg.parent or not reg.stem.isidentifier() or path.name=="saddle_runtime.py":
        raise ValueError("仅支持同目录的独立注册表与调度器")
    if "saddle_runtime" in text or "invoke_agent" in text or "_saddle_" in text:
        raise ValueError("检测到已有运行时引用或命名冲突，不重复接入")
    functions = [f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name==flow["name"]]
    if len(functions)!=1:
        raise ValueError("请人工核对调度函数")
    fn = functions[0]
    loops = [n for n in fn.body if isinstance(n,ast.For) and n.lineno==flow["line"]]
    if len(loops)!=1:
        raise ValueError("仅支持同步函数内的直接调度循环")
    loop = loops[0]
    imports = {}
    for n in tree.body:
        if isinstance(n,ast.ImportFrom) and n.module is None and n.level==1:
            imports.update({x.asname or x.name:"." for x in n.names if x.name==reg.stem})
        if isinstance(n,ast.Import) and path.parent==Path("."):
            imports.update({x.asname or x.name:"" for x in n.names if x.name==reg.stem})
    code, *_, target = [v.id for v in loop.target.elts]
    aliases = [a for a in imports if dispatch(loop,loop.body[0].test.comparators[0].id,a)]
    if len(aliases)!=1:
        raise ValueError("无法确认注册表的导入方式")
    alias = aliases[0]
    calls = [n for n in ast.walk(loop) if isinstance(n,ast.Call)
             and isinstance(n.func,ast.Name) and n.func.id==target]
    if (len(calls)!=1 or calls[0].keywords or len(calls[0].args)!=1
            or not isinstance(calls[0].args[0],ast.Name) or calls[0].lineno!=calls[0].end_lineno):
        raise ValueError("仅支持一次直接的 fn(state) 调用")
    call = calls[0]
    if any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda,
                         ast.Yield,ast.YieldFrom,ast.AsyncFor,ast.Await))
           or (isinstance(n,ast.Constant) and n.lineno!=n.end_lineno)
           or (isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store) and n.id in (target,alias,code))
           for stmt in loop.body for n in ast.walk(stmt)):
        raise ValueError("存在嵌套作用域、多行常量或变量覆盖，请手动接入")
    lines = text.splitlines(keepends=True)
    if any("\t" in line[:len(line)-len(line.lstrip())] for line in lines):
        raise ValueError("请先统一为空格缩进")
    line = lines[call.lineno-1].encode()
    replacement = (f"invoke_agent(_saddle_root, {alias}.__file__, {code}, {target}, "
                   f"{call.args[0].id}, trace=_saddle_trace)")
    lines[call.lineno-1]=(line[:call.col_offset]+replacement.encode()+line[call.end_col_offset:]).decode()
    nl = "\r\n" if "\r\n" in text else "\n"
    pad = " "*loop.col_offset
    before = [f"from {imports[alias]}saddle_runtime import Trace as _saddle_Trace, invoke as invoke_agent",
              "from pathlib import Path as _saddle_Path",
              f"_saddle_root = _saddle_Path(__file__).resolve().parents[{len(path.parts)-1}]",
              "_saddle_trace = _saddle_Trace(_saddle_root)", "try:"]
    start, end = loop.lineno-1,loop.end_lineno
    block = "".join(pad+s+nl for s in before)
    block += "".join("    "+s for s in lines[start:end])
    if not block.endswith("\n"):
        block += nl
    block += pad+"finally:"+nl+pad+"    _saddle_trace.finish()"+(nl if lines[end-1].endswith("\n") else "")
    updated = "".join(lines[:start])+block+"".join(lines[end:])
    compile(updated,str(path),"exec")
    return updated.encode("utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf8")


def replace(path, old, new):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(new)
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        if path.is_symlink() or path.stat().st_nlink!=1 or path.read_bytes()!=old:
            raise ValueError("文件已变化，已停止覆盖")
        os.chmod(tmp,stat.S_IMODE(path.stat().st_mode))
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def run(db, action, root, state, token):
    row = db.execute("SELECT file, original, patched, sdk FROM integrations WHERE root=?",(str(root),)).fetchone()
    registry_hash = None
    if row:
        rel, original, patched, sdk = row
    else:
        current = report(root)
        flows = current["architecture"]["flows"]
        if len(flows)!=1 or current["architecture"]["truncated"]:
            raise ValueError("自动接入需要一个可完整定位的调度点")
        flow = flows[0]
        if signatures(current["agents"])!=signatures(state.get("business",{})) or flow not in state.get("architecture",{}).get("flows",[]):
            raise ValueError("节点或路由已变更，请重新扫描")
        rel = flow["file"]
        graph = checked(root,rel)
        original = graph.read_bytes()
        source = checked(root,flow["registry"]).read_bytes()
        registry_hash = digest(source)
        registry = ast.parse(source.decode("utf-8-sig"))
        tables = [n.value for n in registry.body if isinstance(n,(ast.Assign,ast.AnnAssign))
                  and any(isinstance(x,ast.Name) and x.id=="AGENTS" for x in
                          (n.targets if isinstance(n,ast.Assign) else [n.target]))]
        if len(tables)!=1 or not isinstance(tables[0],(ast.List,ast.Tuple,ast.Dict)):
            raise ValueError("注册表不是单一的静态声明")
        table = tables[0]
        size = len(table.keys) if isinstance(table,ast.Dict) else len(table.elts)
        records = dict(discover(registry,flow["registry"]))
        if len(records)!=size or any(current["agents"].get(k)!=v for k,v in records.items()):
            raise ValueError("注册表包含未知或重复节点，请手动接入")
        patched = rewrite(original,flow)
        sdk = Path(__file__).with_name("agent_runtime.py").read_bytes()
        compile(sdk,"saddle_runtime.py","exec")
    graph = checked(root,rel)
    runtime = checked(root,graph.with_name("saddle_runtime.py").relative_to(root))
    actual = graph.read_bytes()
    exists = runtime.exists()
    if row:
        if actual not in (original, patched) or (exists and runtime.read_bytes()!=sdk):
            raise ValueError("接入后文件已被修改，已保留现场与备份，请人工核对")
    elif exists or runtime.with_suffix("").exists():
        raise ValueError("已有同名运行时，禁止覆盖")
    before, after = (actual,original) if row else (original,patched)
    mode = "undo" if row else "install"
    review = digest(repr((str(root),rel,mode,exists,registry_hash,digest(before),digest(after),digest(sdk),
                         sorted(signatures(state.get("business",{})).items()))).encode())
    if action=="integration-preview":
        diff = "".join(difflib.unified_diff(before.decode("utf-8-sig").splitlines(True),
                        after.decode("utf-8-sig").splitlines(True),fromfile=rel,tofile=rel))
        return dict(mode=mode,file=rel,runtime=runtime.relative_to(root).as_posix(),
                    sdk=sdk.decode(),hash=digest(sdk),diff=diff,review=review)
    if token!=review or action!="integration-"+mode:
        raise ValueError("预览已失效，请重新核对差异")
    if row:
        if actual!=original:
            replace(graph,patched,original)
        if exists:
            if runtime.is_symlink() or runtime.read_bytes()!=sdk:
                raise ValueError("运行时已变化，保留备份")
            runtime.unlink()
        with db:
            db.execute("DELETE FROM integrations WHERE root=?",(str(root),))
    else:
        # Commit the recovery record before touching the project, including on process interruption.
        with db:
            db.execute("INSERT INTO integrations VALUES(?,?,?,?,?)",(str(root),rel,original,patched,sdk))
        created = False
        try:
            with runtime.open("xb") as f:
                created = True
                f.write(sdk)
            if digest(checked(root,flow["registry"]).read_bytes())!=registry_hash:
                raise ValueError("注册表已变化，请重新预览")
            replace(graph,original,patched)
        except Exception:
            if created and runtime.exists() and not runtime.is_symlink() and sdk.startswith(runtime.read_bytes()):
                runtime.unlink()
            if not runtime.exists() and graph.read_bytes()==original:
                with db:
                    db.execute("DELETE FROM integrations WHERE root=?",(str(root),))
            raise
    return dict(done=mode)
