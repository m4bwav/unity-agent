# harvestwright: rd-coastal-sandbox https://www.reddit.com/comments/1yg4zit/ tier - 2026-12-12
"""perf_ab.py with stub builds that print seeded frame times: same build gives no difference, a 3 ms gap wins,
and a steady drift fools the sequential order but not the alternating one. python tests/test_perf_ab.py"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AB = ROOT / "skills" / "unity-agent-workflow" / "scripts" / "perf_ab.py"
STUB = '''import random, sys
from pathlib import Path
base, ctr, drift = float(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
n = int(ctr.read_text()) if ctr.exists() else 0
ctr.write_text(str(n + 1))
r = random.Random(n)
off = r.gauss(0, 0.25) + drift * n
for _ in range(200):
    print(round(r.gauss(base + off, 0.8), 3))
'''


class PerfAB(unittest.TestCase):
    def ab(self, b, drift=0.0, order="alternate"):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "stub.py").write_text(STUB)
            (Path(d) / "temp.py").write_text("print(40)\n")
            py = f'"{sys.executable}"'
            cmd = [sys.executable, str(AB), "--a", f"{py} stub.py 16 ctr {drift}", "--b", f"{py} stub.py {b} ctr {drift}",
                   "--temp-cmd", f"{py} temp.py", "--poll", "0", "--order", order, "--runs", "5"]
            p = subprocess.run(cmd, capture_output=True, text=True, cwd=d)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            return json.loads(p.stdout)

    def test_same_build_no_difference(self):
        o = self.ab(16)
        self.assertEqual(o["verdict"], "no difference", o)
        self.assertEqual(o["cool_gate"], "ok")
        self.assertEqual([r["build"] for r in o["runs"]][:4], ["A", "B", "A", "B"])

    def test_gap_above_noise_wins(self):
        o = self.ab(13)
        self.assertTrue(o["win"], o)
        self.assertGreater(abs(o["gap_ms"]), o["noise_ms"])

    def test_drift_fools_sequential_not_alternate(self):
        self.assertEqual(self.ab(16, 0.6, "sequential")["verdict"], "B slower")
        o = self.ab(16, 0.6)
        self.assertEqual(o["verdict"], "no difference", o)
        self.assertAlmostEqual(o["drift_ms_per_run"], 0.6, delta=0.2)

    def test_no_frames_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.run([sys.executable, str(AB), "--a", "echo none", "--b", "echo none", "--temp-cmd", "echo 1",
                                "--poll", "0"], capture_output=True, text=True, cwd=d)
            self.assertEqual(p.returncode, 1)


if __name__ == "__main__":
    unittest.main()
