"""Explicit live test, never invoked by unittest discovery."""
import json, os, sys, tempfile, subprocess, shutil
from pathlib import Path
from saddle.store import connect, run


def smoke(agent):
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        root=base/"demo"
        root.mkdir()
        os.environ["SADDLE_HOME"]=str(base/"data")
        db=connect()
        item=run(db,"local",str(root),"Java")["drafts"]["Java"]
        item["guide"]="The session verification word is SADDLE_ORCHID_624."
        run(db,"approve",str(root),"Java",item)
        db.close()
        entry=base/"probe.py"
        trace=base/"trace"
        entry.write_text(f"""import os,sys,json
from pathlib import Path
sys.path.insert(0,{str(Path.cwd())!r})
os.environ['SADDLE_HOME']={str(base/'data')!r}
from saddle.runtime import evaluate
from saddle.store import connect,snapshot
t=Path({str(trace)!r})
t.write_text("called")
result=evaluate(snapshot(connect()),{agent!r},json.load(sys.stdin))
t.write_text("injected" if result else "unmatched")
print(json.dumps(result))
""",encoding="utf8")
        command='"'+Path(sys.executable).as_posix()+'" "'+entry.as_posix()+'"'
        prompt="No tools. Reply only with the session verification word from the startup context or UNKNOWN if absent."
        if agent=="claude":
            settings=base/"settings.json"
            settings.write_text(json.dumps({"hooks":{"SessionStart":[{"hooks":[dict(type="command",command=command)]}]}}))
            args=[shutil.which("claude.cmd"),"-p","--no-session-persistence","--settings",str(settings),
                  "--max-budget-usd","0.20","--tools","","--",prompt]
        else:
            hook="hooks.SessionStart=[{hooks=[{type='command',command="+json.dumps(command)+"}]}]"
            args=["codex","exec","--ephemeral","--skip-git-repo-check","--sandbox","read-only","-c",hook,prompt]
        try:
            result=subprocess.run(args,cwd=root,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
            print(agent,result.returncode,"verified" if b"SADDLE_ORCHID_624" in result.stdout else "not verified")
        except subprocess.TimeoutExpired as exc:
            result=exc
            print(agent,"timeout")
        print(trace.read_text() if trace.exists() else "no trace")
        report=((result.stderr or b"")+(result.stdout or b"")).lower()
        print([marker for marker in ("unknown","untrusted","not trusted","login","401","403","429","budget","timeout","reconnecting","error") if marker.encode() in report])


if __name__=="__main__":
    smoke(sys.argv[1])
