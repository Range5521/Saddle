import { useState } from "react";
import { api, type Action, type State } from "./api";
import type { Policy, NodeSpec } from "./business";
import "./proposals.css";

type Evidence = {
  provider: string;
  model: string;
  review: string;
  facts: {
    history: null | { calls: number };
    allowedAfter: string[];
    allowedRequired: string[];
    routes: unknown[];
  };
};
export function Suggest({ root, id, act }: { root: string; id: string; act: Action }) {
  const [plan, setPlan] = useState<Evidence>();
  const [history, include] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function inspect(enabled: boolean) {
    setBusy(true);
    include(enabled);
    setPlan(undefined);
    setError("");
    try {
      setPlan(await api<Evidence>("agent-evidence", root, id, { history: enabled }));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  function send() {
    if (
      !plan ||
      !confirm("向 " + plan.provider + " 发送下方证据并调用一次 " + plan.model + "？可能产生模型费用。")
    )
      return;
    act("agent-generate", id, { history, review: plan.review });
  }
  return (
    <div className="suggest">
      <button disabled={busy} onClick={() => inspect(false)}>
        {busy ? "核对中…" : "预览 AI 契约建议"}
      </button>
      {error && <p role="alert">{error}</p>}
      {plan && (
        <div className="evidenceBox">
          <b>
            发送前核对 · {plan.provider} / {plan.model}
          </b>
          <p>本次仅为当前节点生成待审草稿。请检查名称与字段是否包含内部信息。已有策略在审批前继续生效。</p>
          <label>
            <input type="checkbox" checked={history} onChange={(e) => inspect(e.target.checked)} /> 附带最近
            1,000 次调度内的节点汇总
          </label>
          {history && (
            <p>
              {plan.facts.history
                ? "已纳入 " + plan.facts.history.calls + " 次调用，可能包含历史版本。"
                : "没有该节点的运行样本。"}
            </p>
          )}
          <p>
            匹配分支 {plan.facts.routes.length} 条 · 可新增必填{" "}
            {plan.facts.allowedRequired.join("、") || "无"} · 共同前置候选{" "}
            {plan.facts.allowedAfter.join("、") || "无"}
          </p>
          <details>
            <summary>查看发送给模型的完整业务数据</summary>
            <pre>{JSON.stringify(plan.facts, null, 2)}</pre>
          </details>
          <footer>
            <button className="primary" onClick={send}>
              发送并生成待审契约
            </button>
            <button onClick={() => setPlan(undefined)}>取消预览</button>
          </footer>
        </div>
      )}
    </div>
  );
}
export function Quality({ s, n, p }: { s: State; n: NodeSpec; p: Policy }) {
  const profile = s.architecture?.profiles?.find((x) => x.name === n.fn && x.file === n.file);
  const reads = new Set([...n.reads, ...(profile?.reads || [])]);
  const issues = new Set<string>();
  const group = s.team?.active?.enabled ? s.team.active : undefined;
  const key = n.file + "#" + n.code;
  const hidden = new Set(group?.hidden || []);
  for (const k of reads)
    if (hidden.has(k) || (p.read && !p.read.includes(k))) issues.add("静态读取字段不可见 · " + k);
  for (const k of p.required || []) if (!reads.has(k)) issues.add("未发现直接读取证据 · " + k);
  for (const k of p.write || [])
    if (!profile?.writes.includes(k) || (group && !group.writable.includes(k)))
      issues.add("请核对写回证据和项目权限 · " + k);
  const routes = (s.architecture?.flows || [])
    .filter((f) => f.registry === n.file)
    .flatMap((f) => f.routes)
    .filter((r) => r.order.includes(n.code));
  for (const parent of [...(p.after || []), ...(group?.after[key] || [])]) {
    if (!routes.length) issues.add("缺少可核对的调度分支");
    for (const r of routes) {
      if (!r.order.slice(0, r.order.indexOf(n.code)).some((c) => n.file + "#" + c === parent))
        issues.add(
          (r.cases.join(" / ") || "默认分支") + " 缺少前置 · " + (s.business?.[parent]?.title || parent),
        );
    }
  }
  if (p.retries && !p.idempotent) issues.add("重试前请确认幂等性");
  if (p.limit && p.fallback && p.fallback.length > p.limit) issues.add("降级文本超过输出上限");
  const a = n.proposal;
  return (
    <div className="evidenceBox">
      {a && a.version === p.id && (
        <>
          <b>
            AI 生成依据 · {a.provider} / {a.model}
          </b>
          <p>{a.why}</p>
          <p>
            生成时匹配 {a.routes} 条分支 · {a.usedHistory ? "使用了运行汇总" : "未使用运行汇总"} ·
            编辑后说明不自动更新
          </p>
        </>
      )}
      <b>契约检查 · {issues.size ? issues.size + " 项需核对" : "未发现已知冲突"}</b>
      {[...issues].map((m) => (
        <div className="qualityIssue" key={m}>
          {m}
        </div>
      ))}
    </div>
  );
}
