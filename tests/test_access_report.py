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
