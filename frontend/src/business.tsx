import { Suggest, Quality } from "./proposals";
import { Contract, type V2 } from "./contracts";
import { useState } from "react";
import { Workflow, Check, Layers } from "lucide-react";
import { type Action, type State, type Go } from "./api";
import { Switch } from "./widgets";
import "./business.css";

export type Policy = Partial<V2> & {
  id: string;
  isolate: boolean;
  nonempty: boolean;
  limit: number;
  objects: string[];
  enabled?: boolean;
};
export type NodeSpec = {
  title: string;
  code: string;
  file: string;
  fn: string;
  line: number;
  reads: string[];
  objects: string[];
  draft?: Policy;
  approved?: Policy;
  proposal?: {
    why: string;
    model: string;
    provider: string;
    version: string;
    usedHistory: boolean;
    routes: number;
  };
  stale: boolean;
};
type Props = { s: State; act: Action; go: Go; root: string };

export function ProjectGuide({ s, go, act, root }: Props) {
  const nodes = Object.values(s.business || {});
  const count = Object.keys(s.facts).length;
  const pending =
    Number(!!s.team?.draft) + Object.keys(s.drafts).length + nodes.filter((n) => n.draft).length;
  const ready =
    Number(!!s.team?.active) + Object.keys(s.active).length + nodes.filter((n) => n.approved).length;
  const fresh = Object.keys(s.facts).filter((t) => s.facts[t].used && !s.active[t] && !s.drafts[t]);
  return (
    <article className="projectGuide">
      <header>
        <h2>
          <Layers />
          项目接入进度
        </h2>
        <small>
          {count} 项技术 · {nodes.length} 个业务 Agent
        </small>
      </header>
      <div className="flowLine">
        <b>扫描完成</b>
        <span>›</span>
        <b>{pending} 份待审核</b>
        <span>›</span>
        <b>{ready} 份已批准</b>
      </div>
      <p>
        业务 Agent 策略在项目代码调用节点时执行。下方技术栈建议用于 AI 编程工具，点击「AI 推荐」只分析适用性。
      </p>
      <footer>
        {pending > 0 && (
          <button className="primary" onClick={() => go("更新与审核", root)}>
            审核草稿（{pending}）
          </button>
        )}
        {ready > 0 && <button onClick={() => go("Harness", root)}>管理已批准策略</button>}
        {!!fresh.length && (
          <button onClick={() => act("local-batch", "", fresh)}>批量生成技术草稿（{fresh.length}）</button>
        )}
      </footer>
    </article>
  );
}

export function Business({ s, act, go, root, mode }: { mode: "scan" | "review" | "active" } & Props) {
  const all = Object.entries(s.business || {});
  const nodes = all.filter(([, n]) => mode === "scan" || (mode === "review" ? n.draft : n.approved));
  const [edited, setEdited] = useState<Record<string, Policy>>({});
  if (!nodes.length) return null;
  const fresh = nodes.filter(([, n]) => !n.approved && !n.draft).map(([key]) => key);
  const pending = nodes.filter(([, n]) => n.draft);
  const payload = (pairs: typeof nodes) =>
    Object.fromEntries(pairs.map(([key, n]) => [key, edited[n.draft!.id] || n.draft]));
  return (
    <article className="business">
      <header>
        <h2>
          <Workflow />
          业务 Agent · {nodes.length}
        </h2>
        <span className="tag">Python 运行时</span>
      </header>
      <p>
        按节点执行输入检查、状态隔离和输出校验。只对已接入 Saddle
        包装器的业务调用生效，不改变原有路由。校验失败时抛出异常，由业务项目处理。
      </p>
      {nodes.map(([key, n]) => {
        const policy = mode !== "active" && n.draft ? edited[n.draft.id] || n.draft : n.approved;
        const change = (patch: Partial<Policy>) =>
          policy && setEdited((old) => ({ ...old, [policy.id]: { ...policy, ...patch } }));
        return (
          <div className="businessRow" key={key}>
            <header>
              <h3>
                {n.title} <small>{n.code}</small>
              </h3>
              <span className={"tag " + (n.draft ? "review" : n.approved?.enabled ? "enabled" : "")}>
                {mode !== "active" && n.draft
                  ? "待审核"
                  : n.approved?.enabled
                    ? "已启用"
                    : n.approved
                      ? "已停用"
                      : n.stale
                        ? "节点已变化，需重新生成"
                        : "待生成"}
              </span>
            </header>
            <code>
              {n.file} #{n.line} · {n.fn}(state) → str
            </code>
            <p>
              {n.reads.length ? "读取字段 · " + n.reads.join("、") : "未发现直接的 state.get 读取"}
              {n.objects.length ? "。以下字段存在时须为字典 · " + n.objects.join("、") : "。"}
            </p>
            {mode === "review" && policy && (
              <>
                {policy.schema === 2 && <Quality s={s} n={n} p={policy} />}
                <div className="policyOptions">
                  <label>
                    <input
                      type="checkbox"
                      disabled={policy.schema === 2}
                      checked={policy.isolate}
                      onChange={(e) => change({ isolate: e.target.checked })}
                    />
                    隔离共享状态副本
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={policy.nonempty}
                      onChange={(e) => change({ nonempty: e.target.checked })}
                    />
                    拒绝空白输出
                  </label>
                  <label>
                    输出字符上限（0 不限制）
                    <input
                      type="number"
                      min="0"
                      max="100000"
                      value={policy.limit}
                      onChange={(e) => change({ limit: Number(e.target.value) })}
                    />
                  </label>
                </div>
                {policy.schema === 2 ? (
                  <Contract key={policy.id} p={policy as V2} nodes={all} identity={key} change={change} />
                ) : (
                  <button onClick={() => act("agent-upgrade", key, policy.id)}>升级为 v2 草稿</button>
                )}
                <footer>
                  <button onClick={() => act("agent-approve", "", payload([[key, n]]))}>
                    批准并启用此节点
                  </button>
                  <button onClick={() => act("agent-reject", "", payload([[key, n]]))}>拒绝此草稿</button>
                </footer>
              </>
            )}
            {mode === "scan" && !n.draft && <Suggest id={key} root={root} act={act} />}
            {mode === "scan" && !policy && (
              <button onClick={() => act("agent-draft", "", [key])}>生成节点草稿</button>
            )}
            {mode === "active" && policy && (
              <>
                <small>
                  {policy.schema === 2 ? "v2 · " + policy.role + " · " : "v1 · "}
                  {policy.isolate ? "隔离状态" : "共享原状态"} · {policy.nonempty ? "非空字符串" : "字符串"} ·{" "}
                  {policy.limit ? policy.limit + " 字符" : "不限长度"}
                </small>
                <footer>
                  <Switch
                    label="运行时策略"
                    on={!!policy.enabled}
                    change={() => act("agent-switch", key, { id: policy.id, enabled: !policy.enabled })}
                  />
                  {n.draft ? (
                    <button onClick={() => go("更新与审核", root)}>审核变更</button>
                  ) : (
                    <button onClick={() => act("agent-upgrade", key, policy.id)}>
                      {policy.schema === 2 ? "编辑 v2 契约" : "升级为 v2 草稿"}
                    </button>
                  )}
                  <button
                    disabled={!!n.draft}
                    className="danger"
                    onClick={() => act("agent-remove", key, { id: policy.id })}
                  >
                    移除策略
                  </button>
                </footer>
              </>
            )}
          </div>
        );
      })}
      <footer>
        {mode === "scan" && !!fresh.length && (
          <button className="primary" onClick={() => act("agent-draft", "", fresh)}>
            生成全部未配置节点（{fresh.length}）
          </button>
        )}
        {mode === "scan" && !!pending.length && (
          <button onClick={() => go("更新与审核", root)}>审核业务 Agent</button>
        )}
        {mode === "review" && pending.length > 1 && (
          <button className="primary" onClick={() => act("agent-approve", "", payload(pending))}>
            <Check />
            全部批准并启用（{pending.length}）
          </button>
        )}
      </footer>
    </article>
  );
}
