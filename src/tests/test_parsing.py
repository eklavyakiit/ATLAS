import unittest
from src.app.ingestion.file_reader import SourceFile
from src.app.parsing.pipeline import parse_file, parse_repository


def source(text, language="python"):
    return SourceFile(
        filename="sample.py", relative_path="sample.py",
        language=language, content=text,
        size_bytes=len(text.encode()), line_count=len(text.splitlines()),
    )


class ParsingTests(unittest.TestCase):
    def test_scopes_and_calls(self):
        result = parse_file(source(
            "import os as o\n"
            "class A:\n"
            "    def run(self):\n"
            "        def nested():\n"
            "            target()\n"
            "        self.other(nested(), flag=True)\n"
            "class B:\n"
            "    async def run(self):\n"
            "        await remote()\n"
            "main()\n"
        ))
        self.assertIsNone(result.error)
        self.assertEqual({f.qualified_name for f in result.functions},
                         {"A.run", "A.run.nested", "B.run"})
        self.assertEqual(len(result.classes), 2)
        self.assertEqual(result.imports[0].alias, "o")
        pairs = {(c.caller, c.callee) for c in result.calls}
        self.assertIn(("A.run.nested", "target"), pairs)
        self.assertIn(("A.run", "self.other"), pairs)
        self.assertIn(("A.run", "nested"), pairs)
        self.assertIn(("B.run", "remote"), pairs)
        self.assertIn((None, "main"), pairs)

    def test_error_isolation(self):
        results = parse_repository([source("def broken("), source("ok()"),
                                    source("let x = 1", "javascript")])
        self.assertIsNotNone(results[0].error)
        self.assertEqual(results[1].calls[0].callee, "ok")
        self.assertIsNotNone(results[2].error)

    def test_definition_header_and_lambda(self):
        result = parse_file(source(
            "@decorate()\n"
            "def f(x=default()):\n"
            "    return lambda: inner()\n"
        ))
        calls = {c.callee: c.caller for c in result.calls}
        self.assertIsNone(calls["decorate"])
        self.assertIsNone(calls["default"])
        self.assertTrue(calls["inner"].startswith("f.<lambda@"))


if __name__ == "__main__":
    unittest.main()
