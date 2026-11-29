"""Run unittest discovery over <tree>/tests and record each test's outcome as JSON.
usage: python3 run_all.py <tree> <out.json>   (run with cwd=<tree>)"""
import json, sys, unittest, os, time
tree, out = os.path.abspath(sys.argv[1]), sys.argv[2]
sys.path.insert(0, tree); sys.path.insert(0, os.path.join(tree, "tests"))
os.environ["PYTHONPATH"] = tree + os.pathsep + os.environ.get("PYTHONPATH", "")
res = {}
class R(unittest.TextTestResult):
    def addSuccess(self, t): super().addSuccess(t); res[t.id()] = "pass"
    def addFailure(self, t, e): super().addFailure(t, e); res[t.id()] = "fail"
    def addError(self, t, e): super().addError(t, e); res[t.id()] = "error"
    def addSkip(self, t, r): super().addSkip(t, r); res[t.id()] = "skip"
    def addExpectedFailure(self, t, e): super().addExpectedFailure(t, e); res[t.id()] = "xfail"
    def addUnexpectedSuccess(self, t): super().addUnexpectedSuccess(t); res[t.id()] = "xpass"
suite = unittest.defaultTestLoader.discover(os.path.join(tree, "tests"), pattern="test_*.py", top_level_dir=os.path.join(tree, "tests"))
t0 = time.time()
r = unittest.TextTestRunner(resultclass=R, verbosity=2, stream=sys.stdout).run(suite)
json.dump({"tree": tree, "python": sys.version.split()[0], "ran": r.testsRun, "seconds": round(time.time()-t0,1),
           "counts": {k: list(res.values()).count(k) for k in sorted(set(res.values()))}, "tests": dict(sorted(res.items()))},
          open(out, "w"), indent=1)
print("COUNTS", {k: list(res.values()).count(k) for k in sorted(set(res.values()))})
