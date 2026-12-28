import { useEffect, useRef, useState } from "react";
import { ArrowRight, Play, Pause, StepBack, StepForward, Network } from "lucide-react";
import type { State } from "./api";
import type { Report, NodeEvent } from "./traces";
import "./topology.css";

type Row = Report["recent"][number];
type Labels = Record<string, string>;
const ms = (us: number) => (us / 1000).toFixed(3) + " ms";
const code = (key: string) => key.split("#").at(-1);
function tone(n: NodeEvent) {
  if (n.status === "ok") return "ok";
  if (n.status === "fallback") return "fallback";
  return ["exception", "isolation"].includes(n.status) ? "failed" : "blocked";
}
const labels = { ok: "成功", fallback: "降级", failed: "异常", blocked: "拦截" };

function Branches({ state, row, step }: { state: State; row?: Row; step: number }) {
  const flows = state.architecture?.flows || [];
  if (!flows.length) return <p>当前快照没有可对照的调度分支。可在项目管理重新扫描。</p>;
  return (
    <div className="branchMap">
      <h3>
        路由拓扑 <small>当前扫描快照</small>
      </h3>
      {flows.map((f, i) => (
        <div key={i} className="branchFlow">
          <b title={f.file}>{f.name}</b>
          <div>
            {f.routes.map((r, j) => {
              const match =
                !!row &&
                row.nodes.length === r.order.length &&
                r.order.every((c, k) => row.nodes[k].key === f.registry + "#" + c);
              return (
                <div className={"branchLane" + (match ? " matched" : "")} key={j}>
                  <small>
                    {r.cases.join(" / ") || "默认分支"}
                    {match && <strong>顺序吻合</strong>}
                  </small>
                  <div>
                    {!r.order.length && <span>跳过节点</span>}
                    {r.order.map((c, k) => (
                      <span key={k} className={match && k <= step ? "visited" : ""}>
                        <ArrowRight size={14} />
                        {state.business?.[f.registry + "#" + c]?.title || c}
                      </span>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      ))}
      <small>按注册表路径和完整节点顺序匹配。多个分支可能吻合，不能据此确定历史意图。</small>
    </div>
  );
}

function Playback({
  row,
  state,
  outcomes,
  modes,
}: {
  row: Row;
  state: State;
  outcomes: Labels;
  modes: Labels;
}) {
  const nodes = row.nodes;
  const [step, setStep] = useState(nodes.length - 1);
  const [playing, setPlaying] = useState(false);
  const [delay, setDelay] = useState(1200);
  const rail = useRef<HTMLDivElement>(null);
  const current = nodes[step];
  const end = nodes.length - 1;
  function seek(i: number) {
    setPlaying(false);
    setStep(i);
  }
  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(() => {
      if (step >= end) setPlaying(false);
      else setStep(step + 1);
    }, delay);
    return () => window.clearTimeout(timer);
  }, [playing, step, delay, end]);
  useEffect(() => {
    const host = rail.current;
    const el = host?.querySelector<HTMLElement>('[aria-current="step"]');
    if (host && el) host.scrollLeft = el.offsetLeft - (host.clientWidth - el.offsetWidth) / 2;
  }, [step]);
  const alerts = nodes
    .map((n, i) => ({ n, i }))
    .filter(({ n }) => n.status !== "ok" || (n.attempts || 0) > 1);
  const max = Math.max(1, ...nodes.map((n) => n.elapsed));
  return (
    <>
      {current ? (
        <>
          <div className="playTools">
            <button
              className="primary"
              disabled={end === 0}
              onClick={() => {
                if (!playing && step === end) setStep(0);
                setPlaying(!playing);
              }}
            >
              {playing ? <Pause /> : <Play />}
              {playing ? "暂停回放" : step === end ? "从头回放" : "继续回放"}
            </button>
            <button aria-label="上一步" disabled={!step} onClick={() => seek(step - 1)}>
              <StepBack />
            </button>
            <button aria-label="下一步" disabled={step === end} onClick={() => seek(step + 1)}>
              <StepForward />
            </button>
            <span>
              {step + 1} / {nodes.length}
            </span>
            <select aria-label="回放间隔" value={delay} onChange={(e) => setDelay(Number(e.target.value))}>
              <option value={2400}>2.4 秒 / 步</option>
              <option value={1200}>1.2 秒 / 步</option>
              <option value={600}>0.6 秒 / 步</option>
            </select>
          </div>
          <div className="runRail" ref={rail} aria-label="实际执行路径">
            {nodes.map((n, i) => (
              <div className="runLink" key={i}>
                {i > 0 && <ArrowRight size={18} className={i <= step ? "lit" : ""} />}
                <button
                  data-tone={tone(n)}
                  aria-current={step === i ? "step" : undefined}
                  className={i > step ? "future" : ""}
                  onClick={() => seek(i)}
                  title={n.key}
                >
                  <small>
                    {String(i + 1).padStart(2, "0")} · {i > step ? "待回放" : labels[tone(n)]}
                  </small>
                  <b>{code(n.key)}</b>
                  <span>
                    {i > step ? "—" : ms(n.elapsed)}
                    {i <= step && (n.attempts || 0) > 1 ? " · 重试 " + (n.attempts! - 1) : ""}
                  </span>
                  <i style={{ width: (i > step ? 0 : (100 * n.elapsed) / max) + "%" }} />
                </button>
              </div>
            ))}
          </div>
          <div className="runFocus" data-tone={tone(current)} aria-live="polite">
            <b>
              第 {step + 1} 步 · {labels[tone(current)]} · {outcomes[current.status] || current.status}
            </b>
            <code>{current.key}</code>
            <div>
              {modes[current.mode] || current.mode}
              {current.team ? " · 项目协同已启用" : ""} · {ms(current.elapsed)}
              {current.attempts != null && " · 尝试 " + current.attempts + " 次"}
              {(current.attempts || 0) > 1 && " · 重试 " + (current.attempts! - 1) + " 次"}
            </div>
            {current.tools != null && (
              <small>
                工具调用 {current.tools} 次 · 预留 {current.tokens || 0} Token / {current.costMicros || 0}{" "}
                微元
              </small>
            )}
          </div>
          {!!alerts.length && (
            <div className="runAlerts">
              <b>定位事件</b>
              {alerts.map(({ n, i }) => (
                <button key={i} onClick={() => seek(i)}>
                  第 {i + 1} 步 · {n.status === "ok" ? "重试后成功" : outcomes[n.status] || n.status}
                </button>
              ))}
            </div>
          )}
          <small>按记录顺序逐步回放，底条表示相对最慢节点的耗时。重试合并在节点内，回放不会执行代码。</small>
        </>
      ) : (
        <p>这次调度没有节点记录，无需回放。</p>
      )}
      <Branches state={state} row={row} step={step} />
    </>
  );
}

export function Topology({
  recent,
  state,
  outcomes,
  modes,
}: {
  recent: Row[];
  state: State;
  outcomes: Labels;
  modes: Labels;
}) {
  const [selected, select] = useState<number>();
  useEffect(() => {
    if (selected != null && !recent.some((r) => r.id === selected)) select(undefined);
  }, [recent, selected]);
  const row = recent.find((r) => r.id === selected) || recent[0];
  if (!row && !state.architecture?.flows.length) return null;
  return (
    <article className="topology">
      <header>
        <h2>
          <Network size={19} />
          调用拓扑与回放
        </h2>
        {row && (
          <select aria-label="选择历史调度" value={row.id} onChange={(e) => select(Number(e.target.value))}>
            {recent.map((r) => (
              <option key={r.id} value={r.id}>
                #{r.id} · {new Date(r.created * 1000).toLocaleString()} · {r.nodes.length} 节点 ·{" "}
                {ms(r.elapsed)}
              </option>
            ))}
          </select>
        )}
      </header>
      {row ? (
        <Playback key={row.id} row={row} state={state} outcomes={outcomes} modes={modes} />
      ) : (
        <Branches state={state} step={-1} />
      )}
    </article>
  );
}
