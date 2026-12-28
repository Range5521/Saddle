# 05 腾讯 CodeBuddy Code 接入

后续已完成单会话及反馈验证，当前测试命令和结论以 [06 插件与同会话验收](06-插件与同会话验收.md) 为准。下文保留首轮记录。

Windows 上以腾讯官方 npm 包 @tencent-ai/codebuddy-code 2.191.9 临时安装验证。未全局安装，未改用户配置。WorkBuddy 5.9.3 桌面版内置 CLI 缺少独立入口所需的 dist/codebuddy，不能把此次结果视作桌面版通过。

## 使用与代码入口

运行 python -m saddle codebuddy-settings 输出独立 JSON 片段。saddle/codebuddy.py 生成当前解释器和 saddle/entry.py 的绝对路径。移动安装位置后重新生成。测试把配置写入隔离用户目录 .codebuddy/settings.json。正式使用前需人工检查合并 hooks，勿覆盖已有配置。解除接入时只移除指向该 entry.py 的三条命令。被管项目内无需新增文件。

entry.py 从任意工作目录进入 __main__.py 的 hook codebuddy 分支，读取和管理端一致的 SADDLE_HOME。runtime.py 按 cwd 匹配最近的项目根。每次事件读取 SQLite 的批准快照。UserPromptSubmit 输出 UTF-8 纯文本，PreToolUse 在匹配保护目录时返回 deny，PostToolUse 对空文件提供提示。每次提交提示会消耗上下文预算。原先 SessionStart 返回 JSON 时模型请求未观察到标记，故改用提交提示时注入。

## 复测

1. 在项目外临时路径安装 npm 包 @tencent-ai/codebuddy-code@2.191.9，使用 Node。
2. 在 Saddle 根目录运行 python -m tests.codebuddy "完整路径/node_modules/@tencent-ai/codebuddy-code/bin/codebuddy"。
3. tests/codebuddy.py 使用临时 HOME、独立数据库、合成项目和回环 HTTP 模型。真实 CLI 只启用 Write。检查模型请求中是否有标记，检查下轮是否收到拒绝原因，并核对文件内容。测试不需要用户密钥，CLI 自身可能产生后台联网请求。

| 两次独立 CLI 会话 | 已观察到提示 | 收到拒绝 | probe.txt |
|---|---|---|---|
| 保护开启 | 是 | 是 | 未创建 |
| 仅关闭保护 | 是 | 否 | 内容 verified |

本次未验证同一持续会话内热切换、真实云模型的遵循程度、PostToolUse 反馈、Edit/MultiEdit 实机拦截、Shell 或 MCP。Git Bash 不能启动时曾观察到 Hook 执行失败但文件仍可写入，不能将此保护视为系统安全边界。

参考 [腾讯 Hook 参考指南](https://www.codebuddy.cn/docs/cli/hooks) 和 [自定义模型](https://www.codebuddy.cn/docs/cli/models)。
