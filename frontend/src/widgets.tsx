import { useEffect, useRef, type ReactNode } from "react";
import { X, FolderOpen, Terminal, Command, Braces, Box } from "lucide-react";
import type { Agent } from "./api";

export function Modal({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
    >
      <header>
        <h2>{title}</h2>
        <button className="icon" aria-label="关闭" onClick={close}>
          <X />
        </button>
      </header>
      {children}
    </dialog>
  );
}

export function Switch({ label, on, change }: { label: string; on: boolean; change: () => void }) {
  return (
    <button className="switch" role="switch" aria-checked={on} onClick={change}>
      {label}
      <i />
    </button>
  );
}
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <FolderOpen size={30} />
      <h3>{title}</h3>
      {children}
    </div>
  );
}
export function Badge({ a }: { a: Agent }) {
  const Icon = { codebuddy: Braces, claude: Command, codex: Terminal, workbuddy: Box }[a.agent] || Box;
  return (
    <span className={"badge " + a.agent}>
      <Icon />
    </span>
  );
}
