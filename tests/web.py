"""Optional Playwright test, requires local Edge."""
import json, os, subprocess, sys, tempfile, socket, urllib.request, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright


with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"demo"
    path.mkdir()
    (path/"Demo.java").write_text("class Demo {}")
    ui=path/"ui"
    ui.mkdir()
    (ui/"package.json").write_text('{"dependencies":{"vue":"^3.5"}}')
    (ui/"Main.vue").write_text('<script setup lang="ts"></script>')
    from http.server import HTTPServer,BaseHTTPRequestHandler
    from threading import Thread
    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            request=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert "messages" in request
            suggestion=dict(role="Planner",why="Synthetic evidence",required=[],after=[],limit=300,timeoutMs=0)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(dict(choices=[dict(message=dict(content=json.dumps(suggestion)))])).encode())
    model_server=HTTPServer(("127.0.0.1",0),Model)
    Thread(target=model_server.serve_forever,daemon=True).start()
    server=subprocess.Popen([sys.executable,"-m","saddle","serve"],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            env=dict(os.environ,SADDLE_API_KEY="placeholder",NO_PROXY="127.0.0.1",
                                     SADDLE_API_URL=f"http://127.0.0.1:{model_server.server_port}/",
                                     SADDLE_HOME=tmp+"/data",CODEBUDDY_CONFIG_DIR=tmp+"/.codebuddy",
                                     CLAUDE_CONFIG_DIR=tmp+"/.claude",CODEX_HOME=tmp+"/.codex"),text=True)
    try:
        url=server.stdout.readline().strip()
        address=urllib.parse.urlsplit(url)
        with socket.create_connection((address.hostname,address.port),timeout=6):
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(url.split("#")[0],timeout=6) as response:
                assert response.status==200
        with sync_playwright() as p:
            browser=p.chromium.launch(channel="msedge")
            page=browser.new_page(viewport={"width":1366,"height":940})
            page.set_default_timeout(6000)
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("dialog",lambda dialog:dialog.accept())
            def idle():
                page.locator('.app[aria-busy="false"]').wait_for()
            def click(name):
                idle()
                page.get_by_role("button",name=name,exact=True).click()
                idle()
            def nav(name):
                idle()
                page.locator("nav button").filter(has_text=name).click()
                idle()
            def capture(name):
                if "--capture" in sys.argv:
                    Path(".saddle").mkdir(exist_ok=True)
                    page.screenshot(path=f".saddle/{name}.png",full_page=True)
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),name
            page.goto(url)
            idle()
            assert page.request.get(url.split("#")[0]+"state.db").status==404
            assert page.request.post(url.split("#")[0]+"api",data={"action":"overview"}).status==403
            capture("empty")
            nav("适配器")
            card=page.locator("#inventory article").filter(has_text="CodeBuddy Code")
            assert tmp in card.text_content()
            for operation,state in [("安装适配器","配置已启用"),("停用","已停用"),("启用","配置已启用"),("卸载","未安装")]:
                card.get_by_role("button",name=operation,exact=True).click()
                click("确认"+operation)
                card.locator(".tag").filter(has_text=state).wait_for()
            assert not (Path(tmp)/".codebuddy/settings.json").exists()
            card.get_by_role("button",name="本地自检").click()
            card.get_by_text("空文件反馈 ✓",exact=False).wait_for(timeout=35000)
            card.get_by_text("卸载后缓存失效 ✓").wait_for()
            page.get_by_role("button",name="插件自检").click()
            page.get_by_text("插件清单 ✓").wait_for(timeout=35000)
            capture("adapter-replay")
            nav("项目管理")
            page.locator(".heading button").click()
            page.fill("#path",str(path))
            click("扫描项目")
            filters=page.get_by_label("按模块筛选")
            filters.select_option("ui")
            page.get_by_role("heading",name="Vue",exact=False).wait_for()
            assert not page.get_by_role("heading",name="Java",exact=False).is_visible()
            filters.select_option(".")
            page.get_by_text("编译兼容性",exact=True).wait_for()
            click("本地草稿")
            assert page.get_by_label("流程名称").input_value()=="Java · 编译兼容性"
            page.get_by_label("常驻规则 · 每行一项").fill("使用统一封装")
            page.get_by_label("流程名称").fill("缓存检查")
            page.get_by_label("关键词").fill("缓存\nRedis")
            page.get_by_label("操作说明").fill("确认缓存有效期")
            click("重新检查")
            page.get_by_text("当前检查项未发现问题",exact=False).wait_for()
            click("扫描项目")
            page.get_by_text("未保存 · 仅当前页面",exact=True).wait_for()
            assert page.get_by_label("流程名称").input_value()=="缓存检查"
            nav("项目管理")
            other=Path(tmp)/"second"
            other.mkdir()
            (other/"Main.java").write_text("class Main {}")
            click("接入项目")
            page.fill("#path",str(other))
            page.get_by_role("dialog").get_by_role("button",name="扫描项目").click()
            idle()
            click("本地草稿")
            assert page.get_by_label("流程名称").input_value()=="Java · 编译兼容性"
            page.get_by_label("切换项目").select_option(str(path.resolve()))
            idle()
            assert page.get_by_label("流程名称").input_value()=="缓存检查"
            capture("review")
            click("批准并保存")
            nav("运行观测")
            tracking=page.get_by_role("switch", name="记录 Hook")
            assert tracking.get_attribute("aria-checked")=="false"
            tracking.click()
            page.locator('button[role="switch"][aria-checked="true"]').wait_for()
            def fire():
                return subprocess.run([sys.executable,"-m","saddle","hook","codebuddy"],
                    input=json.dumps(dict(cwd=str(path),hook_event_name="UserPromptSubmit",prompt="Redis")).encode(),
                    env=dict(os.environ,SADDLE_HOME=tmp+"/data"),check=True,capture_output=True).stdout
            assert "确认缓存有效期" in fire().decode()
            click("刷新记录")
            page.get_by_text("Java · 流程 1 · 已返回").wait_for()
            page.locator(".obsItem summary").click()
            capture("observations")
            page.set_viewport_size({"width":390,"height":844})
            capture("observations-mobile")
            page.set_viewport_size({"width":1366,"height":940})
            tracking.click()
            page.locator('button[role="switch"][aria-checked="false"]').wait_for()
            fire()
            click("清空记录")
            page.get_by_text("开启记录后",exact=False).wait_for()
            nav("Harness")
            page.get_by_text("依赖、协同与冲突",exact=True).click()
            page.locator("fieldset").filter(has_text="可选协同").get_by_label("Vue").check()
            click("保存关系")
            for label in ("按需流程","整体"):
                page.get_by_role("switch",name=label).click()
                idle()
                assert page.get_by_role("switch",name=label).get_attribute("aria-checked")=="false"
            nav("效果评估")
            correct = ("SELECT buyer, SUM(cents) AS total_cents FROM orders "
                       "WHERE tenant=:tenant AND status='paid' GROUP BY buyer "
                       "ORDER BY total_cents DESC, buyer")
            def trial(a, b):
                page.get_by_label("A · 无 Harness", exact=True).fill(a)
                page.get_by_label("B · 启用 Harness", exact=True).fill(b)
                click("运行对照")
            trial(correct.replace("total_cents", "cost"), correct)
            page.get_by_text("A 未通过 / B 成功", exact=False).wait_for()
            page.get_by_text("+100 个百分点", exact=True).wait_for()
            capture("benchmark")
            page.set_viewport_size({"width":390,"height":844})
            capture("benchmark-mobile")
            page.set_viewport_size({"width":1366,"height":940})
            trial(correct, correct.replace("total_cents", "cost"))
            page.get_by_text("A 成功 / B 未通过", exact=False).wait_for()
            assert page.get_by_text("0 个百分点",exact=True).count()==3
            page.get_by_label("实验标识").fill("other")
            click("切换实验并清空输入")
            page.get_by_text("暂无记录",exact=True).wait_for()
            page.get_by_label("编程任务").select_option("recent")
            page.get_by_text("暂无记录",exact=True).wait_for()
            page.get_by_label("编程任务").select_option("project")
            page.get_by_text("评审 Java 项目",exact=False).wait_for()
            passed = '{"module":".","versions":[],"decision":"revise","risk":"编译兼容性"}'
            missed = passed.replace("编译兼容性","其他")
            trial(passed, missed)
            page.get_by_text("失败 1 次 · 其中 A 通过 1 次").wait_for()
            click("生成优化草稿")
            page.get_by_label("A · 当前版本", exact=True).fill(missed)
            page.get_by_label("B · 待审草稿", exact=True).fill(passed)
            click("运行对照")
            page.get_by_text("A 未通过 / B 成功", exact=False).wait_for()
            capture("evolution")
            click("前往审核")
            page.get_by_text("评估优化 · Java",exact=False).first.wait_for()
            assert "运行时版本" in page.get_by_label("常驻规则 · 每行一项").input_value()
            click("批准并保存")
            page.get_by_text("Java · 1 个历史版本",exact=True).click()
            click("恢复上一版")
            nav("Harness")
            assert page.get_by_role("switch",name="整体").get_attribute("aria-checked")=="false"
            click("提炼通用模板")
            page.get_by_role("dialog").locator("textarea").fill("需要人工审核的通用提示")
            click("发布到本地库")
            page.get_by_text("v1",exact=True).wait_for()
            nav("更新与审核")
            page.get_by_label("切换项目").select_option(str(path.resolve()))
            idle()
            page.get_by_text("通用模板已有新版本").wait_for()
            click("本地更新")
            assert page.locator("article textarea").first.input_value()=="需要人工审核的通用提示"
            assert page.get_by_label("关键词").input_value()=="缓存\nRedis"
            click("拒绝")
            assert not page.get_by_text("通用模板已有新版本").count()
            nav("系统设置")
            page.get_by_role("switch",name="定时检查").first.click()
            idle()
            page.reload()
            idle()
            capture("home")
            nav("Harness")
            for label in ("按需流程","整体"):
                assert page.get_by_role("switch",name=label).get_attribute("aria-checked")=="false"
            click("导出")
            with page.expect_download() as result:
                click("下载 JSON")
            dest=Path(tmp)/"java.json"
            result.value.save_as(dest)
            click("编辑")
            assert page.get_by_label("关键词").input_value()=="缓存\nRedis"
            page.get_by_text("协同项 Vue 尚未启用",exact=False).wait_for()
            nav("项目管理")
            target=Path(tmp)/"target"
            target.mkdir()
            click("接入项目")
            page.fill("#path",str(target))
            page.get_by_role("dialog").get_by_role("button",name="扫描项目").click()
            idle()
            nav("Harness")
            click("导入 Harness")
            page.get_by_label("选择 Harness 文件").set_input_files(dest)
            click("导入为草稿")
            assert page.get_by_label("关键词").input_value()=="缓存\nRedis"
            assert page.get_by_role("switch",name="整体").get_attribute("aria-checked")=="false"
            (target/"agents.py").write_text(
                "def plan_agent(state: dict) -> str: return 'plan'\n"
                "def action_agent(state: dict) -> str: return 'action'\n"
                "def trend_agent(state: dict) -> str: return 'trend'\n"
                "AGENTS=[('plan_agent','Plan',plan_agent),('action_agent','Action',action_agent),"
                "('trend_agent','Trend',trend_agent)]")
            with (target/"agents.py").open("a") as stream:
                stream.write("\ndef route(intent):\n    if intent=='quick': return ['action_agent']\n    return ['plan_agent','action_agent']\n")
            (target/"graph.py").write_text(
                "import agents\ndef run(state):\n    selected=agents.route(state)\n"
                "    for code,title,fn in agents.AGENTS:\n        if code not in selected: continue\n        fn(state)\n")
            nav("项目管理")
            click("扫描项目")
            page.get_by_text("项目架构与业务流程",exact=True).wait_for()
            page.locator(".archRoute").get_by_text("quick",exact=False).wait_for()
            capture("architecture")
            original_graph=(target/"graph.py").read_bytes()
            click("检查接入与撤销")
            page.get_by_text("确认写入接入代码",exact=True).wait_for()
            capture("integration")
            click("确认写入接入代码")
            assert (target/"saddle_runtime.py").is_file()
            click("检查接入与撤销")
            click("确认撤销接入")
            assert not (target/"saddle_runtime.py").exists()
            assert (target/"graph.py").read_bytes()==original_graph
            page.set_viewport_size({"width":390,"height":844})
            capture("architecture-mobile")
            page.set_viewport_size({"width":1366,"height":940})
            page.get_by_role("button",name="预览 AI 契约建议").first.click()
            page.get_by_text("查看发送给模型的完整业务数据").click()
            capture("agent-evidence")
            click("发送并生成待审契约")
            page.get_by_text("Synthetic evidence",exact=True).wait_for()
            page.get_by_text("契约检查",exact=False).first.wait_for()
            click("拒绝此草稿")
            nav("项目管理")
            click("生成全部未配置节点（3）")
            capture("agent-review")
            page.locator("details.contract summary").first.click()
            page.get_by_label("返回时限（毫秒）").first.fill("500")
            page.get_by_label("只传入指定字段").first.check()
            page.get_by_label("可读字段").first.fill("data,meta")
            page.get_by_label("只允许指定工具").first.check()
            page.get_by_label("工具名称").first.fill("lookup")
            capture("contract")
            page.set_viewport_size({"width":390,"height":844})
            capture("contract-mobile")
            page.set_viewport_size({"width":1366,"height":940})
            click("全部批准并启用（3）")
            nav("Harness")
            assert page.get_by_role("switch",name="运行时策略").count()==3
            click("创建协同策略")
            page.get_by_label("函数调用上限").fill("4")
            page.locator(".teamRelation").nth(1).get_by_label("Plan").check()
            page.get_by_text("部分路由可能被拦截",exact=True).wait_for()
            page.get_by_label("仅传递已声明").check()
            capture("team")
            page.set_viewport_size({"width":390,"height":844})
            capture("team-mobile")
            page.set_viewport_size({"width":1366,"height":940})
            click("批准并启用协同策略")
            nav("Harness")
            team_switch=page.get_by_role("switch",name="启用协同治理")
            assert team_switch.get_attribute("aria-checked")=="true"
            team_switch.click()
            idle()
            assert team_switch.get_attribute("aria-checked")=="false"
            page.get_by_role("button",name="编辑 v2 契约").first.click()
            idle()
            page.locator("details.contract summary").first.click()
            assert page.get_by_label("返回时限（毫秒）").first.input_value()=="500"
            assert page.get_by_label("工具名称").first.input_value()=="lookup"
            click("拒绝此草稿")
            nav("Harness")
            page.get_by_role("switch",name="运行时策略").first.click()
            idle()
            assert page.get_by_role("switch",name="运行时策略").first.get_attribute("aria-checked")=="false"
            nav("运行观测")
            click("业务 Agent 链路")
            capture_switch=page.get_by_role("switch",name="记录业务链路")
            capture_switch.click()
            page.locator('button[role="switch"][aria-checked="true"]').wait_for()
            from saddle.agent_runtime import Trace, invoke
            from unittest.mock import patch
            with patch.dict(os.environ,SADDLE_HOME=tmp+"/data"):
                def plan_agent(state):
                    return "synthetic"
                def action_agent(state):
                    return ""
                Trace(target).finish()
                replay=Trace(target)
                replay.nodes=[
                    dict(key="agents.py#plan_agent",status="ok",mode="enabled",elapsed=8100,attempts=2),
                    dict(key="agents.py#plan_agent",status="fallback",mode="enabled",elapsed=5000,attempts=3),
                    dict(key="agents.py#trend_agent",status="exception",mode="enabled",elapsed=2010)]
                replay.finish()
                trace=Trace(target)
                invoke(target,target/"agents.py","plan_agent",plan_agent,{},trace)
                try:
                    invoke(target,target/"agents.py","action_agent",action_agent,{},trace)
                except ValueError:
                    pass
                trace.finish()
            click("刷新链路")
            page.get_by_text("输出为空",exact=True).wait_for()
            topology=page.locator(".topology")
            history=page.get_by_label("选择历史调度")
            assert len(history.locator("option").all())==3
            topology.locator(".branchLane.matched").wait_for()
            assert topology.locator(".visited").count()==2
            click("上一步")
            assert topology.locator(".visited").count()==1
            click("第 2 步 · 输出为空")
            assert "拦截" in topology.locator(".runFocus").inner_text()
            topology.screenshot(path=".saddle/replay-preview.png") if "--capture" in sys.argv else None
            capture("traces")
            history.select_option(index=1)
            assert not topology.locator(".matched").count()
            assert topology.locator(".runLink").count()==3
            click("第 1 步 · 重试后成功")
            click("下一步")
            assert "重试 2 次" in topology.locator(".runFocus").inner_text()
            click("下一步")
            click("从头回放")
            click("暂停回放")
            page.get_by_label("回放间隔").select_option("600")
            click("继续回放")
            topology.get_by_text("从头回放",exact=True).wait_for()
            assert "节点异常" in topology.locator(".runFocus").inner_text()
            history.select_option(index=2)
            topology.get_by_text("这次调度没有节点记录，无需回放。").wait_for()
            assert not topology.locator(".runFocus").count()
            history.select_option(index=0)
            page.set_viewport_size({"width":390,"height":844})
            capture("traces-mobile")
            page.set_viewport_size({"width":1366,"height":940})
            click("清空链路")
            page.get_by_text("暂无业务链路",exact=True).wait_for()
            assert not history.count()
            assert topology.locator(".branchLane").count()==2
            nav("概览")
            page.get_by_label("搜索项目").fill("target")
            assert page.locator("button.gridRow").count()==1
            page.get_by_label("搜索项目").fill("")
            page.get_by_label("搜索项目").blur()
            page.set_viewport_size({"width":390,"height":844})
            capture("mobile")
            click("导航")
            nav("适配器")
            capture("mobile-tools")
            assert not errors,errors
            browser.close()
            print("web verified")
    finally:
        model_server.shutdown()
        model_server.server_close()
        server.terminate()
        server.wait()
