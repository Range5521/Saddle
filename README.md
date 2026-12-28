![Saddle · AI Agent 的 Harness 管理工作台](docs/brand/banner.svg)

**简体中文** · [English](README.en.md) · [快速体验](#快速体验) · [工具兼容性](#工具兼容性) · [使用指南](docs/使用指南.md)

# Saddle

**按项目管理 AI 编程工具的规则，回放业务 Agent 的执行过程。** Saddle 在本机运行，把提示、按需流程、文件保护和运行时约束组织成可审核、可启停的 Harness。

> **源码可见 · 非商业许可**　个人非商业使用、企业非生产试用评估免费。企业内部生产和其他商业使用须事先取得[书面授权](#使用许可)。

## 用 Saddle 解决什么问题？

- **同一会话里，临时放开文件写入。** 在「Harness」关闭指定项目的路径保护，完成编辑后手动重新开启。已接入的工具在下一次相关 Hook 事件读取新状态。其他项目保持原有规则。
- **找到业务流程在哪一步被拦截。** 在「运行观测」选择一次调度，沿节点顺序查看耗时、重试次数和拦截原因。回放只读历史记录，不会重新请求模型。
- **确认一条规则是否值得保留。** 在「效果评估」用同一任务对比启用前后的结果，检查失败用例，再决定是否批准改进草稿。

![扫描 frontend，识别 React 与 TypeScript，生成待审核的 React Harness](docs/demo/workbench.gif)

**10 秒看流程**　[查看扫描结果](docs/demo/scan.png) → [检查 React 草稿](docs/demo/review.png) · [下载 v0.1.13 源码](https://github.com/Range5521/Saddle/releases/tag/v0.1.13) · [参与贡献](CONTRIBUTING.md)

## 快速体验

**推荐 Windows 和 Python 3.14。** 源码包要求 Python 3.12 及以上。仓库已包含构建好的前端，以下体验无需 Node.js、API Key 或编程工具插件。

```bash
git clone https://github.com/Range5521/Saddle.git
cd Saddle
python -c "from pathlib import Path; print(Path('frontend').resolve())"
python -m saddle serve
```

1. 复制第三条命令打印的 **frontend 绝对路径**。在浏览器打开最后一条命令打印的完整本机链接，保留 `#` 后的令牌，请勿分享。
2. 打开「项目管理 → 接入项目」，粘贴路径，点击「扫描项目」。你会看到 **React** 和 **TypeScript**，可以展开证据查看依据。
3. 在 React 卡片点击「本地草稿」，进入「更新与审核」查看生成的规则。到这里已经完成第一次体验。扫描和草稿生成不会改写项目，也不会接管你的编程工具。

按 `Ctrl+C` 退出。默认数据保存在用户目录下的 `.saddle`。安装、备份和模型配置见[使用指南](docs/使用指南.md)。

## 两种接入方式

| 你要管理的对象 | 接入方式 | 生效时机 |
| --- | --- | --- |
| 开发人员使用的 AI 编程工具 | 预览并安装用户级 Hook 或插件，按项目目录匹配规则 | 下一个支持的事件。已经发送的上下文无法撤回 |
| 项目里的 Python 业务 Agent | 预览调度代码差异，确认后接入运行时并重启业务进程 | 节点契约在调用时读取，协同策略在下一次调度生效 |

**业务示例**　常规路径为 `Plan → Action → Trend`，数据解读路径为 `Plan → Trend`。如果要求 Trend 必须等待 Action 成功，第二条路径就会被拦截。Saddle 可在审核时提示这类冲突，运行后还能核对实际调用链。

业务治理目前面向串行、同步的 Python 函数。自动接入仅支持可明确定位的调度循环。超时检查无法强制终止函数，工具预算只统计通过 `guarded_tool` 声明的用量。[接入与撤销](docs/22-Agent自动接入.md) · [协同策略](docs/20-多Agent协同治理.md) · [拓扑与回放](docs/25-Agent拓扑与回放.md)

## 工具兼容性

| 工具 | 已验证范围 |
| --- | --- |
| CodeBuddy CLI 2.191.9 | Windows 下用真实 CLI 和本机模拟模型，验证了配置和插件两种接入方式的提示、按需流程、Write 与 Edit 保护切换，以及 Write 空文件反馈 |
| Claude Code | 本地协议回放通过，曾观察到 SessionStart 回调。模型采纳与真实写入拦截待验证 |
| Codex | 本地回放覆盖 apply_patch，真实客户端验收待完成 |
| WorkBuddy | 已验证插件导出和入口回放，桌面端待验收 |

Hook 只覆盖受支持的事件，不能保证拦截 Shell、MCP 或其他写入途径。建议先用临时项目验证。[验收方法与限制](docs/24-客户端兼容性验收.md)

## 数据与开发

- 项目记录保存在本机 SQLite。运行观测按项目手动开启。使用外部 AI 生成前请检查发送范围和费用，节点契约支持[发送前预览](docs/23-证据驱动的契约生成.md)。
- [项目架构分析](docs/21-项目架构与业务流程.md) · [模板复用](docs/03-复用和演进.md) · [对照评估](docs/13-Harness效果评估.md) · [开发文档](docs/使用指南.md#开发文档)
- [反馈问题](https://github.com/Range5521/Saddle/issues)时请附系统、客户端版本、复现步骤和脱敏后的现象。不要上传访问令牌、密钥或私有项目数据。

## 使用许可

自 v0.1.13 起，原创内容采用 [Saddle 非商业使用许可](LICENSE)。企业内部生产使用（含正式研发和持续集成）、商业集成、交付、销售和收费服务，即使未单独收取软件费用，也须事先取得书面授权。

**商业授权**　[552182329@qq.com](mailto:552182329@qq.com)　请说明使用主体和计划用途。

此前按 [Apache 2.0 发布的内容](https://github.com/Range5521/Saddle/blob/812158c4c692bf09593ab721eb52e35e81f28cec/LICENSE) 保留原许可权利。[第三方组件](THIRD_PARTY_NOTICES.txt) 遵循各自的许可证。
