import json
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright
from server import ROOT, Handler, HTTPServer, page

h = HTTPServer(("127.0.0.1", 0), Handler)
Thread(target=h.serve_forever, daemon=True).start()
with TemporaryDirectory() as temp, sync_playwright() as pw:
    from pathlib import Path

    def cli(*args):
        subprocess.run(
            [sys.executable, "-m", "minic", *args],
            cwd=ROOT,
            check=True,
            env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"},
        )

    tables = Path(temp) / "tables"
    output = Path(temp) / "out"
    cli("generate", "--lex", "specs/mini-c.lex", "--grammar", "specs/mini-c.cfg", "--out", tables)
    cli("compile", "tests/valid/demo.mc", "--tables", tables, "--out", output)
    backup = Path(temp) / "backup.html"
    backup.write_text(page(True), encoding="utf8")
    b = pw.chromium.launch(channel=os.getenv("DEMO_BROWSER", "chrome"))
    p = b.new_page(viewport={"width": 1366, "height": 768})
    p.set_default_timeout(3000)
    errors = []
    p.on("pageerror", errors.append)
    for url in [f"http://127.0.0.1:{h.server_port}/", backup.as_uri()]:
        p.goto(url)

        def see(t):
            p.get_by_text(t, exact=False).first.wait_for()

        def click(t):
            p.get_by_role("button", name=t, exact=True).click()

        see("63 条 Token")
        for key in ("tokens", "svg", "ast", "code", "q", "error"):
            with p.expect_download() as dl:
                p.select_option("#save", key)
            result = dl.value.path().read_text(encoding="utf8")
            original = (output / dl.value.suggested_filename).read_text(encoding="utf8")
            assert result == original, dl.value.suggested_filename
            if key == "tokens":
                assert len(json.loads(result)) == 63
            if key == "svg":
                assert "<svg" in result
            if key == "code":
                assert "write sum" in result
            if key == "error":
                assert json.loads(result) == []
        click("SLR 分析")
        see("r12")
        click("定位 else")
        see("s75")
        click("语法树")
        p.locator("#out svg").wait_for()
        see("Assign i")
        click("项目原图")
        p.wait_for_function("document.querySelector('img').naturalWidth>0")
        click("中间代码")
        see("write sum")
        print(p.locator("#out").evaluate("(e)=>[e.clientHeight,e.scrollHeight]"))
        click("执行验证")
        see("13")
        click("建表结果")
        see("77 个")
        for key, t, t2 in [("print", "第 6 列", "编译成功"), ("minus", "编译成功", "第 8 列")]:
            p.select_option("#sample", key)
            see(t)
            p.select_option("#mode", key)
            see(t2)
        p.select_option("#sample", "error")
        see("第 2 行第 8 列")
        assert p.locator("#save option[value=svg]").is_disabled()
        click("复位")
        see("63 条 Token")
        if url.startswith("http"):
            p.fill("#num", "5")
            click("建表并编译")
            see("编译成功")
            click("执行验证")
            see("18")
            p.fill("#src", "write(6*7);")
            click("建表并编译")
            see("42")
        assert not errors, errors
        print("PASS", url)
    b.close()
