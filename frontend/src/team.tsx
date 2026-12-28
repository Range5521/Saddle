import { RouteWarnings } from "./architecture";
import { useState } from "react";
import { Network } from "lucide-react";
import type { Action, State, Go } from "./api";
import { Switch } from "./widgets";
import "./team.css";

type Policy = {
  id: string;
  enabled?: boolean;
  signatures: Record<string, string>;
  after: Record<string, string[]>;
  hidden: string[];
  writable: string[];
  maxCalls: number;
  maxPerNode: number;
  timeoutMs: number;
  tokens: number;
  costMicros: number;
  stopOnFailure: boolean;
  restrictResults: boolean;
};
export type TeamState = { draft?: Policy; active?: Policy; previous?: Policy };
const budgets = [
  ["maxCalls", "函数调用上限（含重试）", 10000],
  ["maxPerNode", "单节点进入次数", 1000],
  ["timeoutMs", "调度时限（毫秒）", 3600000],
  ["tokens", "总 Token 预留上限", 1000000000],
  ["costMicros", "总费用上限（微元）", 1000000000000],
] as const;
function fields(raw: string) {
  return raw
    .split(/[,，]/)
    .map((t) => t.trim())
    .filter(Boolean);
}
function Editor({ draft, s, act }: { draft: Policy; s: State; act: Action }) {
  const [p, set] = useState(draft);
  const [hidden, setHidden] = useState(p.hidden.join(", "));
  const [write, setWrite] = useState(p.writable.join(", "));
  const keys = Object.keys(p.after);
  const title = (k: string) => s.business?.[k]?.title || k;
  return (
    <>
      <p>审核后从下一次调度开始执行，包括未单独启用节点策略的调用。现有路由不会重排。</p>
      <h4>执行依赖</h4>
      <RouteWarnings s={s} after={p.after} />
      <p>为每个节点勾选必须先成功的节点。条件路由未选中前置节点时，依赖方也会被拦截。</p>
      {keys.map((k) => (
        <div className="teamRelation" key={k}>
          <div>
            <b>{title(k)}</b>
            <small>{k}</small>
          </div>
          <div className="teamChecks">
            {keys
              .filter((o) => o !== k)
              .map((o) => (
                <label key={o} title={o}>
                  <input
                    type="checkbox"
                    checked={p.after[k].includes(o)}
                    onChange={(e) =>
                      set({
                        ...p,
                        after: {
                          ...p.after,
                          [k]: e.target.checked ? [...p.after[k], o] : p.after[k].filter((x) => x !== o),
                        },
                      })
                    }
                  />
                  {title(o)}
                </label>
              ))}
            {!p.after[k].length && <small>无项目级前置条件</small>}
          </div>
        </div>
      ))}
      <h4>数据传递与失败处理</h4>
      <div className="teamChecks">
        <label>
          <input
            type="checkbox"
            checked={p.restrictResults}
            onChange={(e) => set({ ...p, restrictResults: e.target.checked })}
          />
          仅传递已声明前置节点的成功输出
        </label>
        <label>
          <input
            type="checkbox"
            checked={p.stopOnFailure}
            onChange={(e) => set({ ...p, stopOnFailure: e.target.checked })}
          />
          失败、拦截或降级后阻止后续节点执行
        </label>
      </div>
      <div className="pair">
        <label>
          全局隐藏字段
          <input value={hidden} placeholder="用逗号分隔" onChange={(e) => setHidden(e.target.value)} />
        </label>
        <label>
          允许写回字段
          <input value={write} placeholder="留空禁止写回" onChange={(e) => setWrite(e.target.value)} />
        </label>
      </div>
      <small>每个节点使用独立副本，写回取项目与节点授权的交集。agents 结果区由调度器维护。</small>
      <h4>单次调度预算</h4>
      <div className="teamLimits">
        {budgets.map(([k, label, max]) => (
          <label key={k}>
            {label}
            <input
              type="number"
              min={0}
              max={max}
              value={p[k]}
              onChange={(e) => set({ ...p, [k]: Number(e.target.value) })}
            />
          </label>
        ))}
      </div>
      <p>
        0 表示不限。超时只拒绝结果，不能中断函数。预算仅覆盖通过 guarded_tool
        申报的预留量。单节点进入次数不含内部重试。
      </p>
      <footer>
        <button
          className="primary"
          onClick={() => act("team-approve", "", { ...p, hidden: fields(hidden), writable: fields(write) })}
        >
          批准并启用协同策略
        </button>
        <button onClick={() => act("team-reject", "", { id: p.id })}>丢弃协同草稿</button>
      </footer>
    </>
  );
}
export function Team({
  s,
  root,
  go,
  act,
  mode,
}: {
  s: State;
  root: string;
  go: Go;
  act: Action;
  mode: "active" | "review";
}) {
  const { active, draft, previous } = s.team || {};
  if (mode === "review" ? !draft : !active && !draft && !Object.keys(s.business || {}).length) return null;
  return (
    <article className="team">
      <header>
        <h2>
          <Network />
          项目协同策略
        </h2>
        {mode === "review" ? (
          <span className="tag review">待审核</span>
        ) : active ? (
          <Switch
            label="启用协同治理"
            on={!!active.enabled}
            change={() => act("team-switch", "", { id: active.id, enabled: !active.enabled })}
          />
        ) : (
          <small>尚未配置</small>
        )}
      </header>
      {mode === "review" && draft ? (
        <Editor key={draft.id} draft={draft} s={s} act={act} />
      ) : (
        <>
          {!active ? (
            <p>管理一次业务调度中的前置条件、状态传递、重复调用和共享预算。需接入新版 Trace 调度器。</p>
          ) : (
            <>
              <p>
                {active.stopOnFailure ? "异常后阻止后续执行" : "异常由业务流程处理"} ·{" "}
                {active.restrictResults ? "仅传递前置节点结果" : "沿用业务结果区"} ·{" "}
                {Object.values(active.after).flat().length} 项依赖
              </p>
              <div className="teamLimits">
                {budgets.map(([k, label]) => (
                  <div key={k}>
                    <small>{label}</small>
                    <b>{active[k] || "不限"}</b>
                  </div>
                ))}
              </div>
              <details>
                <summary>查看生效范围</summary>
                <p>
                  隐藏字段 · {active.hidden.join("、") || "无"}　允许写回 ·{" "}
                  {active.writable.join("、") || "无"}
                </p>
                {Object.entries(active.after).map(([k, v]) => (
                  <code key={k}>
                    {k} · 前置 {v.join("、") || "无"}
                  </code>
                ))}
              </details>
            </>
          )}
          <footer>
            {draft ? (
              <button onClick={() => go("更新与审核", root)}>审核协同草稿</button>
            ) : (
              <button onClick={() => act("team-draft")}>{active ? "编辑协同策略" : "创建协同策略"}</button>
            )}
            {previous && active && !draft && (
              <button onClick={() => act("team-rollback", "", { id: active.id })}>恢复上一版协同策略</button>
            )}
            <button className="link" onClick={() => go("运行观测", root)}>
              查看运行观测
            </button>
          </footer>
        </>
      )}
    </article>
  );
}
