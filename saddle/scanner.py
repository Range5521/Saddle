"""Deterministic, local evidence collection. Never execute project code."""
import ast
from .business import discover
from .architecture import Architecture
import os
from pathlib import Path
import re
from xml.etree.ElementTree import ParseError

from .manifests import NODE, PYTHON, SERVICES, maven, node_manifest, python_manifest, version

MANIFESTS = {"pom.xml","pyproject.toml","package.json","package-lock.json"}
SKIP = {"node_modules","target","build","vendor","dist","out","__pycache__",
        "venv","env","coverage","site-packages","generated","__generated__"}
JS = {".js",".jsx",".mjs",".cjs",".ts",".tsx",".mts",".cts",".vue"}
CONFIG = {"application.properties","application.yml","application.yaml"}
SIGNALS = {"source","build","compiler","import","usage","configured"}
TEST = re.compile(r"(^|/)(tests?|__tests__|spec|src/test)(/|$)|(^|/)test_|[._](spec|test)\.|_test\.py$|Test\.java$")
IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*(?:\(\s*)?|\brequire\s*\(\s*)["']([^"']+)["']""")
COMMENTS = re.compile(r"""(?P<quoted>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\x60(?:\\.|[^\x60\\])*\x60)|//[^\n]*|/\*[\s\S]*?\*/|<!--[\s\S]*?-->""")
JAVA = {
    "Spring Boot":(r"@SpringBootApplication\b|SpringApplication\.run","bootstrap"),
    "Redis":(r"\b(?:StringRedisTemplate|RedisTemplate|RedisConnectionFactory|RedisClient|RedissonClient|Jedis)\b","client"),
    "RabbitMQ":(r"\b(?:RabbitTemplate|RabbitListener)\b","messaging"),
    "MySQL":(r"\bcom\.mysql\.","driver"),
    "PostgreSQL":(r"\borg\.postgresql\.","driver"),
}


def strip_comments(source, strings=False):
    def replace(m):
        if m["quoted"] and not strings:
            return m[0]
        return " " + "\n"*m[0].count("\n")
    return COMMENTS.sub(replace,source)


def python_source(source, add, registry=None):
    add("Python","source",1)
    tree=ast.parse(source)
    if registry:
        registry(tree)
    aliases={}
    names={**PYTHON,"MySQLdb":"MySQL","mysql":"MySQL"}
    for node in ast.walk(tree):
        if isinstance(node,ast.ImportFrom) and node.module and not node.level:
            module=node.module.split(".")[0]
            if module in names:
                add(names[module],"import",node.lineno,package=module)
                for ref in node.names:
                    aliases[ref.asname or ref.name]=(names[module],ref.name)
        elif isinstance(node,ast.Import):
            for ref in node.names:
                module=ref.name.split(".")[0]
                if module in names:
                    aliases[ref.asname or module]=(names[module],None)
                    add(names[module],"import",node.lineno,package=module)
        elif isinstance(node,ast.Constant) and isinstance(node.value,str):
            for backend,tech in (("mysql","MySQL"),("postgresql","PostgreSQL")):
                if node.value=="django.db.backends."+backend:
                    add(tech,"configured",node.lineno,detail="Django backend")
    for node in ast.walk(tree):
        if not isinstance(node,ast.Call):
            continue
        ref=node.func
        func=getattr(ref,"attr",getattr(ref,"id",""))
        while isinstance(ref,ast.Attribute):
            ref=ref.value
        tech,original=aliases.get(getattr(ref,"id",""),(None,None))
        if isinstance(node.func,ast.Name) and original:
            func=original
        if tech and func in {"FastAPI","APIRouter","setup","Redis","from_url","connect","ConnectionPool"}:
            add(tech,"usage",node.lineno,detail=func)


def source_file(path, source, add, registry=None):
    ext=path.suffix
    if ext==".py":
        return python_source(source,add,registry)
    if path.name in CONFIG:
        for line,text in enumerate(source.splitlines(),1):
            if text.lstrip().startswith(("#","!")):
                continue
            for token,tech in (("jdbc:mysql:","MySQL"),("jdbc:postgresql:","PostgreSQL"),
                               ("spring.data.redis.","Redis"),("spring.redis.","Redis")):
                if token in text:
                    add(tech,"configured",line,detail="Spring configuration")
        return
    if ext==".java":
        add("Java","source",1)
        code=strip_comments(source,True)
        for tech,(pattern,detail) in JAVA.items():
            match=re.search(pattern,code)
            if match:
                add(tech,"usage",code.count("\n",0,match.start())+1,detail=detail)
        return
    code=strip_comments(source)
    if ext==".vue":
        add("Vue","source",1)
        if re.search(r"""<script[^>]*lang=['"]tsx?['"]""",code):
            add("TypeScript","source",1)
    else:
        add("TypeScript" if ext.endswith(("ts","tsx")) else "JavaScript","source",1)
    # Ignore import-like examples inside strings; keep actual specifiers.
    literals=iter(COMMENTS.finditer(code))
    literal=next(literals,None)
    for match in IMPORT.finditer(code):
        while literal and literal.end()<=match.start():
            literal=next(literals,None)
        if literal and literal.start()<=match.start():
            continue
        dep=match[1].split("/")[0]
        line=code.count("\n",0,match.start())+1
        if dep in NODE:
            add(NODE[dep],"import",line,package=dep)
        elif dep.startswith("node:") or dep in ("fs","path","http","os","crypto","stream"):
            add("Node.js","import",line,detail="builtin")
        elif dep=="react-dom":
            add("React","import",line,package=dep)


def report(root):
    root=Path(root).resolve(strict=True)
    facts, warnings, modules, parents = {}, [], {}, {}
    skip=SKIP | {x.strip() for x in os.getenv("SADDLE_EXCLUDE","").split(",")}

    def warn(file, reason):
        warnings.append({"file":file,"reason":reason})

    def add(tech,kind,line=None,spec="",package="",detail=""):
        row=facts.setdefault(tech,dict(versions=[],used=False,evidence=[],modules={}))
        mod=row["modules"].setdefault(module,dict(versions=[],used=False,kinds=[],count=0))
        if is_test and kind in SIGNALS:
            kind="test"
        if kind in SIGNALS:
            mod["used"]=row["used"]=True
        if kind not in mod["kinds"]:
            mod["kinds"].append(kind)
        mod["count"]+=1
        ev=dict(file=rel,module=module,kind=kind)
        if line:
            ev["line"]=line
        if package:
            ev["package"]=package
        if detail:
            ev["detail"]=detail
        ver=version(spec)
        if ver:
            if tech in SERVICES:
                ev["dependencyVersion" if package.startswith("spring-") else "clientVersion"]=ver
            else:
                ev["version"]=ver
                for dest in (row,mod):
                    if ver not in dest["versions"]:
                        dest["versions"].append(ver)
        # Keep representative evidence per module and kind even in large trees.
        key=(module,kind,detail,package,ver)
        if key not in evidence.setdefault(tech,set()):
            evidence[tech].add(key)
            row["evidence"].append(ev)

    architecture=Architecture()
    agents={}
    duplicates=set()
    def registry(tree):
        if is_test:
            return
        architecture.collect(tree,rel,module)
        for key, spec in discover(tree, rel):
            if key in agents or key in duplicates:
                duplicates.add(key)
                agents.pop(key,None)
                warn(rel,"Agent 标识重复，已跳过")
            else:
                agents[key]=spec

    evidence={}
    for folder,dirs,files in os.walk(root,onerror=lambda _:warn(".","部分目录不可读")):
        here=Path(folder)
        dirs[:]=sorted(d for d in dirs if d not in skip and not d.startswith(".")
                        and not (here/d).is_symlink() and not (here/d).is_junction())
        files=sorted(f for f in files if not f.startswith(".") and f not in skip and not (here/f).is_symlink())
        manifests=[f for f in files if f in MANIFESTS or re.fullmatch(r"requirements[\w.-]*\.txt",f)]
        module=here.relative_to(root).as_posix() if manifests else modules.get(here.parent,".")
        modules[here]=module
        parents[here]=parents.get(here.parent,{})
        for name in manifests+[f for f in files if f in CONFIG or Path(f).suffix in JS|{".java",".py"}]:
            path=here/name
            rel=path.relative_to(root).as_posix()
            is_test=bool(TEST.search(rel))
            try:
                if not path.is_file():
                    continue
                if path.stat().st_size> (8000000 if name=="package-lock.json" else 1000000):
                    warn(rel,"超过扫描大小限制")
                    continue
                source=path.read_text("utf-8-sig")
                if name=="pom.xml":
                    parents[here]=maven(source,add,parents[here])
                elif name in ("package.json","package-lock.json"):
                    node_manifest(name,source,add)
                elif name in manifests:
                    python_manifest(name,source,add)
                else:
                    source_file(path,source,add,registry)
            except (OSError,ValueError,SyntaxError,ParseError,TypeError,AttributeError,RecursionError):
                warn(rel,"读取或解析失败")
    for row in facts.values():
        for mod in row["modules"].values():
            mod["kinds"].sort()
            mod["versions"].sort()
        row["versions"].sort()
    return dict(facts=facts,warnings=warnings,agents=agents,architecture=architecture.finish(agents))


def scan(root):
    return report(root)["facts"]
