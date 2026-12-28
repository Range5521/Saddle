# 18 业务 Agent 运行观测

1. 独立于编程工具 Hook 开关，按项目选择是否记录。一次路由只产生一条链路。
2. 接入小满的节点调用循环，按执行顺序统计耗时、策略状态和失败分类，不采集业务数据。
3. 工作台展示项目概况、逐节点统计和链路详情。用临时项目验证开关、清空、隔离和错误处理。

## 如何接入与使用

小满的 backend/engine/saddle_runtime.py 已同步本阶段的独立 Python 运行时，graph.py 在 prepare 的调度循环外创建 Trace。旧版后端进程需重启一次，后续切换开关不需要重启。业务进程和工作台使用相同的 SADDLE_HOME 和项目绝对路径。数据库未初始化、不可访问或未启用记录时，业务逻辑照常执行。

从「运行观测 → 业务 Agent 链路」开启记录，在接入项目执行一次业务任务，回到页面点击刷新。单独开启此选项不会批准或启用任何策略。编程工具 Hook 仍使用独立开关。停用保留历史，清空会轮换写入标识，旧链路无法回填。没有用真实业务数据做测试。

接入其他 Python 项目时复制 saddle/agent_runtime.py 到业务代码包，按以下模式包裹原有循环。registry 为注册表源码的绝对路径，code 为固定节点 ID，请勿传入用户输入或会话标识。保留原有的条件过滤、错误处理和输出写回。

```python
trace = Trace(root)
try:
    for code, name, fn in selected_nodes:
        result = invoke(root, registry, code, fn, state, trace=trace)
        state["agents"][code] = result
finally:
    trace.finish()
```

## 数据与指标

- 每次循环一个 Trace，按节点实际返回或抛错的顺序记录。当前支持串行调度。未执行的节点不产生记录，循环内没有节点仍记一次空调度。进入循环之前的分流、后续模型请求和其他服务不在链路中。
- 调度耗时包括节点间的业务操作、策略读取和异常处理，不含链路写库。节点耗时在读取策略之后开始，包含校验、隔离和函数执行。用单调时钟换算为微秒，页面显示毫秒。
- 尝试次数包含输入校验未过的节点。成功为正常返回，关闭策略时没有强制输出检查。input、type、empty、length 计入策略拦截，exception、isolation 计入执行异常。成功率为正常返回数除以尝试次数，无法据此判断业务答案质量。按注册文件和节点 ID 汇总，跨策略版本。
- 保存时间、项目根、注册文件相对路径与节点 ID、策略状态、结果类别、耗时。不记录业务 State、问题、回答、异常文本或用户 ID。每项目最多 1000 条，超过 30 天的记录在下次读写时清理。展示最近 30 条。数据库锁等待上限 50 毫秒，写入失败可丢样本，不重试业务函数。

## 代码入口

saddle/agent_runtime.py 保持纯标准库与旧版 invoke 的兼容。Trace 仅读取开关和写入单次链路，不依赖工作台常驻。saddle/traces.py 在 store.connect 时创建 trace_settings 和 agent_traces，store.run 支持 traces、trace-enable（布尔值）和 trace-clear（必须为 true）。frontend/src/observations.tsx 提供切换入口，traces.tsx 与 traces.css 负责链路列表和统计。更新组件后重新构建静态资源。

tests/test_traces.py 验证错误分类、敏感字段排除、项目隔离、清空竞争和写入失败。tests/business_graph.py 使用小满项目的临时副本验证实际调用顺序与策略切换。tests/web.py 通过 Edge 测试开关、分项结果和清空，截图 .saddle/traces.png 与 .saddle/traces-mobile.png 为合成样例。

## 验收结果

v0.1.5 已通过 54 项单元测试、前端生产构建、Edge 桌面与窄屏回归、临时安装包接口测试。隔离小满图执行 5 次调度、11 次节点尝试、2 次预期拦截、1 次空路由。局域网 IPv4 和公网 IPv6 地址从部署主机验证通过，未执行外部网络测试。小满源码已接入，但未重启业务后端，未开启真实项目的业务链路采集。
