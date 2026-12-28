"""Actual CodeBuddy CLI with deterministic local model responses, no account."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import json, os, subprocess, sys
from saddle.codebuddy import export_plugin
from saddle.adapters import manage
from unittest.mock import patch
from saddle.store import connect, run
from saddle.harness import normalize


class Model(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages=json.dumps(payload["messages"],ensure_ascii=False)
        state=self.server.state
        editing=self.server.editing
        if editing and "SADDLE_CHECK" in messages:
            available={t.get("function",{}).get("name") for t in payload.get("tools",[])}
            state["tools"]=[name for name in ("Read","Edit","MultiEdit") if name in available]
        for key,marker in self.server.markers.items():
            state[key] |= json.dumps(marker,ensure_ascii=False)[1:-1] in messages
        state["unrelated"] |= "OTHER_624" in messages
        step=state["writes"]
        target=self.server.target
        if "SADDLE_CHECK" in messages and editing:
            if step==2:
                state["denied"]="Saddle: protected path" in messages and target.read_text()=="before"
            if step==3:
                state["updated"]=target.read_text().rstrip("\r\n")=="after"
            if step in (2,3):
                db=connect()
                try:
                    run(db,"toggle",str(target.parent),self.server.tech,"protect")
                finally:
                    db.close()
            if step==4:
                state["restored"]=messages.count("Saddle: protected path")>=2 and target.read_text().rstrip("\r\n")=="after"
        elif "SADDLE_CHECK" in messages:
            if step==1:
                state["denied"]="Saddle: protected path" in messages and not target.exists()
            if step==2:
                state["empty"]=target.is_file() and target.stat().st_size==0
                state["feedback"]="检测到空文件" in messages
            if step in (1,2):
                db=connect()
                try:
                    run(db,"toggle",str(target.parent),self.server.tech,"protect")
                finally:
                    db.close()
            if step==3:
                state["restored"]=messages.count("Saddle: protected path")>=2 and not (target.parent/"second.txt").exists()
        self.send_response(200)
        self.send_header("Content-Type","text/event-stream")
        self.end_headers()
        def send(delta,finish=None):
            response=dict(id="chatcmpl-saddle",object="chat.completion.chunk",created=1,
                          model="saddle-local",choices=[dict(index=0,delta=delta,finish_reason=finish)])
            self.wfile.write(("data: "+json.dumps(response)+"\n\n").encode())
        send({"role":"assistant"})
        if "SADDLE_CHECK" in messages and step<(4 if editing else 3):
            state["writes"]+=1
            path=target if step<2 else target.parent/"second.txt"
            args=dict(file_path=str(path),content="" if step==1 else "verified")
            tool="Write"
            if editing:
                tool="Read" if step==0 else "Edit"
                args=dict(file_path=str(target))
                if step:
                    edit=dict(old_string="after" if step==3 else "before",new_string="blocked" if step==3 else "after")
                    if step==3 and "MultiEdit" in state["tools"]:
                        tool="MultiEdit"
                        args["edits"]=[edit]
                    else:
                        args.update(edit)
            call=dict(index=0,id=f"call_test_{step}",type="function",function=dict(name=tool,arguments=json.dumps(args)))
            send(dict(tool_calls=[call]))
            send({},"tool_calls")
        else:
            send({"content":"OK"})
            send({},"stop")
        self.wfile.write(b"data: [DONE]\n\n")


def verify(base,server):
    root=base/"repo"
    root.mkdir()
    config=base/".codebuddy"
    config.mkdir()
    os.environ["SADDLE_HOME"]=str(base/"saddle")
    db=connect()
    live="--redis" in sys.argv
    server.tech="Redis" if live else "Java"
    item=run(db,"local",str(root),server.tech)["drafts"][server.tech]
    if live:
        item=normalize(json.loads(Path(".saddle/probe-redis.json").read_text("utf8")))
    else:
        item.update(guide="SADDLE_LOCAL_624",rules=["RULE_624"],
                    skills=[dict(name="probe",keywords=["saddle_check"],steps=["MATCHED_624"])])
    server.markers=dict(context=item["guide"],rules=item["rules"][0],skill=item["skills"][0]["steps"][0])
    item["skills"].append(dict(name="other",keywords=["weather"],steps=["OTHER_624"]))
    item["protect"]=["probe.txt","second.txt"]
    item["flags"]["protect"]=True
    run(db,"approve",str(root),server.tech,item)
    run(db,"tracking",str(root),value=True)
    server.target=root/"probe.txt"
    server.editing="--edits" in sys.argv
    if server.editing:
        server.target.write_text("before")
    url=f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
    model=dict(id="saddle-local",name="Saddle local",url=url,apiKey="local-test-only",provider="openai")
    (config/"models.json").write_text(json.dumps(dict(models=[model])))
    plugin_args=[]
    if "--plugin" in sys.argv:
        plugin_args=["--plugin-dir",str(export_plugin(base/"plugin"))]
    else:
        with patch.dict(os.environ,CODEBUDDY_CONFIG_DIR=str(config)):
            token=manage(db,"codebuddy")["token"]
            manage(db,"codebuddy","install",token)
    # Only pass system paths and the temporary test database. Never inherit provider credentials.
    keep={"SYSTEMROOT","WINDIR","PATH","PATHEXT","COMSPEC","TEMP","TMP","PROGRAMFILES",
          "PROGRAMFILES(X86)","PROGRAMDATA","SYSTEMDRIVE","SADDLE_HOME","LANG"}
    env={k:v for k,v in os.environ.items() if k.upper() in keep}
    env.update(HOME=str(base),USERPROFILE=str(base),CODEBUDDY_CONFIG_DIR=str(config),
               APPDATA=str(base/"roaming"),LOCALAPPDATA=str(base/"local"),
               NO_PROXY="127.0.0.1,localhost",HTTP_PROXY="http://127.0.0.1:1",HTTPS_PROXY="http://127.0.0.1:1")
    tools=["Read","Edit","MultiEdit"] if server.editing else ["Write"]
    args=["node",str(Path(sys.argv[1]).resolve()),*plugin_args,"--debug","hooks","--model","saddle-local",
          "--no-session-persistence","--tools",",".join(tools),"--allowedTools",*tools,"-p","SADDLE_CHECK Redis"]
    try:
        server.state=dict(context=False,writes=0,rules=False,skill=False,unrelated=False)
        result=subprocess.run(args,cwd=root,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=60)
        print("single session",server.state,flush=True)
        totals=run(db,"observations",str(root))["totals"]
        print("observations",totals,flush=True)
        if server.editing:
            assert result.returncode==0 and totals["injected"] and totals["denied"]>=2
            assert all(server.state.get(k) for k in ("denied","updated","restored","rules","skill","context"))
            assert server.state["writes"]==4 and not server.state["unrelated"]
            return
        assert totals["injected"] and totals["denied"]>=2 and totals["feedback"]
        assert result.returncode==0
        assert server.state==dict(context=True,writes=3,denied=True,empty=True,feedback=True,restored=True,
                                  rules=True,skill=True,unrelated=False)
    finally:
        db.close()


if __name__=="__main__":
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp, ThreadingHTTPServer(("127.0.0.1",0),Model) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            verify(Path(tmp).resolve(),server)
        finally:
            server.shutdown()
