import { useState } from "react";
import { RefreshCw, Activity, Plus, BookOpen, ShieldCheck, Database, Cpu, Timer } from "lucide-react";
import { basename, api, agentState, type Agent, type Task, type Template, type Overview } from "./api";
import { Badge, Modal, Empty, Switch } from "./widgets";

const operations: Record<string, string> = {
  install: "安装适配器",
  enable: "启用",
  disable: "停用",
  uninstall: "卸载",
  restore: "恢复上一步",
};
const checkNames: Record<string, string> = {
  context: "上下文",
  deny: "写入拒绝",
  feedback: "空文件反馈",
  outside: "未注册目录隔离",
  ordinary: "普通文件放行",
  update: "更新",
  delete: "删除",
  move: "移动目标",
  off: "保护停用",
  on: "保护恢复",
  cached: "卸载后缓存失效",
  manifest: "插件清单",
  hooks: "Hook 配置",
};
export function Adapters({ rows, task, reload }: { rows: Agent[]; task: Task; reload: () => Promise<void> }) {
  const [checks, setChecks] = useState<Record<string, Record<string, boolean>>>({});
  const [testing, setTesting] = useState("");
  const [target, setTarget] = useState<{ agent: Agent; op: string }>();
  return (
    <>
      <div className="toolbar">
        <p>用户级配置影响所有本地会话。安装后请在工具中审核 Hook。</p>
        <button
          onClick={() => {
            setChecks({});
            task(reload);
          }}
        >
          <RefreshCw />
          重新检测
        </button>
      </div>
      <div className="stack" id="inventory">
        {rows.map((a) => {
          const actions =
            a.state === "enabled"
              ? ["disable", "uninstall"]
              : a.state === "disabled"
                ? ["enable", "uninstall"]
                : a.state === "absent"
                  ? ["install"]
                  : [];
          if (a.restore) actions.push("restore");
          return (
            <article key={a.agent}>
              <header>
                <Badge a={a} />
                <div className="grow">
                  <h3>{a.name}</h3>
                  <small>{a.version || (a.executable ? "版本未知" : "未在默认位置发现")}</small>
                </div>
                <span className={"tag " + a.state}>{a.state ? agentState[a.state] : "仅检测"}</span>
              </header>
              <p>
                <b>客户端验收记录 · </b>
                {a.limits}
              </p>
              {a.issue && <p className="error">{a.issue}</p>}
              {a.outdated && <p className="error">安装位置已变化，请卸载后重新安装。</p>}
              <details>
                <summary>安装路径与能力范围</summary>
                <code>{a.executable || "未发现程序"}</code>
                {a.config && <code>{a.config}</code>}
                {Object.entries(a.capabilities || {}).map(([k, v]) => (
                  <div className="line" key={k}>
                    <b>{k}</b>
                    <span>{v}</span>
                  </div>
                ))}
                {a.command && <code>{a.command}</code>}
              </details>
              {!a.state && <code>python -m saddle export-plugin 新目录</code>}
              <footer>
                {actions.map((op) => (
                  <button
                    key={op}
                    className={op === "install" || op === "enable" ? "dark" : ""}
                    onClick={() => setTarget({ agent: a, op })}
                  >
                    {operations[op]}
                  </button>
                ))}
                {(a.state || a.extendedReplay) && (
                  <button
                    disabled={!!testing}
                    onClick={() =>
                      task(async () => {
                        setTesting(a.agent);
                        setChecks((prev) => {
                          const next = { ...prev };
                          delete next[a.agent];
                          return next;
                        });
                        try {
                          const result = await api<Record<string, boolean>>(
                            "adapter-check",
                            "",
                            a.agent,
                            "extended",
                          );
                          setChecks((prev) => ({ ...prev, [a.agent]: result }));
                        } finally {
                          setTesting("");
                        }
                      })
                    }
                  >
                    <Activity />
                    {testing === a.agent ? "检查中…" : a.state ? "本地自检" : "插件自检"}
                  </button>
                )}
              </footer>
              {checks[a.agent] && (
                <div className="probeResults" role="status">
                  <b>
                    {a.state ? "本地协议回放" : "插件与入口回放"} ·{" "}
                    {Object.values(checks[a.agent]).filter(Boolean).length}/
                    {Object.keys(checks[a.agent]).length} 通过
                  </b>
                  <p>临时目录测试，未启动实际客户端。</p>
                  <div>
                    {Object.entries(checks[a.agent]).map(([k, v]) => (
                      <span key={k} className={"tag " + (v ? "enabled" : "review")}>
                        {checkNames[k] || k}
                        {v ? " ✓" : " 失败"}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </article>
          );
        })}
      </div>
      <p>自检仅验证本地入口。配置已启用不代表当前会话已加载。Shell 或 Hook 故障可能导致写入放行。</p>
      {target && (
        <Modal title={operations[target.op] + " · " + target.agent.name} close={() => setTarget(undefined)}>
          <p>
            将修改以下用户级配置并保留上一步备份。备份可能含有敏感信息。恢复操作会还原上一步之前的文件及安装状态。
          </p>
          <code>{target.agent.config}</code>
          <p>{target.agent.events?.join(" / ")}</p>
          <code>{target.agent.command}</code>
          <footer>
            <button onClick={() => setTarget(undefined)}>取消</button>
            <button
              className="primary"
              onClick={() =>
                task(async () => {
                  const { agent, op } = target;
                  setTarget(undefined);
                  try {
                    await api("adapter", "", agent.agent, { operation: op, token: agent.token });
                  } finally {
                    await reload();
                  }
                })
              }
            >
              确认{operations[target.op]}
            </button>
          </footer>
        </Modal>
      )}
    </>
  );
}

export function Publish({
  seed,
  save,
  close,
  error,
}: {
  seed: string[];
  save: (name: string, guide: string) => void;
  close: () => void;
  error: string;
}) {
  const [name, setName] = useState(seed[0]),
    [guide, setGuide] = useState(seed[1]);
  return (
    <Modal title="发布通用模板" close={close}>
      <p>请先移除内部地址、路径和业务信息。新草稿优先复用同名技术的最新版提示。</p>
      <label>
        技术名称
        <input value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label>
        通用提示
        <textarea rows={6} maxLength={3000} value={guide} onChange={(e) => setGuide(e.target.value)} />
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <footer>
        <button
          className="primary"
          disabled={!guide.trim() || !name.trim()}
          onClick={() => save(name.trim(), guide)}
        >
          发布到本地库
        </button>
      </footer>
    </Modal>
  );
}
export function Library({ items, open }: { items: Template[]; open: (v: string[]) => void }) {
  const [q, setQ] = useState("");
  const list = items.filter(([name]) => name.toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <div className="toolbar">
        <input type="search" placeholder="搜索技术名称" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="primary" onClick={() => open(["", ""])}>
          <Plus />
          新建模板
        </button>
      </div>
      {!list.length ? (
        <Empty title={q ? "没有匹配的模板" : "模板库为空"}>发布通用提示，在不同项目中复用。</Empty>
      ) : (
        <div className="stack">
          {list.map(([name, rev, guide]) => (
            <article key={JSON.stringify([name, rev])}>
              <header>
                <BookOpen />
                <h3 className="grow">{name}</h3>
                <span className="tag">v{rev}</span>
              </header>
              <p className="pre">{guide}</p>
              <button onClick={() => open([name, guide])}>基于此版编辑</button>
            </article>
          ))}
        </div>
      )}
    </>
  );
}
export function Settings({ data, change }: { data: Overview; change: (dir: string) => void }) {
  return (
    <div className="stack">
      <article>
        <header>
          <Timer />
          <h3>变化检测</h3>
        </header>
        <p>服务运行时每分钟在本机检查一次。关闭网页后仍继续，停止服务后暂停。变更不会自动覆盖已审核版本。</p>
        {!data.projects.length && <small>请先接入项目。</small>}
        {data.projects.map((p) => (
          <div key={p.root} className="line">
            <div className="grow">
              <b>{basename(p.root)}</b>
              <code>{p.root}</code>
              {data.watches[p.root] && (
                <small>
                  {data.watches[p.root].problem ||
                    (data.watches[p.root].checked
                      ? "上次检测 · " + new Date(data.watches[p.root].checked! * 1000).toLocaleString()
                      : "等待检测")}
                </small>
              )}
            </div>
            <Switch label="定时检查" on={!!data.watches[p.root]} change={() => change(p.root)} />
          </div>
        ))}
      </article>
      <article>
        <header>
          <Cpu />
          <h3>模型连接</h3>
        </header>
        <div className="line">
          服务主机<code>{data.provider}</code>
        </div>
        <div className="line">
          默认模型<code>{data.model}</code>
        </div>
        <p>模型由本地环境变量配置。更新 DeepSeek 密钥可在 Windows 终端使用以下命令，界面不会显示密钥。</p>
        <code>python -m saddle.credentials</code>
      </article>
      <article>
        <header>
          <Database />
          <h3>本机存储</h3>
        </header>
        <code>{data.home}</code>
        <p>
          额外排除目录 · {data.exclude || "未设置"}。启动前可通过 SADDLE_EXCLUDE 配置，多个名称用逗号分隔。
        </p>
      </article>
      <article>
        <header>
          <ShieldCheck />
          <h3>数据发送范围</h3>
        </header>
        <p>
          扫描与自检仅在本机执行。AI
          推荐和生成需要确认后才会发送模块、相对路径、版本与用法标签。生成还会包含对应通用提示。
        </p>
      </article>
    </div>
  );
}
