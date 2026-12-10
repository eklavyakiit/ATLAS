import unittest
from src.app.ingestion.file_reader import SourceFile
from src.app.parsing.pipeline import parse_repository
from src.app.resolution.pipeline import resolve_repository


def resolve(files, source_root=""):
    sources = [SourceFile(filename=p.split("/")[-1], relative_path=p,
                          language="python", content=s, size_bytes=len(s.encode()),
                          line_count=len(s.splitlines())) for p, s in files.items()]
    return resolve_repository(sources, parse_repository(sources), source_root)


class ResolutionTests(unittest.TestCase):
    def test_injected_dependency_and_inheritance(self):
        r = resolve({
            "services/payment.py": "class Base:\n    def charge(self): pass\nclass Payment(Base): pass\n",
            "services/order.py": "from .payment import Payment as P\nclass Order:\n    def __init__(self, payment: P):\n        self.payment = payment\n    def place(self):\n        self.payment.charge()\n",
        })
        self.assertTrue(any(e.relationship_type == "CALLS" and "Order.place@" in e.source_id
                            and "Base.charge@" in e.target_id for e in r.relationships))
        self.assertTrue(any(e.relationship_type == "INHERITS" for e in r.relationships))
        self.assertTrue(any(e.relationship_type == "USES" for e in r.relationships))

    def test_alias_and_reexport(self):
        r = resolve({
            "package/__init__.py": "from .helpers import run\n",
            "package/helpers.py": "def run(): pass\n",
            "main.py": "from package import run as go\nimport package.helpers as h\ndef main():\n    go()\n    h.run()\n",
        })
        calls = [e for e in r.relationships if e.relationship_type == "CALLS"]
        self.assertEqual(len(calls), 2)
        self.assertTrue(all("package/helpers.py::run@" in e.target_id for e in calls))

    def test_ambiguity_and_unknown(self):
        r = resolve({"main.py": "class A:\n    def run(self): pass\nclass B:\n    def run(self): pass\ndef main(flag):\n    if flag: obj = A()\n    else: obj = B()\n    obj.run()\n    unknown()\n    print(1)\n"})
        statuses = {d.reference: d.status for d in r.diagnostics}
        self.assertEqual(statuses["obj.run"], "ambiguous")
        self.assertEqual(statuses["unknown"], "unresolved")
        self.assertEqual(statuses["print"], "external")

    def test_scope_and_src_layout(self):
        r = resolve({"src/main.py": "from helper import run\ndef outer():\n    def run(): pass\n    run()\ndef other():\n    run()\n",
                     "src/helper.py": "def run(): pass\n"}, "src")
        calls = [e for e in r.relationships if e.relationship_type == "CALLS"]
        self.assertTrue(any("outer.run@" in e.target_id for e in calls))
        self.assertTrue(any("src/helper.py::run@" in e.target_id for e in calls))


if __name__ == "__main__":
    unittest.main()
