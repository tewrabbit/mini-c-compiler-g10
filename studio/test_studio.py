"""用真实命令入口验证工作台的表缓存、诊断与导出。"""

import base64
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import studio


class StudioTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.engine = studio.Engine(Path(directory.name).resolve())
        self.lex, self.cfg = studio.inputs()["rules"]

    def compile(self, source, lex=None):
        return json.loads(
            self.engine.run("compile", [source, lex if lex is not None else self.lex, self.cfg])
        )

    def test_independent_lexer(self):
        rules = ["int keep int", "IDENT keep [a-z]+"]
        for order, expected in [(rules, "int"), (rules[::-1], "IDENT")]:
            for source, kind in [("int", expected), ("intx", "IDENT")]:
                result = json.loads(self.engine.run("scan", [source, "\n".join(order), self.cfg]))
                self.assertEqual(result["tokens"][0]["kind"], kind)
                self.assertEqual(result["tokens"][0]["lexeme"], source)
                self.assertIn("edges", result["scanDfa"])

    def test_compare_dfa(self):
        result = json.loads(self.engine.run("compare", ["int intx = 1;", self.lex, self.cfg]))
        comparison = result["comparison"]
        self.assertEqual(comparison["passed"], comparison["total"])
        self.assertGreater(comparison["total"], 1)
        self.assertIn("ir", result)

    def test_export_matches_compiler(self):
        sample = studio.ROOT / "tests" / "valid" / "smoke.mc"
        data = self.compile(sample.read_text("utf8"))
        self.assertEqual(data["diagnostics"], [])
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(data["archive"]))) as z:
            self.assertEqual(z.read("main.mc"), sample.read_bytes())
            self.assertEqual(z.read("output/ast.svg"), data["svg"].encode())
            self.assertEqual(json.loads(z.read("tables/slr.json")), data["slr"])
            self.assertEqual(
                z.read("output/ir.txt"),
                (studio.ROOT / "tests/fixtures/smoke/ir.txt").read_bytes(),
            )

    def test_rules_change_and_restore(self):
        source = "print(1);"
        self.assertEqual(self.compile(source)["error"]["stage"], "parse")
        new = self.lex.replace("keep   write", "keep   print")
        self.assertEqual(self.compile(source, new)["text"], "write 1\n")
        self.assertEqual(self.compile(source, "WS skip a*")["error"]["stage"], "lexer_gen")
        self.assertEqual(self.compile(source)["error"]["column"], 6)

    def test_remove_subtraction_then_restore(self):
        source = "write(5-1);"
        original = self.compile(source)
        cfg = self.cfg.replace("(30) AddExpr -> AddExpr - Term", "")
        changed = json.loads(self.engine.run("compile", [source, self.lex, cfg]))
        self.assertEqual(changed["tokens"], original["tokens"])
        self.assertEqual(len(changed["slr"]["rules"]), 36)
        self.assertEqual(len(changed["meta"]["items"]), 75)
        error = changed["error"]
        self.assertEqual((error["stage"], error["column"], error["found"]), ("parse", 8, "-"))
        self.assertNotIn("ir", changed)
        restored = self.compile(source)
        self.assertEqual(restored["slr"], original["slr"])
        self.assertEqual(restored["text"], original["text"])

    def test_no_stale_outputs(self):
        self.assertIn("ast", self.compile("write(1);"))
        bad = self.compile("int a,b;")
        self.assertEqual(bad["tokens"][3]["lexeme"], "b")
        self.assertNotIn("ast", bad)
        self.assertNotIn("tokens", self.compile("@"))

    def test_generation_and_conflict(self):
        tables = json.loads(self.engine.run("generate", ["", self.lex, self.cfg]))
        self.assertNotIn("tokens", tables)
        self.assertEqual(len(tables["slr"]["rules"]), 37)
        self.assertEqual(tables["slr"]["resolutions"][0]["lookahead"], "else")
        cfg = "\n".join(s for s in self.cfg.splitlines() if not s.startswith("@resolve"))
        failed = json.loads(self.engine.run("generate", ["", self.lex, cfg]))
        self.assertEqual(failed["error"]["stage"], "parser_gen")
        self.assertNotIn("slr", failed)
