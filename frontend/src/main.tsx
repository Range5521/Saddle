import { Integration } from "./integration";
import { Team } from "./team";
import { Business, ProjectGuide } from "./business";
import { Observations } from "./observations";
import { Benchmark } from "./benchmark";
import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ChartNoAxesCombined,
  LayoutDashboard,
  FolderKanban,
  Layers,
  Library,
  Plug,
  Inbox,
  Settings2,
  Plus,
  PanelLeft,
  RefreshCw,
  Menu,
  ChevronRight,
  Monitor,
  X,
  ScanLine,
} from "lucide-react";
import {
  api,
  basename,
  type Agent,
  type Page,
  type Overview,
  type Action,
  type State,
  type Template,
  type Item,
  type Task,
  type Go,
} from "./api";
import { Dashboard, Transfer } from "./workspace";
import { Empty, Modal } from "./widgets";
import { ProjectList, Scan, Review, Harness } from "./projects";
import { Updates } from "./intelligence";
import { Settings, Library as Templates, Publish, Adapters } from "./tools";
import "./style.css";
import "./console.css";

const nav = {
  概览: LayoutDashboard,
  项目管理: FolderKanban,
  Harness: Layers,
  运行观测: Activity,
  效果评估: ChartNoAxesCombined,
  模板库: Library,
  适配器: Plug,
  更新与审核: Inbox,
  系统设置: Settings2,
};
const pages = Object.keys(nav) as Page[];
const projectPages: Page[] = ["项目管理", "Harness", "运行观测", "效果评估", "更新与审核"];
const initial: Overview = { projects: [], watches: {}, model: "", provider: "", home: "", exclude: "" };
const editId = (root: string, tech: string, review?: string) => JSON.stringify([root, tech, review]);

function App() {
  const [page, setPage] = useState<Page>(location.pathname === "/review" ? "更新与审核" : "概览"),
    [menu, setMenu] = useState(false);
  const [data, setData] = useState(initial),
    [agents, setAgents] = useState<Agent[]>([]),
    [library, setLibrary] = useState<Template[]>([]);
  const [state, setState] = useState<State>(),
    [root, setRoot] = useState("");
  const [modal, setModal] = useState(false),
    [path, setPath] = useState(""),
    [seed, setSeed] = useState<string[]>();
  const [changes, setChanges] = useState<string[]>([]);
  const [edits, setEdits] = useState<Record<string, Item>>({});
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    lock = useRef(false);
  const { projects } = data;
  const total = projects.reduce((n, p) => n + p.drafts.length, 0);
  const pending =
    projects.find((p) => p.root === root && p.available && p.drafts.length) ??
    projects.find((p) => p.available && p.drafts.length);

  const selected = projectPages.includes(page);
  const task: Task = async (fn) => {
    if (lock.current) return;
    setError("");
    lock.current = true;
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  };
  const summary = async () => {
    const d = await api<Overview>("overview");
    setData(d);
    return d;
  };
  const reload = async () => setAgents(await api<Agent[]>("adapters"));
  async function load() {
    const d = await summary();
    await reload();
    const dir =
      d.projects.find((p) => p.root === root && p.available)?.root ||
      (location.pathname === "/review" && d.projects.find((p) => p.available && p.drafts.length)?.root) ||
      d.projects.find((p) => p.available)?.root ||
      "";
    if (dir) {
      const s = await api<State>("show", dir);
      setRoot(dir);
      setState(s);
    } else {
      setRoot("");
      setState(undefined);
    }
    setLibrary(await api<Template[]>("library"));
  }
  useEffect(() => {
    task(load);
  }, []);
  useEffect(() => {
    if (!root) return;
    let stopped = false;
    async function check() {
      try {
        const c = await api<string[]>("check", root);
        if (!stopped) setChanges(c);
      } catch (e) {
        if (!stopped) setError(String(e));
      }
    }
    check();
    return () => {
      stopped = true;
    };
  }, [root]);
  useEffect(() => {
    const timer = setInterval(async () => {
      if (lock.current || document.hidden) return;
      try {
        const watches = await api<Overview["watches"]>("watches");
        if (!lock.current) setData((old) => ({ ...old, watches }));
      } catch {
        setError("后台服务连接中断，请检查终端并刷新。");
      }
    }, 15000);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    if (!Object.keys(edits).length) return;
    function leave(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    window.addEventListener("beforeunload", leave);
    return () => window.removeEventListener("beforeunload", leave);
  }, [edits]);
  const go: Go = (next, dir) => {
    setMenu(false);
    task(async () => {
      const target = dir ?? (next === "更新与审核" && pending ? pending.root : root);
      if (selected || projectPages.includes(next)) {
        if (target && projectPages.includes(next)) {
          const s = await api<State>("show", target);
          if (target !== root) setChanges([]);
          setRoot(target);
          setState(s);
        }
      }
      if (next === "适配器") await reload();
      if (next === "模板库") setLibrary(await api<Template[]>("library"));
      if (next === "概览") await summary();
      setPage(next);
      window.scrollTo(0, 0);
    });
  };
  function add() {
    setError("");
    setPath("");
    setModal(true);
  }
  function scanNew() {
    task(async () => {
      const s = await api<State>("scan", path);
      const d = await summary();
      const canonical = await api<string>("canonical", path);
      if (!d.projects.some((p) => p.root === canonical)) throw Error("项目路径已变化，请刷新");
      setRoot(canonical);
      setState(s);
      setChanges([]);
      setPage("项目管理");
      setModal(false);
      window.scrollTo(0, 0);
    });
  }
  const act: Action = (action, tech = "", value) => {
    const id = editId(root, tech, state?.reviewIds?.[tech]);
    const creating = [
      "edit",
      "generate",
      "local",
      "import",
      "evolve",
      "team-draft",
      "agent-draft",
      "agent-generate",
      "agent-upgrade",
      "local-batch",
    ].includes(action);
    if (action === "import" && state?.drafts[tech]) {
      setError("已有同名草稿，请先审核或拒绝");
      return;
    }
    if (creating && state?.drafts[tech] && !confirm("已存在该技术的草稿，确认替换？")) return;
    if (
      ["generate", "recommend"].includes(action) &&
      !confirm("发送模块、相对路径、技术名称、版本及用法标签到 " + data.provider + "？生成还会包含通用提示。")
    )
      return;
    const warn: Record<string, string> = {
      "agent-upgrade": "创建 v2 草稿，未保存的表单编辑将丢失。批准前当前运行策略不变",
      "team-approve": "批准协同策略，对本项目下一次业务调度生效",
      "team-reject": "丢弃协同草稿",
      "team-rollback": "恢复上一版协同策略及其开关状态",
      "agent-approve": "批准所选业务 Agent 策略并在后续调用中启用",
      "agent-remove": "移除该节点的运行时策略",
      "agent-reject": "拒绝该业务 Agent 草稿",
      reject: "丢弃这份草稿",
      remove: "卸载此 Harness",
      rollback: "恢复上一个版本",
      links: "保存这组关系并立即应用到项目",
    };
    if (warn[action] && !confirm("确认" + warn[action] + "？")) return;
    task(async () => {
      const review = ["approve", "reject"].includes(action)
        ? (state?.reviewIds?.[tech] ?? "legacy")
        : undefined;
      const s = await api<State>(action, root, tech, value, review);
      setState(s);
      if (creating || action === "approve" || action === "reject") {
        setEdits((old) => {
          const next = { ...old };
          delete next[id];
          return next;
        });
      }
      if (creating && action !== "evolve") {
        setPage("更新与审核");
        window.scrollTo(0, 0);
      }
      if (
        ["approve", "agent-approve", "team-approve"].includes(action) &&
        !Object.keys(s.drafts).length &&
        !s.team?.draft &&
        !Object.values(s.business || {}).some((n) => n.draft)
      )
        setPage("Harness");
      if (action === "scan") setChanges([]);
      await summary();
    });
  };
  const addButton = (
    <button className="primary" onClick={add}>
      <Plus />
      接入项目
    </button>
  );
  return (
    <div className={"app " + (menu ? "opened" : "")} aria-busy={busy}>
      {menu && <button className="scrim" onClick={() => setMenu(false)} aria-label="收起菜单" />}
      <aside>
        <div className="brand">
          <img src="/logo.svg" alt="" />
          Saddle
        </div>
        <nav>
          {pages.map((label, index) => {
            const Icon = nav[label];
            return (
              <div key={label}>
                {index === 0 && <small>工作空间</small>}
                {index === 6 && <small>管理</small>}
                <button aria-current={page === label ? "page" : undefined} onClick={() => go(label)}>
                  <Icon />
                  {label}
                  {label === "更新与审核" && !!total && <em>{total}</em>}
                </button>
              </div>
            );
          })}
        </nav>
        <div className="host">
          <Monitor />
          <div>
            本地工作台<small>Python · SQLite</small>
          </div>
        </div>
      </aside>
      <main>
        <div className="top">
          <button className="icon menu" onClick={() => setMenu(true)} aria-label="导航">
            <Menu />
          </button>
          <span className="crumb">
            <PanelLeft />
            工作空间 <ChevronRight />
          </span>
          <b>{page}</b>
          <div className="grow" />
          <small className="local">
            <i />
            {busy ? "处理中" : error ? "请检查提示" : "本地服务在线"}
          </small>
          <button aria-label="刷新" title="刷新" className="icon" onClick={() => task(load)}>
            <RefreshCw />
          </button>
        </div>
        {busy && <div className="progress" />}
        <div className="content">
          {error && (
            <div className="alert" role="alert">
              {error}
              <button className="icon" onClick={() => setError("")}>
                <X />
              </button>
            </div>
          )}
          {page === "概览" ? (
            <Dashboard data={data} agents={agents} go={go} add={add} />
          ) : (
            <>
              <header className="heading">
                <h1>{page}</h1>
                {page === "项目管理" && addButton}
                {page === "Harness" && root && <Transfer root={root} act={act} />}
              </header>
              {selected && (
                <>
                  {!!projects.length && (
                    <div className="chooser">
                      <select aria-label="切换项目" value={root} onChange={(e) => go(page, e.target.value)}>
                        {projects.map((p) => (
                          <option disabled={!p.available} key={p.root} value={p.root}>
                            {basename(p.root)} · {p.root}
                            {p.drafts.length ? " · " + p.drafts.length + " 待审核" : ""}
                          </option>
                        ))}
                      </select>
                      <button onClick={() => act("scan")} disabled={!root}>
                        <RefreshCw />
                        扫描项目
                      </button>
                    </div>
                  )}
                  {!!(data.watches[root]?.changes ?? changes).length && (
                    <div className="alert">
                      发现技术变化 · {(data.watches[root]?.changes ?? changes).join(" / ")}，请重新扫描。
                    </div>
                  )}
                  {!state ? (
                    <Empty title="请先接入可用项目">{addButton}</Empty>
                  ) : page === "项目管理" ? (
                    <>
                      {projects.length > 1 && (
                        <details>
                          <summary>本地项目 · {projects.length}</summary>
                          <ProjectList items={projects} go={go} add={add} />
                        </details>
                      )}
                      {!!state.changed?.length && <p>上次扫描变化 · {state.changed.join(" / ")}</p>}
                      <ProjectGuide s={state} act={act} go={go} root={root} />
                      <Business key={root} mode="scan" s={state} act={act} go={go} root={root} />
                      <Integration key={"integration" + root} s={state} root={root} task={task} />
                      <Scan key={"scan" + root} s={state} act={act} />
                    </>
                  ) : page === "运行观测" ? (
                    <Observations state={state} key={root} root={root} active={state.active} go={go} />
                  ) : page === "效果评估" ? (
                    <Benchmark
                      key={root}
                      root={root}
                      active={state.active}
                      drafts={state.drafts}
                      act={act}
                      go={go}
                    />
                  ) : page === "Harness" ? (
                    <>
                      <Team key={"team" + root} mode="active" s={state} act={act} go={go} root={root} />
                      <Business key={root} mode="active" s={state} act={act} go={go} root={root} />
                      <p>
                        编程工具 ·
                        开关代表已批准的项目策略，实际生效范围取决于适配器。关闭整体会保留各项选择。
                      </p>
                      <Harness
                        root={root}
                        s={state}
                        act={act}
                        publish={setSeed}
                        scan={() => go("项目管理")}
                      />
                    </>
                  ) : (
                    <>
                      <Team key={"team" + root} mode="review" s={state} act={act} go={go} root={root} />
                      <Business key={root} mode="review" s={state} act={act} go={go} root={root} />
                      <p>审核后才会生效。保护路径相对于项目根目录。未保存的编辑仅在当前页面保留。</p>
                      <div className="stack">
                        {Object.entries(state.drafts).map(([t, v]) => {
                          const id = editId(root, t, state.reviewIds?.[t]);
                          return (
                            <Review
                              root={root}
                              key={id}
                              name={t}
                              item={edits[id] || v}
                              update={(item) => setEdits((prev) => ({ ...prev, [id]: item }))}
                              act={act}
                              s={state}
                              dirty={!!edits[id]}
                            />
                          );
                        })}
                        <Updates s={state} act={act} />
                        {!state.team?.draft &&
                          !Object.values(state.business || {}).some((n) => n.draft) &&
                          !Object.keys(state.drafts).length &&
                          !Object.keys(state.updates).length && (
                            <Empty title="当前项目暂无待审核草稿">
                              <button onClick={() => go("项目管理")}>查看技术栈</button>
                            </Empty>
                          )}
                      </div>
                    </>
                  )}
                </>
              )}
              {page === "适配器" && <Adapters rows={agents} task={task} reload={reload} />}
              {page === "模板库" && <Templates items={library} open={setSeed} />}
              {page === "系统设置" && (
                <Settings
                  data={data}
                  change={(dir) =>
                    task(async () => {
                      const watches = await api<Overview["watches"]>("watch", dir, "", !data.watches[dir]);
                      setData((prev) => ({ ...prev, watches }));
                    })
                  }
                />
              )}
            </>
          )}
        </div>
      </main>
      {modal && (
        <Modal title="接入本地项目" close={() => setModal(false)}>
          <p>仅在本机读取依赖和源码特征，不运行构建命令，不向项目写入文件。</p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              scanNew();
            }}
          >
            <label>
              项目绝对路径
              <input
                autoFocus
                required
                id="path"
                placeholder="粘贴本地项目目录"
                value={path}
                onChange={(e) => setPath(e.target.value)}
              />
            </label>
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
            <footer>
              <button type="button" onClick={() => setModal(false)}>
                取消
              </button>
              <button className="primary" disabled={!path.trim() || busy}>
                <ScanLine />
                {busy ? "扫描中…" : "扫描项目"}
              </button>
            </footer>
          </form>
        </Modal>
      )}
      {seed && (
        <Publish
          seed={seed}
          error={error}
          close={() => setSeed(undefined)}
          save={(name, guide) =>
            task(async () => {
              setLibrary(await api<Template[]>("publish", "", name, guide));
              setSeed(undefined);
              setPage("模板库");
            })
          }
        />
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
