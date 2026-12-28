import { Traces } from "./traces";
import { useEffect, useState, useRef } from "react";
import { Activity, Layers, ShieldBan, MessageSquareWarning, RefreshCw, Trash2 } from "lucide-react";
import { api, type State, type Go } from "./api";
import { Switch } from "./widgets";
import "./observations.css";

type Entry = {
  seen: number;
  hits: number;
  last: number | null;
  parts: Record<string, number>;
  issues: string[];
  skipped: number;
  duplicate: number;
};
type Event = {
  created: number;
  agent: string;
  event: string;
  actions: { tech: string; part: string; status: string; current: boolean }[];
};
type Report = {
  enabled: boolean;
  totals: Record<string, number>;
  items: Record<string, Entry>;
  recent: Event[];
};
const cards = [
  ["events", "Hook 事件", Activity],
  ["injected", "返回上下文", Layers],
  ["denied", "拦截决定", ShieldBan],
  ["feedback", "空文件反馈", MessageSquareWarning],
] as const;
const states: Record<string, string> = {
  sent: "已返回",
  deny: "拒绝",
  duplicate: "去重",
  partial: "部分截断",
  skipped: "预算不足",
};
function label(key: string) {
  const [kind, index] = key.split(":");
  switch (kind) {
    case "rule":
      return "规则 " + (+index + 1);
    case "skill":
      return "流程 " + (+index + 1);
    case "guide":
      return "项目提示";
    case "protect":
      return "路径保护";
    default:
      return "空文件反馈";
  }
}
export function Observations({
  state,
  root,
  active,
  go,
}: {
  state: State;
  root: string;
  active: State["active"];
  go: Go;
}) {
  const [business, setBusiness] = useState(false);
  const [report, setReport] = useState<Report>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const seq = useRef(0);
  async function request(action = "observations", value?: boolean) {
    const id = ++seq.current;
    setBusy(true);
    try {
      const r = await api<Report>(action, root, "", value);
      if (id === seq.current) {
        setReport(r);
        setError("");
      }
    } catch (e) {
      if (id === seq.current) setError(String(e));
    } finally {
      if (id === seq.current) setBusy(false);
    }
  }
  useEffect(() => {
    request();
    return () => {
      seq.current++;
    };
  }, [root, active]);
  return (
    <>
      <div className="traceTabs">
        <button aria-pressed={!business} onClick={() => setBusiness(false)}>
          编程工具 Hook
        </button>
        <button aria-pressed={business} onClick={() => setBusiness(true)}>
          业务 Agent 链路
        </button>
      </div>
      {business ? (
        <Traces state={state} key={root} root={root} />
      ) : (
        <div className="observations stack">
          <article>
            <header>
              <h2>本地运行记录</h2>
              <div className="line">
                <button disabled={busy} onClick={() => request()}>
                  <RefreshCw />
                  刷新记录
                </button>
                {report && (
                  <Switch
                    label="记录 Hook"
                    on={report.enabled}
                    change={() => {
                      if (!busy) request("tracking", !report.enabled);
                    }}
                  />
                )}
              </div>
            </header>
            <p>
              仅记录当前项目的时间、工具、事件和命中编号。不会保存用户输入、代码、目标文件路径或规则原文。关闭后保留已有记录。
            </p>
            <div className="line">
              <small>最近 30 天 · 最多 1,000 次事件 · 手动刷新</small>
              <button
                className="link danger"
                disabled={busy || !report?.totals.events}
                onClick={() => {
                  if (confirm("清空当前项目的运行记录？此操作无法撤销。"))
                    request("clear-observations", true);
                }}
              >
                <Trash2 />
                清空记录
              </button>
            </div>
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
          </article>
          {report && (
            <>
              <div className="obsCards">
                {cards.map(([key, name, Icon], i) => (
                  <section key={key}>
                    <span className={"statIcon tint" + i}>
                      <Icon />
                    </span>
                    <div>
                      {name}
                      <strong>{report.totals[key]}</strong>
                    </div>
                  </section>
                ))}
              </div>
              <article>
                <header>
                  <h2>当前版本命中情况</h2>
                  <button onClick={() => go("效果评估", root)}>进入效果评估</button>
                </header>
                <p>
                  按实际返回内容或拦截决定计次。切换版本后单独统计，恢复相同定义可看到之前的记录。模型是否采纳需另行评估。
                </p>
                {!Object.keys(report.items).length && <p>请先批准一项 Harness。</p>}
                {Object.entries(report.items).map(([tech, row]) => (
                  <details className="obsItem" key={tech} open={!!row.issues.length}>
                    <summary>
                      <b>{tech}</b> · {active[tech]?.on ? "已启用" : "已停用"} · 命中 {row.hits} / {row.seen}{" "}
                      次事件 {row.issues.length ? " · " + row.issues.length + " 项提醒" : ""}
                    </summary>
                    <small>
                      {row.last ? "最近命中 " + new Date(row.last * 1000).toLocaleString() : "暂无命中记录"} ·
                      截断或跳过 {row.skipped} 项 · 去重 {row.duplicate} 项
                    </small>
                    {row.issues.map((issue) => (
                      <p className="alert" key={issue}>
                        {issue}
                      </p>
                    ))}
                    {Object.entries(row.parts).map(([part, n]) => {
                      const [kind, index] = part.split(":");
                      const content =
                        kind === "rule"
                          ? active[tech]?.rules[+index]
                          : kind === "skill"
                            ? active[tech]?.skills[+index]?.name
                            : "";
                      return (
                        <div className="line obsPart" key={part}>
                          <b>{label(part)}</b>
                          <span className="grow">{content}</span>
                          <span>{n} 次</span>
                        </div>
                      );
                    })}
                  </details>
                ))}
              </article>
              <article>
                <header>
                  <h2>最近事件</h2>
                  <small>最多展示 30 条 · 包含旧版本</small>
                </header>
                {!report.recent.length && (
                  <p>
                    {report.enabled
                      ? "等待编程工具触发 Hook。操作后点击刷新记录。"
                      : "开启记录后，后续 Hook 事件将显示在这里。"}
                  </p>
                )}
                {report.recent.map((ev, i) => (
                  <div className="obsEvent" key={i}>
                    <small>{new Date(ev.created * 1000).toLocaleString()}</small>
                    <b>
                      {ev.agent} · {ev.event}
                    </b>
                    <div>
                      {ev.actions.map((a, j) => (
                        <span key={j}>
                          {a.tech}
                          {a.current ? "" : "（历史）"} · {label(a.part)} · {states[a.status]}
                        </span>
                      ))}
                      {!ev.actions.length && <small>无输出</small>}
                    </div>
                  </div>
                ))}
              </article>
            </>
          )}
        </div>
      )}
    </>
  );
}
