import { useState, useEffect } from "react";
import { Cable } from "lucide-react";
import { api, type State, type Task } from "./api";
import "./integration.css";

type Preview = {
  file: string;
  runtime: string;
  mode: "install" | "undo";
  diff: string;
  sdk: string;
  hash: string;
  review: string;
};

export function Integration({ s, root, task }: { s: State; root: string; task: Task }) {
  const [preview, setPreview] = useState<Preview>();
  const [message, setMessage] = useState("");
  useEffect(() => {
    setPreview(undefined);
    setManaged(s.integrationManaged);
    setMessage("");
  }, [s]);
  const profiles = s.architecture?.profiles || [];
  const nodes = Object.values(s.business || {});
  const flows = s.architecture?.flows || [];
  const local = location.hostname === "127.0.0.1" && location.protocol === "http:";
  const [managed, setManaged] = useState(s.integrationManaged);
  const undo = preview?.mode === "undo";
  function inspect() {
    setPreview(undefined);
    setMessage("");
    task(async () => {
      setPreview(await api<Preview>("integration-preview", root));
    });
  }
  function apply() {
    if (!preview) return;
    if (
      !confirm(
        undo
          ? "恢复接入前的调度文件并删除 Saddle 创建的运行时？"
          : "修改调度文件并新增本地运行时？原调度文件将备份到 Saddle 本机数据库。已启用策略将在业务重启后生效。",
      )
    )
      return;
    task(async () => {
      setPreview(undefined);
      await api("integration-" + preview.mode, root, "", preview.review);
      setManaged(!undo);
      setMessage((undo ? "已恢复原文件。" : "已写入接入代码。") + "请重启业务进程并重新扫描项目。");
    });
  }
  if (!profiles.length && !nodes.length && !flows.length && !s.integrationManaged) return null;
  return (
    <section className="arch integration">
      <h3>
        <Cable size={18} />
        Agent 运行时接入
      </h3>
      <p>
        {nodes.length} 个已注册节点 · {profiles.filter((p) => !p.registered).length} 个候选函数 ·{" "}
        {flows.length} 个调度点
      </p>
      {!!profiles.length && (
        <details>
          <summary>查看节点职责与上下游证据</summary>
          {profiles.map((p) => {
            const node = nodes.find((n) => n.file === p.file && n.fn === p.name);
            const links = new Set<string>();
            for (const f of flows.filter((f) => f.registry === p.file)) {
              for (const route of f.routes) {
                for (const n of nodes.filter((n) => n.fn === p.name && n.file === p.file)) {
                  const i = route.order.indexOf(n.code);
                  if (i >= 0)
                    links.add(
                      (route.cases.join(" / ") || "默认分支") +
                        " · " +
                        route.order.slice(Math.max(0, i - 1), i + 2).join(" → "),
                    );
                }
              }
            }
            return (
              <div className="nodeInfo" key={p.file + p.line}>
                <b>
                  {node?.title || p.name} · {p.registered ? "注册表" : p.asynchronous ? "异步候选" : "候选"}
                </b>{" "}
                <code>
                  {p.file}:{p.line}
                </code>
                <div>
                  读取 {p.reads.join("、") || "未识别"}　写入或删除 {p.writes.join("、") || "未识别"}
                </div>
                {[...links].map((l) => (
                  <div key={l}>{l}</div>
                ))}
              </div>
            );
          })}
          <p>相邻顺序来自静态路由。函数命名或装饰器匹配的候选项不会自动启用。</p>
        </details>
      )}
      {managed ? (
        <p>本机有接入备份，可检查文件并撤销。</p>
      ) : flows.some((f) => f.wrapped) && !message ? (
        <p>检测到已有 Saddle 运行时调用。请在运行观测中确认执行情况，已有手动接入不会被覆盖或撤销。</p>
      ) : null}
      {local ? (
        <>
          <p>仅支持单一同步调度循环。预览不会写入项目，已有手动接入不会覆盖。</p>
          <button onClick={inspect}>检查接入与撤销</button>
        </>
      ) : (
        <p>请从本机工作台预览源码差异并管理接入。</p>
      )}
      {message && <p role="status">{message}</p>}
      {preview && (
        <div className="integrationPreview">
          <h4>
            {undo ? "撤销接入" : "接入预览"} · {preview.file}
          </h4>
          <pre>{preview.diff || "原调度文件已恢复"}</pre>
          <details>
            <summary>
              {undo ? "移除" : "新增"} {preview.runtime} · 查看运行时源码
            </summary>
            <code>SHA-256 {preview.hash}</code>
            <pre>{preview.sdk}</pre>
          </details>
          <p>原调度文件保存在本机 SQLite，成功撤销后删除备份。请先核对源码和已启用策略。</p>
          <button className="primary" onClick={apply}>
            {undo ? "确认撤销接入" : "确认写入接入代码"}
          </button>
          <button onClick={() => setPreview(undefined)}>取消预览</button>
        </div>
      )}
    </section>
  );
}
