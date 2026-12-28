# 07 Harness v1 实施记录

本阶段先统一草稿、批准、历史和运行时的数据校验，再为人工审核和按需加载接入相同定义，最后复测插件。保留现有技术名索引和项目级关系。版本号描述数据结构，模板修订号与技术版本保持独立。旧记录在读取时补充空能力，不自动授权或执行任何操作。

验收包含旧库读取与回滚、拒绝未知字段和嵌套命令、审核后规则生效、按提示命中流程、整体与内部开关、空文件反馈、临时浏览器审批和真实 CLI 隔离测试。

## 数据契约

saddle/harness.py 是定义入口。draft 创建完整结构，normalize 校验类型和白名单并返回标准记录，apply_proposal 只接受模型生成的内容字段。不要在适配器内给不可信字段赋予执行语义。

|字段|示例及约束|
|---|---|
|schema|整数 1，与模板修订号无关|
|on|整体布尔开关，关闭后不改变子开关|
|flags|guide、rules、skills、protect、feedback 五个布尔值|
|guide|基础项目提示，上限 3000 字符|
|rules|最多 8 条自然语言指导，每条最多 300 字符，不能保证强制执行|
|skills|最多 8 个具名流程，名称不能重复。每个包含 name、keywords、steps。每组关键词与步骤各 1 到 8 条|
|protect|相对路径数组，目录采用路径边界匹配。新建时默认关闭|

feedback 仍为内置空文件检查。Hook 注册和可执行代码归工具适配器管理，不能由模型指定。模型仍可返回旧版 guide 与 protect，或额外同时提供 rules 和 skills。提示文字需要人工审核，字段检查不会识别所有不安全自然语言指令。

## 读取与执行

store.run 在载入项目时归一化 active、drafts、history、baseline、suggested。snapshot 只读取已批准项。旧结构没有 schema，读取时新增空列表且新增开关关闭，纯读取不改数据库。下一次项目写操作才保存新版。升级前请备份数据库，旧程序不能识别新版字段。历史回退恢复对应定义。

runtime.evaluate 在每次事件读取开关。guidance 对 CodeBuddy UserPromptSubmit 的 prompt 作本地、不区分大小写的子串匹配。任一关键词命中即注入该流程完整步骤。不会存储提示或调用模型。只有 SessionStart 的接入只得到基础提示和规则。所有启用项共享 3500 字符预算，基础内容优先，超限的流程整段跳过，基础内容本身过长会截断。流程为文本指引，不会安装原生 Skill。库里的通用模板仍只复用 guide。

saddle/index.html 以表单审核项目提示、常驻规则、流程、受保护路径与开关。列表每行一项。未批准的表单编辑按项目和技术暂存在浏览器内存中，切换后可恢复，关闭页面不持久化。已批准项通过 toggle 切换，模型不控制开关。

## 测试记录

- tests/test_harness.py 检查旧数据读取、历史回退、拒绝未知字段和错误类型、关键词与两级开关。python -m unittest discover -s tests -v 共七项通过。
- tests/web.py 临时 Edge 验证表单、流程开关、刷新及编辑回读。运行 python -m tests.web。
- tests/codebuddy.py 沿用 06 的隔离命令加 --plugin。CodeBuddy 2.191.9 的真实 CLI 和回环模拟模型收到规则和命中流程，未收到无关流程。三次写入、拒绝、恢复及空文件反馈均通过。未接入 WorkBuddy 桌面端，未调用付费模型。新版提示词尚未用真实 DeepSeek 验证。
