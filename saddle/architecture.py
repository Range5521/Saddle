"""Bounded, local Python flow evidence. Never evaluate expressions or import modules."""
import ast
from collections import defaultdict, deque
from pathlib import PurePosixPath

FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)


def strings(node):
    if isinstance(node, (ast.Tuple, ast.List)) and len(node.elts)<=128 and all(
        isinstance(v, ast.Constant) and isinstance(v.value, str)
        and v.value.isidentifier() and len(v.value) <= 80 for v in node.elts
    ):
        return [v.value for v in node.elts]


def branches(fn):
    """Only accept a complete chain of simple guards and literal returns."""
    args = fn.args.posonlyargs + fn.args.args
    if not args:
        return []
    body = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
    if len(body)>128:
        return []
    result = []
    for i, stmt in enumerate(body):
        if isinstance(stmt, ast.If) and not stmt.orelse and len(stmt.body) == 1:
            test = stmt.test
            if not (isinstance(test, ast.Compare) and len(test.ops) == 1
                    and isinstance(test.left, ast.Name) and test.left.id == args[0].arg):
                return []
            rhs = test.comparators[0]
            if isinstance(test.ops[0], ast.In):
                cases = strings(rhs)
            elif isinstance(test.ops[0], ast.Eq):
                cases = strings(ast.List(elts=[rhs]))
            else:
                return []
            if not cases:
                return []
            ret = stmt.body[0]
        elif i == len(body)-1:
            ret, cases = stmt, []
        else:
            return []
        selected = strings(ret.value) if isinstance(ret, ast.Return) else None
        if selected is None:
            return []
        result.append(dict(cases=cases, selected=selected, line=ret.lineno))
    return result if result and not result[-1]["cases"] else []


def dispatch(loop, route, alias):
    source = loop.iter
    mapping = isinstance(source, ast.Call) and isinstance(source.func, ast.Attribute) and source.func.attr == "items"
    if mapping:
        source = source.func.value
    if not (isinstance(source, ast.Attribute) and source.attr == "AGENTS"
            and isinstance(source.value, ast.Name) and source.value.id == alias
            and isinstance(loop.target, ast.Tuple) and len(loop.target.elts) == (2 if mapping else 3)
            and all(isinstance(n, ast.Name) for n in loop.target.elts)):
        return False
    code, *_, fn = (n.id for n in loop.target.elts)
    guard = loop.body[0]
    if not (isinstance(guard, ast.If) and isinstance(guard.test, ast.Compare)
            and len(guard.test.ops) == 1 and isinstance(guard.test.ops[0], ast.NotIn)
            and isinstance(guard.test.left, ast.Name) and guard.test.left.id == code
            and isinstance(guard.test.comparators[0], ast.Name)
            and guard.test.comparators[0].id == route and isinstance(guard.body[0], ast.Continue)):
        return False
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and (
        n.func.id == fn or (n.func.id in ("invoke_agent", "invoke") and len(n.args) >= 4
        and isinstance(n.args[3], ast.Name) and n.args[3].id == fn)) for n in ast.walk(loop))


def profile(fn, file, module, arg):
    reads, writes = set(), set()
    stack = list(fn.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.ClassDef,ast.Lambda,*FUNCTION)):
            continue
        field = None
        if isinstance(node,ast.Subscript) and isinstance(node.value,ast.Name) and node.value.id==arg:
            field = node.slice
        elif (isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="get"
              and isinstance(node.func.value,ast.Name) and node.func.value.id==arg and node.args):
            field = node.args[0]
        if isinstance(field,ast.Constant) and isinstance(field.value,str) and field.value.isidentifier():
            dest = writes if isinstance(node,ast.Subscript) and not isinstance(node.ctx,ast.Load) else reads
            dest.add(field.value)
        stack.extend(ast.iter_child_nodes(node))
    return dict(name=fn.name,file=file,line=fn.lineno,module=module,reads=sorted(reads)[:64],
                writes=sorted(writes)[:64],asynchronous=isinstance(fn,ast.AsyncFunctionDef),
                candidate=fn.name.lower().endswith("_agent") or fn.name.lower().startswith("agent_")
                or any(isinstance(d,ast.Name) and d.id=="agent" for d in fn.decorator_list))


class Architecture:
    def __init__(self):
        self.functions = {}
        self.entries = []
        self.loops = []
        self.routes = {}
        self.profiles = {}
        self.truncated = False

    def collect(self, tree, file, module):
        imports, web = {}, set()
        sdk_calls = {x.asname or x.name for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)
                     and n.module=="saddle_runtime" for x in n.names if x.name=="invoke"}
        for n in tree.body:
            if isinstance(n, ast.ImportFrom):
                for ref in n.names:
                    name = ref.asname or ref.name
                    if n.module in ("fastapi", "flask") and ref.name in ("FastAPI","APIRouter","Flask","Blueprint"):
                        web.add(name)
                    if n.level:
                        parent = PurePosixPath(file).parent
                        for _ in range(n.level-1):
                            parent = parent.parent
                        imports[name] = (parent / (n.module or "").replace(".", "/") / (ref.name+".py")).as_posix()
                    else:
                        imports[name] = "/" + ((n.module or "").replace(".", "/") + "/" + ref.name + ".py").lstrip("/")
            elif isinstance(n, ast.Import):
                for ref in n.names:
                    if ref.asname or "." not in ref.name:
                        imports[ref.asname or ref.name] = "/" + ref.name.replace(".", "/") + ".py"
        apps = {n.targets[0].id for n in tree.body if isinstance(n, ast.Assign)
                and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.Call)
                and isinstance(n.value.func, ast.Name) and n.value.func.id in web}
        has_registry = any(isinstance(n,ast.Name) and n.id=="AGENTS" and isinstance(n.ctx,ast.Store)
                           for n in ast.walk(tree))
        for fn in tree.body:
            if not isinstance(fn, FUNCTION):
                continue
            if len(self.functions) >= 5000:
                self.truncated = True
                return
            key = (file, fn.name)
            args = fn.args.posonlyargs + fn.args.args
            if len(args)==1 and (fn.name.lower().endswith("_agent") or fn.name.lower().startswith("agent_")
                                 or any(isinstance(d,ast.Name) and d.id=="agent" for d in fn.decorator_list)
                                 or has_registry):
                self.profiles[key] = profile(fn, file, module, args[0].arg)
            calls = self.functions[key] = {}
            def record(target):
                if len(calls) < 256:
                    calls[target] = None
                elif target not in calls:
                    self.truncated = True
            for deco in fn.decorator_list:
                if (isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute)
                        and isinstance(deco.func.value, ast.Name) and deco.func.value.id in apps
                        and deco.func.attr in ("get","post","patch","put","delete","route")):
                    self.entries.append(dict(module=module,file=file,line=deco.lineno,
                                             name=fn.name,method=deco.func.attr.upper()))
            rows = branches(fn)
            if rows:
                self.routes[key] = rows
            bindings = {}
            helpers = {n.name:n for n in fn.body if isinstance(n,FUNCTION)}
            stack = list(reversed(fn.body))
            while stack:
                n = stack.pop()
                if isinstance(n, (ast.ClassDef, ast.Lambda, *FUNCTION)):
                    continue
                if isinstance(n, ast.Call):
                    ref = n.func
                    if isinstance(ref, ast.Name):
                        if ref.id in helpers:
                            helper = helpers[ref.id]
                            if helper is not None:
                                helpers[ref.id] = None
                                stack.extend(reversed(helper.body))
                        else:
                            record((file,ref.id))
                    elif isinstance(ref, ast.Attribute) and isinstance(ref.value, ast.Name) and ref.value.id in imports:
                        record((imports[ref.value.id],ref.attr))
                if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
                    name = n.targets[0].id
                    bindings.pop(name,None)
                    if isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute):
                        ref = n.value.func
                        if isinstance(ref.value, ast.Name) and ref.value.id in imports:
                            bindings[name] = (ref.value.id,ref.attr)
                if isinstance(n, ast.For):
                    for route,(alias,method) in bindings.items():
                        if dispatch(n,route,alias):
                            wrapped = any(isinstance(c,ast.Call) and isinstance(c.func,ast.Name)
                                          and c.func.id in sdk_calls for c in ast.walk(n))
                            self.loops.append((key,module,n.lineno,imports[alias],method,wrapped))
                stack.extend(reversed(list(ast.iter_child_nodes(n))))

    def finish(self, agents):
        files = defaultdict(set)
        for file,_ in self.functions:
            parts = file.split("/")
            for i in range(max(0,len(parts)-8),len(parts)):
                files["/"+"/".join(parts[i:])].add(file)

        def resolve(path):
            if not path.startswith("/"):
                return path
            matches = files.get(path,())
            return next(iter(matches)) if len(matches)==1 else None

        edges = defaultdict(list)
        for key, calls in self.functions.items():
            for path,name in calls:
                target = (resolve(path), name)
                if target in self.functions:
                    edges[target].append(key)
        flows = []
        for key,module,line,path,method,wrapped in self.loops[:40]:
            registry = resolve(path)
            rows = self.routes.get((registry,method))
            codes = [a["code"] for a in agents.values() if a["file"] == registry]
            if not codes or not rows or any(set(r["selected"])-set(codes) for r in rows):
                continue
            positions = {c:i for i,c in enumerate(codes)}
            paths, queue = {key:[key[1]]}, deque([key])
            while queue and len(paths)<500:
                current = queue.popleft()
                if len(paths[current]) < 6:
                    for caller in edges[current]:
                        if caller not in paths:
                            paths[caller] = [caller[1]] + paths[current]
                            queue.append(caller)
            linked = [dict(e,chain=paths[e["file"],e["name"]]) for e in self.entries
                      if (e["file"],e["name"]) in paths]
            if len(linked)>20:
                self.truncated = True
            flows.append(dict(wrapped=wrapped,file=key[0],name=key[1],line=line,module=module,registry=registry,
                              method=method,entries=linked[:20],
                              routes=[dict(r,order=sorted(set(r["selected"]),key=positions.__getitem__)) for r in rows]))
        registered = {(a["file"],a["fn"]) for a in agents.values()}
        profiles = [dict(p,registered=k in registered) for k,p in self.profiles.items()
                    if k in registered or p["candidate"]]
        return dict(entries=self.entries[:200],flows=flows,profiles=profiles[:200],
                    truncated=self.truncated or len(profiles)>200 or len(self.entries)>200 or len(self.loops)>40)
