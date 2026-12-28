"""Read-only client inventory. Never execute a discovered PATH command."""
import json
import os
from pathlib import Path
import re
import shutil

TOOLS = {
    "codebuddy": ("CodeBuddy Code", "CODEBUDDY_CONFIG_DIR", "settings.json", "@tencent-ai/codebuddy-code"),
    "claude": ("Claude Code", "CLAUDE_CONFIG_DIR", "settings.json", "@anthropic-ai/claude-code"),
    "codex": ("Codex", "CODEX_HOME", "hooks.json", "@openai/codex"),
}
LIMITS = {
    "codebuddy": "2.191.9 隔离 CLI + 本机模拟模型已验证提示、按需流程、Write / Edit 热切换和空文件反馈。MultiEdit 仅通过协议回放。",
    "claude": "实验性。曾观察到 SessionStart 回调，模型是否收到提示及写入拦截尚未确认。",
    "codex": "实验性。仅适配 apply_patch 文件操作，实际客户端未验收。需在客户端审核并信任 Hook。",
    "workbuddy": "可检测并自检导出插件。尚未在桌面端加载验收，未接管桌面配置。",
}


def config_path(agent):
    _, key, filename, _ = TOOLS[agent]
    folder = Path(os.getenv(key) or Path.home()/("."+agent)).expanduser()
    if not folder.is_absolute():
        raise ValueError(key+" 必须是绝对路径")
    return folder / filename


def desktop():
    if os.name=="nt":
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive,r"Software\Microsoft\Windows\CurrentVersion\Uninstall") as apps:
                    for i in range(winreg.QueryInfoKey(apps)[0]):
                        key=winreg.EnumKey(apps,i)
                        try:
                            with winreg.OpenKey(apps,key) as sub:
                                if not winreg.QueryValueEx(sub,"DisplayName")[0].startswith("WorkBuddy"):
                                    continue
                                path=winreg.QueryValueEx(sub,"DisplayIcon")[0].split(",")[0].strip('"')
                                if Path(path).is_file():
                                    return path,winreg.QueryValueEx(sub,"DisplayVersion")[0]
                        except OSError:
                            continue
            except OSError:
                continue
    return shutil.which("workbuddy"),None


def detect(agent):
    if agent=="workbuddy":
        path,version=desktop()
        return dict(name="WorkBuddy",executable=path,version=version,limits=LIMITS[agent])
    name,_,_,package=TOOLS[agent]
    path=shutil.which(agent) or (shutil.which("codebuddy-code") if agent=="codebuddy" else None)
    version=None
    if path:
        folder=Path(path).parent
        for base in (folder/"node_modules",folder.parent/"lib/node_modules",folder.parent):
            try:
                data=json.loads((base/package/"package.json").read_text("utf8"))
                if data.get("name")==package:
                    version=data.get("version")
                    break
            except (OSError,ValueError,AttributeError):
                continue
        if not version and agent=="codex":
            match=re.search(r"OpenAI\.Codex_([\d.]+)_",path,re.I)
            if match:
                version="桌面包 "+match[1]
    return dict(name=name,executable=path,version=version,limits=LIMITS[agent])
