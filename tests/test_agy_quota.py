import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "skills/agent-tuneup/scripts/agy_quota.py"
spec = importlib.util.spec_from_file_location("agy_quota", SCRIPT)
quota = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quota)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def report(*buckets, status="SUCCESS"):
    return {"status": status, "command": {"data": {"groups": [{"buckets": list(buckets)}]}}}


class QuotaTest(unittest.TestCase):
    def test_pools_are_independent_and_the_latest_reset_wins(self):
        usage = report(
            dict(id="3p-weekly", remaining_fraction=0, reset_time="2026-01-03T00:00:00Z"),
            dict(id="3p-5h", remaining_fraction=0, reset_time="2026-01-02T00:00:00Z"),
            dict(id="gemini-weekly", remaining_fraction=0.5),
            dict(id="gemini-5h"),
        )
        for model in ("claude-example", "gpt-example"):
            code, message = quota.check(usage, model, NOW)
            self.assertEqual(code, 75)
            self.assertIn("2026-01-03", message)
        self.assertEqual(quota.check(usage, "gemini-example", NOW)[0], 0)
        # A burner alias is another login, so this account says nothing about it.
        self.assertEqual(quota.check(usage, "agy-gemini-example", NOW)[0], 2)
        # A reset time in the past needs a fresh reading.
        self.assertEqual(quota.check(usage, "gpt-example", NOW.replace(day=4))[0], 2)
        # A past reset on one window never hides another that is still exhausted.
        for buckets in (usage["command"]["data"]["groups"][0]["buckets"][:2],
                        usage["command"]["data"]["groups"][0]["buckets"][1::-1]):
            code, message = quota.check(report(*buckets), "gpt-example", NOW.replace(day=2, hour=12))
            self.assertEqual(code, 75)
            self.assertIn("2026-01-03", message)

    def test_one_exhausted_window_blocks_and_low_quota_is_shown(self):
        weekly = dict(id="gemini-weekly", remaining_fraction=0.27, reset_time="2026-01-03T00:00:00Z")
        short = dict(id="gemini-5h", remaining_fraction=0.0475, reset_time="2026-01-01T05:00:00Z")
        code, message = quota.check(report(weekly, short), "gemini-example", NOW)
        self.assertEqual(code, 0)
        self.assertIn("4.8%", message)
        code, message = quota.check(report(weekly, {**short, "remaining_fraction": 0}), "gemini-example", NOW)
        self.assertEqual(code, 75)
        self.assertIn("2026-01-01T05:00", message)

    def test_a_share_that_rounds_to_zero_is_exhausted(self):
        for fraction, expected in ((0.00007, 75), (0.0004, 75), (0.0006, 0)):
            usage = report(dict(id="gemini-5h", remaining_fraction=fraction, reset_time="2026-01-01T05:00:00Z"))
            code, message = quota.check(usage, "gemini-example", NOW)
            self.assertEqual(code, expected, fraction)
            self.assertNotIn(" 0.0%", message)

    def test_untrustworthy_reports_are_unknown(self):
        for fraction in (True, -0.1, 1.1, "0.5"):
            usage = report(dict(id="gemini-5h", remaining_fraction=fraction))
            self.assertEqual(quota.check(usage, "gemini-example", NOW)[0], 2, fraction)
        full = dict(id="gemini-5h", remaining_fraction=1)
        self.assertEqual(quota.check(report(full, status="ERROR"), "gemini-example", NOW)[0], 2)
        self.assertEqual(quota.check(report(dict(id="gemini-5h")), "gemini-example", NOW)[0], 2)

    def test_probe_failures_are_unknown_and_print_no_output(self):
        failures = [
            dict(side_effect=OSError("secret")),
            dict(side_effect=subprocess.TimeoutExpired("agy", 20)),
            dict(side_effect=subprocess.CalledProcessError(1, "agy", output=b"secret")),
            dict(return_value=subprocess.CompletedProcess("agy", 0, b"secret")),
            dict(return_value=subprocess.CompletedProcess("agy", 0, b'{"status": "SUCCESS"}')),
            dict(return_value=subprocess.CompletedProcess("agy", 0, json.dumps(
                report(dict(id="gemini-5h", remaining_fraction=0))).encode())),
        ]
        for failure in failures:
            with self.subTest(failure), patch.object(quota.sys, "argv", ["probe", "gemini-example"]), \
                 patch.dict(quota.os.environ), patch.object(quota.subprocess, "run", **failure):
                quota.os.environ.pop("AGY_LLM_GATEWAY_URL", None)
                self.assertEqual(quota.main(), (2, "AGY quota unavailable"))

    def test_gateway_login_is_never_probed(self):
        with patch.object(quota.sys, "argv", ["probe", "gemini-example"]), \
             patch.dict(quota.os.environ, AGY_LLM_GATEWAY_URL="https://gateway.invalid"), \
             patch.object(quota.subprocess, "run") as run:
            self.assertEqual(quota.main()[0], 2)
            run.assert_not_called()

    def test_copied_script_runs_from_a_foreign_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            copied = root / "agy_quota.py"
            shutil.copy(SCRIPT, copied)
            usage = report(dict(id="gemini-5h", remaining_fraction=0, reset_time="2999-01-01T00:00:00Z"))
            fake = root / "agy"
            fake.write_text(f"#!{sys.executable}\nprint({json.dumps(usage)!r})\n", encoding="utf-8")
            fake.chmod(0o755)
            env = {key: value for key, value in os.environ.items() if key != "AGY_LLM_GATEWAY_URL"}
            env["PATH"] = folder
            result = subprocess.run([sys.executable, str(copied), "gemini-example"], cwd=folder, env=env,
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 75, result.stderr)
            self.assertIn("2999-01-01", result.stdout)


if __name__ == "__main__":
    unittest.main()
