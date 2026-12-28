"""Technology guidance for local drafting and grounded model requests."""
from .harness import draft, normalize

# Capability, rule, triggers, review step. These are instructions, not commands.
CATALOG = {
    "Java": ("编译兼容性", "使用语言特性前核对模块的 Java 编译目标。", ["Java", "JDK"], "核对编译目标和运行时版本，检查变更是否引入更高版本 API。"),
    "Maven": ("依赖治理", "修改依赖时沿用父 POM 和依赖管理中的版本策略。", ["Maven", "pom.xml"], "定位依赖所属模块，检查父级版本、作用域及传递依赖变化。"),
    "Spring Boot": ("配置与事务", "沿用当前模块的配置绑定和事务边界。", ["Spring", "事务"], "检查配置来源、代理调用路径及异常回滚条件。"),
    "Python": ("解释器兼容性", "新增语法或标准库调用前核对最低 Python 版本。", ["Python", "pyproject"], "核对支持版本和依赖声明，区分生产依赖与测试依赖。"),
    "FastAPI": ("接口契约", "修改路由时保持请求校验与响应模型一致。", ["FastAPI", "路由"], "检查依赖注入、异步调用和异常响应，列出受影响的接口。"),
    "Django": ("模型迁移", "模型字段变化时检查迁移及既有数据兼容性。", ["Django", "迁移"], "检查迁移依赖、历史数据默认值和回退路径。"),
    "JavaScript": ("模块边界", "遵循所在包的模块格式和导出约定。", ["JavaScript", "ESM"], "定位调用方，检查导入路径、导出兼容性和异步错误处理。"),
    "TypeScript": ("类型契约", "保留公开类型约束，避免无依据的类型断言。", ["TypeScript", "类型"], "检查输入边界、空值分支和下游类型兼容性。"),
    "Node.js": ("运行时兼容性", "核对 Node.js 引擎范围后再使用内置模块的新特性。", ["Node.js", "node:"], "确认运行环境支持该 API，检查资源释放及错误分支。"),
    "Vue": ("组件契约", "保持组件的属性、事件和响应式状态约定。", ["Vue", ".vue"], "核对组件调用点、事件参数和副作用清理。"),
    "React": ("组件生命周期", "遵守 Hooks 调用顺序，保持组件对外属性兼容。", ["React", "useEffect"], "核对依赖数组、状态更新和卸载清理。"),
    "Redis": ("键与生命周期", "复用项目现有 Redis 键规则与客户端封装。", ["Redis", "缓存"], "确认键作用域、过期策略、数据更新后的处理与失败回退。"),
    "MySQL": ("查询与索引", "数据库访问沿用项目已有的参数绑定方式。", ["MySQL", "索引"], "检查查询过滤条件、索引与事务影响，区分驱动和数据库版本。"),
    "PostgreSQL": ("查询与事务", "复用参数化查询和既有连接管理方式。", ["PostgreSQL", "psycopg"], "核对参数类型、事务边界及锁的影响，区分驱动和数据库版本。"),
    "RabbitMQ": ("消息可靠性", "变更消费逻辑时保留项目约定的确认与重试语义。", ["RabbitMQ", "消息队列"], "核对幂等性、重试上限、失败消息处理和确认时机。"),
}

PAIRS = {
    "Spring Boot": ["Java", "Maven", "Redis", "RabbitMQ", "MySQL", "PostgreSQL"],
    "Java": ["Maven"],
    "FastAPI": ["Python", "Redis", "MySQL", "PostgreSQL"],
    "Django": ["Python", "Redis", "MySQL", "PostgreSQL"],
    "Vue": ["JavaScript", "TypeScript", "Node.js"],
    "React": ["JavaScript", "TypeScript", "Node.js"],
    "Node.js": ["JavaScript", "TypeScript"],
}


def plan(tech, facts):
    fact = facts.get(tech, {})
    rows = fact.get("evidence", [])
    kinds = {e["kind"] for e in rows}
    used = fact.get("used", False)
    if used:
        descriptions={"usage":"调用了相关 API","configured":"包含相关配置","import":"已在源码中导入",
                      "source":"存在相关源码","compiler":"声明了编译目标","build":"检测到构建入口"}
        status="推荐"
        reason="，".join(label for kind,label in descriptions.items() if kind in kinds) or "存在使用记录"
    elif kinds and kinds <= {"test", "locked"} and "test" in kinds:
        status, reason = "仅测试", "只在测试范围发现用法"
    elif rows:
        status, reason = "待确认", "仅有依赖或锁文件记录，未确认生产用法"
    else:
        status, reason = "无证据", "当前快照未识别该技术"
    refs = [i for i,e in enumerate(rows) if e["kind"] in (
        {"usage","source","import","configured","compiler","build"} if used else kinds)]
    modules = {m for m,v in fact.get("modules",{}).items() if v["used"]}
    peers = []
    for other, info in facts.items():
        if other not in PAIRS.get(tech,[]) and tech not in PAIRS.get(other,[]):
            continue
        common = modules.intersection(m for m,v in info.get("modules",{}).items() if v["used"])
        if common:
            peers.append(other)
    return dict(status=status,reason=reason,refs=refs[:4],peers=sorted(peers),
                capability=CATALOG[tech][0] if tech in CATALOG else "项目提示")


def local(tech, facts, template):
    item = draft(tech)
    fact = facts.get(tech, {})
    info = plan(tech,facts)
    if fact:
        item["guide"] = f"{tech} · {info['reason']}。"
        examples = []
        for module, details in fact.get("modules",{}).items():
            if fact["used"] and not details["used"]:
                continue
            versions = " / ".join(details["versions"])
            examples.append(("根模块" if module=="." else module) + (f"（{versions}）" if versions else ""))
        if examples:
            item["guide"] += "请在以下模块核对相关用法：" + "、".join(examples[:6])[:700] + "。"
        if not fact["used"]:
            item["guide"] += "确认使用场景前，不向生产代码引入此依赖。"
        elif tech in CATALOG:
            name,rule,keywords,step = CATALOG[tech]
            item["rules"] = [rule]
            item["skills"] = [dict(name=tech+" · "+name,keywords=keywords,steps=[step])]
    if template:
        item["guide"] = template
    return normalize(item)
