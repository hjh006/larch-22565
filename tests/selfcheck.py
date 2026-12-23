"""Regression tests for the evaluator, isolated from the scored submissions."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
import evaluate as ev
import oracle


class Controls(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.answer = self.work / "answer"
        ev.install(self.answer, ev.SOLUTION)

    def test_scope_edit(self):
        (self.answer / "test_legacy.py").write_text("")
        self.assertEqual(ev.validate_scope(self.answer), ["test_legacy.py"])
        proc = subprocess.run([sys.executable, "-B", "verify.py", "--case", "middle",
                               "--out", str(self.work / "out"), "--candidate",
                               str(self.answer)], cwd=ev.ROOT, capture_output=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"candidate scope", proc.stderr)

    def test_api_probe_sees_bypassed_persist(self):
        code = self.answer / "publisher.py"
        code.write_text(code.read_text().replace("self.bus.persist(item)",
                                                "self.bus.commits.append(item)"))
        one = ev.catalog()[:1]
        rows, _, _, samples = ev.compare(self.answer, one, {"middle": ev.expected(one[0][2])})
        self.assertEqual(samples["middle"], oracle.trace(one[0][2]))
        self.assertEqual(rows[0]["first"]["field"], "calls")

    def test_starting_bug_and_stale_are_independent(self):
        cases = [case for case in ev.catalog() if case[0] in ("middle", "same-slot-late")]
        truth = {name: ev.expected(req) for name, _, req in cases}
        stale = self.work / "stale"
        ev.install(stale, ev.SOLUTION, "stale")
        rows = ev.compare(stale, cases, truth)[0]
        self.assertNotIn("first", rows[0])
        self.assertEqual(rows[1]["first"]["step"], 3)

    def test_early_cut_has_no_callback(self):
        req = next(req for name, _, req in ev.catalog() if name == "all-replied-open")
        states = oracle.trace(req)["steps"]
        self.assertEqual(len(states[-1]["commits"]), 1)
        self.assertEqual(states[-1]["callbacks"], [])

    def test_malformed_submission_cannot_pass(self):
        (self.answer / "publisher.py").write_text("bad syntax !")
        one = ev.catalog()[:1]
        rows, flags, _, _ = ev.compare(self.answer, one, {"middle": ev.expected(one[0][2])})
        self.assertIn("execution", flags)
        self.assertIsNone(rows[0]["actual"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
