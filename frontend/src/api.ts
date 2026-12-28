import type { Architecture } from "./architecture";
import type { TeamState } from "./team";
import type { NodeSpec } from "./business";
export type Page =
  "概览" | "项目管理" | "Harness" | "运行观测" | "效果评估" | "模板库" | "适配器" | "更新与审核" | "系统设置";
export type Agent = {
  agent: string;
  name: string;
  version?: string;
  executable?: string;
  state?: string;
  limits: string;
  issue?: string;
  extendedReplay?: boolean;
  capabilities?: Record<string, string>;
  token?: string;
  restore?: boolean;
  command?: string;
  events?: string[];
  config?: string;
  outdated?: boolean;
};
export type Project = {
  stack: string[];
  root: string;
  available: boolean;
  tech: number;
  active: number;
  total: number;
  drafts: string[];
};
export type Overview = {
  watches: Record<string, { checked: number | null; changes: string[]; problem: string }>;
  projects: Project[];
  model: string;
  provider: string;
  home: string;
  exclude: string;
};
export type Flag = "guide" | "protect" | "feedback" | "rules" | "skills";
export type Item = {
  schema: 1;
  on: boolean;
  guide: string;
  rules: string[];
  protect: string[];
  flags: Record<Flag, boolean>;
  skills: { name: string; keywords: string[]; steps: string[] }[];
};
export type Fact = {
  used: boolean;
  versions: string[];
  modules?: Record<string, { versions: string[]; kinds: string[] }>;
  evidence: {
    file: string;
    line?: number;
    kind: string;
    detail?: string;
    package?: string;
    clientVersion?: string;
    dependencyVersion?: string;
    version?: string;
  }[];
};
export type State = {
  team?: TeamState;
  integrationManaged?: boolean;
  architecture?: Architecture;
  business?: Record<string, NodeSpec>;
  reviewIds?: Record<string, string>;
  plans: Record<
    string,
    { status: string; reason: string; capability: string; refs: number[]; peers: string[] }
  >;
  quality: Record<string, Evaluation>;
  updates: Record<string, string[]>;
  conflicts?: Record<string, (keyof Item)[]>;
  links?: Record<string, Partial<Record<Relation, string[]>>>;
  pending?: Record<
    string,
    {
      template: number | null;
      source: string;
      experiment?: { task: string; samples: number; latest: number; added: string[] };
      evidence: Fact["evidence"];
    } | null
  >;
  facts: Record<string, Fact>;
  active: Record<string, Item>;
  drafts: Record<string, Item>;
  suggested?: Record<string, Item>;
  changed?: string[];
  recommendations?: Record<string, string>;
  warnings?: { file: string; reason: string }[];
  history: Record<string, Item[]>;
};
export type Relation = "requires" | "conflicts" | "cooperates";
export type Evaluation = { warnings: string[]; characters: number };
export type Template = [string, number, string];
export const basename = (s: string) => s.split(/[\\/]/).pop() || s;
export const flags: Record<Flag, string> = {
  guide: "项目提示",
  rules: "常驻规则",
  skills: "按需流程",
  protect: "路径保护",
  feedback: "空文件反馈",
};
export const switches = Object.keys(flags) as Flag[];
export const agentState: Record<string, string> = {
  absent: "未安装",
  enabled: "配置已启用",
  disabled: "已停用",
  conflict: "配置异常",
};
export async function api<T>(
  action: string,
  root = "",
  tech = "",
  value: unknown = null,
  review?: string,
): Promise<T> {
  const res = await fetch("/api", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Key": location.hash.slice(1) },
    body: JSON.stringify({ action, root, tech, value, review }),
  });
  if (!res.ok)
    throw Error(res.status === 403 ? "地址已失效，请打开终端显示的完整工作台地址。" : "本地服务请求失败");
  const result = await res.json();
  if (result.error) throw Error(result.error);
  return result;
}
export type Task = (fn: () => Promise<void>) => void;
export type Go = (page: Page, root?: string) => void;
export type Action = (action: string, tech?: string, value?: unknown) => void;
