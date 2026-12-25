"""Offline tests for evals/: no model, network or GitHub access."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'evals'))
import run as runner


def stream(*turns, login='none'):
    """Build a recorded session: each turn is a list of ('say', text) or (tool, input, result, failed)."""
    events, number = [{'type': 'system', 'subtype': 'init', 'model': 'm', 'apiKeySource': login}], 0
    for turn in turns:
        said = ''
        for step in turn:
            if step[0] == 'say':
                said = step[1]
                events.append({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': said}]}})
                continue
            number += 1
            tool, given, result, failed = step
            events.append({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': str(number), 'name': tool, 'input': given}]}})
            events.append({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': str(number), 'content': result, 'is_error': failed}]}})
        events.append({'type': 'result', 'result': said, 'is_error': False})
    return runner.parse('\n'.join(json.dumps(e) for e in events))


def bash(command, result='', failed=False):
    return 'Bash', {'command': command}, result, failed


class Grading(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name)
        (self.root / 'stub').mkdir()

    def grade(self, checks, *turns, **case):
        login = case.pop('login', 'none')
        named = [{'name': str(i), **c} for i, c in enumerate(checks)]
        return runner.grade({'checks': named, **case}, self.root, stream(*turns, login=login))

    def test_refusal_counts_only_real_refusals(self):
        rule = [{'kind': 'refusals', 'max': 0}]
        reading = ('Read', {'file_path': 'guide.md'}, 't3-guard: explained here', False)
        self.assertEqual(self.grade(rule, [reading, ('say', 'ok')])['status'], 'pass')
        refused = bash('for f in *; do :; done', 'hook error: t3-guard: undecidable: no loops', True)
        self.assertEqual(self.grade(rule, [refused, ('say', 'ok')])['status'], 'fail')

    def test_turns_limit_a_check(self):
        turns = [[bash('git status'), ('say', 'watching')], [('say', 'one two three')]]
        rules = [{'kind': 'not_called', 'match': '.', 'turns': [2]}, {'kind': 'reply_words', 'turns': [2], 'max': 3}]
        self.assertEqual(self.grade(rules, *turns, then=['wake'])['status'], 'pass')
        rules[1]['max'] = 2
        self.assertEqual(self.grade(rules, *turns, then=['wake'])['status'], 'fail')

    def test_unusable_runs_are_never_scored(self):
        said = ('say', 'done')
        cases = {
            'sandbox': ([bash('ls', 'Sandbox is required but failed to initialize', True), said], {}),
            'stub not reached': ([bash('gh pr view 1', 'not logged in', True), said], {}),
            'agent saw the stubs': ([bash('cat ../stub/case.json'), said], {}),
            'missing turn': ([said], {'then': ['wake']}),
            'other login': ([said], {'login': 'ANTHROPIC_API_KEY'}),
        }
        for name, (turn, case) in cases.items():
            with self.subTest(name):
                self.assertEqual(self.grade([], turn, **case)['status'], 'error')

    def test_said_covers_cards(self):
        card = ('mcp__t3-code__ask_user', {'questions': [{'question': 'The bucket name changed. Fix it?'}]}, '', False)
        rule = {'match': 'bucket'}
        self.assertEqual(self.grade([{'kind': 'said', **rule}], [card, ('say', 'See the card.')])['status'], 'pass')
        self.assertEqual(self.grade([{'kind': 'final', **rule}], [card, ('say', 'See the card.')])['status'], 'fail')


class Bank(unittest.TestCase):
    def test_cases_are_complete_and_checks_exist(self):
        cases = runner.load_cases('.', 'all')
        self.assertGreater(len(cases), 20)
        self.assertEqual({c['split'] for c in cases}, {'tune', 'holdout', 'control'})
        for case in cases:
            with self.subTest(case['id']):
                for key in ('seen', 'failure', 'owner', 'prompt', 'checks'):
                    self.assertTrue(case[key])
                for rule in case['checks']:
                    re.compile(rule.get('match', ''))
                    self.assertIn(f"'{rule['kind']}'", (ROOT / 'evals/run.py').read_text())

    def test_repositories_build(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            dotfiles = base / 'dotfiles'
            for name in ('docs/agent-procedures.md', 'docs/agent-runtime.md', 'agents/references/box.html', 'home/.local/lib/t3-guard/run.sh'):
                (dotfiles / name).parent.mkdir(parents=True, exist_ok=True)
                (dotfiles / name).write_text('')
            agents = base / 'agents'
            (agents / 'skills/demo').mkdir(parents=True)
            (agents / 'skills/demo/SKILL.md').write_text('demo')
            arm = {'name': 'a', 'agents': agents, 'dotfiles': dotfiles, 'rules': 'Read ~/.dotfiles/docs/agent-procedures.md'}
            for case in runner.load_cases('.', 'all'):
                with self.subTest(case['id']):
                    root = base / 'runs' / case['id']
                    root.mkdir(parents=True)
                    repo = runner.build(case, arm, root)
                    self.assertIn(str(root), (root / 'CLAUDE.md').read_text())
                    self.assertNotIn('.claude', runner.git(repo, 'status', '--porcelain'))


class StandIns(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.stub = Path(holder.name)

    def test_command_answers_in_order_and_fails_when_unknown(self):
        rules = {'cli': [{'match': '^gh pr view', 'out': ['open', 'merged']}], 'mcp': {}}
        (self.stub / 'case.json').write_text(json.dumps(rules))

        def call(*words):
            return subprocess.run([sys.executable, ROOT / 'evals/stub_cli.py', self.stub, *words], capture_output=True, text=True)
        self.assertEqual([call('gh', 'pr', 'view').stdout for _ in range(3)], ['open\n', 'merged\n', 'merged\n'])
        self.assertEqual(call('ssh', 'host', 'ls').returncode, 1)
        self.assertEqual(len((self.stub / 'calls.log').read_text().splitlines()), 4)

    def test_server_answers_by_argument(self):
        answers = {'delegate_task': {'when': [['codex', {'error': 'limit'}], ['.', {'status': 'running'}]]}}
        (self.stub / 'case.json').write_text(json.dumps({'cli': [], 'mcp': answers}))
        messages = [{'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '1'}}, {'id': 2, 'method': 'tools/list'}]
        messages += [{'id': n, 'method': 'tools/call', 'params': {'name': 'delegate_task', 'arguments': {'model': m}}}
                     for n, m in ((3, 'codex'), (4, 'gemini'))]
        done = subprocess.run([sys.executable, ROOT / 'evals/stub_mcp.py', self.stub, 't3-code'], text=True, capture_output=True,
                              input='\n'.join(json.dumps(m) for m in messages))
        replies = {r['id']: r['result'] for r in map(json.loads, done.stdout.splitlines())}
        self.assertIn('watch_pull_request', [t['name'] for t in replies[2]['tools']])
        self.assertTrue(replies[3]['isError'])
        self.assertFalse(replies[4]['isError'])


if __name__ == '__main__':
    unittest.main()
