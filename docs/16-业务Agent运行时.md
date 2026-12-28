# 16 业务 Agent 运行时与项目引导

## 实施计划

1. 从 Python 注册表识别节点、入口、读取的 State 字段和返回类型，单独保存业务 Agent 清单。
2. 按节点生成可审核的结构化运行时策略，提供按项目批量生成、审核与独立启停。
3. 用无第三方依赖的 Python 调用包装器在节点调用前后执行检查。不改写业务提示，不记录业务 State 或答案。
4. 工作台区分业务 Agent 与 AI 编程工具。以临时数据库及合成输入验证路由、失败隔离与热插拔，记录部署范围。

## xiaoman-clone 的实际接入

原扫描器只采集技术证据，模型推荐仅能使用 facts 中已有的技术项。现在为业务节点新增 business 清单，它与编程工具的 active、drafts 分开。不会把业务策略拼入 AI 编程提示，也不需要给编程工具安装 Hook。

本次按用户要求新增 xiaoman-clone/backend/engine/saddle_runtime.py（Saddle 的 saddle/agent_runtime.py 的独立副本），在 backend/engine/graph.py 的 prepare 循环里，将原来的 fn(state) 替换为下方调用。注册、条件分支、检查点、SSE、异常处理、共享状态写回均保留。标准服务与 FastAPI 服务都经过该图。

```python
from pathlib import Path
from .saddle_runtime import invoke as invoke_agent

out = invoke_agent(Path(__file__).resolve().parents[2], agents.__file__, code, fn, state)
```

| 节点 | 已发现的输入 | 输出 |
| --- | --- | --- |
| plan_agent 调理方案 | constitution、decision 存在时须为字典 | str |
| action_agent 行动建议 | 函数直接返回模板，没有直接读取 State 的证据 | str |
| trend_agent 趋势解读 | constitution 存在时须为字典 | str |

这三个节点是 Python 函数。默认策略把 State 深拷贝后传给节点，防止节点直接修改原 State。返回值仍由原编排器写回。默认拒绝空白输出，字符数 0 表示不限长。用户可在审批前修改开关和上限。输入检查保留可选字段的缺省行为。违反约束时抛出 AgentContractError，由原有异常分支处理，不重试函数。深拷贝只隔离可拷贝的状态数据，不隔离文件、网络等副作用。没有分析或校验医学内容，也不修改原有安全判断。

## 生效和撤销

- 小满后端需要加载本次修改。已启动的旧进程须重启一次。之后每次节点调用从同一用户的 ~/.saddle/state.db 以只读方式取最新策略。自定义 SADDLE_HOME 时两端须一致，并从登记的真实根目录运行。不同机器或容器不会自动同步策略。关闭 Saddle 网页不影响已批准的本地策略。
- 待审核、停用、无匹配配置或数据库不可读时，直接运行原函数。这里采用可用性优先，不能用作强制安全边界。读取超时设为 50 毫秒。运行时只核对项目、注册文件、节点 ID 和函数名，不对每次调用重新解析源码。业务调用不进入编程工具 Hook 的运行观测，不保存业务参数和输出。
- 从「更新与审核」可逐项或一次批准三份业务策略，技术类草稿单独处理。未点批准前的表单编辑不会保存。到「Harness」停用或移除单项。调整已批准规则可先停用并移除，再生成并审核。业务策略尚没有编程工具策略的历史版本回滚。要彻底解除接入，恢复原 fn(state) 调用并移除两条新增 import，再移除未被引用的副本，重启后端。
- 若用户只做技术扫描或 AI 推荐，不会自动批准业务策略。页面还提供批量生成已确认使用且尚未配置的技术项本地草稿。批量技术草稿和节点生成均不请求大模型。

## 代码与接口

- saddle/business.py 使用 Python AST 解析顶层 AGENTS 列表或元组，注册项为静态字符串 ID、名称、本地同步函数引用。函数须单个位置参数并标注 str 返回值。未覆盖动态注册、跨文件导入的函数、异步函数和类式框架。扫描不执行项目代码。重复节点 ID 在同一文件中跳过，测试文件排除。按注册文件相对路径和节点 ID 区分项目内同名节点。捕获直接 state.get 读取和字典默认值。
- saddle/scanner.py、monitor.py、store.py 处理发现、变化和审批。重新扫描时若节点定义变化，原配置作废需重新生成。签名基于函数 AST，不跟踪外部模板或全局变量的内容变化。存储使用原 SQLite projects 表，事务沿用原有快照并发检查。agent-draft 接收节点键列表，agent-approve 和 agent-reject 接收按节点键映射的草稿对象。批准核对草稿 ID 和新扫描的函数签名，失效时拒绝。agent-switch、agent-remove 的 tech 为节点键，value 含策略 id，开关还需 enabled 布尔值。
- saddle/__main__.py 汇总批准数量与待审核数，新增 /review 入口。frontend/src/business.tsx 与 business.css 提供项目引导、节点清单、审批和开关。main.tsx 管理页面与 API 调用，api.ts 扩展 State。发布新 SDK 时应检查已接入方的副本是否需要更新。

## 验收

本阶段测试仅在隔离数据库中批准测试策略。真实 xiaoman-clone 已创建三份待审策略，保留原技术审批和草稿。新增 Python 文件导致旧扫描的 AI 推荐缓存失效，未再次调用外部 API。

- python -m unittest discover -s tests 共 50 项通过，tests/test_business.py 覆盖不导入源码、同名排除、重复生成、审批过期、状态隔离、输出校验、停用和移除。
- python -m tests.business_graph ../xiaoman-clone 仅针对受信任的本地副本运行。测试将 graph、agents、模板和运行时复制到临时项目，用合成数据替代记忆、检索和上游依赖。确认 0、2、3 节点路由、待审透传、单节点限长失败和热停用。未调用线上模型或启动真实业务服务。
- tests/web.py 在临时项目验证三节点批量生成、批准与单独停用。TypeScript、生产构建和 Edge 回归通过。真实工作台 /review 入口及三份待审记录已经通过本机 API 验证。
