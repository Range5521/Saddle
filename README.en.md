![Saddle — Harness management for AI agents](docs/brand/banner.svg)

[简体中文](README.md) · **English** · [Quick start](#quick-start) · [Client support](#client-support) · [Guide in Chinese](docs/使用指南.md)

# Saddle

**Manage coding agent rules per project and replay business agent runs.** Saddle runs on your machine. A harness groups instructions, on-demand workflows, file protections and runtime constraints that you can review and switch on or off.

> **Source available · Noncommercial license**　Free for personal noncommercial use and non-production evaluation by organizations. Internal production use and other commercial uses require [prior written permission](#license).

## What can you do with Saddle?

- **Allow a file edit during a coding session.** Turn off path protection for one project, edit the file, then turn protection back on. A connected client reads the new policy at its next supported hook event. Other projects keep their own rules.
- **Find the node that blocked a run.** Select a recorded run to see the sequence of calls, elapsed time, retries and reasons for blocked calls. Replay reads the trace without calling the model again.
- **Decide whether to keep a rule.** Compare results on the same task with and without a harness. Inspect failed cases before approving a revision.

![Scan frontend, detect React and TypeScript, and review a local React harness draft](docs/demo/workbench.gif)

**10-second walkthrough**　[Scan results](docs/demo/scan.png) → [Review a draft](docs/demo/review.png) · [Get v0.1.13 source](https://github.com/Range5521/Saddle/releases/tag/v0.1.13) · [Contribute](CONTRIBUTING.md)

## Quick start

We tested on Windows with Python 3.14. The package requires Python 3.12 or later. The built UI is included. This walkthrough needs no Node.js installation, model key or client plugin.

```bash
git clone https://github.com/Range5521/Saddle.git
cd Saddle
python -c "from pathlib import Path; print(Path('frontend').resolve())"
python -m saddle serve
```

The workbench currently uses Chinese labels.

1. Copy the absolute **frontend** path printed by the third command. Open the full local URL printed by the last command. Keep the token after `#` private.
2. Select **项目管理 → 接入项目** (Projects → Add project). Paste the path and click **扫描项目** (Scan). Look for **React** and **TypeScript** and expand the evidence for each.
3. Click **本地草稿** (Local draft) on the React card. Inspect the proposed rules under **更新与审核** (Review). You can stop here without modifying the project or connecting a coding tool.

Press `Ctrl+C` to stop the server. Data defaults to `.saddle` in your home directory. To change it, set `SADDLE_HOME` to a directory outside your projects. Back up that directory before upgrading.

## Two integration paths

| Target | Setup | When changes take effect |
| --- | --- | --- |
| AI coding tools | Review and install a user-level hook or plugin. Saddle matches rules by project directory. | The next supported event. Previously sent context cannot be recalled. |
| Python agents in your application | Review the proposed code diff, integrate the runtime and restart the application once. | Node contracts load on each call. Team policies load at the start of each run. |

Suppose the normal route is `Plan → Action → Trend`, while an analysis request follows `Plan → Trend`. Making Action a prerequisite for Trend would block the analysis route. Saddle can flag the conflict during review and show the recorded path afterward.

Runtime governance currently targets synchronous Python functions called in sequence. Automatic integration requires a recognizable dispatch loop. Timeouts are cooperative. Tool budgets count only usage declared through `guarded_tool`. [Integration](docs/22-Agent自动接入.md) · [Team policies](docs/20-多Agent协同治理.md) · [Trace replay](docs/25-Agent拓扑与回放.md) (Chinese)

## Client support

| Client | Evidence |
| --- | --- |
| CodeBuddy CLI 2.191.9 | Real Windows CLI with a local mock model. Both settings and plugin modes passed tests for context, conditional workflows, toggling Write and Edit protection, and empty-file feedback after Write. |
| Claude Code | Protocol replay passed. SessionStart was observed. Model adoption and actual write blocking remain unverified. |
| Codex | Local replay covered apply_patch. End-to-end client verification is pending. |
| WorkBuddy | Plugin export and entry point replay passed. Desktop verification is pending. |

Hooks cover specific events. Shell commands, MCP tools and other write paths may bypass these checks. Test with a disposable project first. [Test scope and limitations](docs/24-客户端兼容性验收.md)

## Data and development

Saddle stores project records in local SQLite. Recording is opt-in per project. External AI generation sends context to the selected provider and may incur fees. Inspect the evidence before sending it. Keep credentials out of the repository.

To rebuild the UI and run the Python suite from the repository root:

```bash
npm --prefix frontend ci
npm --prefix frontend run build
python -m unittest discover -s tests -v
```

[Report an issue](https://github.com/Range5521/Saddle/issues) with your OS, client version, reproduction steps and redacted results. Omit credentials, session URLs and private project data.

## License

Starting with v0.1.13, original material is covered by the [Saddle Noncommercial License](LICENSE). Internal production use, including routine development and CI, commercial integration, customer delivery, resale and paid services require prior written authorization, even if Saddle is bundled at no separate charge.

**Commercial licensing**　[552182329@qq.com](mailto:552182329@qq.com). Include your organization and intended use.

Rights previously granted under [Apache 2.0](https://github.com/Range5521/Saddle/blob/812158c4c692bf09593ab721eb52e35e81f28cec/LICENSE) remain in effect. [Third-party components](THIRD_PARTY_NOTICES.txt) retain their own licenses.
