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
