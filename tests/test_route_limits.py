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
        when = when if isinstance(when, str) else at(when)
        self.db.execute(f'INSERT INTO {T}runs VALUES (?, ?, ?, ?, ?)', (
            self.n, instance, status, when, json.dumps({'modelSelection': {'model': model}})))
        if failure:
            self.db.execute(f"INSERT INTO {T}turn_items VALUES (?, 'error', ?, ?)",
                            (self.n, when, json.dumps({'failure': failure, 'message': 'PRIVATE'})))
        self.db.commit()

    def limit(self, instance, model, when, reset, kind='usage_limit'):
        reset = at(reset) if isinstance(reset, int) else reset
        self.run_(instance, model, when, 'failed', {'class': kind, 'resetAt': reset})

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
                         ['antigravity: gemini', 'antigravity_burner: gemini', 'opencode: vendor/claude'])

    def test_antigravity_serves_claude_and_gpt_from_one_pool(self):
        self.limit('antigravity_burner', 'agy-claude-example', -3, 24)
        self.assertEqual(self.routes(), ['antigravity_burner: claude and gpt'])
        self.run_('antigravity_burner', 'agy-gpt-example', -1)
        self.assertEqual(self.routes(), [])

    def test_accounts_behind_one_router_are_separate(self):
        self.limit('opencode', 'one/claude-example', -3, 24)
        self.run_('opencode', 'two/claude-example', -1)
        self.assertEqual(self.routes(), ['opencode: one/claude'])

    def test_a_short_limit_does_not_end_a_longer_one(self):
        self.limit('codex', 'gpt-example', -10, 90)
        for reset in (-1, 2):
            self.limit('codex', 'gpt-example', -5, reset)
            line = self.read()[1][0]
            shown = datetime.fromisoformat(line.rsplit(' ', 1)[1])
            self.assertLess(abs(shown - NOW - timedelta(hours=90)), timedelta(minutes=2))

    def test_times_are_compared_as_instants(self):
        day = (NOW - timedelta(days=1)).strftime('%Y-%m-%d')
        # Text order would put the later success first, because "." sorts before "Z".
        self.limit('codex', 'gpt-example', f'{day}T10:00:00Z', 48)
        self.run_('codex', 'gpt-example', f'{day}T10:00:00.5Z')
        self.assertEqual(self.routes(), [])
        # 05:00-05:00 is 10:00 UTC, after this success.
        self.limit('claude', 'claude-example', f'{day}T05:00:00.123456789-05:00', 48)
        self.run_('claude', 'claude-example', f'{day}T09:00:00.000Z')
        self.assertEqual(self.routes(), ['claude: claude'])
        # 20:30-05:00 the day before is 01:30 UTC, after this limit.
        before = (NOW - timedelta(days=2)).strftime('%Y-%m-%d')
        self.limit('other', 'model-example', f'{day}T00:30:00Z', 48)
        self.run_('other', 'model-example', f'{before}T20:30:00-05:00')
        self.assertEqual(self.routes(), ['claude: claude'])

    def test_a_limit_on_a_run_that_has_not_finished_counts(self):
        self.run_('codex', 'gpt-example', -1, 'running', {'class': 'usage_limit', 'resetAt': at(24)})
        self.assertEqual(self.routes(), ['codex: gpt'])

    def test_other_failures_and_limits_without_a_reset_are_left_out(self):
        self.limit('codex', 'gpt-example', -1, 24, kind='provider_error')
        self.limit('claude', 'claude-example', -1, None)
        code, lines = self.read()
        self.assertEqual((code, lines), (0, ['No unexpired usage limit recorded on this host']))

    def test_unreadable_history_is_unknown_and_nothing_is_created(self):
        missing = self.root / 'missing.sqlite'
        self.assertEqual(self.read(missing), (2, ['T3 usage limits unknown (OperationalError)']))
        self.assertFalse(missing.exists())

    def test_a_damaged_record_does_not_hide_the_others(self):
        self.limit('codex', 'gpt-example', -3, 24)
        for reset in ('soon', '2999-01-01T00:00:00', 4102444800):
            self.run_('other', 'model-example', -2, 'failed', {'class': 'usage_limit', 'resetAt': reset})
        self.limit('other', '', -2, 24)
        good = json.dumps({'failure': {'class': 'usage_limit', 'resetAt': at(24)}})
        run = json.dumps({'modelSelection': {'model': 'model-example'}})
        for name, updated, item in (('null', None, good), ('naive', '2026-01-01T10:00:00', good),
                                    ('empty', at(-2), None), ('bytes', at(-2), good.encode())):
            self.db.execute(f"INSERT INTO {T}runs VALUES (?, 'other', 'failed', ?, ?)", (name, at(-2), run))
            self.db.execute(f"INSERT INTO {T}turn_items VALUES (?, 'error', ?, ?)", (name, updated, item))
        # Readable, but far enough back to overflow any date arithmetic.
        self.db.execute(f"INSERT INTO {T}runs VALUES ('old', 'early', 'failed', ?, ?)", (at(-2), run))
        self.db.execute(f"INSERT INTO {T}turn_items VALUES ('old', 'error', '0001-01-01T00:00:00+05:00', ?)", (good,))
        self.db.execute(f"INSERT INTO {T}runs VALUES ('later', 'codex', 'completed', ?, NULL)", (at(-1),))
        self.limit('distant', 'model-example', -2, '9999-12-31T23:59:59.000Z')
        code, lines = self.read()
        self.assertEqual(code, 0)
        self.assertEqual([line.split(' models')[0] for line in lines],
                         ['codex: gpt', 'distant: model', 'early: model', 'Skipped 8 unreadable error records'])

    def test_reading_leaves_the_database_alone(self):
        self.limit('codex', 'gpt-example', -1, 24)
        before = self.path.read_bytes()
        self.read()
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
