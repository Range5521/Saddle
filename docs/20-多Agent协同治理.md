# 20 多 Agent 协同治理

## 计划

1. 为已发现业务节点的项目增加独立策略草稿，校验节点依赖、输入输出范围和调度预算。
2. 使用每次调度单独的 Trace 执行全局限制，沿用节点级审批和业务错误处理。
3. 工作台支持审批、停用、版本恢复和链路反馈。使用小满临时副本与独立数据库验证。

## 使用与验收（0.1.7）

1. 在项目管理扫描已接入的业务项目，在「Harness」选择「创建协同策略」。进入「更新与审核」核对项目和各节点依赖，批准后从下一次调度开始生效。单独批准节点不会自动开启项目策略。
2. 小满示例有 plan_agent、action_agent 和 trend_agent。先按真实路由检查前置节点。data_interpret 只经过 plan 和 trend，如果给 trend 强制增加 action 前置，这条路由会触发 team_order。运行时只检查顺序，不改变业务调度。
3. 在临时项目将 maxCalls 设为 2，三节点路由的第三次调用应返回 team_calls。到「Harness」关闭「启用协同治理」，新调度恢复单节点规则。开启运行观测后可核对链路状态。项目策略关闭与采集关闭是独立操作。

## 代码与持久化

- saddle/team.py 管理 projects.body.team 的 draft、active、previous。saddle/store.py 在 team-draft、team-approve、team-reject、team-switch、team-rollback 中处理版本和节点签名。审批提交整份草稿，拒绝、开关与恢复携带对应 id。只保留上一版，恢复会消耗该版本并分配新 id。重新扫描发现签名变化时停用失配规则，重新核对后再批准。
- 审核时合并节点契约和项目 after 检查环，拒绝未知前置和隐藏必填字段。frontend/src/team.tsx 与 team.css 对应编辑和审批，business.tsx 接入节点页，traces.tsx 展示链路状态。修改后运行 npm.cmd --prefix frontend run build，提交生成的 saddle/static 资源。
- 独立接入方同步 saddle/agent_runtime.py 到业务侧 saddle_runtime.py 并重启业务进程一次。每次调度新建一个 Trace(root)，全部 invoke 传同一个 trace，最后在 finally 调用 trace.finish()。项目策略在创建 Trace 时读取，节点策略逐次读取。无 Trace 或启动时无法从数据库读取项目策略时，项目限制不生效。只适用于串行协作，不能跨进程累计。

## 执行语义

- hidden 删除顶层字段。restrictResults 开启后，已有 agents 区只展示本次成功的直接前置结果。节点收到深拷贝，写回字段取节点 write 与项目 writable 交集，默认不写回。agents 禁止写回。项目规则开启时未启用节点契约的节点也须返回字符串。降级结果不计成功，stopOnFailure 会阻断后续节点。
- maxPerNode 默认 1，限制进入次数，递归始终拦截。maxCalls 计入实际尝试和重试。数值上限为 0 表示不限制。timeoutMs 在检查点判断，不能强制终止卡住的函数或撤销外部操作。
- tokens 与 costMicros 只累计 guarded_tool 调用前声明的预算，启用上限后缺失声明会被拦截。已预留的额度在失败后也计入累计。未包装的外部请求无法计量，这些数字不代表模型账单。协同输出只保存在本次 Trace 内存，观测记录不写入输入输出正文。

## 回归

在仓库根目录运行以下命令。business_graph 使用小满临时副本和独立数据库，依赖同级项目。web 使用隔离浏览器测试审批与停用。

~~~powershell
python -m unittest discover -s tests
python -m tests.business_graph ../xiaoman-clone
python -m tests.web --capture
python -m tests.remote_check
~~~

本次 69 项单元及集成测试通过，小满 0、2、3 节点路由与停用恢复通过，浏览器流程和双栈回环检查通过。未发起付费模型调用。
