import json
import subprocess
import sys
import unittest

from pulse_asgi.access_report import summarize


def event(ms, status=200, outcome="complete"):
    return json.dumps(dict(event="access", outcome=outcome, duration_ms=ms,
                           status=status, response_bytes=3, extra="private-marker"))


class AccessReport(unittest.TestCase):
    def test_mixed(self):
        result = summarize([event(0), event(1.001, 500, "error"), event(2, None, "disconnect"),
                            "startup", event(-1), event(float("inf")), event(True)])
        self.assertEqual(result["skipped"], 4)
        self.assertEqual(result["failures"], 1)
        self.assertEqual(result["disconnected"], 1)
        self.assertEqual(result["p50_ms_upper"], 2)
        self.assertEqual(result["response_bytes"], 9)
        self.assertNotIn("private-marker", str(result))

    def test_tail(self):
        result = summarize([event(10)]*19 + [event(10001)])
        self.assertEqual(result["p95_ms_upper"], 10)
        self.assertIsNone(result["p99_ms_upper"])
        self.assertIsNone(summarize([])["p50_ms_upper"])

    def test_exit_status(self):
        for text, code in [(event(3),0), (event(3.1),1), (event(1,503),1), ("",1)]:
            run = subprocess.run([sys.executable, "-m", "pulse_asgi.access_report",
                                  "--p95-ms", "3", "--max-failures", "0"],
                                 input=text, text=True, capture_output=True, timeout=10)
            self.assertEqual(run.returncode, code, run.stderr)
            self.assertNotIn("private-marker", run.stdout)

class WindowReport(unittest.TestCase):
    def test_local_failure_is_not_averaged_away(self):
        from pulse_asgi.access_report import windows
        rows = [event(1)] * 10 + [event(1, 503), event(1, 500)] + [event(1)] * 8 + ["bad"]
        reports = list(windows(iter(rows), 10, max_failure_ppm=100000, strict=True))
        self.assertEqual([r["violations"] for r in reports],
                         [[], ["failure_rate"], ["empty", "malformed"]])
        self.assertEqual(reports[-1]["first_line"], 21)
        self.assertTrue(reports[-1]["partial"])
        self.assertNotIn("private-marker", str(reports))
        self.assertFalse(list(windows([], 4)))
        equal, = windows([event(1), event(2, 500)], 2, max_failure_ppm=500000)
        self.assertEqual(equal["violations"], [])

    def test_cli_preserves_failure_across_later_windows(self):
        run = subprocess.run([sys.executable, "-m", "pulse_asgi.access_report",
                              "--window-lines", "2", "--p95-ms", "100"],
                             input="\n".join([event(10001), event(1), event(1)]),
                             capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 1, run.stderr)
        first, last = map(json.loads, run.stdout.splitlines())
        self.assertEqual(first["violations"], ["p95"])
        self.assertEqual(last["violations"], [])

    def test_first_run(self):
        example = subprocess.run([sys.executable, "-m", "examples.first_run"],
                                 capture_output=True, text=True, timeout=10)
        self.assertEqual(example.returncode, 0, example.stderr)
        self.assertEqual(example.stdout.strip(), "Slow window starts at line 3")

class RollingReport(unittest.TestCase):
    def test_rolling_against_independent_sorted_samples(self):
        from pulse_asgi.access_report import windows
        import math
        import random
        rng = random.Random(71)
        for size in (1, 2, 7, 31, 80):
            for step in {1, max(1, size // 2), size}:
                data = [rng.choice([0, 0.1, 20, 500, 10000, 10000.1, None]) for _ in range(73)]
                lines = [event(x, 503 if i % 7 == 0 else 200) if x is not None else "bad"
                         for i, x in enumerate(data)]
                reports = list(windows(iter(lines), size, step=step, strict=True))
                start = 0
                for row in reports:
                    block = data[start:start+size]
                    values = sorted(math.ceil(v) for v in block if v is not None)
                    self.assertEqual(row["first_line"], start+1)
                    self.assertEqual(row["last_line"], start+len(block))
                    self.assertEqual(row["partial"], len(block) < size)
                    self.assertEqual(row["skipped"], block.count(None))
                    self.assertEqual(row["response_bytes"], 3*len(values))
                    failures = sum(i%7 == 0 and x is not None for i, x in enumerate(block, start))
                    self.assertEqual(row["failures"], failures)
                    self.assertEqual(row["statuses"].get("503", 0), failures)
                    self.assertEqual(row["requests"], len(values))
                    for q in (50, 95, 99):
                        expected = values[math.ceil(q*len(values)/100)-1] if values else None
                        if expected and expected > 10000:
                            expected = None
                        self.assertEqual(row[f"p{q}_ms_upper"], expected)
                    start += step
                self.assertEqual(reports[-1]["last_line"], len(lines))
                self.assertEqual(len(reports), 1+math.ceil(max(0, len(data)-size)/step))
                self.assertNotIn("private-marker", str(reports))

    def test_cross_boundary_failure_and_tail(self):
        from pulse_asgi.access_report import windows
        rows = [event(1, 503 if i in (3, 4) else 200) for i in range(8)]
        self.assertFalse(any(r["violations"] for r in windows(rows, 4, max_failure_ppm=250000)))
        result = subprocess.run([sys.executable, "-m", "pulse_asgi.access_report",
                                 "--window-lines", "4", "--step-lines", "2", "--max-failure-ppm", "250000"],
                                input="\n".join(rows), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual([json.loads(line)["violations"] for line in result.stdout.splitlines()],
                         [[], ["failure_rate"], []])
        self.assertEqual(list(windows([], 4, step=1)), [])
        for size, step in [(3, 0), (3, 4), (3, True), (1000001, 1)]:
            with self.assertRaises(ValueError):
                list(windows([], size, step=step))
