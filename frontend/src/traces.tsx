import { useEffect, useState } from "react";
import { RefreshCw, Trash2, Workflow, CircleCheck, ShieldAlert, TriangleAlert } from "lucide-react";
import { Topology } from "./topology";
import { api, type State } from "./api";
import { Switch } from "./widgets";
import "./traces.css";

type Stats = {
  fallback: number;
  calls: number;
  blocked: number;
  failed: number;
  protected: number;
  elapsed: number;
};
export type NodeEvent = {
  team?: string;
  attempts?: number;
  tokens?: number;
  costMicros?: number;
  tools?: number;
  key: string;
  mode: string;
  status: string;
  elapsed: number;
};
export type Report = {
  enabled: boolean;
  totals: Record<string, number>;
  stats: Record<string, Stats>;
  recent: { id: number; created: number; elapsed: number; nodes: NodeEvent[] }[];
};
const modes: Record<string, string> = {
  enabled: "策略开启",
  disabled: "已停用",
  unconfigured: "无已批准策略",
  unavailable: "读取失败",
};
const outcomes: Record<string, string> = {
  team_order: "前置未成功",
  team_unknown: "未登记节点",
  team_stop: "上游失败",
  team_repeat: "重复或递归调用",
  team_calls: "总次数超限",
  team_timeout: "调度超时",
  team_tokens: "项目 Token 超限",
  team_costMicros: "项目费用超限",
  ok: "成功",
  input: "输入不符",
  timeout: "超时",
  fallback: "已降级",
  order: "前置条件未满足",
  tool: "工具被拒绝",
  tokens: "Token 预算拦截",
  costMicros: "费用预算拦截",
  schema: "版本不支持",
  type: "输出类型不符",
  empty: "输出为空",
  length: "输出超限",
  exception: "节点异常",
  isolation: "隔离失败",
};
const cards = [
  ["routes", "调度次数", Workflow],
  ["calls", "节点尝试", CircleCheck],
  ["blocked", "策略拦截", ShieldAlert],
  ["failed", "执行异常", TriangleAlert],
] as const;
const ms = (us: number) => (us / 1000).toFixed(3) + " ms";
const code = (key: string) => key.split("#").at(-1);
export function Traces({ state, root }: { state: State; root: string }) {
  const [data, setData] = useState<Report>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function request(action = "traces", value?: boolean) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      setData(await api<Report>(action, root, "", value));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    request();
  }, []);
  return (
    <div className="stack observations">
      <article>
        <header>
          <h2>业务 Agent 执行链路</h2>
          <div className="line">
            <button disabled={busy} onClick={() => request()}>
              <RefreshCw />
              刷新链路
            </button>
            {data && (
              <Switch
                label="记录业务链路"
                on={data.enabled}
                change={() => request("trace-enable", !data.enabled)}
              />
            )}
          </div>
        </header>
        <p>
          记录节点顺序、策略状态、耗时和结果分类。不记录用户输入、共享状态、回答或异常原文。关闭后保留已有链路。
        </p>
        <div className="line">
          <small>最近 30 天 · 最多 1,000 次调度 · 手动刷新</small>
          <button
            className="link danger"
            disabled={busy || !data?.totals.routes}
            onClick={() => {
              if (confirm("清空本项目业务链路？此操作不可撤销，不影响编程工具记录。"))
                request("trace-clear", true);
            }}
          >
            <Trash2 />
            清空链路
          </button>
        </div>
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </article>
      {data && (
        <>
          <div className="obsCards">
            {cards.map(([id, title, Icon], i) => (
              <section key={id}>
                <span className={"statIcon tint" + i}>
                  <Icon />
                </span>
                <div>
                  {title}
                  <strong>{data.totals[id]}</strong>
                </div>
              </section>
            ))}
          </div>
          <Topology state={state} recent={data.recent} outcomes={outcomes} modes={modes} />
          {data.recent.length === 0 ? (
            <article>
              <h3>暂无业务链路</h3>
              <p>
                {data.enabled
                  ? "请在接入新版运行时的业务项目中触发一次调度，再点击刷新链路。"
                  : "开启记录后，接入运行时的业务项目会在调度结束时写入链路。"}
              </p>
            </article>
          ) : (
            <>
              <article>
                <header>
                  <h2>节点统计</h2>
                  <small>包含窗口内各版本 · 空路由 {data.totals.empty} 次</small>
                </header>
                <div className="traceScroll">
                  <table>
                    <thead>
                      <tr>
                        {["节点", "尝试", "策略开启", "拦截", "异常", "降级", "成功率", "平均耗时"].map(
                          (t) => (
                            <th key={t}>{t}</th>
                          ),
                        )}
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(data.stats).map(([key, s]) => (
                        <tr key={key}>
                          <td title={key}>{code(key)}</td>
                          <td>{s.calls}</td>
                          <td>{s.protected}</td>
                          <td>{s.blocked}</td>
                          <td>{s.failed}</td>
                          <td>{s.fallback || 0}</td>
                          <td>
                            {((100 * (s.calls - s.failed - s.blocked - (s.fallback || 0))) / s.calls).toFixed(
                              1,
                            )}
                            %
                          </td>
                          <td>{ms(s.elapsed / s.calls)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <small>
                  累计重试 {data.totals.retries || 0} 次，预留 {data.totals.tokens || 0} Token、
                  {data.totals.costMicros || 0}{" "}
                  微元。成功率按节点调用计算，降级不计成功。耗时包含输入与输出校验，不含策略读取。未开启策略的节点也计入统计。
                </small>
              </article>
              <article>
                <header>
                  <h2>最近链路</h2>
                  <small>按结束时间倒序 · 最多 30 条</small>
                </header>
                {data.recent.map((row, i) => (
                  <details className="obsItem" key={row.id} open={i === 0}>
                    <summary>
                      #{row.id} · {new Date(row.created * 1000).toLocaleString()} · {row.nodes.length} 个节点
                      · {ms(row.elapsed)}
                      {row.nodes.some((n) => n.status !== "ok") ? " · 有拦截、异常或降级" : ""}
                    </summary>
                    {!row.nodes.length && <p>本次调度未执行节点</p>}
                    {row.nodes.map((n, j) => (
                      <div className="traceNode" key={j}>
                        <strong>{j + 1}</strong>
                        <b title={n.key}>{code(n.key)}</b>
                        <small>
                          {n.team ? "协同 · " : ""}
                          {modes[n.mode]}
                        </small>
                        <span className={n.status === "ok" ? "gain" : "error"}>
                          {outcomes[n.status] || n.status}
                          {(n.attempts || 0) > 1 ? " · 重试 " + (n.attempts! - 1) + " 次" : ""}
                        </span>
                        <small>{ms(n.elapsed)}</small>
                      </div>
                    ))}
                  </details>
                ))}
              </article>
            </>
          )}
        </>
      )}
    </div>
  );
}
