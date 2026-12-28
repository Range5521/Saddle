# 22 Agent 发现与接入

## 计划

1. 识别字典和三元组注册表，补充候选函数、状态字段和路由上下游证据。
2. 为可确认的单一 Python 调度点生成本地差异，确认后接入独立运行时，保留原件供撤销。
3. 在工作台增加预览、状态和撤销入口。使用临时项目验证运行、漂移保护、回退及浏览器交互，真实小满只做只读核验。

## 使用（0.1.9）

1. 在本机「项目管理」选择可信项目并扫描。展开「查看节点职责与上下游证据」。注册表中的名称、状态字段和前后节点只代表静态证据。已有手工接入显示运行时引用，需通过运行观测验证是否执行。
2. 选择「检查接入与撤销」，核对调度文件 diff、运行时源码与哈希。取消不会写项目。确认前保存工作并停止并发编辑。批准接入后，业务侧重启一次，再扫描项目并执行一次测试调度。启用观测后到「运行观测」核对链路。不会替你审批策略，之前已批准并启用的策略会随运行时加载。
3. 撤销使用同一入口。核对恢复差异，确认后恢复原调度文件，删除本工具创建的运行时和本机备份记录。业务进程重启后生效。业务进程需能访问相同的项目绝对路径和 Saddle 数据目录。不要跨机器搬动接入记录。

## 文件与数据

- saddle/business.py 的 discover 新增字典 AGENTS，键为节点标识，值为本文件同步函数名。保留三元组列表。节点契约要求单参数和 str 返回注解。saddle/architecture.py 识别 items 循环及显式导入的 invoke 引用。顶层单参数函数按 agent_ 前缀、_agent 后缀或 @agent 标记为候选。profiles 提供 get、下标读取、直接写入或删除的静态证据。候选函数不会直接创建可执行策略。相邻顺序不能证明实际数据依赖。
- saddle/integration.py 的 rewrite 仅接受单一可解析路由、同目录注册表、同步函数顶层循环和一次直接 fn(state) 调用。根目录使用 import agents，包内使用 from . import agents，均可使用别名。生成 Trace、invoke 和 finally 清理。按 AST 字节列替换，保留 UTF-8 BOM 与常规 CRLF，写前编译检查。多调度点、动态或不完整注册表、异步调度、已有手工接入、同名 SDK、链接及不支持的语法留给人工处理。静态检查无法覆盖运行时动态导入和所有名称遮蔽。
- saddle/store.py 创建本机 SQLite integrations 表。integration-preview 返回 mode、file、runtime、diff、sdk、hash、review。integration-install 和 integration-undo 的 value 为预览 review，后端重算差异，不接受外部指定路径或补丁。saddle/__main__.py 在远程代理入口拒绝三项操作。frontend/src/integration.tsx 与 integration.css 由 main.tsx 挂载，api.ts、architecture.tsx 增补类型。更新后运行 npm.cmd --prefix frontend run build。
- 备份包含完整调度文件原件、修改版和 SDK，请保护本机数据库。写入先提交恢复记录，独占创建 SDK，最后同目录临时文件替换调度文件。两文件不具备跨文件事务。中断后重新预览撤销，如果检测到文件内容偏离或 SDK 残缺则保留现场。先复制业务文件和数据库，再人工比对 integrations.original、patched、sdk，避免覆盖后续修改。仅恢复文件内容，不承诺恢复时间戳、ACL 等元数据。请勿在并发写入、热重载中的项目上应用。

## 验收

- python -m unittest discover -s tests 共 80 项通过。tests/test_integration.py 验证字典、候选项、未知节点拒绝、预览失效、同名文件保护、修改保护、模拟失败、中断恢复、真实子进程运行和原件逐字节恢复。
- python -m tests.web --capture 在临时项目完成确认接入和撤销。python -m tests.remote_check 验证双栈入口拒绝源码预览与写入。python -m tests.business_graph ../xiaoman-clone 验证副本业务路由。
- 小满只读扫描得到 3 个已注册节点和 prepare 调度点的运行时引用。本次没有在真实项目执行安装或撤销。
