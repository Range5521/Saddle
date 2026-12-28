import type { State } from "./api";
import { Workflow } from "lucide-react";
import "./architecture.css";

type Entry = { file: string; module: string; name: string; line: number; method: string };
type Route = { cases: string[]; selected: string[]; order: string[]; line: number };
type Flow = Entry & {
  wrapped?: boolean;
  registry: string;
  entries: (Entry & { chain: string[] })[];
  routes: Route[];
};
export type Architecture = {
  profiles?: {
    file: string;
    name: string;
    line: number;
    registered: boolean;
    asynchronous: boolean;
    reads: string[];
    writes: string[];
  }[];
  entries: Entry[];
  flows: Flow[];
  truncated: boolean;
};

const condition = (r: Route) => r.cases.join(" / ") || "默认分支";

export function RouteWarnings({ s, after }: { s: State; after: Record<string, string[]> }) {
  const issues = new Set<string>();
  for (const f of s.architecture?.flows || []) {
    for (const r of f.routes) {
      const keys = r.order.map((c) => f.registry + "#" + c);
      keys.forEach((key, i) => {
        const local = s.business?.[key]?.approved;
        const required = local?.enabled ? local.after || [] : [];
        for (const parent of [...(after[key] || []), ...required]) {
          if (!keys.slice(0, i).includes(parent)) {
            issues.add(
              condition(r) +
                " · " +
                (s.business?.[key]?.title || key) +
                " 需要的前置节点 " +
                (s.business?.[parent]?.title || parent) +
                (keys.includes(parent) ? " 排在后面" : " 未被选中"),
            );
          }
        }
      });
    }
  }
  return issues.size ? (
    <div role="status" className="routeWarning">
      <b>部分路由可能被拦截</b>
      {[...issues].map((m) => (
        <div key={m}>{m}</div>
      ))}
      请核对项目策略和已启用的节点契约。
    </div>
  ) : null;
}

export function ArchitectureView({ s, filter }: { s: State; filter: string }) {
  const a = s.architecture;
  if (!a) return <p>重新扫描项目可分析 Python 接口与业务路由。</p>;
  const entries = a.entries.filter((e) => !filter || e.module === filter);
  const flows = a.flows.filter(
    (f) => !filter || f.module === filter || f.entries.some((e) => e.module === filter),
  );
  if (!entries.length && !flows.length && !a.truncated) return null;
  return (
    <section className="arch">
      <h3>
        <Workflow size={18} />
        项目架构与业务流程
      </h3>
      <p>
        静态分析 · {entries.length} 个 HTTP 入口 · {flows.length} 个调度点
        {a.truncated ? " · 已达分析上限，仅展示部分证据" : ""}
      </p>
      {!filter && <RouteWarnings s={s} after={s.team?.active?.enabled ? s.team.active.after : {}} />}
      {flows.map((f, i) => (
        <div key={i} className="archFlow">
          <b>按注册顺序调度 · {f.name}</b>{" "}
          <code>
            {f.file}:{f.line}
          </code>
          {f.entries.map((e, j) => (
            <div className="archChain" key={j}>
              <strong>{e.method}</strong> {e.chain.join(" → ")}{" "}
              <code>
                {e.file}:{e.line}
              </code>
            </div>
          ))}
          <p>
            路由函数 {f.method} · {f.registry}
          </p>
          {f.routes.map((r, j) => (
            <div key={j} className="archRoute">
              <span>
                {condition(r)} <code>#{r.line}</code>
              </span>
              <div>
                {r.order.map((c) => s.business?.[f.registry + "#" + c]?.title || c).join(" → ") ||
                  "跳过全部节点"}
                {r.selected.join() !== r.order.join() && (
                  <small>返回列表顺序不同，调度循环按注册表筛选</small>
                )}
              </div>
            </div>
          ))}
          <p>
            Harness 建议 · {f.routes.some((r) => !r.order.length) ? "保留无需调用 Agent 的分支。" : ""}
            核对每条分支的前置条件，按最长调用链和重试次数设置预算。
          </p>
        </div>
      ))}
      {!!entries.length && (
        <details>
          <summary>查看 HTTP 入口证据（{entries.length}）</summary>
          {entries.map((e, i) => (
            <div className="archChain" key={i}>
              <strong>{e.method}</strong> {e.name}{" "}
              <code>
                {e.file}:{e.line}
              </code>
            </div>
          ))}
          <p>Harness 建议 · 核对接口的输入校验、错误返回和响应契约。</p>
        </details>
      )}
    </section>
  );
}
