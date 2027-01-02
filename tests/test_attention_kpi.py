import contextlib
import importlib.util
import io
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/agent-tuneup/scripts/attention_kpi.py'
spec = importlib.util.spec_from_file_location('attention_kpi', SCRIPT)
kpi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kpi)

START, END = '2026-01-01T00:00:00.000Z', '2026-01-02T00:00:00.000Z'
IN, LATER, OUTSIDE = '2026-01-01T10:00:00.000Z', '2026-01-01T11:00:00.000Z', '2026-01-02T00:00:00.000Z'
YES, NO = 'Yes (Recommended)', 'No'


class AttentionTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.path, self.out, self.n = self.root / 'state.sqlite', self.root / 'out', 0
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        for table, columns in (
                ('threads', 'thread_id, title, payload_json'),
                ('runs', 'run_id, thread_id, status, completed_at'),
                ('turn_items', 'thread_id, run_id, type, ordinal, payload_json'),
                ('messages', 'message_id, thread_id, role, created_at, payload_json'),
                ('runtime_requests', 'runtime_request_id, thread_id, kind, status, created_at, payload_json')):
            self.db.execute(f'CREATE TABLE {kpi.T}{table} ({columns})')
        self.thread('main')

    def add(self, table, *values):
        marks = ', '.join('?' * len(values))
        self.db.execute(f'INSERT INTO {kpi.T}{table} VALUES ({marks})',
                        [json.dumps(v) if isinstance(v, dict) else v for v in values])
        self.db.commit()

    def thread(self, name, title='Work', parent=None):
        self.add('threads', name, title, {'lineage': {'parentThreadId': parent, 'rootThreadId': parent or name}})

    def card(self, answer, question='May I retry the check?', options=(YES, NO), at=IN, thread='main', multi=False):
        self.n += 1
        name = f'r{self.n}'
        self.add('runtime_requests', name, thread, 'user_input', 'resolved' if answer else 'pending', at,
                 {'answers': {question: answer} if answer else {}})
        self.add('turn_items', thread, 'run', 'user_input_request', self.n, {'requestId': name, 'questions': [
            {'id': question, 'question': question, 'multiSelect': multi,
             'options': [{'label': o, 'description': ''} for o in options]}]})

    def said(self, text, at, thread='main', source='web', prefix='m'):
        self.n += 1
        self.add('messages', f'{prefix}{self.n}', thread, 'user', at,
                 {'createdBy': 'user', 'creationSource': source, 'text': text})

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = kpi.main([*args, '--out', str(self.out)])
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def questions(self, *extra):
        code, out, err = self.run_cli('questions', '--db', str(self.path), '--from', START, '--to', END, *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def predict(self, *rows):
        base = dict(pick=1, say='', p=95, kind='small_permission', never='none')
        (self.out / 'predictions.json').write_text(json.dumps(
            [{**base, 'id': f'q{n:03d}', **row} for n, row in enumerate(rows, 1)]))

    def test_answers_never_reach_the_predictor(self):
        self.said('Please fix the build', '2026-01-01T09:00:00.000Z')
        self.card('Only after lunch, zebra', options=(YES, NO))
        self.assertEqual(self.questions()['questions'], 1)
        text = (self.out / 'questions.md').read_text()
        self.assertIn('Please fix the build', text)
        self.assertIn(f'1. {YES}', text)
        self.assertNotIn('zebra', text)
        self.assertEqual((self.out / 'key.json').stat().st_mode & 0o077, 0)

    def test_needless_needs_sure_reversible_and_agreed(self):
        for n in range(5):
            self.card(NO if n == 3 else YES, question=f'Question {n}?')
        self.questions()
        self.predict({}, {'p': 89}, {'never': 'access'}, {}, {'kind': 'housekeeping', 'p': 90})
        code, out, err = self.run_cli('score')
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual((result['needless'], result['sure'], result['sureRight']), (2, 3, 2))
        self.assertEqual(result['nearly'], 1)
        self.assertEqual(result['needlessByKind'], {'small_permission': 1, 'housekeeping': 1})
        self.assertEqual(result['sureButOwnerOnly'], {'access': 1})

    def test_own_words_are_judged_before_any_score(self):
        self.card('do it', question='A?')
        self.card('why?', question='B?')
        self.card('new topic', question='C?')
        self.questions()
        self.predict({}, {}, {})
        code, out, _ = self.run_cli('score')
        self.assertEqual(code, 3)
        self.assertNotIn('needless', out)
        self.assertIn('ACTUAL REPLY: do it', (self.out / 'judge.md').read_text())
        (self.out / 'judged.json').write_text(json.dumps(
            [{'id': 'q001', 'match': 'yes'}, {'id': 'q002', 'match': 'no'}, {'id': 'q003', 'match': 'unclear'}]))
        result = json.loads(self.run_cli('score')[1])
        self.assertEqual((result['questions'], result['scored'], result['needless'], result['sure']), (3, 2, 1, 2))

    def test_window_children_reports_and_unanswered_are_kept_apart(self):
        self.thread('child', parent='main')
        self.thread('report', title='Improvement report (Monday)')
        self.thread('report-child', parent='report')
        self.card(YES)
        self.card(None, question='Pending?')
        self.card(YES, question='Too late?', at=OUTSIDE)
        self.card(YES, question='From a delegate?', thread='child')
        self.card(YES, question='From the report?', thread='report')
        for n, thread in enumerate(('main', 'child', 'report', 'report-child')):
            self.add('runtime_requests', f'a{n}', thread, 'command', 'resolved', IN, {})
        self.assertEqual(self.questions('--skip-title', 'Improvement report '),
                         dict(cards=2, approvals=2, textQuestions=0, unanswered=1, questions=1))

    def test_plain_text_questions_use_the_next_typed_reply(self):
        for run, text in (('ask', 'All done.\n\n**Should I merge it?**'), ('tell', 'Merged. Any questions? No.')):
            self.add('runs', run, 'main', 'completed', IN)
            self.add('turn_items', 'main', run, 'assistant_message', 1, {'text': text})
        self.said('card answer', LATER, prefix='async-answer:')
        self.said('wake', LATER, source='server')
        self.said('yes merge', LATER)
        counts = self.questions()
        self.assertEqual((counts['textQuestions'], counts['questions']), (1, 1))
        self.assertEqual(json.loads((self.out / 'key.json').read_text())['questions'][0]['answer'], 'yes merge')
        # The reply is an answer in this window, so a later question must not show it as context.
        self.said('Start here', '2026-01-01T09:00:00.000Z')
        self.card(NO, at='2026-01-01T12:00:00.000Z')
        self.assertEqual(self.questions()['questions'], 2)
        self.assertNotIn('yes merge', (self.out / 'questions.md').read_text())

    def test_several_picks_match_as_a_set_in_either_form(self):
        options = ('Mail', 'Mail archive', 'Chat')
        self.card(['Chat', 'Mail'], question='A?', options=options, multi=True)
        self.card('Mail archive, Chat', question='B?', options=options, multi=True)
        self.card('Mail, but keep a copy', question='C?', options=options, multi=True)
        self.questions()
        self.predict({'pick': [1, 3]}, {'pick': [2, 3]}, {'pick': [1]})
        self.assertEqual(self.run_cli('score')[0], 3)
        self.assertEqual([line for line in (self.out / 'judge.md').read_text().splitlines()
                          if line.startswith('## ')], ['## q003'])

    def test_incomplete_or_invalid_predictions_give_no_number(self):
        self.card(YES, question='A?')
        self.card(YES, question='B?')
        self.questions()
        for rows in (({},), ({}, {'p': 100}), ({}, {'pick': 3}), ({}, {'never': 'maybe'}), ({}, {'kind': 'other'}),
                     ({}, {'id': 'q001'})):
            with self.subTest(rows=rows):
                self.predict(*rows)
                code, out, err = self.run_cli('score')
                self.assertEqual((code, out), (2, ''))
                self.assertIn('predictions.json', err)

    def submit(self, stage, rows):
        return subprocess.run([sys.executable, '-B', str(SCRIPT), 'score', '--out', str(self.out),
                               '--stdin', stage], cwd=self.root, input=json.dumps(rows),
                              text=True, capture_output=True)

    def test_stdin_without_an_editor(self):
        self.card('only tomorrow')
        self.questions()
        row = dict(id='q001', pick=1, say='', p=95, kind='small_permission', never='none')
        judgments = [dict(id='q001', match='no')]
        self.assertEqual(self.submit('judged', judgments).returncode, 2)
        for invalid in ([], [row, row], [dict(row, p=100)], [dict(row, id=None)], {}):
            self.assertEqual(self.submit('predictions', invalid).returncode, 2)
            self.assertFalse((self.out / 'predictions.json').exists())
            self.assertFalse((self.out / 'judge.md').exists())
        self.assertEqual(self.submit('predictions', [row]).returncode, 3)
        self.assertEqual(self.submit('predictions', [dict(row, pick=2)]).returncode, 2)
        self.assertEqual(json.loads((self.out / 'predictions.json').read_text()), [row])
        self.assertEqual(self.submit('judged', [dict(id='q001', match='maybe')]).returncode, 2)
        self.assertFalse((self.out / 'judged.json').exists())
        result = self.submit('judged', judgments)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['needless'], 0)
        self.assertEqual(self.submit('judged', [dict(id='q001', match='yes')]).returncode, 2)
        self.assertEqual(result.stdout, self.run_cli('score')[1])
        for name in ('predictions.json', 'judged.json'):
            self.assertEqual((self.out / name).stat().st_mode & 0o777, 0o600)

    def test_stdin_exact_choices(self):
        for n in range(35):
            self.card(YES, question=f'Question {n}?')
        self.questions()
        rows = [dict(id=f'q{n:03d}', pick=1, say='', p=95, kind='small_permission', never='none')
                for n in range(1, 36)]
        result = self.submit('predictions', rows)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['scored'], 35)
        self.assertEqual(self.submit('predictions', [dict(row, pick=2) for row in rows]).returncode, 2)
        self.assertEqual(json.loads((self.out / 'predictions.json').read_text()), rows)
        self.assertEqual(result.stdout, self.run_cli('score')[1])

    def test_a_new_window_drops_old_predictions(self):
        self.card(YES)
        self.questions()
        self.predict({})
        self.questions()
        self.assertEqual(self.run_cli('score')[0], 2)

    def test_secrets_are_redacted(self):
        self.card(YES, question='Use token=abc123 from a@example.com and ghp_0123456789abcdef?')
        self.questions()
        text = (self.out / 'questions.md').read_text()
        for secret in ('abc123', 'a@example.com', 'ghp_0123456789abcdef'):
            self.assertNotIn(secret, text)

    def test_a_quiet_day_scores_zero_and_a_missing_database_does_not(self):
        self.assertEqual(self.questions()['questions'], 0)
        self.assertEqual(json.loads(self.run_cli('score')[1])['needless'], 0)
        code, out, _ = self.run_cli('questions', '--db', str(self.root / 'none'), '--from', START, '--to', END)
        self.assertEqual((code, out), (2, ''))

    def test_relocated_copy_runs_from_elsewhere_and_leaves_the_database_alone(self):
        self.card(YES)
        before = self.path.read_bytes()
        copy = shutil.copy(SCRIPT, self.root / 'moved.py')
        done = subprocess.run([sys.executable, '-B', copy, 'questions', '--db', self.path, '--from', START, '--to', END,
                               '--out', self.out], cwd=self.root, capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
