"""Synthetic library/helper contracts. No provider or network access."""
import ast
import importlib.util
from importlib.machinery import SourceFileLoader
from contextlib import contextmanager, redirect_stdout, redirect_stderr
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(relative):
    loader = SourceFileLoader(Path(relative).stem, str(ROOT / relative))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = load('scripts/check_library.py')
timings = load('skills/test-writer/scripts/summarize_timings.py')
scanner = load('skills/agent-tuneup/scripts/scan_config.py')
waiter = load('skills/babysitter/scripts/pr-wait')


def library_fixture(root):
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    for name in checker.SKILLS:
        shutil.copytree(ROOT / 'skills' / name, root / 'skills' / name,
                        ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('README.md', 'AGENTS.md', 'LICENSE', '.env.example'):
        shutil.copy2(ROOT / name, root / name)
    shutil.copytree(ROOT / 'site', root / 'site')
    subprocess.run(['git', '-C', str(root), 'add', 'skills'], check=True)


class Helpers(unittest.TestCase):
    def test_date_replay_repeats_offline_after_relocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            foreign = root / 'foreign'
            foreign.mkdir()
            example = shutil.copy(ROOT / 'skills/test-writer/examples/date_replay.py', root)
            for _ in range(2):
                run = subprocess.run([sys.executable, '-I', '-B', example], cwd=foreign,
                                     capture_output=True, text=True, check=True)
                self.assertEqual(run.stdout.splitlines(), [
                    'before 2025-02-29 expected=False observed=True',
                    'before 2025-02-28 expected=True observed=True',
                    'after 2025-02-29 expected=False observed=False',
                    'after 2025-02-28 expected=True observed=True',
                    'restored 2025-02-29 expected=False observed=True',
                    'restored 2025-02-28 expected=True observed=True',
                ])
                self.assertEqual(list(foreign.iterdir()), [])

    def test_date_replay_rejects_false_success(self):
        replay = load('skills/test-writer/examples/date_replay.py')
        for reason, observations in (
            ('missing original failure', [False, True, False, True, True, True]),
            ('rejects both after repair', [True, True, False, False, True, True]),
            ('misses restored fault', [True, True, False, True, False, True]),
        ):
            with self.subTest(reason=reason), redirect_stdout(io.StringIO()), \
                    mock.patch.object(replay, 'accepts', side_effect=observations), \
                    self.assertRaisesRegex(SystemExit, 'missed fault'):
                replay.main()

    def test_timing_includes_failures_and_nearest_rank(self):
        rows = [{'seconds': n, 'outcome': 'failed' if n == 20 else 'passed'}
                for n in range(1, 21)]
        result = timings.summarize(rows)
        self.assertEqual(result['p50_seconds'], 10)
        self.assertEqual(result['p95_seconds'], 19)
        self.assertEqual(result['runner_seconds'], 210)
        self.assertEqual(result['outcomes'], {'failed': 1, 'passed': 19})

    def test_invalid_observations_rejected(self):
        for rows in ([], {}, [None], [{'seconds': True, 'outcome': 'passed'}],
                     [{'seconds': -1, 'outcome': 'passed'}],
                     [{'seconds': float('nan'), 'outcome': 'passed'}],
                     [{'seconds': float('inf'), 'outcome': 'passed'}],
                     [{'seconds': 2}], [{'seconds': 2, 'outcome': []}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                timings.summarize(rows)

    def test_config_flags_without_values_and_escapes_pointers(self):
        result = scanner.scan({'permissions': {'allow': ['tool:*', 'tool:read'],
                                               'a/b~c': '*'},
                               'token': 'synthetic-private-value', 'other': '*'})
        self.assertEqual(result['leaves'], 5)
        self.assertEqual(result['broad_permission_pointers'],
                         ['/permissions/allow/0', '/permissions/a~1b~0c'])
        self.assertEqual(result['prompt_policy_pointers'], [])
        self.assertEqual(result['findings'], [
            {'pointer': '/permissions/allow/0', 'category': 'wildcard_or_allow'},
            {'pointer': '/permissions/a~1b~0c', 'category': 'wildcard_or_allow'},
        ])
        self.assertNotIn('synthetic-private-value', json.dumps(result))

    def test_config_restrictive_branches_agent_ids_and_opencode_shapes(self):
        claude = scanner.scan({
            'permissions': {
                'allow': ['Bash(git *)', 'Read'],
                'ask': ['Bash(rm *)'],
                'deny': ['Bash(sudo *)', '*'],
                'defaultMode': 'dontAsk',
            },
            'deny': ['*'],
        })
        self.assertEqual(claude['leaves'], 7)
        self.assertEqual(claude['broad_permission_pointers'], ['/permissions/allow/0'])
        self.assertEqual(claude['prompt_policy_pointers'], ['/permissions/defaultMode'])

        # Agent ID colliding with "ask" must not suppress its nested permissions.
        agent_ask = scanner.scan({
            'agents': {
                'ask': {
                    'permissions': [
                        {'action': 'shell', 'resource': '*', 'effect': 'allow'},
                    ],
                },
            },
        })
        self.assertEqual(agent_ask['broad_permission_pointers'],
                         ['/agents/ask/permissions/0/resource'])

        # OpenCode V1: scoped selectors, literal regex punctuation, and whitespace are excluded.
        opencode_v1_clean = scanner.scan({
            'permission': {
                'bash': {
                    '*': 'ask',
                    'rm *': 'deny',
                    'git status': 'allow',
                    'git status*': 'allow',
                    '/.*/': 'allow',
                    '* ': 'allow',
                },
            },
        })
        self.assertEqual(opencode_v1_clean['broad_permission_pointers'], [])
        self.assertEqual(opencode_v1_clean['leaves'], 6)

        opencode_v1_broad = scanner.scan({
            'permission': {
                'bash': {'*': 'allow'},
                'read': 'allow',
            },
        })
        self.assertEqual(opencode_v1_broad['broad_permission_pointers'],
                         ['/permission/bash/*', '/permission/read'])

        # OpenCode V2: require exact action/resource/effect=="allow" and whole-value wildcard.
        opencode_v2 = scanner.scan({
            'permissions': [
                {'decision': 'always', 'path': '*'},
                {'action': 'shell', 'resource': '*', 'effect': False, 'allow': '*'},
                {'action': '*', 'resource': 'git status', 'effect': 'allow'},
                {'action': 'read', 'resource': '**/*', 'effect': 'allow'},
                {'action': 'shell', 'resource': '*', 'effect': 'ask'},
                {'action': 'shell', 'resource': '*', 'effect': 'deny'},
                {'action': 'shell', 'resource': 'git status*', 'effect': 'allow'},
                {'action': 'shell', 'resource': '* ', 'effect': 'allow'},
                {'action': 'shell', 'resource': '*', 'effect': 'allow'},
            ],
        })
        self.assertEqual(opencode_v2['broad_permission_pointers'],
                         ['/permissions/8/resource'])
        self.assertEqual(opencode_v2['leaves'], 27)

    def test_config_separates_prompt_policy_and_matches_vscode_catchalls(self):
        restricted = scanner.scan({
            'approval_policy': 'never',
            'sandbox_mode': 'workspace-write',
        })
        self.assertEqual(restricted['broad_permission_pointers'], [])
        self.assertEqual(restricted['prompt_policy_pointers'], ['/approval_policy'])

        unrestricted = scanner.scan({
            'approval_policy': 'never',
            'sandbox_mode': 'danger-full-access',
            'defaultMode': 'bypassPermissions',
            'runtimeMode': 'full-access',
            'secret': 'synthetic-secret-token',
        })
        self.assertEqual(unrestricted['broad_permission_pointers'], [
            '/sandbox_mode', '/defaultMode', '/runtimeMode',
        ])
        self.assertEqual(unrestricted['prompt_policy_pointers'], ['/approval_policy'])
        self.assertNotIn('synthetic-secret-token', json.dumps(unrestricted))

        vscode_pos = scanner.scan({
            'chat.tools.global.autoApprove': True,
            'chat.tools.terminal.autoApprove': {
                '/.*/': True,
                '/.*/gi': True,
                '/.*/ii': True,
                '/.*/uv': True,
                '/.+/': True,
                '/.+/gg': True,
            },
        })
        self.assertEqual(vscode_pos['broad_permission_pointers'], [
            '/chat.tools.global.autoApprove',
            '/chat.tools.terminal.autoApprove/~1.*~1',
            '/chat.tools.terminal.autoApprove/~1.*~1gi',
            '/chat.tools.terminal.autoApprove/~1.*~1ii',
            '/chat.tools.terminal.autoApprove/~1.*~1uv',
            '/chat.tools.terminal.autoApprove/~1.+~1',
            '/chat.tools.terminal.autoApprove/~1.+~1gg',
        ])

        vscode_obj = scanner.scan({
            'chat.tools.terminal.autoApprove': {
                '/.*/': {'approve': True, 'matchCommandLine': True},
                'git status': {'approve': True, 'matchCommandLine': False},
            },
        })
        self.assertEqual(vscode_obj['broad_permission_pointers'],
                         ['/chat.tools.terminal.autoApprove/~1.*~1'])

        # Invalid non-dict types and conflicting-case/disabled/inactive VS Code rules.
        for payload in (
            {'chat.tools.terminal.autoApprove': True},
            {'chat.tools.terminal.autoApprove': '*'},
            {
                'chat.tools.global.autoApprove': False,
                'chat.tools.terminal.autoApprove': {
                    '*': True,
                    '/^.*$/': True,
                    r'/[\s\S]*/': True,
                    '/.*/q': True,
                    '/.+/ii': True,
                    '/.+/uv': True,
                    '/^git status[ ]*$/': True,
                    '/.*/': False,
                    '/.*/i': {'approve': False, 'matchCommandLine': True},
                },
                'claudeCode.allowDangerouslySkipPermissions': True,
            },
            {
                'chat.tools.terminal.autoApprove': {
                    '/.*/': {'approve': False, 'Approve': True, 'matchCommandLine': True},
                },
            },
            {
                'bypassPermissions': False,
                'approval_policy': 'on-request',
                'sandbox_mode': 'workspace-write',
                'runtimeMode': 'auto',
            },
            {
                'permissions': {'defaultMode': {'allow': ['*']}},
                'defaultMode': {'allow': ['*']},
            },
        ):
            with self.subTest(payload=payload):
                res = scanner.scan(payload)
                self.assertEqual(res['broad_permission_pointers'], [])
                self.assertEqual(res['prompt_policy_pointers'], [])

        for malformed_scalar in (
            {'permissions': {'defaultMode': {'allow': ['*']}}},
            {'defaultMode': {'allow': ['*']}},
        ):
            with self.subTest(malformed_scalar=malformed_scalar):
                res = scanner.scan(malformed_scalar)
                self.assertEqual(res['leaves'], 1)
                self.assertEqual(res['broad_permission_pointers'], [])
                self.assertEqual(res['prompt_policy_pointers'], [])

    def test_config_parses_jsonc_and_rejects_malformed_inputs(self):
        jsonc = (
            '// leading comment\n'
            '{\n'
            '  "url": "https://example.invalid/*not-a-comment*/",\n'
            '  /* block comment */\n'
            '  "bypassPermissions": true, /* trailing */\n'
            '  "allow": ["tool:*",],\n'
            '}\n'
        )
        parsed = scanner.parse_config(jsonc, '.jsonc')
        self.assertEqual(parsed['url'], 'https://example.invalid/*not-a-comment*/')
        res = scanner.scan(parsed)
        self.assertEqual(res['broad_permission_pointers'],
                         ['/bypassPermissions', '/allow/0'])
        self.assertNotIn('example.invalid', json.dumps(res))

        bom_jsonc = '\ufeff// settings with UTF-8 BOM\n{"bypassPermissions": true,}\n'
        self.assertEqual(scanner.scan(scanner.parse_config(bom_jsonc, '.jsonc'))['broad_permission_pointers'],
                         ['/bypassPermissions'])

        malformed = (
            'tr/* gap */ue',
            '1/* gap */2',
            '[,]',
            '{,}',
            '[1,,]',
            '{"a": ,}',
            '{"a": 1 /* unterminated',
            '[NaN,]',
            '{"a": Infinity}',
            '{"a": -Infinity}',
        )
        for bad in malformed:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                scanner.parse_config(bad, '.jsonc')

    def test_config_toml_and_python310_compatibility(self):
        source = (ROOT / 'skills/agent-tuneup/scripts/scan_config.py').read_text(encoding='utf-8')
        tree = ast.parse(source, feature_version=(3, 10))
        py310_stdlib = {'argparse', 'importlib', 'json', 'pathlib', 're', 'sys'}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertIn(alias.name.split('.')[0], py310_stdlib)
            elif isinstance(node, ast.ImportFrom):
                self.assertIn((node.module or '').split('.')[0], py310_stdlib)

        toml_text = (
            'approval_policy = "never"\n'
            'sandbox_mode = "danger-full-access"\n'
            'secret_key = "synthetic-toml-secret"\n'
            '[permissions]\n'
            'deny = ["*"]\n'
            'ask = ["Bash(git *)"]\n'
        )
        if sys.version_info >= (3, 11):
            parsed = scanner.parse_config(toml_text, '.toml')
            res = scanner.scan(parsed)
            self.assertEqual(res['broad_permission_pointers'], ['/sandbox_mode'])
            self.assertEqual(res['prompt_policy_pointers'], ['/approval_policy'])
            self.assertNotIn('synthetic-toml-secret', json.dumps(res))

        # Verify Python 3.10 fallback without tomllib emits sanitized exit 2.
        with tempfile.TemporaryDirectory() as tmp:
            toml_path = Path(tmp) / 'config.toml'
            toml_path.write_text(toml_text, encoding='utf-8')
            err = io.StringIO()
            with mock.patch.object(scanner, '_load_tomllib', return_value=None), \
                    mock.patch.object(sys, 'argv', ['scan_config.py', str(toml_path)]), \
                    redirect_stderr(err), self.assertRaises(SystemExit) as exited:
                scanner.main()
            self.assertEqual(exited.exception.code, 2)
            self.assertIn('Python 3.11+', err.getvalue())
            self.assertNotIn('synthetic-toml-secret', err.getvalue())

    def test_copied_skill_helpers_run_from_foreign_cwd(self):
        # Copy entire independent skill folders, without repository/runtime support.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            foreign = root / 'foreign'
            foreign.mkdir()
            for name, helper, data, expected in (
                ('test-writer', 'summarize_timings.py',
                 [{'seconds': 3, 'outcome': 'failed'}], 'runner_seconds'),
                ('agent-tuneup', 'scan_config.py', {'allow': ['*']},
                 'broad_permission_pointers')):
                copied = root / name
                shutil.copytree(ROOT / 'skills' / name, copied,
                                ignore=shutil.ignore_patterns('__pycache__'))
                source = foreign / 'input.json'
                source.write_text(json.dumps(data))
                result = subprocess.run([sys.executable, str(copied / 'scripts' / helper),
                                         str(source)], cwd=foreign, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(expected, json.loads(result.stdout))
                source.write_text('invalid secret-like text')
                failed = subprocess.run([sys.executable, str(copied / 'scripts' / helper),
                                         str(source)], cwd=foreign, capture_output=True, text=True)
                self.assertEqual(failed.returncode, 2)
                self.assertNotIn('secret-like', failed.stderr)

            # Verify copied scan_config.py handles JSONC, invalid JSONC and TOML from foreign cwd.
            copied_scanner = root / 'agent-tuneup' / 'scripts' / 'scan_config.py'
            jsonc_file = foreign / 'settings.jsonc'
            jsonc_file.write_text('// comment\n{"bypassPermissions": true,}\n')
            ok_jsonc = subprocess.run([sys.executable, str(copied_scanner), str(jsonc_file)],
                                      cwd=foreign, capture_output=True, text=True)
            self.assertEqual(ok_jsonc.returncode, 0, ok_jsonc.stderr)
            self.assertEqual(json.loads(ok_jsonc.stdout)['broad_permission_pointers'],
                             ['/bypassPermissions'])

            bad_jsonc = foreign / 'bad.jsonc'
            bad_jsonc.write_text('[NaN,] // secret-token\n')
            fail_jsonc = subprocess.run([sys.executable, str(copied_scanner), str(bad_jsonc)],
                                        cwd=foreign, capture_output=True, text=True)
            self.assertEqual(fail_jsonc.returncode, 2)
            self.assertNotIn('secret-token', fail_jsonc.stderr)
            self.assertNotIn('NaN', fail_jsonc.stderr)

            toml_file = foreign / 'config.toml'
            toml_file.write_text('approval_policy = "never"\nsandbox_mode = "danger-full-access"\n'
                                 'token = "secret-toml"\n')
            toml_run = subprocess.run([sys.executable, str(copied_scanner), str(toml_file)],
                                      cwd=foreign, capture_output=True, text=True)
            if sys.version_info >= (3, 11):
                self.assertEqual(toml_run.returncode, 0, toml_run.stderr)
                payload = json.loads(toml_run.stdout)
                self.assertEqual(payload['broad_permission_pointers'], ['/sandbox_mode'])
                self.assertEqual(payload['prompt_policy_pointers'], ['/approval_policy'])
            else:
                self.assertEqual(toml_run.returncode, 2)
                self.assertIn('Python 3.11+', toml_run.stderr)
                self.assertNotIn('secret-toml', toml_run.stderr)


class Watcher(unittest.TestCase):
    @contextmanager
    def fixture(self, checks=None, merge_state='CLEAN', unresolved=False, review=False):
        pr = {'state': 'OPEN', 'headRefOid': 'a' * 40, 'baseRefName': 'main',
              'url': 'https://github.com/example/repo/pull/1',
              'isDraft': False, 'reviewDecision': 'APPROVED',
              'baseRef': {'target': {'oid': 'b' * 40}},
              'author': {'login': 'author'}, 'viewer': 'owner',
              'comments': {'nodes': []}, 'reviews': {'nodes': []},
              'reviewThreads': {'nodes': []}, 'mergeStateStatus': merge_state}
        if unresolved:
            pr['reviewThreads']['nodes'].append({
                'isResolved': False, 'path': 'app.py', 'line': 1,
                'comments': {'nodes': [{'id': 'finding', 'url': 'https://example.invalid/review',
                                       'body': 'A real finding', 'author': {'login': 'reviewer'}}]}})
        if review:
            pr['reviews']['nodes'].append({
                'id': 'review', 'url': 'https://example.invalid/review',
                'state': 'APPROVED', 'body': 'Review completed',
                'commit': {'oid': 'c' * 40},
                'author': {'login': 'greptile[bot]', '__typename': 'Bot'}})
        if checks is None:
            checks = {'gate': {'bucket': 'pass', 'link': 'https://example.invalid/check'}}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(waiter, 'STATE_DIR', Path(tmp)), \
                mock.patch.object(waiter, 'required_checks', return_value={'gate'}), \
                mock.patch.object(waiter, 'gh', side_effect=AssertionError('network forbidden')), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            watcher = waiter.Watcher('example/repo', 1, 'ready', 20)
            watcher.fetch_pr = mock.Mock(return_value=pr)
            watcher.fetch_checks = mock.Mock(return_value=checks)
            watcher.behind = mock.Mock(return_value='')
            yield watcher, pr

    def test_ready_without_optional_review_bots(self):
        with self.fixture() as (watcher, _):
            watcher.poll()
            watcher.baseline = False
            with self.assertRaises(SystemExit) as done:
                watcher.poll()
            self.assertEqual(done.exception.code, 0)

    def test_new_head_requires_two_samples_of_that_head(self):
        with self.fixture() as (watcher, pr):
            watcher.poll()
            watcher.baseline = False
            pr['headRefOid'] = 'd' * 40
            watcher.poll()
            with self.assertRaises(SystemExit) as done:
                watcher.poll()
            self.assertEqual(done.exception.code, 0)

    def test_head_changed_during_check_collection_cannot_be_ready(self):
        with self.fixture() as (watcher, pr):
            newer = dict(pr, headRefOid='d' * 40)
            watcher.fetch_pr.side_effect = [pr, pr, newer]
            watcher.poll()
            watcher.baseline = False
            watcher.poll()
            watcher.fetch_pr.side_effect = None
            watcher.fetch_pr.return_value = newer
            watcher.poll()
            with self.assertRaises(SystemExit) as done:
                watcher.poll()
            self.assertEqual(done.exception.code, 0)

    def test_ready_waits_for_pending_nonrequired_check(self):
        checks = {'gate': {'bucket': 'pass', 'link': 'gate-link'},
                  'extra': {'bucket': 'pending', 'link': 'extra-link'}}
        with self.fixture(checks=checks) as (watcher, _):
            watcher.poll()
            watcher.baseline = False
            watcher.poll()
            checks['extra']['bucket'] = 'pass'
            watcher.poll()
            with self.assertRaises(SystemExit) as done:
                watcher.poll()
            self.assertEqual(done.exception.code, 0)

    def test_new_feedback_during_final_refresh_cannot_be_ready(self):
        with self.fixture() as (watcher, pr):
            newer = dict(pr, reviewThreads={'nodes': [{
                'isResolved': False, 'path': 'app.py', 'line': 1,
                'comments': {'nodes': [{'id': 'late-finding',
                    'url': 'https://example.invalid/review', 'body': 'A late finding',
                    'author': {'login': 'reviewer'}}]}}]})
            watcher.fetch_pr.side_effect = [pr, pr, newer]
            watcher.poll()
            watcher.baseline = False
            watcher.poll()
            watcher.fetch_pr.side_effect = None
            watcher.fetch_pr.return_value = newer
            watcher.poll()
            with self.assertRaises(SystemExit) as stopped:
                watcher.poll()
            self.assertEqual(stopped.exception.code, 1)

    def test_draft_or_missing_approval_cannot_be_ready(self):
        for field, value in (('isDraft', True), ('reviewDecision', 'REVIEW_REQUIRED'),
                             ('reviewDecision', 'CHANGES_REQUESTED')):
            with self.subTest(field=field, value=value), self.fixture() as (watcher, pr):
                pr[field] = value
                if value == 'REVIEW_REQUIRED':
                    watcher.poll()
                    watcher.baseline = False
                    watcher.poll()
                else:
                    with self.assertRaises(SystemExit) as stopped:
                        watcher.poll()
                    self.assertEqual(stopped.exception.code, 1)

    def test_no_check_repository_can_be_ready_after_stable_samples(self):
        with self.fixture(checks={}) as (watcher, pr), mock.patch.object(
                waiter, 'required_checks', return_value=set()):
            watcher.allow_no_checks = True
            pr['reviewDecision'] = None
            watcher.poll()
            watcher.baseline = False
            with self.assertRaises(SystemExit) as done:
                watcher.poll()
            self.assertEqual(done.exception.code, 0)

    def test_empty_checks_wait_for_late_registration(self):
        with self.fixture(checks={}) as (watcher, _), mock.patch.object(
                waiter, 'required_checks', return_value=set()), mock.patch.object(
                waiter.time, 'monotonic', return_value=0) as clock:
            watcher.poll()
            watcher.baseline = False
            clock.return_value = 20
            watcher.poll()
            watcher.fetch_checks.return_value = {'late-ci': {'bucket': 'pending', 'link': 'ci-link'}}
            clock.return_value = 40
            watcher.poll()
            watcher.fetch_checks.return_value['late-ci']['bucket'] = 'pass'
            watcher.poll()
            with self.assertRaises(SystemExit) as done:
                watcher.poll()
            self.assertEqual(done.exception.code, 0)

    def test_empty_checks_expire_as_action_not_success(self):
        with self.fixture(checks={}) as (watcher, _), mock.patch.object(
                waiter, 'required_checks', return_value=set()), mock.patch.object(
                waiter.time, 'monotonic', return_value=0) as clock:
            watcher.poll()
            watcher.baseline = False
            clock.return_value = 20
            watcher.poll()
            clock.return_value = 181
            with self.assertRaises(SystemExit) as stopped:
                watcher.poll()
            self.assertEqual(stopped.exception.code, 1)

    def test_review_bot_check_does_not_substitute_for_ci_registration(self):
        checks = {'Greptile Review': {'bucket': 'pass', 'link': 'review-link'}}
        for until in ('ready', 'green'):
            with self.subTest(until=until), self.fixture(checks=checks) as (watcher, _), \
                    mock.patch.object(waiter, 'required_checks', return_value=set()), \
                    mock.patch.object(waiter.time, 'monotonic', return_value=0) as clock:
                watcher.until = until
                watcher.poll()
                watcher.baseline = False
                clock.return_value = 20
                watcher.poll()
                clock.return_value = 181
                with self.assertRaises(SystemExit) as stopped:
                    watcher.poll()
                self.assertEqual(stopped.exception.code, 1)

    def test_older_change_request_waits_for_rereview_then_becomes_ready(self):
        with self.fixture() as (watcher, pr):
            pr['reviewDecision'] = 'CHANGES_REQUESTED'
            pr['reviews']['nodes'] = [{
                'id': 'request', 'url': 'https://example.invalid/review',
                'state': 'CHANGES_REQUESTED', 'body': 'Fix the bug',
                'commit': {'oid': 'c' * 40}, 'author': {'login': 'reviewer'}}]
            watcher.poll()
            watcher.baseline = False
            watcher.poll()
            watcher.poll()
            self.assertEqual(watcher.fetch_pr.call_count, 3)
            pr['reviews']['nodes'].append({
                'id': 'approval', 'url': 'https://example.invalid/review',
                'state': 'APPROVED', 'body': 'Fixed',
                'commit': {'oid': pr['headRefOid']}, 'author': {'login': 'reviewer'}})
            pr['reviewDecision'] = 'APPROVED'
            with self.assertRaises(SystemExit) as done:
                watcher.poll()
            self.assertEqual(done.exception.code, 0)

    def test_current_head_change_request_returns_action(self):
        with self.fixture() as (watcher, pr):
            pr['reviewDecision'] = 'CHANGES_REQUESTED'
            pr['reviews']['nodes'] = [{
                'id': 'request', 'url': 'https://example.invalid/review',
                'state': 'CHANGES_REQUESTED', 'body': 'Fix the bug',
                'commit': {'oid': pr['headRefOid']}, 'author': {'login': 'reviewer'}}]
            with self.assertRaises(SystemExit) as stopped:
                watcher.poll()
            self.assertEqual(stopped.exception.code, 1)

    def test_required_approval_hold_is_named_in_status(self):
        with self.fixture(merge_state='BLOCKED') as (watcher, pr):
            pr['reviewDecision'] = 'REVIEW_REQUIRED'
            output = io.StringIO()
            with redirect_stdout(output):
                watcher.poll()
            self.assertIn('waiting for required approval', output.getvalue())

    def test_required_check_read_failure_does_not_mean_no_protection(self):
        for transient in (True, False):
            with self.subTest(transient=transient), mock.patch.object(
                    waiter, 'gh_lines', side_effect=waiter.GhError('HTTP 403: rate limit', transient)):
                with self.assertRaises(waiter.GhError) as stopped:
                    waiter.required_checks('example/repo', 'main')
                self.assertEqual(stopped.exception.transient, transient)

    def test_failed_gate_refresh_preserves_previous_requirements(self):
        with self.fixture() as (watcher, pr):
            watcher.poll()
            previous_target = watcher.required_target
            pr['baseRef']['target']['oid'] = 'e' * 40
            with mock.patch.object(waiter, 'required_checks', side_effect=waiter.GhError(
                    'HTTP 403: rate limit', True)), self.assertRaises(waiter.GhError):
                watcher.poll()
            self.assertEqual(watcher.required, {'gate'})
            self.assertEqual(watcher.required_target, previous_target)

    def test_approval_hold_does_not_double_graphql_reads(self):
        with self.fixture(merge_state='BLOCKED') as (watcher, _):
            watcher.poll()
            watcher.baseline = False
            watcher.poll()
            self.assertEqual(watcher.fetch_pr.call_count, 2)

    def test_long_pending_checks_emit_one_actionable_notice(self):
        checks = {'gate': {'bucket': 'pending', 'link': 'gate-link'}}
        with self.fixture(checks=checks) as (watcher, _), mock.patch.object(
                waiter.time, 'monotonic', return_value=0) as clock:
            watcher.poll()
            watcher.baseline = False
            clock.return_value = 601
            output = io.StringIO()
            with redirect_stdout(output):
                watcher.poll()
                watcher.poll()
            self.assertEqual(output.getvalue().count('check still pending after ten minutes: gate'), 1)

    def test_base_change_during_collection_invalidates_readiness(self):
        with self.fixture() as (watcher, pr):
            watcher.base_overlap = mock.Mock(return_value=[])
            newer = dict(pr, baseRefName='release',
                         baseRef={'target': {'oid': 'e' * 40}})
            watcher.fetch_pr.side_effect = [pr, pr, newer]
            watcher.poll()
            watcher.baseline = False
            watcher.poll()
            watcher.fetch_pr.side_effect = None
            watcher.fetch_pr.return_value = newer
            watcher.poll()
            with self.assertRaises(SystemExit) as done:
                watcher.poll()
            self.assertEqual(done.exception.code, 0)

    def test_missing_required_check_and_blocked_merge_stay_pending(self):
        for kwargs in ({'checks': {}}, {'merge_state': 'BLOCKED'}, {'merge_state': 'UNKNOWN'}):
            with self.subTest(kwargs=kwargs), self.fixture(**kwargs) as (watcher, _):
                watcher.poll()
                watcher.baseline = False
                watcher.poll()

    def test_failed_required_check_needs_action(self):
        checks = {'gate': {'bucket': 'fail', 'link': 'https://example.invalid/check'}}
        with self.fixture(checks=checks) as (watcher, _):
            with self.assertRaises(SystemExit) as stopped:
                watcher.poll()
            self.assertEqual(stopped.exception.code, 1)

    def test_unresolved_thread_blocks_readiness(self):
        with self.fixture(unresolved=True) as (watcher, _):
            watcher.poll()
            watcher.baseline = False
            with self.assertRaises(SystemExit) as stopped:
                watcher.poll()
            self.assertEqual(stopped.exception.code, 1)

    def test_observed_review_bot_must_review_current_head(self):
        with self.fixture(review=True) as (watcher, pr):
            watcher.poll()
            watcher.baseline = False
            watcher.poll()
            pr['reviews']['nodes'][0]['commit']['oid'] = pr['headRefOid']
            with self.assertRaises(SystemExit) as done:
                watcher.poll()
            self.assertEqual(done.exception.code, 0)

    def test_copied_watcher_runs_from_foreign_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            copied = root / 'babysitter'
            shutil.copytree(ROOT / 'skills/babysitter', copied,
                            ignore=shutil.ignore_patterns('__pycache__'))
            result = subprocess.run([sys.executable, str(copied / 'scripts/pr-wait'), '--help'],
                                    cwd=root, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('--until', result.stdout)

    def test_fetch_checks_uses_cli_fields_and_worst_duplicate(self):
        rows = [{'name': 'gate', 'bucket': 'pass', 'link': 'pass-link', 'description': 'ok'},
                {'name': 'gate', 'bucket': 'fail', 'link': 'fail-link', 'description': 'failed'}]
        with self.fixture() as (watcher, _), mock.patch.object(
                waiter, 'gh', return_value=subprocess.CompletedProcess([], 1, json.dumps(rows), '')) as gh:
            result = waiter.Watcher.fetch_checks(watcher)
            self.assertEqual(result['gate']['bucket'], 'fail')
            self.assertEqual(result['gate']['link'], 'fail-link')
            args = gh.call_args.args[0]
            self.assertEqual(set(args[args.index('--json') + 1].split(',')),
                             {'name', 'bucket', 'link', 'description'})

    def test_invalid_check_payload_needs_action(self):
        for payload in ('not JSON', '{}', '[{}]', '[{"name":"gate","bucket":"unknown"}]'):
            with self.subTest(payload=payload), self.fixture() as (watcher, _), mock.patch.object(
                    waiter, 'gh', return_value=subprocess.CompletedProcess([], 0, payload, '')):
                with self.assertRaises(waiter.GhError):
                    waiter.Watcher.fetch_checks(watcher)

    def test_fetch_pr_handles_lost_access_invalid_json_and_truncated_history(self):
        with self.fixture() as (watcher, pr):
            payload = {'data': {'repository': {'pullRequest': pr}, 'viewer': {'login': 'owner'}}}
            with mock.patch.object(waiter, 'gh', return_value=subprocess.CompletedProcess(
                    [], 0, json.dumps(payload), '')):
                self.assertEqual(waiter.Watcher.fetch_pr(watcher)['headRefOid'], 'a' * 40)
            pr['reviewThreads']['pageInfo'] = {'hasPreviousPage': True}
            cases = ('not JSON', 'null', '{"data":{"repository":null}}',
                     '{"errors":[{"message":"access denied"}]}', json.dumps(payload))
            for body in cases:
                with self.subTest(body=body), mock.patch.object(waiter, 'gh', return_value=(
                        subprocess.CompletedProcess([], 0, body, ''))):
                    with self.assertRaises(waiter.GhError):
                        waiter.Watcher.fetch_pr(watcher)

    def test_required_check_branch_is_url_encoded(self):
        with mock.patch.object(waiter, 'gh_lines', side_effect=[['gate'], []]) as gh:
            self.assertEqual(waiter.required_checks('example/repo', 'release/a#b?c%'), {'gate'})
            paths = [call.args[0][1] for call in gh.call_args_list]
            self.assertTrue(all('release%2Fa%23b%3Fc%25' in path for path in paths))

    def test_embedded_sha_in_stale_summary_does_not_mark_review_complete(self):
        with self.fixture(review=True) as (watcher, pr):
            summary = {'id': 'summary', 'url': 'https://example.invalid/review',
                       'body': '0' + pr['headRefOid'][:7] + '0',
                       'author': {'login': 'greptile[bot]', '__typename': 'Bot'}}
            pr['comments']['nodes'].append(summary)
            watcher.poll()
            watcher.baseline = False
            watcher.poll()
            summary['body'] = 'Reviewed commit ' + pr['headRefOid']
            with self.assertRaises(SystemExit) as done:
                watcher.poll()
            self.assertEqual(done.exception.code, 0)


class Library(unittest.TestCase):
    fixture = staticmethod(library_fixture)

    def test_library_and_independent_folders(self):
        self.assertEqual(checker.check(ROOT), [])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            self.assertEqual(checker.check(root), [])

    def test_missing_skill_bad_metadata_retired_dependency_and_broken_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            (root / 'skills/think/SKILL.md').unlink()
            p = root / 'skills/challenge/SKILL.md'
            p.write_text(p.read_text().replace('name: challenge', 'name: wrong') +
                         '\n[missing](missing.md)\nPKG/shared/contract.md\n')
            errors = '\n'.join(checker.check(root))
            for expected in ('missing skill: think', 'mismatched name',
                             'retired dependency', 'broken/escaping link'):
                self.assertIn(expected, errors)

    def test_external_import_rejected_and_vendor_state_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            vendor = root / 'skills/synced'
            vendor.mkdir()
            (vendor / 'SKILL.md').write_text('PKG/shared/private.md')
            self.assertEqual(checker.check(root), [])
            folder = root / 'skills/challenge/scripts'
            folder.mkdir()
            for name in ('bad.py', 'bad-script'):
                with self.subTest(name=name):
                    p = folder / name
                    p.write_text('#!/usr/bin/env python3\nimport external_provider_sdk\n')
                    self.assertIn('non-stdlib import', '\n'.join(checker.check(root)))
                    p.unlink()

    def test_external_installs_stay_local_but_force_added_copies_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            shutil.copy2(ROOT / '.gitignore', root / '.gitignore')
            before = (root / 'README.md').read_bytes()
            for name in ('bro', 'unslop', 'ketchup', 'catch-up', 'writing-for-agents',
                         'hindsight-coding-agent'):
                folder = root / 'skills' / name
                folder.mkdir()
                (folder / 'SKILL.md').write_text(
                    f'---\nname: {name}\ndescription: Synthetic external skill.\n---\n'
                    '[upstream-only link](not-in-this-library.md)\n')
            (root / '.skill-lock.json').write_text('{"skills": {}}\n')
            for relative in ('skills/bro/SKILL.md', 'skills/unslop/SKILL.md',
                             'skills/catch-up/SKILL.md',
                             'skills/ketchup/SKILL.md', 'skills/writing-for-agents/SKILL.md',
                             'skills/hindsight-coding-agent/SKILL.md',
                             '.skill-lock.json'):
                subprocess.run(['git', '-C', str(root), 'check-ignore', '-q', relative],
                               check=True)
            self.assertEqual(checker.check(root), [])
            self.assertEqual(checker.check(root, True, True), [])
            self.assertEqual((root / 'README.md').read_bytes(), before)
            for name in ('bro', 'hindsight-coding-agent'):
                with self.subTest(force_added=name):
                    subprocess.run(['git', '-C', str(root), 'add', '-f',
                                    f'skills/{name}/SKILL.md'], check=True)
                    self.assertIn(f'unregistered skill: {name}',
                                  '\n'.join(checker.check(root)))

    def test_upstream_urls_do_not_hide_retired_local_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            readme = root / 'README.md'
            readme.write_text(readme.read_text() +
                             '\n[Upstream](https://github.com/cursor/plugins/blob/main/pstack/skills/example/SKILL.md)\n')
            self.assertEqual(checker.check(root), [])
            original = readme.read_text()
            for retired in (
                    '[Upstream](https://github.com/cursor/plugins/tree/main/pstack) plugins/old-adapter',
                    'curl -fsSL https://raw.githubusercontent.com/seankoji-com/.agents/main/scripts/install.sh | sh',
                    'Run https://github.com/seankoji-com/.agents/blob/main/bin/agents',
                    '[Other](https://example.com/plugins/old-adapter)'):
                with self.subTest(retired=retired):
                    readme.write_text(original + '\n' + retired + '\n')
                    self.assertIn('retired dependency', '\n'.join(checker.check(root)))

    def test_metadata_without_instructions_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            p = root / 'skills/think/SKILL.md'
            p.write_text('---\nname: think\ndescription: Ask questions.\n---\n')
            self.assertIn('think: missing instructions', checker.check(root))

    def test_retired_tracked_container_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            retired = root / 'core'
            retired.mkdir()
            (retired / 'engine.py').write_text('pass\n')
            subprocess.run(['git', '-C', str(root), 'add', 'core/engine.py'], check=True)
            self.assertIn('retired source container', '\n'.join(checker.check(root)))


class Workflows(unittest.TestCase):
    """T3 workflow lint: names, headers, placement, references and secrets, without Node."""

    GOOD = ('// @tested-t3 0.1.12-nightly.20991231.1\n// @start manual\n'
            '// Bookkeeping for skills/vote/SKILL.md.\n'
            'export default T3.workflow("sample", { version: 2, payload: T3.WebhookRequest,\n'
            '  triggers: [T3.webhook("start")] }, () => Effect.succeed(Math.max(1, 2)));\n')

    def lint(self, files):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'skills/vote').mkdir(parents=True)
            (root / 'skills/vote/SKILL.md').write_text('---\nname: vote\n---\n')
            paths = set()
            for relative, text in files.items():
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
                paths.add(path)
            return '\n'.join(checker.workflow_errors(root, paths))

    def test_current_workflows_and_a_minimal_definition_pass(self):
        # Git drops an empty workflows/ folder, so a library with none left must still pass.
        folder = ROOT / 'workflows'
        self.assertEqual(checker.workflow_errors(ROOT, set(folder.iterdir()) if folder.is_dir() else set()), [])
        self.assertEqual(self.lint({'workflows/sample.ts': self.GOOD}), '')

    def test_a_library_without_a_workflows_folder_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library_fixture(root)  # Copies skills and docs only: no workflows/ folder.
            self.assertFalse((root / 'workflows').exists())
            self.assertEqual(checker.check(root), [])

    def test_bad_names_and_nested_files_are_rejected(self):
        for relative in ('workflows/-sample.ts', 'workflows/sample.tsx', 'workflows/notes.md',
                         'workflows/sub/sample.ts'):
            with self.subTest(relative=relative):
                errors = self.lint({relative: self.GOOD})
                self.assertRegex(errors, 'file name must match|directly in workflows/')

    def test_missing_version_and_headers_are_rejected(self):
        nested = self.GOOD.replace('version: 2, ', '').replace(
            'triggers: [T3.webhook("start")]', 'triggers: [T3.webhook("start")], onEnd: () => ({ version: 3 })')
        self.assertIn('exactly one T3.workflow', self.lint({'workflows/sample.ts': nested}))
        commented = self.GOOD.replace('version: 2, ', '/* version: 9 */ ')
        self.assertIn('exactly one T3.workflow', self.lint({'workflows/sample.ts': commented}))
        for version in ('version: 2.5,', 'version: 1 + 0.5,', 'version: two,'):
            with self.subTest(version=version):
                self.assertIn('exactly one T3.workflow',
                              self.lint({'workflows/sample.ts': self.GOOD.replace('version: 2,', version)}))
        cases = {
            'version': self.GOOD.replace('version: 2, ', ''),
            'tested': self.GOOD.replace('// @tested-t3 0.1.12-nightly.20991231.1\n', ''),
            'start': self.GOOD.replace('// @start manual\n', ''),
            'name': self.GOOD.replace('"sample"', '"other"'),
        }
        expected = {'version': 'exactly one T3.workflow', 'tested': '@tested-t3',
                    'start': '@start', 'name': 'must match the file name'}
        for case, text in cases.items():
            with self.subTest(case=case):
                self.assertIn(expected[case], self.lint({'workflows/sample.ts': text}))

    def test_trigger_placement_must_match_the_start_header(self):
        automated = self.GOOD.replace('T3.webhook("start")', 'T3.daily("09:00")')
        self.assertIn('manual workflow declares an automated trigger',
                      self.lint({'workflows/sample.ts': automated}))
        for trigger in ('T3.issues.opened({ project: "p" })', 'T3.pullRequests.opened({ project: "p" })',
                        'T3.every("1 hour")', 'T3 . issues . opened({ project: "p" })',
                        'T3./* x */pullRequests.\n  opened({ project: "p" })'):
            with self.subTest(trigger=trigger):
                forge = self.GOOD.replace('T3.webhook("start")', trigger)
                self.assertIn('manual workflow declares an automated trigger',
                              self.lint({'workflows/sample.ts': forge}))
        for opaque in ('T3["daily"]("09:00")', 'T3.issues?.opened({ project: "p" })',
                       'T3.pullRequests["opened"]({ project: "p" })'):
            with self.subTest(opaque=opaque):
                self.assertIn('computed or optional access',
                              self.lint({'workflows/sample.ts': self.GOOD.replace('T3.webhook("start")', opaque)}))
        # A string that merely mentions a trigger is not a trigger.
        self.assertEqual(self.lint({'workflows/sample.ts': self.GOOD + 'const note = "T3.daily runs elsewhere";\n'}), '')
        self.assertIn('automated workflow declares no automated trigger',
                      self.lint({'workflows/sample.ts': self.GOOD.replace('@start manual', '@start automated')}))
        self.assertEqual(self.lint({'workflows/sample.ts': automated.replace('@start manual', '@start automated')}), '')

    def test_missing_references_effort_and_secrets_are_rejected(self):
        commented = {
            'skills/nope/SKILL.md': 'references missing skills/nope',
            'skills/vote/references/missing-card.md': 'references missing skills/vote/references',
            'http://127.0.0.1:3773/api/hooks/wf-sample.start/x': 'hook URL or token',
            '"123e4567-e89b-42d3-a456-426614174000"': 'hook URL or token',
        }
        for snippet, expected in commented.items():
            with self.subTest(snippet=snippet):
                self.assertIn(expected, self.lint({'workflows/sample.ts': self.GOOD + f'// {snippet}\n'}))
        for option in ('{ id: "effort", value: "max" }', "{ id: 'reasoningEffort', value: 'ultra' }",
                       '{ value: "max", id: "effort" }', '{ effort: "max" }'):
            with self.subTest(option=option):
                self.assertIn('above the xhigh ceiling',
                              self.lint({'workflows/sample.ts': self.GOOD + f'const seat = {option};\n'}))
        # A quoted "max" that is not an effort setting, or effort only in a comment, is fine.
        self.assertEqual(self.lint({'workflows/sample.ts': self.GOOD + 'const options = ["min", "max"];\n'
                                    '// { effort: "max" } was the old default\n'}), '')


class Discovery(unittest.TestCase):
    """Descriptions, link conditions and trigger evals keep selection cheap and predictable."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        library_fixture(self.root)
        self.entry = self.root / 'skills/think/SKILL.md'
        self.original = self.entry.read_text()

    def errors(self):
        return '\n'.join(checker.check(self.root))

    def describe(self, description, extra=''):
        current = next(line for line in self.original.splitlines()
                       if line.startswith('description: '))
        self.entry.write_text(self.original.replace(
            current, f'description: {json.dumps(description)}{extra}', 1))

    def test_current_library_passes_every_discovery_check(self):
        self.assertEqual(checker.check(self.root), [])

    def test_long_descriptions_fail_on_words_and_characters(self):
        self.describe('Use when asked. ' + 'word ' * 40)
        self.assertIn('think: description exceeds 40 words', self.errors())
        self.describe('Use when asked to ' + 'x' * 240 + '.')
        errors = self.errors()
        self.assertIn('think: description exceeds 250 characters', errors)
        self.assertNotIn('exceeds 40 words', errors)

    def test_person_and_procedure_words_fail_outside_quotes(self):
        for word, text in (('i', 'I turn ideas into briefs. Use when asked.'),
                           ('you', 'Help you plan. Use when asked.'),
                           ('your', 'Plan your work. Use when asked.'),
                           ('then', 'Ask questions, then write a brief. Use when asked.'),
                           ('this skill', 'This skill plans. Use when asked.')):
            with self.subTest(word=word):
                self.describe(text)
                self.assertIn(f'think: description uses "{word}"', self.errors())
        for text in ("Plan work. Use when asked 'are you sure?' or \"can I ship?\".",
                     "Plan work. Use when asked 'are you sure it isn't stale?'.",
                     "Plan the user's work. Use when asked."):
            with self.subTest(text=text):
                self.describe(text)
                self.assertNotIn('description uses', self.errors())
        # A step chain is banned even inside quotes.
        self.describe('Plan work. Use when asked "what then".')
        self.assertIn('think: description uses "then"', self.errors())

    def test_trigger_clause_required_only_for_model_invoked_skills(self):
        self.describe('Turn an idea into a brief.')
        self.assertIn('think: model-invoked description lacks a trigger clause', self.errors())
        for clause in ('Use when asked.', 'Use for planning.', 'Use at the start.',
                       'Run when asked.', 'Run when the user plans.'):
            with self.subTest(clause=clause):
                self.describe('Turn an idea into a brief. ' + clause)
                self.assertNotIn('trigger clause', self.errors())
        self.describe('Turn an idea into a brief.', '\ndisable-model-invocation: true')
        self.assertNotIn('trigger clause', self.errors())

    def test_local_links_need_a_reading_condition(self):
        body = self.original + '\nSee [the notes](references/trigger-evals.md).\n'
        self.entry.write_text(body)
        self.assertIn('think: link without a reading condition: references/trigger-evals.md',
                      self.errors())
        self.entry.write_text(self.original +
                              '\nRead [the notes](references/trigger-evals.md) before asking.\n'
                              'See [upstream](https://example.invalid/skill).\n')
        self.assertNotIn('reading condition', self.errors())

    def test_link_sentences_stay_inside_their_block(self):
        flagged = 'think: link without a reading condition: references/trigger-evals.md'
        for case in (
                # A condition in the previous bullet does not cover this one.
                '\n- Before publishing, inspect the diff\n- See [notes](references/trigger-evals.md)\n',
                # Punctuation inside link text does not split the sentence early.
                '\nSee [What next? Notes](references/trigger-evals.md).\n',
                # Parenthesised ordered lists are list items too.
                '\n1) Before publishing, inspect the diff\n2) See [notes](references/trigger-evals.md)\n',
                '\n1)\tBefore publishing, inspect the diff\n2)\tSee [notes](references/trigger-evals.md)\n',
                # A shorter inner fence does not close a longer one, and the link after it is live.
                '\n~~~~markdown\n~~~md\n~~~~\nSee [notes](references/trigger-evals.md).\n~~~text\nx\n~~~\n',
                # A heading is its own block.
                '\n## When ready\nSee [notes](references/trigger-evals.md).\n'):
            with self.subTest(case=case):
                self.entry.write_text(self.original + case)
                self.assertIn(flagged, self.errors())
        # A link inside a fenced example is not a live link.
        for fence in ('```', '~~~'):
            with self.subTest(fence=fence):
                self.entry.write_text(self.original +
                                      f'\n{fence}md\nSee [notes](references/trigger-evals.md).\n{fence}\n')
                self.assertNotIn('reading condition', self.errors())

    def test_model_invoked_skills_need_well_formed_trigger_evals(self):
        evals = self.root / 'skills/think/references/trigger-evals.md'
        evals.unlink()
        self.assertIn('think: missing references/trigger-evals.md', self.errors())
        fire = ''.join(f'{i}. Synthetic prompt {i}.\n' for i in range(1, 6))
        miss = ''.join(f'{i}. Synthetic near miss {i}. (expect: none)\n' for i in range(1, 6))

        def body(fire_items=fire, miss_items=miss, extra=''):
            return (f'# Trigger evals: think\n\n## Should fire\n\n{fire_items}\n'
                    f'## Should not fire\n\n{miss_items}{extra}')

        evals.write_text(body())
        self.assertNotIn('trigger-evals', self.errors())
        prefix = 'think: references/trigger-evals.md '
        cases = {
            'needs 5 "Should fire" prompts': body(fire_items=fire.split('5.')[0]),
            'needs 5 "Should not fire" prompts': body(extra='6. Extra. (expect: none)\n'),
            '"Should not fire" prompts must end with (expect: <skill|none>)':
                body(miss_items=miss.replace(' (expect: none)', '', 1)),
            'expects unknown skill: retired-skill':
                body(miss_items=miss.replace('(expect: none)', '(expect: retired-skill)', 1)),
            'needs one "Should fire" section': body(extra='\n## Should fire\n\n' + fire),
            # Prompts only inside a fence are examples, not prompts.
            'needs 5 "Should not fire" prompts ': body(miss_items='```\n' + miss + '```\n'),
            'needs 5 "Should not fire" prompts  ': body(miss_items='~~~\n' + miss + '~~~\n'),
            'needs 5 "Should not fire" prompts   ': body(miss_items='~~~~\n~~~\n' + miss + '~~~~\n'),
            'near miss expects the skill under test':
                body(miss_items=miss.replace('(expect: none)', '(expect: think)', 1)),
        }
        for expected, text in cases.items():
            with self.subTest(expected=expected):
                self.assertNotEqual(text, body())
                evals.write_text(text)
                self.assertIn(prefix + expected.strip(), self.errors())
        # A near miss with no prompt text before the suffix is not a prompt.
        evals.write_text(body(miss_items=miss.replace('Synthetic near miss 1. ', '', 1)))
        self.assertIn(prefix + '"Should not fire" prompts must end with', self.errors())
        evals.unlink()
        self.describe('Turn an idea into a brief.', '\ndisable-model-invocation: true')
        self.assertNotIn('trigger-evals', self.errors())


class Documentation(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        library_fixture(self.root)
        self.readme = self.root / 'README.md'

    def errors(self):
        return '\n'.join(checker.check(self.root))

    def test_site_skill_list_tracks_registered_skills(self):
        page = self.root / 'site/index.html'
        original = page.read_text()
        renamed = original.replace('id="skill-think"', 'id="skill-ponder"')
        cases = {
            'missing skill: think': renamed,
            'unknown skill: ponder': renamed,
            'duplicate skill: think':
                original.replace('id="skill-challenge"', 'id="skill-think"'),
            'install command names unknown skill: interrogate':
                original + '<!-- npx skills add seankoji-com/.agents --skill interrogate -->\n',
            'missing GitHub definition link: think':
                original.replace('/skills/think/SKILL.md', '/skills/review/SKILL.md', 1),
            'missing install link or target: think':
                original.replace('href="#install-think"', 'href="#install-review"', 1),
            'incorrect copy target: think':
                original.replace('data-command="cmd-think"', 'data-command="cmd-review"', 1),
            'missing diagram or trigger: think':
                original.replace('id="lb-think"', 'id="lb-missing"', 1),
            'incorrect install command: think':
                original.replace('<span class="skill-arg">think</span>',
                                 '<span class="skill-arg">review</span>', 1),
            'unknown related skill: interrogate':
                original.replace('href="#skill-review"', 'href="#skill-interrogate"', 1),
            'skill missing from a tier: ocr':
                original.replace(' <a href="#skill-ocr">ocr</a>', '', 1),
            'skill in more than one tier: think':
                original.replace('<a href="#skill-settle">settle</a>',
                                 '<a href="#skill-settle">settle</a> '
                                 '<a href="#skill-think">think</a>', 1),
        }
        for expected, text in cases.items():
            with self.subTest(expected=expected):
                self.assertNotEqual(text, original)
                page.write_text(text)
                self.assertIn(expected, self.errors())
        page.unlink()
        self.assertIn('site/index.html: missing Pages site', self.errors())

    def test_missing_duplicate_renamed_and_edited_catalog_entries_fail(self):
        original = self.readme.read_text()
        row = next(line for line in original.splitlines() if line.startswith('| [think]'))
        for replacement in ('', row + '\n' + row,
                            row.replace('skills/think/', 'skills/old-think/'),
                            row.replace(' | ', ' | Outdated. ', 1)):
            with self.subTest(replacement=replacement):
                self.readme.write_text(original.replace(row, replacement))
                self.assertIn('stale skill catalog', self.errors())

    def test_metadata_change_requires_catalog_refresh_and_docs_review(self):
        source = self.root / 'skills/think/SKILL.md'
        lines = source.read_text().splitlines()
        index = next(i for i, line in enumerate(lines) if line.startswith('description: '))
        lines[index] = 'description: Explain a difficult idea clearly. Use when asked to explain.'
        source.write_text('\n'.join(lines) + '\n')
        errors = self.errors()
        self.assertIn('stale skill catalog', errors)
        self.assertIn('skill instructions changed', errors)
        self.assertEqual(checker.check(self.root, True, True), [])
        self.assertIn('| Explain a difficult idea clearly. Use when asked to explain. |',
                      self.readme.read_text())

    def test_instruction_and_reference_changes_require_review_without_catalog_drift(self):
        for relative in ('skills/ship/SKILL.md',
                         'skills/review/references/deferred-bugs.md'):
            with self.subTest(relative=relative):
                source = self.root / relative
                original = source.read_text()
                source.write_text(original + '\nA synthetic instruction change.\n')
                errors = self.errors()
                self.assertIn('skill instructions changed', errors)
                self.assertNotIn('stale skill catalog', errors)
                source.write_text(original)

    def test_continuation_heading_remains_reachable_from_both_loop_skills(self):
        reference = self.root / 'skills/review/references/budget-exhaustion.md'
        reference.write_text(reference.read_text().replace(
            '## Continue a stopped scoring loop', '## Renamed fixture heading'))
        errors = self.errors()
        for name in ('hillclimb', 'review-loop'):
            with self.subTest(name=name):
                self.assertIn(f'skills/{name}/SKILL.md: broken heading link: '
                              '../review/references/budget-exhaustion.md'
                              '#continue-a-stopped-scoring-loop', errors)

    def test_new_skill_reference_requires_docs_review_before_it_is_staged(self):
        reference = self.root / 'skills/ship/references/fixture-new-rule.md'
        reference.parent.mkdir(exist_ok=True)
        reference.write_text('# Synthetic workflow rule\nRecord an observable outcome.\n')
        errors = self.errors()
        self.assertIn('skill instructions changed', errors)
        self.assertNotIn('stale skill catalog', errors)
        self.assertEqual(checker.check(self.root, True, True), [])

    def test_new_and_renamed_source_skills_cannot_escape_registration(self):
        extra = self.root / 'skills/fixture-new'
        extra.mkdir()
        (extra / 'SKILL.md').write_text(
            '---\nname: fixture-new\ndescription: A synthetic skill.\n---\nDo the task.\n')
        self.assertIn('unregistered skill: fixture-new', self.errors())
        (self.root / 'skills/think').rename(self.root / 'skills/renamed-think')
        self.assertIn('missing skill: think', self.errors())
        self.assertIn('unregistered skill: renamed-think', self.errors())

    def test_workflow_diagrams_link_registered_skills(self):
        guide = self.root / 'site/workflows.html'
        original = guide.read_text()
        cases = {
            'links unknown skill: retired-review':
                original.replace('href="./#skill-review-loop"', 'href="./#skill-retired-review"', 1),
            'links unknown skill: interrogate':
                original.replace('/skills/think/SKILL.md', '/skills/interrogate/SKILL.md', 1),
            'missing workflow diagram: outcome':
                original.replace('<figure class="workflow-map">', '<figure>', 1),
        }
        for expected, text in cases.items():
            with self.subTest(expected=expected):
                self.assertNotEqual(text, original)
                guide.write_text(text)
                self.assertIn(f'site/workflows.html: {expected}', self.errors())
        guide.unlink()
        self.assertIn('site/workflows.html: missing workflow guide', self.errors())

    def test_readme_mermaid_rejects_retired_skill_names(self):
        self.readme.write_text(self.readme.read_text() +
                               '\n```mermaid\nflowchart TD\n    a["retired-review<br/>x"]:::skill\n```\n')
        self.assertIn('README.md: unknown Mermaid skill: retired-review', self.errors())

    def test_role_cards_stay_short_and_self_contained(self):
        for relative in checker.CARDS:
            with self.subTest(relative=relative):
                card = self.root / relative
                original = card.read_text()
                card.write_text(original + '\nRead [review](../SKILL.md) too.\n')
                self.assertIn(f'{relative}: role card must not link', self.errors())
                card.write_text(original + ' word' * checker.CARD_WORDS)
                self.assertIn(f'{relative}: role card exceeds', self.errors())
                card.unlink()
                self.assertIn(f'{relative}: missing role card', self.errors())
                card.write_text(original)

    def test_children_are_sent_to_role_cards_not_whole_skills(self):
        # A child told to read a SKILL.md loads that skill and can follow its links.
        for relative in ('skills/review/SKILL.md', 'skills/review-loop/SKILL.md',
                         'skills/challenge/SKILL.md', 'skills/raise-pr/SKILL.md',
                         'skills/focus-group/SKILL.md'):
            with self.subTest(relative=relative):
                self.assertIn('references/assigned-reviewer.md',
                              (self.root / relative).read_text())
        self.assertIn('references/implementation-participant.md',
                      (self.root / 'skills/implement/SKILL.md').read_text())
        self.assertIn('references/ocr-watcher.md',
                      (self.root / 'skills/ocr/SKILL.md').read_text())

    def test_load_stats_follow_links_and_report_each_skill_once(self):
        rows = {name: (entry, own, closure, files)
                for name, entry, own, closure, files in checker.load_stats(self.root)}
        self.assertEqual(set(rows), set(checker.SKILLS))
        for name, (entry, own, closure, files) in rows.items():
            with self.subTest(name=name):
                self.assertLessEqual(entry, 1500)
                self.assertLessEqual(entry, own)
                self.assertLessEqual(own, closure)
        self.assertEqual(rows['github-writing'][3], 1)
        extra = self.root / 'skills/github-writing/references/fixture.md'
        extra.parent.mkdir(exist_ok=True)
        extra.write_text('one two three\n')
        entry = self.root / 'skills/github-writing/SKILL.md'
        entry.write_text(entry.read_text() + '\n[fixture](references/fixture.md)\n')
        after = {row[0]: row for row in checker.load_stats(self.root)}['github-writing']
        self.assertEqual(after[4], 2)
        self.assertEqual(after[2], after[1] + 3)

    def test_refresh_refuses_ambiguous_markers_without_overwriting_prose(self):
        original = self.readme.read_text()
        for bad in (original.replace('<!-- skill-catalog:start -->', ''),
                    original + '\n<!-- skill-catalog:end -->\n',
                    original.replace('<!-- skill-catalog:start -->', '<!-- swapped -->')
                    .replace('<!-- skill-catalog:end -->', '<!-- skill-catalog:start -->')
                    .replace('<!-- swapped -->', '<!-- skill-catalog:end -->'),
                    original + '\n<!-- skills-review: duplicate -->\n'):
            with self.subTest(bad=bad[-70:]):
                self.readme.write_text(bad)
                self.assertTrue(checker.check(self.root, True, True))
                self.assertEqual(self.readme.read_text(), bad)

    def test_heading_rename_cannot_silently_break_readme_navigation(self):
        self.readme.write_text(self.readme.read_text().replace(
            '## Skill catalog', '## Available skills'))
        self.assertIn('broken heading link: #skill-catalog', self.errors())

    def test_generated_descriptions_preserve_quotes_and_escape_table_pipes(self):
        source = self.root / 'skills/think/SKILL.md'
        original = source.read_text()
        description = next(line for line in original.splitlines()
                           if line.startswith('description: '))
        for scalar, expected in (
                ('"Say \\"hello\\" | keep it short. Use when asked."',
                 'Say "hello" \\| keep it short. Use when asked.'),
                ("'Say ''hello'' | keep it short. Use when asked.'",
                 "Say 'hello' \\| keep it short. Use when asked.")):
            with self.subTest(scalar=scalar):
                source.write_text(original.replace(description, 'description: ' + scalar))
                self.assertEqual(checker.check(self.root, True, True), [])
                self.assertIn(expected, self.readme.read_text())

    def test_ignored_notes_do_not_affect_checks_or_receipt_but_tracked_sources_do(self):
        ignore = self.root / '.gitignore'
        ignore.write_text('skills/think/local-notes.md\n'
                          'skills/review/references/deferred-bugs.md\n')
        (self.root / 'skills/think/local-notes.md').write_text(
            '# Synthetic local draft\n[unfinished](missing.md)\nPKG/shared/retired.md\n')
        before = self.readme.read_bytes()
        self.assertEqual(checker.check(self.root), [])
        self.assertEqual(checker.check(self.root, True, True), [])
        self.assertEqual(self.readme.read_bytes(), before)
        tracked = self.root / 'skills/review/references/deferred-bugs.md'
        tracked.write_text(tracked.read_text() + '\nA changed tracked instruction.\n')
        self.assertIn('skill instructions changed', self.errors())

    def test_malformed_or_multiline_descriptions_cannot_enter_catalog(self):
        source = self.root / 'skills/think/SKILL.md'
        original = source.read_text()
        description = next(line for line in original.splitlines()
                           if line.startswith('description: '))
        before = self.readme.read_bytes()
        for scalar in ('>-', '|-', '>+', "'unfinished", "'", "''", '""',
                       '"   "', '"One\\nTwo"'):
            with self.subTest(scalar=scalar):
                source.write_text(original.replace(description, 'description: ' + scalar))
                self.assertIn('think: invalid single-line description',
                              '\n'.join(checker.check(self.root, True, True)))
                self.assertEqual(self.readme.read_bytes(), before)

    def test_relocated_cli_preserves_prose_and_refresh_is_idempotent(self):
        script = self.root / 'scripts/check_library.py'
        script.parent.mkdir()
        shutil.copy2(ROOT / 'scripts/check_library.py', script)
        foreign = self.root / 'elsewhere'
        foreign.mkdir()
        prose = 'A synthetic portfolio introduction.\n\n'
        self.readme.write_text(prose + self.readme.read_text())
        command = [sys.executable, str(script), '--update-readme', '--acknowledge-docs']
        result = subprocess.run(command, cwd=foreign, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        first = self.readme.read_bytes()
        self.assertTrue(first.decode().startswith(prose))
        result = subprocess.run(command, cwd=foreign, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.readme.read_bytes(), first)


if __name__ == '__main__':
    unittest.main()
