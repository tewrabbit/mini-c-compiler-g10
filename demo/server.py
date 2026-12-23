import json
import operator as op
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
# ruff: noqa: E402
from minic import ast_builder, ir, lexer, lexer_gen, parser, parser_gen, visualization
from minic.common import CompileError
from minic.lexer_gen.dfa import determinize, minimize


def read(p):
    return (ROOT / p).read_text(encoding="utf-8")


def trace(tokens, t):
    stack = [0]
    pos = 0
    rows = []
    while len(rows) < 4000:
        tok = tokens[pos]
        kind = tok["kind"]
        a = t.action.get(stack[-1], {}).get(kind, "错误")
        row = [" ".join(map(str, stack[-10:])), kind, a, ""]
        rows.append(row)
        if a.startswith("s"):
            stack.append(int(a[1:]))
            pos += 1
            row[3] = "移进 " + tok["lexeme"]
        elif a.startswith("r"):
            r = t.rules[int(a[1:])]
            for _ in r["rhs"]:
                stack.pop()
            lhs = r["lhs"]
            nxt = t.goto[stack[-1]][lhs]
            row[3] = (
                lhs + " → " + (" ".join(r["rhs"]) or "ε") + f"    GOTO({stack[-1]}, {lhs}) = {nxt}"
            )
            stack.append(nxt)
        else:
            row[3] = "接受" if a == "acc" else "无可用动作"
            break
    return rows


def execute(q, n):
    labels = {v["result"]: i for i, v in enumerate(q) if v["op"] == "label"}
    env = {}
    outputs = []
    sums = []
    pc = reads = 0
    ops = {
        "+": op.add,
        "-": op.sub,
        "*": op.mul,
        "<": op.lt,
        ">": op.gt,
        "==": op.eq,
        "!=": op.ne,
        "<=": op.le,
        ">=": op.ge,
    }

    def val(x):
        if x in env:
            return env[x]
        if x.isdecimal():
            return int(x)
        raise ValueError("变量未赋值 " + x)

    for _ in range(10000):
        if pc >= len(q):
            return dict(output=outputs, sums=sums)
        v = q[pc]
        k, a, b, r = [v[x] for x in ("op", "arg1", "arg2", "result")]
        pc += 1
        if k == "label":
            continue
        if k == "goto" or (k == "ifFalse" and not val(a)):
            pc = labels[r]
        elif k == "read":
            reads += 1
            if reads > 1:
                raise ValueError("演示器仅提供一次输入")
            env[r] = int(n)
        elif k == "write":
            outputs.append(val(a))
        elif k == "=":
            env[r] = val(a)
            if r == "sum":
                sums.append(env[r])
        elif k == "/":
            x, y = val(a), val(b)
            env[r] = (abs(x) // abs(y)) * (-1 if x * y < 0 else 1)
        elif k in ops:
            env[r] = int(ops[k](val(a), val(b)))
        if r in env and env[r].bit_length() > 256:
            raise ValueError("超出演示数值范围")
    raise ValueError("已达到一万步执行上限，请检查循环或减小输入")


def compile_demo(src, mode="base", n=4):
    lex = read("specs/mini-c.lex")
    cfg = read("specs/mini-c.cfg")
    if mode == "print":
        lex = lex.replace("keep   write", "keep   print")
    if mode == "minus":
        cfg = "\n".join(x for x in cfg.splitlines() if not x.startswith("(30)"))
    nf = lexer_gen.build_nfa(lex)
    raw = determinize(nf)
    d = minimize(raw)
    t = parser_gen.generate(cfg)
    data = dict(
        src=src,
        stats=[
            len(list(lexer_gen.parse_rules(lex))),
            len(nf.edges),
            len(raw.edges),
            len(d.edges),
            len(t.rules),
            len(set(t.action) | set(t.goto)),
        ],
        conf=t.resolutions,
    )
    try:
        tokens = data["tokens"] = lexer.scan(src, d)
        data["steps"] = trace(tokens, t)
        tree = parser.parse(tokens, t)
        ast = data["ast"] = ast_builder.build(tree, tokens)
        data["svg"] = visualization.render_svg(ast)
        q = data["q"] = ir.emit(ast)
        data["code"] = ir.format_text(q)
        try:
            data.update(execute(q, n))
        except (ValueError, ZeroDivisionError) as e:
            data["runtime"] = str(e)
    except CompileError as e:
        data["error"] = e.diagnostic
    return data


samples = {x: read("tests/valid/" + x + ".mc") for x in ("demo", "smoke")}
samples.update(error="int n;\nwrite(n;", print="print(1);", minus="write(5-1);")


def page(backup=False):
    saved = {}
    if backup:
        for key, s in samples.items():
            for m in ["base", key] if key in ("print", "minus") else ["base"]:
                saved[key + m] = compile_demo(s, m)
    return (
        (HERE / "index.html")
        .read_text(encoding="utf8")
        .replace("__SAMPLES__", json.dumps(samples))
        .replace("__SAVED__", json.dumps(saved).replace("</", "<\\/"))
    )


class Handler(BaseHTTPRequestHandler):
    def send(self, s, typ="application/json", status=200):
        b = s.encode()
        self.send_response(status)
        self.send_header("Content-Type", typ + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/":
            self.send(page(), "text/html")
        else:
            self.send_error(404)

    def do_POST(self):
        if (
            self.path != "/compile"
            or self.headers.get("Origin")
            != "http://" + self.server.server_address[0] + ":" + str(self.server.server_port)
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 24000:
                raise ValueError("请缩短程序")
            req = json.loads(self.rfile.read(size))
            self.send(json.dumps(compile_demo(**req)))
        except Exception as e:
            self.send(json.dumps(dict(failure=str(e))), status=400)


if __name__ == "__main__":
    if "--backup" in sys.argv:
        (HERE / "备用演示.html").write_text(page(True), encoding="utf8")
    else:
        httpd = HTTPServer(("127.0.0.1", 0), Handler)
        url = f"http://127.0.0.1:{httpd.server_port}/"
        print(url, flush=True)
        if "--test" not in sys.argv:
            webbrowser.open(url)
        httpd.serve_forever()
