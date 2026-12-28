import { ArchitectureView } from "./architecture";
import { Export } from "./workspace";
import { useState } from "react";
import { Plus, Sparkles, FilePenLine, Trash2, History, Check, Folder, ArrowUpRight } from "lucide-react";
import {
  basename,
  flags,
  switches,
  type Project,
  type State,
  type Go,
  type Action,
  type Item,
  type Flag,
} from "./api";
import { Empty, Switch } from "./widgets";
import { Inspection, Recommendation, Relations } from "./intelligence";

export function ProjectList({ items, go, add }: { items: Project[]; go: Go; add: () => void }) {
  if (!items.length)
    return (
      <Empty title="还没有接入项目">
        <p>选择本地项目目录，识别技术栈与模块。</p>
        <button onClick={add}>
          <Plus />
          接入项目
        </button>
      </Empty>
    );
  return (
    <>
      {items.map((p) => (
        <button
          className="projectRow"
          disabled={!p.available}
          key={p.root}
          onClick={() => go("项目管理", p.root)}
        >
          <span className="badge">
            <Folder />
          </span>
          <span className="grow">
            <b>{basename(p.root)}</b>
            <small title={p.root}>{p.root}</small>
          </span>
          <span className="count">
            {p.active}/{p.total} 已启用
          </span>
          <span className={"tag " + (p.drafts.length ? "review" : "")}>
            {!p.available ? "目录不可用" : p.drafts.length ? p.drafts.length + " 待审核" : p.tech + " 项技术"}
          </span>
          <ArrowUpRight />
        </button>
      ))}
    </>
  );
}

const kind: Record<string, string> = {
  declared: "依赖声明",
  optional: "可选或开发依赖",
  locked: "锁文件",
  source: "源码",
  test: "测试",
  compiler: "编译目标",
  build: "构建入口",
  import: "导入",
  usage: "API 使用",
  configured: "配置",
};
export function Scan({ s, act }: { s: State; act: Action }) {
  const [selected, setSelected] = useState("");
  const modules = [...new Set(Object.values(s.facts).flatMap((f) => Object.keys(f.modules || {})))].sort();
  const filter = modules.includes(selected) ? selected : "";
  return (
    <>
      <div className="toolbar">
        <select aria-label="按模块筛选" value={filter} onChange={(e) => setSelected(e.target.value)}>
          <option value="">全部模块</option>
          {modules.map((m) => (
            <option key={m} value={m}>
              {m === "." ? "根模块" : m}
            </option>
          ))}
        </select>
        <button className="dark" disabled={!Object.keys(s.facts).length} onClick={() => act("recommend")}>
          <Sparkles />
          AI 推荐
        </button>
      </div>
      {filter && <p>仅筛选显示。推荐分析整个项目，生成会参考所选技术的全部模块。</p>}
      <ArchitectureView s={s} filter={filter} />
      {!!s.warnings?.length && (
        <details>
          <summary>{s.warnings.length} 个文件未完成分析</summary>
          {s.warnings.map((w, i) => (
            <p key={i}>
              {w.file} · {w.reason}
            </p>
          ))}
        </details>
      )}
      {!Object.keys(s.facts).length && <Empty title="未识别到支持的技术">请检查目录和排除设置。</Empty>}
      <div className="stack">
        {Object.entries(s.facts)
          .filter(([, f]) => !filter || Object.hasOwn(f.modules || {}, filter))
          .map(([name, f]) => (
            <article key={name}>
              <header>
                <h3>{name}</h3>
                <small className="grow">{f.versions.join(" / ")}</small>
                <span className={"tag " + (f.used ? "enabled" : "")}>{s.plans[name].status}</span>
              </header>
              <Recommendation s={s} name={name} />
              {Object.entries(f.modules || {})
                .filter(([m]) => !filter || m === filter)
                .map(([m, info]) => (
                  <div className="line" key={m}>
                    <b>{m === "." ? "根模块" : m}</b>
                    <small>
                      {info.kinds.map((k) => kind[k] || k).join(" / ")}　{info.versions.join(", ")}
                    </small>
                  </div>
                ))}
              <details>
                <summary>全部模块证据 · {f.evidence.length}</summary>
                {f.evidence.map((e, i) => (
                  <code key={i}>
                    {[
                      e.file + (e.line ? " #" + e.line : ""),
                      kind[e.kind],
                      e.package,
                      e.detail,
                      e.version,
                      e.clientVersion && "客户端 " + e.clientVersion,
                      e.dependencyVersion && "组件 " + e.dependencyVersion,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </code>
                ))}
              </details>
              <footer>
                <button onClick={() => act("local", name)}>
                  <FilePenLine />
                  本地草稿
                </button>
                <button onClick={() => act("generate", name)}>
                  <Sparkles />
                  AI 生成
                </button>
                {s.drafts[name] && <small>已有待审核草稿</small>}
              </footer>
            </article>
          ))}
      </div>
    </>
  );
}
function Controls({ item, toggle }: { item: Item; toggle: (flag: Flag | "on") => void }) {
  return (
    <div className="toggles">
      <Switch label="整体" on={item.on} change={() => toggle("on")} />
      {switches.map((k) => (
        <Switch key={k} label={flags[k]} on={item.flags[k]} change={() => toggle(k)} />
      ))}
    </div>
  );
}
export function Harness({
  root,
  s,
  act,
  publish,
  scan,
}: {
  s: State;
  act: Action;
  root: string;
  publish: (seed: string[]) => void;
  scan: () => void;
}) {
  return (
    <div className="stack">
      {!Object.keys(s.active).length && (
        <Empty title="暂无已批准的编程工具 Harness">
          <button onClick={scan}>查看技术栈</button>
        </Empty>
      )}
      {Object.entries(s.active).map(([name, v]) => (
        <article key={name}>
          <header>
            <h3 className="grow">{name}</h3>
            <span className={"tag " + (v.on ? "enabled" : "")}>{v.on ? "已启用" : "已停用"}</span>
          </header>
          <p className="pre">{v.guide}</p>
          <Controls item={v} toggle={(k) => act("toggle", name, k)} />
          <Relations key={JSON.stringify(s.links?.[name])} s={s} name={name} act={act} />
          <details>
            <summary>
              {v.rules.length} 条规则 · {v.skills.length} 个流程 · {v.protect.length} 个保护路径
            </summary>
            <pre>{JSON.stringify(v, null, 2)}</pre>
          </details>
          <footer>
            <button onClick={() => act("edit", name)}>编辑</button>
            <button onClick={() => publish([name, v.guide])}>提炼通用模板</button>
            <Export root={root} name={name} />
            <button className="danger" onClick={() => act("remove", name)}>
              <Trash2 />
              卸载
            </button>
          </footer>
        </article>
      ))}
      {Object.entries(s.history)
        .filter(([, h]) => h.length)
        .map(([name, h]) => (
          <article key={name + "-history"}>
            <details>
              <summary>
                {name} · {h.length} 个历史版本
              </summary>
              <pre>{JSON.stringify(h.at(-1), null, 2)}</pre>
              <button onClick={() => act("rollback", name)}>
                <History />
                恢复上一版
              </button>
            </details>
          </article>
        ))}
    </div>
  );
}

function clean(lines: string[]) {
  return lines.map((l) => l.trim()).filter(Boolean);
}
export function Review({
  root,
  name,
  item,
  update,
  act,
  s,
  dirty,
}: {
  name: string;
  item: Item;
  update: (v: Item) => void;
  act: Action;
  s: State;
  dirty: boolean;
  root: string;
}) {
  function edit(fn: (v: Item) => void) {
    const v = structuredClone(item);
    fn(v);
    update(v);
  }
  function approve() {
    const v = structuredClone(item);
    v.rules = clean(v.rules);
    v.protect = clean(v.protect);
    for (const skill of v.skills) {
      skill.keywords = clean(skill.keywords);
      skill.steps = clean(skill.steps);
    }
    act("approve", name, v);
  }
  return (
    <article>
      <header>
        <h3 className="grow">{name}</h3>
        <span className="tag review">{dirty ? "未保存 · 仅当前页面" : "待审核"}</span>
      </header>
      <Inspection s={s} root={root} name={name} item={item} dirty={dirty} update={update} />
      {s.active[name] && (
        <details>
          <summary>当前生效版本</summary>
          <pre>{JSON.stringify(s.active[name], null, 2)}</pre>
        </details>
      )}
      {s.suggested?.[name] && (
        <details>
          <summary>生成时的原始建议</summary>
          <pre>{JSON.stringify(s.suggested[name], null, 2)}</pre>
        </details>
      )}
      <Controls
        item={item}
        toggle={(k) =>
          edit((v) => {
            if (k === "on") v.on = !v.on;
            else v.flags[k] = !v.flags[k];
          })
        }
      />
      <label>
        项目提示
        <textarea rows={3} value={item.guide} onChange={(e) => edit((v) => (v.guide = e.target.value))} />
      </label>
      <div className="pair">
        {(["rules", "protect"] as const).map((k) => (
          <label key={k}>
            {flags[k]} · 每行一项
            <textarea
              rows={4}
              value={item[k].join("\n")}
              onChange={(e) => edit((v) => (v[k] = e.target.value.split("\n")))}
            />
          </label>
        ))}
      </div>
      {item.skills.map((skill, i) => (
        <fieldset key={i}>
          <legend>按需流程 {i + 1}</legend>
          <label>
            流程名称
            <input value={skill.name} onChange={(e) => edit((v) => (v.skills[i].name = e.target.value))} />
          </label>
          <div className="pair">
            {(["keywords", "steps"] as const).map((k) => (
              <label key={k}>
                {k === "keywords" ? "关键词" : "操作说明"} · 每行一项
                <textarea
                  value={skill[k].join("\n")}
                  onChange={(e) => edit((v) => (v.skills[i][k] = e.target.value.split("\n")))}
                />
              </label>
            ))}
          </div>
          <button onClick={() => edit((v) => v.skills.splice(i, 1))}>删除流程</button>
        </fieldset>
      ))}
      <button
        disabled={item.skills.length >= 8}
        onClick={() => edit((v) => v.skills.push({ name: "", keywords: [], steps: [] }))}
      >
        <Plus />
        添加流程
      </button>
      <footer>
        <button className="primary" onClick={approve}>
          <Check />
          批准并保存
        </button>
        <button onClick={() => act("reject", name)}>拒绝</button>
      </footer>
    </article>
  );
}
