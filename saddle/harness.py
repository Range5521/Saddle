"""Single validation boundary for stored and proposed Harness definitions."""
from pathlib import PurePosixPath

LEGACY = {"guide", "protect", "on", "flags"}
SWITCHES = ("guide", "rules", "skills", "protect", "feedback")
GENERATION = (
    '依照 modules 和 evidence 限定适用范围。仅声明或测试的依赖不能视作生产用法，clientVersion 不是服务端版本。'
    '仅返回 JSON {"guide":"中文项目提示","rules":["常驻规则"],'
    '"skills":[{"name":"流程名","keywords":["触发词"],"steps":["操作说明"]}],'
    '"protect":["相对路径"]}。无证据时数组留空。规则和流程各不超过 8 项，'
    '单项流程的关键词和步骤各 1 到 8 条。不要提供命令或开关。'
)


def text(value, limit, label):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\0" in value:
        raise ValueError(f"{label} 需要 1 至 {limit} 字符的非空文本")


def texts(values, label, limit=300, minimum=0):
    if not isinstance(values, list) or not minimum <= len(values) <= 8:
        raise ValueError(f"{label} 需要 {minimum} 至 8 项")
    for value in values:
        text(value, limit, label)


def normalize(item):
    if not isinstance(item, dict):
        raise ValueError("Harness 需要 JSON 对象")
    if set(item) == LEGACY:
        old = item["flags"]
        if not isinstance(old, dict) or set(old) != {"guide", "protect", "feedback"}:
            raise ValueError("旧版开关无效")
        item = dict(item, schema=1, rules=[], skills=[],
                    flags=dict(old, rules=False, skills=False))
    if set(item) != LEGACY | {"schema", "rules", "skills"} or type(item["schema"]) is not int or item["schema"] != 1:
        raise ValueError("不支持的 Harness 版本或字段")
    if not isinstance(item["guide"], str) or len(item["guide"]) > 3000:
        raise ValueError("guide 最多 3000 字符")
    flags = item["flags"]
    if not isinstance(flags, dict) or set(flags) != set(SWITCHES) or any(
        type(b) is not bool for b in [item["on"], *flags.values()]
    ):
        raise ValueError("开关字段缺失、未知或不是布尔值")
    if not isinstance(item["protect"], list):
        raise ValueError("protect 需要相对路径列表")
    for path in item["protect"]:
        if (not isinstance(path, str) or not path.strip() or PurePosixPath(path).is_absolute()
                or ".." in PurePosixPath(path).parts or any(c in path for c in ":\\\0")):
            raise ValueError("仅允许项目相对路径，用 / 分隔")
    texts(item["rules"], "常驻规则")
    if not isinstance(item["skills"], list) or len(item["skills"]) > 8:
        raise ValueError("最多 8 个流程")
    names = set()
    for skill in item["skills"]:
        if not isinstance(skill, dict) or set(skill) != {"name", "keywords", "steps"}:
            raise ValueError("流程仅允许 name、keywords 和 steps")
        text(skill["name"], 80, "流程名")
        name = skill["name"].strip().casefold()
        if name in names:
            raise ValueError("流程名重复")
        names.add(name)
        texts(skill["keywords"], "关键词", 64, 1)
        texts(skill["steps"], "步骤", 300, 1)
    return item


def draft(tech):
    return normalize(dict(schema=1, on=True, flags={k:k != "protect" for k in SWITCHES},
                          guide=f"{tech}：遵循项目已有封装。修改前请核对模块及技术版本。",
                          rules=[], skills=[], protect=[]))


def apply_proposal(item, reply):
    if not isinstance(reply, dict) or set(reply) not in (
        {"guide", "protect"}, {"guide", "protect", "rules", "skills"}
    ):
        raise ValueError("模型返回字段无效")
    return normalize({**item, **reply})


def normalize_state(state):
    for field in ("drafts", "active", "baseline", "suggested"):
        for tech, item in state.get(field, {}).items():
            state[field][tech] = normalize(item)
    for tech, items in state.get("history", {}).items():
        state["history"][tech] = [normalize(item) for item in items]
    return state


def guidance_parts(item, prompt):
    """Return mandatory text separately so optional procedures never displace it."""
    flags = item["flags"]
    common, selected = [], []
    if flags["rules"]:
        common.extend((f"rule:{i}", rule) for i,rule in enumerate(item["rules"]))
    if flags["guide"] and item["guide"]:
        common.append(("guide", item["guide"]))
    if flags["skills"] and isinstance(prompt, str):
        query = prompt.casefold()
        for i,skill in enumerate(item["skills"]):
            if any(k.strip().casefold() in query for k in skill["keywords"]):
                selected.append((f"skill:{i}",skill["name"] + "\n" + "\n".join(
                    f"{i}. {step}" for i, step in enumerate(skill["steps"], 1))))
    return common, selected


def guidance(item, prompt):
    common, selected = guidance_parts(item, prompt)
    return [value for _,value in common], [value for _,value in selected]
