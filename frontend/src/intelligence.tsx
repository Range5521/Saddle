import { useState } from "react";
import { api, type State, type Action, type Item, type Evaluation, type Relation } from "./api";

const relationNames = { requires: "必须依赖", cooperates: "可选协同", conflicts: "互斥" };
export function Relations({ s, name, act }: { s: State; name: string; act: Action }) {
  const [links, setLinks] = useState(s.links?.[name] || {});
  const peers = s.plans[name]?.peers || [];
  const options = [
    ...new Set([...Object.keys(s.active), ...Object.keys(s.facts), ...Object.values(links).flat()]),
  ].filter((t) => t !== name);
  return (
    <details>
      <summary>依赖、协同与冲突</summary>
      <p>依赖和互斥会限制启停。协同只提供提醒，保存后立即生效。</p>
      {peers.length > 0 && <p>同模块协同建议 · {peers.join("、")}</p>}
      {!options.length ? (
        <p>当前没有其他可关联技术。</p>
      ) : (
        <>
          {(Object.keys(relationNames) as Relation[]).map((k) => (
            <fieldset key={k} className="relations">
              <legend>{relationNames[k]}</legend>
              {options.map((t) => {
                const values = links[k] || [];
                return (
                  <label key={t}>
                    <input
                      type="checkbox"
                      checked={values.includes(t)}
                      onChange={(e) =>
                        setLinks({
                          ...links,
                          [k]: e.target.checked ? [...values, t] : values.filter((x) => x !== t),
                        })
                      }
                    />
                    {t}
                  </label>
                );
              })}
            </fieldset>
          ))}
          <button onClick={() => act("links", name, links)}>保存关系</button>
        </>
      )}
    </details>
  );
}

export function Recommendation({ s, name }: { s: State; name: string }) {
  const p = s.plans[name];
  const refs = p.refs.map((i) => s.facts[name].evidence[i]);
  return (
    <div className="insight">
      <b>{p.capability}</b> · {p.reason}
      {refs.map((e, i) => (
        <code key={i}>
          {e.file}
          {e.line ? " #" + e.line : ""} {e.detail || e.package}
        </code>
      ))}
      {p.peers.length > 0 && <small>同模块可协同 · {p.peers.join("、")}</small>}
      {s.recommendations?.[name] && <p>AI 建议 · {s.recommendations[name]}</p>}
    </div>
  );
}

const labels = {
  guide: "项目提示",
  rules: "常驻规则",
  skills: "按需流程",
  protect: "保护路径",
  on: "整体开关",
  flags: "能力开关",
  schema: "格式版本",
};
export function Inspection({
  s,
  name,
  root,
  item,
  update,
  dirty,
}: {
  s: State;
  name: string;
  root: string;
  item: Item;
  update: (v: Item) => void;
  dirty: boolean;
}) {
  const [report, setReport] = useState<{ key: string; value: Evaluation }>();
  const [error, setError] = useState("");
  const origin = s.pending?.[name];
  const key = JSON.stringify([item, s.active, s.links, s.facts[name]]);
  const current = report?.key === key ? report.value : dirty ? undefined : s.quality[name];
  async function evaluate() {
    setError("");
    try {
      setReport({ key, value: await api<Evaluation>("assess", root, name, item) });
    } catch (e) {
      setError(String(e));
    }
  }
  const old = s.active[name];
  const suggestion = s.suggested?.[name];
  const changed = old
    ? (Object.keys(labels) as (keyof Item)[]).filter(
        (k) => JSON.stringify(item[k]) !== JSON.stringify(old[k]),
      )
    : [];
  return (
    <>
      {origin?.experiment && (
        <div className="preview">
          <b>评估优化 · {origin.experiment.task}</b>
          <p>
            依据最近 {origin.experiment.samples} 组样本（截至 #{origin.experiment.latest}
            ）提出以下建议。对比只覆盖保存的草稿，手动修改后需重新验证。
          </p>
          {origin.experiment.added.map((tip) => (
            <p key={tip}>{tip}</p>
          ))}
        </div>
      )}
      {origin && (
        <details>
          <summary>
            {origin.source === "evolve"
              ? "评估优化"
              : origin.source === "import"
                ? "文件导入"
                : origin.source === "generate"
                  ? "AI 生成"
                  : "本地生成"}{" "}
            ·{" "}
            {origin.experiment
              ? origin.experiment.task
              : origin.source === "import"
                ? "需人工核对"
                : origin.template
                  ? "通用模板 v" + origin.template
                  : "内置知识"}{" "}
            · 查看依据
          </summary>
          {origin.evidence.map((e, i) => (
            <code key={i}>
              {e.file}
              {e.line ? " #" + e.line : ""} {e.kind} {e.detail || e.package}
            </code>
          ))}
          {!origin.evidence.length && <p>无项目证据</p>}
        </details>
      )}
      {old && <p>与当前版本相比 · {changed.map((k) => labels[k]).join("、") || "内容一致"}</p>}
      {old &&
        suggestion &&
        s.conflicts?.[name]?.map((k) => (
          <fieldset key={k}>
            <legend>{labels[k]}存在分歧</legend>
            <p>
              {origin?.source === "import"
                ? "草稿采用导入内容，批准后替换当前定义。"
                : "默认保留人工修改，可选择新建议后再编辑。"}
            </p>
            <div className="pair">
              {[old, suggestion].map((v, i) => (
                <div key={i}>
                  <pre>{JSON.stringify(v[k], null, 2)}</pre>
                  <button onClick={() => update({ ...item, [k]: structuredClone(v[k]) })}>
                    {i ? "采用建议" : "使用已批准内容"}
                  </button>
                </div>
              ))}
            </div>
          </fieldset>
        ))}
      <div className="insight">
        <header>
          <b>本地质量检查</b>
          <button onClick={evaluate}>重新检查</button>
        </header>
        {error && <p className="error">{error}</p>}
        {current ? (
          <>
            <small>预计常驻上下文 · {current.characters} / 3500 字符</small>
            {current.warnings.length ? (
              current.warnings.map((w) => (
                <p className="error" key={w}>
                  {w}
                </p>
              ))
            ) : (
              <p>当前检查项未发现问题，仍需审核具体内容。</p>
            )}
          </>
        ) : (
          <p>编辑后请重新检查。</p>
        )}
      </div>
    </>
  );
}
export function Updates({ s, act }: { s: State; act: Action }) {
  if (!Object.keys(s.updates).length) return null;
  return (
    <article>
      <h3>建议复核</h3>
      {Object.entries(s.updates).map(([name, reasons]) => (
        <div key={name} className="line">
          <div>
            <b>{name}</b>
            <p>{reasons.join(" · ")}</p>
          </div>
          {s.drafts[name] ? (
            <small>已有草稿</small>
          ) : s.facts[name] ? (
            <footer>
              <button onClick={() => act("local", name)}>本地更新</button>
              <button onClick={() => act("generate", name)}>AI 更新</button>
            </footer>
          ) : (
            <small>保留当前版本</small>
          )}
        </div>
      ))}
    </article>
  );
}
