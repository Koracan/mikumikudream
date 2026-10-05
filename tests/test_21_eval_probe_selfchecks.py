import json
import os
import subprocess
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
MANIFEST = os.path.join(FIXTURES, "manifest.json")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")
FRAMES = 30
SUBSTEPS = 2
MIN_FIXTURES = 10

KNOWN_RED = {}


def run_mmdm(*args):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace")


def manifest_models():
    with open(MANIFEST, "r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    return [entry["path"] for entry in manifest["fixtures"] if entry["kind"] == "pmx"]


def motion_for(model_path):
    candidate = os.path.splitext(model_path)[0] + ".vmd"
    return candidate if os.path.exists(candidate) else None


def probe(name, model, motion, extra=()):
    out = os.path.join(TMP, "t21-everywhere-" + name + ".json")
    if os.path.exists(out):
        os.remove(out)
    args = ["eval_probe", "--model", model, "--frames", str(FRAMES), "--substeps", str(SUBSTEPS), "--output", out]
    if motion:
        args += ["--motion", motion]
    args += list(extra)
    proc = run_mmdm(*args)
    report = None
    if os.path.exists(out):
        with open(out, "r", encoding="utf-8") as handle:
            report = json.load(handle)
    return proc, report


class EvalProbeRunsEverywhereTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = []
        for rel in manifest_models():
            model = os.path.join(REPO_ROOT, rel)
            basename = os.path.basename(model)
            motion = motion_for(model)
            proc, report = probe(os.path.splitext(basename)[0], model, motion)
            cls.rows.append((basename, model, motion, proc, report))
        covered = sum(1 for _b, _m, _v, _p, r in cls.rows if r is not None)
        total = sum(len(r["checks"]) for _b, _m, _v, _p, r in cls.rows if r is not None)
        red = sum(1 for _b, _m, _v, _p, r in cls.rows if r is not None for c in r["checks"] if not c["ok"])
        print("[INFO] eval_probe self-check census: %d pmx in the manifest, %d of them produced a report, "
              "%d checks in total over all models, %d of them red (%d registered)"
              % (len(cls.rows), covered, total, red, len(KNOWN_RED)))
        for basename, _model, motion, proc, report in cls.rows:
            if report is None:
                print("[INFO]   %-28s no JSON report rc=%s" % (basename, proc.returncode))
                continue
            checks = report["checks"]
            bad = [check["name"] for check in checks if not check["ok"]]
            print("[INFO]   %-28s motion=%-4s checks=%d ok=%d red=%s"
                  % (basename, "yes" if motion else "none", len(checks), len(checks) - len(bad),
                     ",".join(bad) if bad else "(none)"))

    def test_the_manifest_actually_lists_models(self):
        self.assertGreaterEqual(len(self.rows), MIN_FIXTURES,
                                "too few pmx entries in manifest.json (%d): 'every self-check is OK' would be an empty claim" % len(self.rows))
        for basename, model, _motion, _proc, _report in self.rows:
            self.assertTrue(os.path.exists(model), "a model from the manifest is not on disk: %s" % model)
            self.assertTrue(basename.endswith(".pmx"), basename)

    def test_every_fixture_produced_a_report(self):
        for basename, _model, _motion, proc, report in self.rows:
            self.assertIsNotNone(report, "%s: eval_probe wrote no report rc=%s\n%s\n%s"
                                 % (basename, proc.returncode, proc.stdout, proc.stderr))
            checks = report["checks"]
            self.assertGreaterEqual(len(checks), 8, "%s only has %d self-checks" % (basename, len(checks)))
            for check in checks:
                marker = "[OK] " if check["ok"] else "[FAIL] "
                self.assertIn(marker + check["name"], proc.stdout, "%s: %s is not in stdout"
                              % (basename, check["name"]))
            self.assertEqual(report["ok"], all(check["ok"] for check in checks), basename)

    def test_every_check_is_ok_or_registered_as_known_red(self):
        unexpected = []
        fixed = []
        for basename, _model, _motion, proc, report in self.rows:
            self.assertIsNotNone(report, "%s: no report" % basename)
            for check in report["checks"]:
                key = (basename, check["name"])
                if check["ok"]:
                    if key in KNOWN_RED:
                        fixed.append("%s :: %s" % key)
                    continue
                if key not in KNOWN_RED:
                    unexpected.append("%s :: %s (%s) rc=%s" % (key[0], key[1], check["detail"], proc.returncode))
        self.assertEqual(unexpected, [], "eval_probe has **unregistered** red self-checks:\n  " + "\n  ".join(unexpected))
        self.assertEqual(fixed, [], "a red check registered in KNOWN_RED is fixed now, please delete the registration (otherwise the registry rots into a list of things nobody looks at again):\n  " + "\n  ".join(fixed))
        for key, reason in KNOWN_RED.items():
            self.assertTrue(any(basename == key[0] and any(c["name"] == key[1] for c in (report["checks"] if report else []))
                                for basename, _m, _v, _p, report in self.rows),
                            "%s :: %s in KNOWN_RED has no matching model / self-check in the manifest (the registry is stale): %s"
                            % (key[0], key[1], reason[:60]))

    def test_single_leg_ik_bind_snapshot_is_bit_identical(self):
        row = [row for row in self.rows if row[0] == "single-leg-ik.pmx"]
        self.assertEqual(len(row), 1, "there is no single-leg-ik.pmx in manifest.json: the acceptance object of this ticket is gone")
        _basename, _model, _motion, proc, report = row[0]
        self.assertIsNotNone(report, proc.stdout + proc.stderr)
        snapshot = report["bind_snapshot"]
        self.assertTrue(snapshot["checked"], snapshot)
        self.assertEqual(snapshot["max_vertex_delta"], 0.0, snapshot)
        self.assertEqual(snapshot["worst_vertex"], -1, snapshot)
        self.assertIn("[OK] skin() bind snapshot equals the live rest data: checked=yes vertices=24 "
                      "max|delta|=0 worst_vertex=-1", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
