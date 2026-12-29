import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class ConfigReport(unittest.TestCase):
    def inspect(self, *opts, application="absent_service:app", **env):
        return subprocess.run(
            [sys.executable, "-m", "pulse_asgi", application,
             "--check-config", *opts], text=True, capture_output=True,
            env={**os.environ, "CONFIG_TEST": "private-sentinel", **env}, timeout=12)

    def test_defaults_and_stability(self):
        r = self.inspect()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.inspect().stdout, r.stdout)
        self.assertNotIn("private-sentinel", r.stdout)
        c = json.loads(r.stdout)
        self.assertEqual((c["port"], c["workers"], c["limit"]), (8000, 1, 512))
        self.assertEqual(c["max_body"], 16777216)

    def test_inherited_listener_config_does_not_touch_descriptor(self):
        result = self.inspect("--fd", "9876", "--workers", "2")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["fd"], 9876)
        self.assertIsNone(report["host"])
        self.assertIsNone(report["port"])
        for args in [("--fd", "2"), ("--fd", "3", "--port", "8000"),
                     ("--host", "127.0.0.1", "--fd", "3")]:
            self.assertEqual(self.inspect(*args).returncode, 2)

    def test_reload_needs_a_pool_and_readiness(self):
        for opts in [(), ("--workers", "2"), ("--ready-dir", "private")]:
            result = self.inspect("--reload-on-hup", *opts)
            self.assertEqual(result.returncode, 2)
            self.assertIn("--reload-on-hup", result.stderr)
        result = self.inspect("--reload-on-hup", "--ready-dir", "private", "--workers", "2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIs(json.loads(result.stdout)["reload_on_hup"], True)

    def test_http_slots(self):
        for value in ("0", "-1", "9"):
            self.assertEqual(self.inspect("--limit", "8", "--http-slots", value).returncode, 2)
        result = self.inspect("--http-slots", "8", "--limit", "128")
        self.assertEqual(json.loads(result.stdout)["http_slots"], 8)
        self.assertNotIn("http_slots", json.loads(self.inspect().stdout))

    def test_multi_worker(self):
        r = self.inspect("--workers", "2", "--limit", "128", "--read-timeout", ".25",
                         "--max-message", "5000", "--no-lifespan")
        self.assertEqual(r.returncode, 0, r.stderr)
        c = json.loads(r.stdout)
        self.assertEqual(c["nominal_connection_limit"], 256)
        self.assertEqual(c["read_timeout"], .25)
        self.assertEqual(c["max_message"], 5000)
        self.assertFalse(c["lifespan"])

    def test_invalid(self):
        for flag, value in [("--port", "65536"), ("--workers", "0"), ("--grace", "nan")]:
            r = self.inspect(flag, value)
            self.assertEqual(r.returncode, 2)
            self.assertEqual(r.stdout, "")
            self.assertIn(flag.lstrip("-"), r.stderr)

    def test_effective_settings_without_import(self):
        with tempfile.TemporaryDirectory() as directory:
            module = Path(directory) / "config_test_app.py"
            module.write_text('raise AssertionError("configuration check imported the app")\n',
                              encoding="utf-8")
            modules = [directory]
            if pythonpath := os.environ.get("PYTHONPATH"):
                modules.append(pythonpath)
            result = self.inspect("--read-timeout", "0.125", "--write-timeout", "1.75",
                                  "--no-lifespan", "--unbuffered",
                                  application="config_test_app:app",
                                  PYTHONPATH=os.pathsep.join(modules))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        config = json.loads(result.stdout)
        self.assertEqual(config["read_timeout"], 0.125)
        self.assertEqual(config["write_timeout"], 1.75)
        self.assertIs(config["lifespan"], False)
        self.assertIs(config["unbuffered"], True)

    def test_startup_errors(self):
        for app, port, why in [("main", "8000", "module:app"),
                               ("main:app", "65536", "--port in 1..65535")]:
            result = subprocess.run([sys.executable, "-m", "pulse_asgi", app, "--port", port],
                                    capture_output=True, text=True, timeout=12)
            self.assertEqual(result.returncode, 2)
            self.assertIn(why, result.stderr.splitlines()[-1])

    def test_json_access_mode(self):
        result = self.inspect("--access-log-json")
        self.assertTrue(json.loads(result.stdout)["access_log_json"])
        self.assertEqual(self.inspect("--access-log", "--access-log-json").returncode, 2)
