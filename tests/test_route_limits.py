import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/agent-tuneup/scripts/route_limits.py'
T = 'orchestration_v2_projection_'
NOW = datetime.now(timezone.utc)


def at(hours):
    return (NOW + timedelta(hours=hours)).strftime('%Y-%m-%dT%H:%M:%S.000Z')


class RouteLimitsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.path, self.n = self.root / 'state.sqlite', 0
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.db.execute(f'CREATE TABLE {T}runs (run_id, provider_instance_id, status, requested_at, payload_json)')
        self.db.execute(f'CREATE TABLE {T}turn_items (run_id, type, updated_at, payload_json)')

    def run_(self, instance, model, when, status='completed', failure=None):
        self.n += 1
        self.db.execute(f'INSERT INTO {T}runs VALUES (?, ?, ?, ?, ?)', (
            self.n, instance, status, at(when), json.dumps({'modelSelection': {'model': model}})))
        if failure:
            self.db.execute(f"INSERT INTO {T}turn_items VALUES (?, 'error', ?, ?)",
                            (self.n, at(when), json.dumps({'failure': failure, 'message': 'PRIVATE'})))
        self.db.commit()

    def limit(self, instance, model, when, reset, kind='usage_limit'):
        self.run_(instance, model, when, 'failed', {'class': kind, 'resetAt': reset and at(reset)})

    def read(self, path=None):
        # From a foreign directory with a relocated copy, as another project would run it.
        script = shutil.copy(SCRIPT, self.root)
        run = subprocess.run([sys.executable, '-I', '-B', script, '--db', str(path or self.path)],
                             cwd=self.root, capture_output=True, text=True)
        self.assertEqual(run.stderr, '')
        self.assertNotIn('PRIVATE', run.stdout)
        return run.returncode, run.stdout.splitlines()

    def routes(self):
        code, lines = self.read()
        self.assertEqual(code, 0)
        return [line.split(' models')[0] for line in lines if 'exhausted until' in line]

    def test_one_refusal_excludes_the_route_until_its_reset(self):
        self.limit('codex', 'gpt-example', -48, 24)
        # Later runs that never started or were stopped prove nothing.
        self.run_('codex', 'gpt-example', -2, 'interrupted')
        code, lines = self.read()
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith('codex: gpt models exhausted until '))
        shown = datetime.fromisoformat(lines[0].rsplit(' ', 1)[1])
        self.assertLess(abs(shown - NOW - timedelta(hours=24)), timedelta(minutes=2))

    def test_a_past_reset_or_a_later_success_reopens_it(self):
        self.limit('codex', 'gpt-example', -48, -1)
        self.assertEqual(self.routes(), [])
        self.limit('codex', 'gpt-example', -3, 24)
        self.run_('codex', 'gpt-other', -5)  # Before the refusal.
        self.assertEqual(self.routes(), ['codex: gpt'])
        self.run_('codex', 'gpt-other', -1)
        self.assertEqual(self.routes(), [])

    def test_pools_and_logins_are_separate(self):
        self.limit('antigravity', 'gemini-4-example', -3, 24)
        self.run_('antigravity', 'claude-example', -1)
        self.run_('antigravity_burner', 'agy-gemini-4-example', -1)
        self.assertEqual(self.routes(), ['antigravity: gemini'])
        self.limit('antigravity_burner', 'agy-gemini-4-example', 0, 5)
        self.limit('opencode', 'vendor/claude-example', -1, 5)
        self.assertEqual(self.routes(),
                         ['antigravity: gemini', 'antigravity_burner: gemini', 'opencode: claude'])

    def test_the_newest_record_wins(self):
        self.limit('codex', 'gpt-example', -10, 90)
        self.limit('codex', 'gpt-example', -5, -1)
        self.assertEqual(self.routes(), [])

    def test_other_failures_and_limits_without_a_reset_are_left_out(self):
        self.limit('codex', 'gpt-example', -1, 24, kind='provider_error')
        self.limit('claude', 'claude-example', -1, None)
        code, lines = self.read()
        self.assertEqual((code, lines), (0, ['No unexpired usage limit recorded on this host']))

    def test_unreadable_history_is_unknown_and_nothing_is_created(self):
        missing = self.root / 'missing.sqlite'
        self.assertEqual(self.read(missing), (2, ['T3 usage limits unknown (OperationalError)']))
        self.assertFalse(missing.exists())
        self.run_('codex', 'gpt-example', -1, 'failed', {'class': 'usage_limit', 'resetAt': 'soon'})
        self.assertEqual(self.read(), (2, ['T3 usage limits unknown (ValueError)']))

    def test_reading_leaves_the_database_alone(self):
        self.limit('codex', 'gpt-example', -1, 24)
        before = self.path.read_bytes()
        self.read()
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
