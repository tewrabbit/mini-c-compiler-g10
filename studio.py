"""运行 mini-C 本地工作台。仅监听 127.0.0.1。"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "studio"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/tree.js": ("tree.js", "text/javascript"),
}
FILES = ("main.mc", "mini-c.lex", "mini-c.cfg")


def inputs():
    tests = ROOT / "tests"
    return {
        "rules": [(ROOT / "specs" / p).read_text("utf8") for p in FILES[1:]],
        "examples": [
            [row["id"], row["expect"]["stage"], (tests / row["file"]).read_text("utf8")]
            for row in json.loads((tests / "cases.json").read_bytes())
        ],
    }


class Engine:
    def __init__(self, base):
        self.base = base
        self.lock = threading.Lock()
        self.previous = None

    def run(self, mode, texts):
        if (
            mode not in ("compile", "generate", "compare", "scan")
            or not isinstance(texts, list)
            or len(texts) != 3
        ):
            raise ValueError("请求格式不正确")
        if not all(isinstance(t, str) and len(t) <= 32768 for t in texts):
            raise ValueError("单个文件最多 32768 个字符")
        with self.lock, tempfile.TemporaryDirectory(dir=self.base) as folder:
            work = Path(folder)
            for name, text in zip(FILES, texts):
                (work / name).write_bytes(text.encode("utf8"))
            cache = self.base / "build"
            if (
                mode == "generate"
                or self.previous != texts[1:]
                or not (cache / "analysis.json").is_file()
            ):
                self.previous = None
                if cache.exists():
                    shutil.rmtree(cache)
                cache.mkdir()
            result = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(WEB / "worker.py"), str(cache), mode],
                cwd=work,
                env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
                capture_output=True,
                timeout=10,
            )
            if result.returncode:
                print(result.stderr.decode("utf8", errors="replace"), file=sys.stderr)
                raise ValueError("编译进程异常，请检查规则和输入。详细信息见本地终端。")
            if (cache / "analysis.json").is_file():
                self.previous = texts[1:]
            return (work / "result.json").read_bytes()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, data, mime="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; img-src 'self' data:",
        )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != self.server.address:
            return self.send_error(403)
        if self.path == "/inputs":
            return self.respond(json.dumps(inputs()).encode())
        if self.path not in ASSETS:
            return self.send_error(404)
        filename, mime = ASSETS[self.path]
        self.respond((WEB / filename).read_bytes(), mime)

    def do_POST(self):
        if (
            self.headers.get("Host") != self.server.address
            or self.headers.get("Origin") != "http://" + self.server.address
            or self.headers.get_content_type() != "application/json"
            or self.path not in ("/generate", "/compile", "/compare", "/scan")
        ):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 512000:
                raise ValueError("文件过大")
            self.respond(self.server.engine.run(self.path[1:], json.loads(self.rfile.read(size))))
        except (ValueError, subprocess.TimeoutExpired) as exc:
            reason = (
                "编译超过 10 秒，已停止。请检查输入或规则。"
                if isinstance(exc, subprocess.TimeoutExpired)
                else str(exc)
            )
            self.respond(
                json.dumps({"error": {"stage": "engine", "message": reason}}).encode(), status=400
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    with (
        tempfile.TemporaryDirectory() as temp,
        ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server,
    ):
        server.engine = Engine(Path(temp).resolve())
        server.address = "127.0.0.1:" + str(server.server_port)
        url = "http://" + server.address
        print(f"mini-C Studio    {url}    Ctrl+C to stop", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
