import json, sys, secrets, os
from urllib.parse import urlsplit
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from .store import connect, run, home
from .observations import hook
from .adapters import dispatch
from . import monitor


def overview(db):
    projects=[]
    for root,raw in db.execute("SELECT root,body FROM projects ORDER BY root"):
        state=json.loads(raw)
        agents=list(state.get("business",{}).values())
        if state.get("team"):
            agents.append(dict(code="项目协同",draft=state["team"].get("draft"),approved=state["team"].get("active")))
        projects.append(dict(root=root,available=Path(root).is_dir(),tech=len(state["facts"]),
                             active=sum(item["on"] for item in state["active"].values())+sum(bool((a.get("approved") or {}).get("enabled")) for a in agents),
                             total=len(state["active"])+sum(bool(a.get("approved")) for a in agents),drafts=list(state["drafts"])+[a["code"] for a in agents if a.get("draft")],stack=list(state["facts"])))
    return dict(projects=projects,watches=monitor.status(db),home=str(home()),model=os.getenv("SADDLE_MODEL","deepseek-flash"),
                provider=urlsplit(os.getenv("SADDLE_API_URL","https://api.deepseek.com")).hostname,
                exclude=os.getenv("SADDLE_EXCLUDE",""))


def serve(db, ready=None):
    key=secrets.token_urlsafe(24)

    class Handler(BaseHTTPRequestHandler):
        # An idle browser preconnection must not monopolize the serial SQLite server.
        timeout = 2

        def send(self,data,kind="application/json"):
            self.send_response(200)
            self.send_header("Content-Type",kind+"; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data.encode())

        def do_GET(self):
            assets={"/":("index.html","text/html"),"/review":("index.html","text/html"),"/app.js":("app.js","text/javascript"),
                    "/app.css":("app.css","text/css"),"/logo.svg":("logo.svg","image/svg+xml")}
            if self.path not in assets:
                return self.send_error(404)
            file,kind=assets[self.path]
            self.send((Path(__file__).with_name("static")/file).read_text("utf8"),kind)

        def do_POST(self):
            if self.path not in ("/","/api"):
                return self.send_error(404)
            if self.headers.get("Origin")!=origin or self.headers.get("X-Key")!=key:
                return self.send_error(403)
            try:
                n=int(self.headers["Content-Length"])
                if not 0<n<=1000000:
                    raise ValueError("请求过长")
                body=json.loads(self.rfile.read(n))
                if ready and body["action"].startswith("integration-"):
                    raise ValueError("源码预览、接入和撤销仅在本机工作台开放")
                handler=dispatch if body["action"] in ("adapters","adapter","adapter-check") else run
                result=overview(db) if body["action"]=="overview" else handler(db,**body)
                self.send(json.dumps(result))
            except Exception as exc:
                self.send(json.dumps(dict(error=str(exc))))

    server=HTTPServer(("127.0.0.1",0),Handler)
    origin="http://127.0.0.1:"+str(server.server_port)
    if ready:
        ready(server.server_port, key)
    else:
        print(origin+"/#"+key,flush=True)
    stop=monitor.start(connect)
    try:
        server.serve_forever()
    finally:
        stop.set()
        server.server_close()


def main():
    args=sys.argv[1:]
    if not args:
        print("python -m saddle serve | adapters | adapter-check AGENT | adapter AGENT OPERATION TOKEN | hook claude|codex|codebuddy | codebuddy-settings | export-plugin NEW_DIR | ACTION [ROOT] [TECH] [JSON]")
        return
    if args[0]=="export-plugin":
        from .codebuddy import export_plugin
        if len(args)!=2:
            raise SystemExit("python -m saddle export-plugin NEW_DIR")
        print(export_plugin(args[1]))
        return
    if args == ["codebuddy-settings"]:
        from .codebuddy import settings
        print(json.dumps(settings(),indent=2))
        return
    db=connect()
    if args[0]=="serve":
        serve(db)
    elif args[0] in ("adapters","adapter","adapter-check"):
        if args[0]=="adapter" and len(args)!=4:
            raise SystemExit("python -m saddle adapter AGENT OPERATION TOKEN")
        try:
            result=dispatch(db,args[0],args[1] if len(args)>1 else "",
                            dict(operation=args[2],token=args[3]) if args[0]=="adapter" else None)
        except (OSError,ValueError) as exc:
            raise SystemExit(str(exc))
        print(json.dumps(result,ensure_ascii=False,indent=2))
    elif args[0]=="hook":
        event=json.loads(sys.stdin.buffer.read())
        result=hook(db,args[1],event)
        if args[1]=="codebuddy" and event.get("hook_event_name")=="UserPromptSubmit":
            note=result.get("hookSpecificOutput",{}).get("additionalContext","")
            sys.stdout.buffer.write(note.encode("utf8"))
        else:
            print(json.dumps(result))
    else:
        result=run(db,*args[:3],value=json.loads(args[3]) if len(args)>3 else None)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
