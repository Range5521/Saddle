import { useState } from "react";
import {
  ArrowRight,
  ChevronRight,
  Folder,
  Search,
  Layers,
  Plus,
  Activity,
  Upload,
  Download,
  ShieldCheck,
  Inbox,
  Plug,
  FolderPlus,
  Network,
} from "lucide-react";
import { api, basename, agentState, type Overview, type Agent, type Go, type Action } from "./api";
import { Badge, Modal } from "./widgets";

function Blueprint() {
  return (
    <svg className="blueprint" viewBox="0 0 280 116" aria-hidden="true">
      <defs>
        <pattern id="points" width="12" height="12" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r=".8" fill="#cad7eb" />
        </pattern>
        <linearGradient id="face" x1="0" x2="1" y1="0" y2="1">
          <stop stopColor="#f4f9ff" />
          <stop offset="1" stopColor="#c8ddff" />
        </linearGradient>
      </defs>
      <rect width="280" height="116" fill="url(#points)" />
      <g fill="none" stroke="#90b1ef" strokeDasharray="4 4">
        <path d="M30 70L140 14 250 70 140 115Z" />
        <path d="M30 42L140 99 250 42M140 0V114" />
      </g>
      {[38, 19, 0].map((off, i) => (
        <g
          transform={"translate(0 " + off + ")"}
          key={i}
          stroke={i === 1 ? "#205cdb" : "#719eef"}
          strokeLinejoin="round"
        >
          <path d="M89 34v7l51 26 51-26v-7" fill={i === 1 ? "#214bb9" : "#94b8ff"} />
          <path d="M89 34l51-25 51 25-51 26z" fill={i === 1 ? "#4279f3" : "url(#face)"} />
        </g>
      ))}
      <g stroke="#2560d5" strokeWidth="2.6" fill="none" strokeLinecap="round">
        <path d="M131 30l-9 5 9 4m18-9 9 5-9 4m-5-13-8 17" />
      </g>
      {[30, 250].map((x) => (
        <circle key={x} cx={x} cy="70" r="4" fill="white" stroke="#6394f5" strokeWidth="2" />
      ))}
    </svg>
  );
}

export function Dashboard({
  data,
  agents,
  go,
  add,
}: {
  data: Overview;
  agents: Agent[];
  go: Go;
  add: () => void;
}) {
  const [query, setQuery] = useState("");
  const projects = data.projects;
  const rows = projects.filter((p) => p.root.toLowerCase().includes(query.toLowerCase()));
  const active = projects.reduce((n, p) => n + p.active, 0);
  const count = projects.reduce((n, p) => n + p.total, 0);
  const drafts = projects.reduce((n, p) => n + p.drafts.length, 0);
  const watchers = Object.entries(data.watches);
  const metrics = [
    {
      name: "本地项目",
      value: projects.length,
      desc: watchers.length + " 个后台检测中",
      icon: Folder,
      page: "项目管理",
    },
    {
      name: "启用的 Harness",
      value: active,
      desc: "共 " + count + " 个已批准",
      icon: Layers,
      page: "Harness",
    },
    {
      name: "待审核草稿",
      value: drafts,
      desc: projects.filter((p) => p.drafts.length).length + " 个项目待处理",
      icon: Inbox,
      page: "更新与审核",
    },
    {
      name: "已配置适配器",
      value: agents.filter((a) => a.state === "enabled").length,
      desc: "检测到 " + agents.filter((a) => a.executable).length + " 款工具",
      icon: Plug,
      page: "适配器",
    },
  ] as const;
  return (
    <>
      <header className="titlebar">
        <div>
          <h1>工作空间概览</h1>
          <p>查看项目、Harness 和本机编程工具的接入状态。</p>
        </div>
        <button className="primary" onClick={add}>
          <Plus />
          接入项目
        </button>
      </header>
      <div className="stats">
        {metrics.map(({ name, value, desc, icon: Icon, page }, i) => (
          <button key={name} onClick={() => go(page)}>
            <div className={"statIcon tint" + i}>
              <Icon />
            </div>
            <span>{name}</span>
            <strong>{value}</strong>
            <small>{desc}</small>
          </button>
        ))}
      </div>
      <div className="board">
        <div className="boardLeft">
          <section className="panel projectsPanel">
            <header>
              <h2>
                项目列表 <sup>{projects.length}</sup>
              </h2>
              <div className="searchbox">
                <Search />
                <input
                  aria-label="搜索项目"
                  placeholder="搜索项目"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </div>
            </header>
            {!projects.length ? (
              <div className="welcome">
                <Blueprint />
                <h3>接入第一个项目</h3>
                <p>输入本地路径，扫描技术栈并创建 Harness 草稿。</p>
                <button onClick={add}>
                  <FolderPlus />
                  填写项目路径
                </button>
              </div>
            ) : (
              <>
                <div className="gridRow tableHead">
                  <span>项目名称</span>
                  <span>技术栈</span>
                  <span>已启用</span>
                  <span>审核</span>
                  <span />
                </div>
                {rows.map((p) => (
                  <button
                    key={p.root}
                    className="gridRow"
                    disabled={!p.available}
                    onClick={() => go("项目管理", p.root)}
                  >
                    <span className="projectName">
                      <Folder />
                      <span>
                        <b>{basename(p.root)}</b>
                        <small title={p.root}>{p.root}</small>
                      </span>
                    </span>
                    <span title={p.stack.join(", ")}>
                      {p.stack[0] || "未识别"}
                      {p.stack.length > 1 ? " +" + (p.stack.length - 1) : ""}
                    </span>
                    <span>
                      {p.active} / {p.total}
                    </span>
                    <span className={"tag " + (p.drafts.length ? "review" : "")}>
                      {!p.available ? "不可用" : p.drafts.length ? p.drafts.length + " 待审" : "无待审"}
                    </span>
                    <ChevronRight />
                  </button>
                ))}
                {!rows.length && <p className="hint">没有匹配的项目</p>}
              </>
            )}
          </section>
          <section className="panel">
            <header>
              <h2>后台检测</h2>
              <button className="link" onClick={() => go("系统设置")}>
                设置
                <ChevronRight />
              </button>
            </header>
            {!watchers.length ? (
              <div className="muteline">
                <Activity />
                <div>
                  <b>未启用项目检测</b>
                  <p>按项目开启后，关闭页面也能继续检测。</p>
                </div>
              </div>
            ) : (
              watchers.map(([dir, w]) => (
                <button
                  key={dir}
                  className="watchRow"
                  onClick={() => go("项目管理", dir)}
                  disabled={!!w.problem && !projects.find((p) => p.root === dir)?.available}
                >
                  <Activity />
                  <b title={dir}>{basename(dir)}</b>
                  <small>
                    {w.problem ||
                      (w.changes.length
                        ? w.changes.join(" / ") + " 有变化"
                        : w.checked
                          ? "暂无变化"
                          : "等待首次检测")}
                  </small>
                  <ChevronRight />
                </button>
              ))
            )}
          </section>
        </div>
        <div className="boardRight">
          <section className="panel">
            <header>
              <h2>编程工具</h2>
              <button className="link" onClick={() => go("适配器")}>
                管理
                <ArrowRight />
              </button>
            </header>
            {agents.map((a) => (
              <button className="client" key={a.agent} onClick={() => go("适配器")}>
                <Badge a={a} />
                <span className="grow">
                  {a.name}
                  <small>{a.version || (!a.executable ? "未发现程序" : "版本未知")}</small>
                </span>
                <span className={"tag " + a.state}>{a.state ? agentState[a.state] : "仅检测"}</span>
              </button>
            ))}
          </section>
          <section className="panel">
            <header>
              <h2>本机环境</h2>
              <Network />
            </header>
            <div className="env">
              <div>
                生成模型<b>{data.model || "—"}</b>
              </div>
              <div>
                数据存储<b>SQLite · 本地</b>
              </div>
              <div>
                生效方式
                <b>
                  <ShieldCheck />
                  人工审核
                </b>
              </div>
            </div>
          </section>
        </div>
      </div>
    </>
  );
}

export function Transfer({ root, act }: { root: string; act: Action }) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        onClick={() => {
          setText("");
          setError("");
          setOpen(true);
        }}
      >
        <Upload />
        导入 Harness
      </button>
      {open && (
        <Modal close={() => setOpen(false)} title="导入至当前项目">
          <code>{root}</code>
          <p>仅创建停用的草稿。请检查提示、规则和流程中的项目专属信息。</p>
          <input
            type="file"
            aria-label="选择 Harness 文件"
            accept=".json"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              if (!f) return;
              setError("");
              setText("");
              try {
                if (f.size > 262144) throw Error("文件不能超过 256 KB");
                const data = JSON.parse(await f.text());
                if (data?.format !== "saddle/harness-1" || typeof data.tech !== "string")
                  throw Error("文件格式不正确");
                setText(JSON.stringify(data, null, 2));
              } catch (err) {
                setError(String(err));
              }
            }}
          />
          {error && <p className="error">{error}</p>}
          {text && <pre className="preview">{text}</pre>}
          <footer>
            <button
              disabled={!text}
              className="primary"
              onClick={() => {
                const v = JSON.parse(text);
                setOpen(false);
                act("import", v.tech, v);
              }}
            >
              导入为草稿
            </button>
          </footer>
        </Modal>
      )}
    </>
  );
}

export function Export({ root, name }: { root: string; name: string }) {
  const [text, setText] = useState(""),
    [error, setError] = useState("");
  async function preview() {
    try {
      setError("");
      setText(JSON.stringify(await api("export", root, name), null, 2));
    } catch (e) {
      setError(String(e));
    }
  }
  return (
    <>
      <button onClick={preview}>
        <Download />
        导出
      </button>
      {error && <p>{error}</p>}
      {text && (
        <Modal close={() => setText("")} title={"导出 " + name}>
          <p>已移除保护路径、审核记录和项目元数据。请检查文本中的内部地址、业务名和目录，必要时在此删改。</p>
          <textarea aria-label="导出预览" rows={12} value={text} onChange={(e) => setText(e.target.value)} />
          {error && <p className="error">{error}</p>}
          <footer>
            <button
              className="primary"
              onClick={async () => {
                try {
                  const value = JSON.parse(text);
                  if (new Blob([text]).size > 262144) throw Error("文件不能超过 256 KB");
                  if (
                    value.tech !== name ||
                    value.format !== "saddle/harness-1" ||
                    value.definition.protect.length
                  )
                    throw Error("请保持格式和技术名，并清空保护路径");
                  await api("validate-package", root, name, value);
                  const a = document.createElement("a");
                  a.href = URL.createObjectURL(new Blob([text], { type: "application/json" }));
                  a.download = name + ".saddle.json";
                  a.click();
                  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
                  setText("");
                } catch (e) {
                  setError(String(e));
                }
              }}
            >
              下载 JSON
            </button>
          </footer>
        </Modal>
      )}
    </>
  );
}
