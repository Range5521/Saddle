import type { NodeSpec, Policy } from "./business";
import { useState } from "react";

export type V2 = {
  schema: 2;
  role: string;
  required: string[];
  read: string[] | null;
  write: string[];
  tools: string[] | null;
  after: string[];
  tokens: number;
  timeoutMs: number;
  costMicros: number;
  retries: number;
  idempotent: boolean;
  fallback: string;
};
function Names({
  title,
  values,
  update,
}: {
  title: string;
  values: string[];
  update: (v: string[]) => void;
}) {
  const [raw, setRaw] = useState(values.join(", "));
  return (
    <label>
      {title}
      <input
        value={raw}
        placeholder="多个名称用逗号分隔"
        onChange={(e) => {
          setRaw(e.target.value);
          update(
            e.target.value
              .split(/[,，]/)
              .map((x) => x.trim())
              .filter(Boolean),
          );
        }}
      />
    </label>
  );
}
export function Contract({
  p,
  nodes,
  identity,
  change,
}: {
  p: V2;
  nodes: [string, NodeSpec][];
  identity: string;
  change: (patch: Partial<Policy>) => void;
}) {
  const limits = [
    ["timeoutMs", "返回时限（毫秒）", 600000],
    ["retries", "额外重试次数", 3],
    ["tokens", "Token 预留上限", 100000000],
    ["costMicros", "费用上限（微元）", 1000000000000],
  ] as const;
  return (
    <details className="contract">
      <summary>v2 执行契约 · {p.role}</summary>
      <label>
        职责说明（供审核）
        <input maxLength={300} value={p.role} onChange={(e) => change({ role: e.target.value })} />
      </label>
      <h4>共享状态</h4>
      <div className="pair">
        <Names title="必填字段" values={p.required} update={(required) => change({ required })} />
        <Names title="允许写回的字段" values={p.write} update={(write) => change({ write })} />
      </div>
      <label className="inlineOption">
        <input
          type="checkbox"
          checked={p.read !== null}
          onChange={(e) =>
            change({
              read: e.target.checked
                ? [...new Set([...nodes.find(([key]) => key === identity)![1].reads, ...p.required])]
                : null,
            })
          }
        />
        只传入指定字段
      </label>
      {p.read !== null && (
        <Names title="可读字段（留空不传入任何字段）" values={p.read} update={(read) => change({ read })} />
      )}
      <p>默认可读全部字段。仅在成功后写回指定顶层字段，写回会替换该字段的完整值。</p>
      {nodes.length > 1 && (
        <fieldset>
          <legend>本次调度须先成功的节点</legend>
          {nodes
            .filter(([key]) => key !== identity)
            .map(([key, n]) => (
              <label className="inlineOption" key={key}>
                <input
                  type="checkbox"
                  checked={p.after.includes(key)}
                  onChange={(e) =>
                    change({ after: e.target.checked ? [...p.after, key] : p.after.filter((k) => k !== key) })
                  }
                />
                {n.title} · {key}
              </label>
            ))}
          <small>不会自动重排。条件路由跳过前置节点时，当前节点会被拦截。</small>
        </fieldset>
      )}
      <h4>工具与预算</h4>
      <label className="inlineOption">
        <input
          type="checkbox"
          checked={p.tools !== null}
          onChange={(e) => change({ tools: e.target.checked ? [] : null })}
        />
        只允许指定工具
      </label>
      {p.tools !== null && (
        <Names title="工具名称（留空全部拒绝）" values={p.tools} update={(tools) => change({ tools })} />
      )}
      <p>仅约束通过 guarded_tool 接入的调用，按声明的上限预留，跨重试累加。1 元等于 1,000,000 微元。</p>
      <div className="pair">
        {limits.map(([field, title, max]) => (
          <label key={field}>
            {title}
            <input
              type="number"
              min={0}
              max={max}
              value={p[field]}
              onChange={(e) => change({ [field]: Number(e.target.value) })}
            />
          </label>
        ))}
      </div>
      <p>0 表示不设上限或不重试。时限涵盖全部尝试，超时结果会丢弃，无法强制中断正在执行的函数。</p>
      <label className="inlineOption">
        <input
          type="checkbox"
          checked={p.idempotent}
          onChange={(e) => change({ idempotent: e.target.checked })}
        />
        确认节点支持安全重试
      </label>
      <label>
        异常降级文本（留空则抛出原异常）
        <textarea
          rows={2}
          maxLength={2000}
          value={p.fallback}
          onChange={(e) => change({ fallback: e.target.value })}
        />
      </label>
      <small>仅处理函数异常。校验拦截不重试、不降级。降级不写回状态，也不满足后续节点的成功条件。</small>
    </details>
  );
}
