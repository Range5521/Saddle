import { useEffect, useState } from "react";
import { Copy, Play, FlaskConical } from "lucide-react";
import { api, type Action, type Go, type State } from "./api";
import { Empty } from "./widgets";
import "./benchmark.css";

type Outcome = {
  checks: Record<string, boolean>;
  rules: Record<string, boolean>;
  success: boolean;
  error: string;
};
type Pair = { id: number; created: number; baseline: Outcome; treatment: Outcome };
type Report = {
  baseline: string;
  issues: { label: string; tip: string; count: number; regressions: number }[];
  invalid: number;
  task: string;
  title: string;
  tasks: Record<string, string>;
  columns: string[];
  prompt: string;
  context: string;
  revision: string;
  history: Pair[];
};
const sides = ["baseline", "treatment"] as const;

const metrics = [
  ["checks", "用例通过率"],
  ["rules", "规范遵循率"],
  ["success", "任务成功率"],
] as const;
function Results({ rows, labels }: { rows: Pair[]; labels: string[] }) {
  if (!rows.length)
    return (
      <article>
        <h3>暂无记录</h3>
        <p>提交两组答案后，这里会显示各项通过率和失败原因。</p>
      </article>
    );
  return (
    <article aria-live="polite">
      <header>
        <h2>对照结果</h2>
        <small>当前对照 · 最近 {rows.length} 组</small>
      </header>
      <div className="rates">
        {metrics.map(([field, title]) => {
          const values = sides.map((side) => {
            const data = rows.flatMap((row) =>
              field === "success" ? [row[side].success] : Object.values(row[side][field]),
            );
            return (data.filter(Boolean).length / data.length) * 100;
          });
          const diff = +(values[1] - values[0]).toFixed(1);
          return (
            <div key={field}>
              <header>
                <b>{title}</b>
                <small className={diff < 0 ? "error" : diff > 0 ? "gain" : ""}>
                  {diff > 0 ? "+" : ""}
                  {diff} 个百分点
                </small>
              </header>
              {values.map((v, i) => (
                <div className="rate" key={i}>
                  <b>{i ? "B" : "A"}</b>
                  <progress max={100} value={v} aria-label={labels[i] + title} />
                  <span>{+v.toFixed(1)}%</span>
                </div>
              ))}
            </div>
          );
        })}
      </div>
      <p>任务成功要求全部用例与两项规范都通过。差值为 B 减 A，仅描述这批样本。</p>
      {rows.map((row, i) => (
        <details key={row.created + "-" + i} open={i === 0}>
          <summary>
            {i === 0 ? "最近一次 · " : ""}
            {new Date(row.created * 1000).toLocaleString()} ·{" "}
            {sides.map((side, n) => (n ? "B" : "A") + (row[side].success ? " 成功" : " 未通过")).join(" / ")}
          </summary>
          <div className="pair">
            {sides.map((side, n) => (
              <div key={side}>
                <b>{labels[n]}</b>
                {row[side].error && <p className="error">{row[side].error}</p>}
                {Object.entries({ ...row[side].checks, ...row[side].rules }).map(([name, pass]) => (
                  <div className="line" key={name}>
                    <span>{name}</span>
                    <span className={pass ? "gain" : "error"}>{pass ? "通过" : "未通过"}</span>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </details>
      ))}
    </article>
  );
}
export function Benchmark({
  root,
  active,
  drafts,
  act,
  go,
}: {
  root: string;
  active: State["active"];
  drafts: State["drafts"];
  act: Action;
  go: Go;
}) {
  const names = Object.keys(active);
  const [group, setGroup] = useState(""),
    [entry, setEntry] = useState("");
  const [name, setName] = useState(names[0]),
    [task, setTask] = useState("buyers");
  const [report, setReport] = useState<Report>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const [sql, setSql] = useState(["", ""]),
    [copied, setCopied] = useState(-1);
  const tech = names.includes(name) ? name : names[0];
  const [standard, setStandard] = useState(false);
  const compare = !!drafts[tech] && !standard;
  const labels = compare ? ["A · 当前版本", "B · 待审草稿"] : ["A · 无 Harness", "B · 启用 Harness"];
  const project = task === "project" || task === "control";
  useEffect(() => {
    let live = true;
    setReport(undefined);
    setSql(["", ""]);
    setError("");
    setCopied(-1);
    if (tech)
      api<Report>("benchmark", root, tech, { task, group, compare })
        .then((r) => {
          if (live) setReport(r);
        })
        .catch((e) => {
          if (live) setError(String(e));
        });
    return () => {
      live = false;
    };
  }, [root, tech, task, active, group, compare]);
  if (!tech)
    return (
      <Empty title="先批准一项 Harness，再进行对照">
        <button onClick={() => go("项目管理")}>查看项目</button>
      </Empty>
    );
  async function submit() {
    if (!report || busy) return;
    setBusy(true);
    setError("");
    try {
      const r = await api<Report>("benchmark-run", root, tech, {
        task,
        group,
        compare,
        revision: report.revision,
        baseline: sql[0],
        treatment: sql[1],
      });
      setReport(r);
      setSql(["", ""]);
      setCopied(-1);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="stack experiment">
      <article>
        <header>
          <h2>
            <FlaskConical /> Harness 对照实验
          </h2>
          <small>本地判分 · 不调用模型</small>
        </header>
        <div className="selectors">
          <label>
            评估对象
            <select
              disabled={busy}
              value={tech}
              onChange={(e) => {
                setName(e.target.value);
                setTask("buyers");
                setStandard(false);
              }}
            >
              {names.map((t) => (
                <option key={t} value={t}>
                  {t}
                  {active[t].on ? "" : "（模拟启用）"}
                </option>
              ))}
            </select>
          </label>
          <label>
            编程任务
            <select disabled={busy || !report} value={task} onChange={(e) => setTask(e.target.value)}>
              {Object.entries(report?.tasks || {}).map(([id, title]) => (
                <option value={id} key={id}>
                  {title}
                </option>
              ))}
            </select>
          </label>
          <label>
            实验标识 · 模型与版本
            <input
              maxLength={80}
              disabled={busy}
              value={entry}
              placeholder="例如 deepseek-flash · 第 1 轮"
              onChange={(e) => setEntry(e.target.value)}
            />
          </label>
        </div>
        {drafts[tech] && (
          <div className="line preview">
            <b>{compare ? "正在比较当前版本与已保存草稿" : "正在对比无提示与当前版本"}</b>
            <button disabled={busy} onClick={() => setStandard(!standard)}>
              {compare ? "切换到基准实验" : "比较待审草稿"}
            </button>
            <button onClick={() => go("更新与审核", root)}>前往审核</button>
          </div>
        )}
        {entry.trim() !== group ? (
          <button disabled={busy} onClick={() => setGroup(entry.trim())}>
            切换实验并清空输入
          </button>
        ) : (
          <small>
            {group ? "仅统计相同标识的记录" : "未指定标识。不同模型请分别填写标识，避免合并统计。"}
          </small>
        )}
        {entry.trim() === group && report && (
          <>
            <p>{report.prompt}</p>
            <details>
              <summary>评分约定与实验组上下文</summary>
              <p>
                {project
                  ? "按扫描到的目标模块、版本、风险类别、结论和字段集合评分。题目含项目元数据。"
                  : "列名依次为 " + report.columns.join("、") + "，使用 :tenant 绑定参数。"}
                仅模拟当前单项的 CodeBuddy 提示，保留分项开关，不改变项目状态。
              </p>
              {compare && (
                <>
                  <b>{labels[0]}</b>
                  <pre className="preview">{report.baseline || "无上下文"}</pre>
                  <b>{labels[1]}</b>
                </>
              )}
              <pre className="preview">{report.context || "没有匹配的提示"}</pre>
            </details>
            {report.context === report.baseline ? (
              <p className="error">两组上下文相同，请检查提示、规则开关及流程触发词。</p>
            ) : (
              <>
                <p>
                  用相同模型分别开启两个干净会话，关闭额外注入。复制前请核对上下文中的内部信息。粘贴纯
                  {project ? " JSON" : " SQL"}，切换任务或离开本页会清空输入。
                </p>
                <div className="pair">
                  {sides.map((side, i) => (
                    <div key={side}>
                      <header>
                        <b>{labels[i]}</b>
                        <button
                          disabled={busy}
                          onClick={async () => {
                            try {
                              await navigator.clipboard.writeText(
                                report.prompt +
                                  ((i ? report.context : report.baseline)
                                    ? "\n\n项目约定\n" + (i ? report.context : report.baseline)
                                    : ""),
                              );
                              setCopied(i);
                            } catch {
                              setError("无法复制，请手动复制题目和相应上下文。");
                            }
                          }}
                        >
                          <Copy />
                          {copied === i ? "已复制" : "复制题目"}
                        </button>
                      </header>
                      <textarea
                        disabled={busy}
                        rows={5}
                        maxLength={2000}
                        aria-label={labels[i]}
                        placeholder={project ? '{"module": …}' : "SELECT …"}
                        value={sql[i]}
                        onChange={(e) => setSql(sql.map((v, j) => (i === j ? e.target.value : v)))}
                      />
                    </div>
                  ))}
                </div>
                <footer>
                  <button className="primary" disabled={busy || sql.some((v) => !v.trim())} onClick={submit}>
                    <Play />
                    运行对照
                  </button>
                  <small>本地判分，仅保留分项结果，不保存答案原文。</small>
                </footer>
              </>
            )}
          </>
        )}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </article>
      {entry.trim() === group && report && (
        <>
          {report.history.length > 0 && (
            <article>
              <header>
                <h2>失败分析</h2>
                <small>B 组 · 最近 {report.history.length} 组</small>
              </header>
              {report.invalid > 0 && (
                <p>有 {report.invalid} 份 B 组答案格式错误或无法运行，已计入失败，不用于生成建议。</p>
              )}
              {!report.issues.length && <p>暂无可用于优化的失败项。</p>}
              {report.issues.map((issue) => (
                <div className="finding" key={issue.label}>
                  <header>
                    <b>{issue.label}</b>
                    <small>
                      失败 {issue.count} 次 · 其中 A 通过 {issue.regressions} 次
                    </small>
                  </header>
                  <p>{issue.tip}</p>
                </div>
              ))}
              {!!report.issues.length && !drafts[tech] && (
                <footer>
                  <button
                    className="primary"
                    onClick={() => {
                      setStandard(false);
                      act("evolve", tech, {
                        task,
                        group,
                        revision: report.revision,
                        latest: report.history[0].id,
                      });
                    }}
                  >
                    生成优化草稿
                  </button>
                  <small>按失败项提出最多两条建议，保留现有开关。请人工核对适用范围。</small>
                </footer>
              )}
            </article>
          )}
          <Results labels={labels} rows={report.history} />
        </>
      )}
    </div>
  );
}
