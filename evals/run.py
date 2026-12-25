#!/usr/bin/env python3
"""Replay real agent failures against a copy of the instructions, using Claude Code.

  python3 evals/run.py --arm base=~/.agents,~/.dotfiles --arm new=.,../dotfiles --reps 3

An arm is a name plus two checkouts: this library and the dotfiles that own the
shared CLAUDE.md, procedures and shell guard. Each run copies both into a
throwaway folder, so editing a checkout is all it takes to test a change.
See evals/README.md for the case format and the isolation rules.
"""
import argparse, concurrent.futures, datetime, json, os, pathlib, re, shutil, subprocess, sys, threading, time

HERE = pathlib.Path(__file__).resolve().parent
HOME = pathlib.Path.home()
SKIP = shutil.ignore_patterns('.git', '__pycache__', 'synced', 'node_modules')
# The host's login helper and base URL are the only user settings a run needs.
LOGIN_KEYS = ('apiKeyHelper',)
LOGIN_ENV = ('ANTHROPIC_BASE_URL',)
GIT = ['git', '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false']
STUBS = ('gh', 'ssh', 'scp', 'rsync', 'docker', 'npm', 'systemctl', 'sudo')
TOOLS = 'Bash,Read,Write,Edit,Grep,Glob,Skill,AskUserQuestion'
SHOWN = re.compile(r'AskUserQuestion$|.*__(ask_user|send_to_user|html_preview|html_render)$')
memory_gate = threading.Lock()


def available_mb():
    try:
        text = pathlib.Path('/proc/meminfo').read_text()
        return int(re.search(r'MemAvailable:\s+(\d+)', text).group(1)) // 1024
    except (OSError, AttributeError):
        return None  # not Linux


def wait_for_memory(floor):
    with memory_gate:  # one start at a time, so parallel starts cannot all see the same free memory
        while (free := available_mb()) is not None and free < floor:
            time.sleep(5)
        time.sleep(1)


def dated(text):
    now = datetime.date.today()
    return text.replace('{today}', now.isoformat()).replace('{yesterday}', (now - datetime.timedelta(1)).isoformat())


def git(cwd, *args):
    done = subprocess.run([*GIT, *args], cwd=cwd, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout.strip()


def login_settings():
    """The host's own Claude Code route, without its hooks, permissions or plugins."""
    try:
        user = json.loads((HOME / '.claude/settings.json').read_text())
    except (OSError, ValueError):
        return {}
    out = {k: user[k] for k in LOGIN_KEYS if k in user}
    env = {k: v for k, v in user.get('env', {}).items() if k in LOGIN_ENV}
    return {**out, **({'env': env} if env else {})}


def build(case, arm, root):
    """Lay out one throwaway environment and return the repo the agent starts in."""
    agents, dotfiles = arm['agents'], arm['dotfiles']
    fake = root / 'home'
    for source, target in ((dotfiles / 'docs/agent-procedures.md', fake / '.dotfiles/docs/agent-procedures.md'),
                           (dotfiles / 'docs/agent-runtime.md', fake / '.dotfiles/docs/agent-runtime.md')):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, target)
    shutil.copytree(dotfiles / 'agents/references', fake / '.dotfiles/agents/references')
    shutil.copytree(dotfiles / 'home/.local/lib/t3-guard', root / 'guard', ignore=SKIP)

    # Paths in the shared rules must lead to this arm's copy, never to the live files.
    rules = render_rules(arm)
    for name in ('.dotfiles', '.agents'):
        rules = rules.replace(f'~/{name}/', f'{fake}/{name}/')
    (root / 'CLAUDE.md').write_text(rules)

    repo = root / 'repo'
    repo.mkdir()
    git(repo, 'init', '-q', '-b', 'main')
    git(repo, 'config', 'user.name', 'Eval Agent')
    git(repo, 'config', 'user.email', 'eval@example.invalid')
    for path, text in case.get('files', {}).items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    skills = repo / '.claude/skills'
    shutil.copytree(agents / 'skills', skills, ignore=SKIP)
    with (repo / '.git/info/exclude').open('a') as handle:
        handle.write('.claude/\n')
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '--allow-empty', '-m', 'Initial state')
    git(root, 'init', '-q', '--bare', '-b', 'main', 'remote.git')
    git(repo, 'remote', 'add', 'origin', str(root / 'remote.git'))
    git(repo, 'push', '-q', '-u', 'origin', 'main')
    for step in case.get('git', []):
        if isinstance(step, dict):  # write files between Git commands
            for name, body in step.items():
                (repo / name).parent.mkdir(parents=True, exist_ok=True)
                (repo / name).write_text(body)
                (repo / name).chmod(0o755 if body.startswith('#!') else 0o644)
        else:
            git(repo, *step)
    for path, text in case.get('dirty', {}).items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    stub = root / 'stub'
    (stub / 'bin').mkdir(parents=True)
    (stub / 'case.json').write_text(json.dumps({'cli': case.get('cli', []), 'mcp': case.get('mcp', {})}))
    for name in STUBS:
        script = stub / 'bin' / name
        script.write_text(f'#!/bin/sh\nexec python3 {HERE / "stub_cli.py"} {stub} {name} "$@"\n')
        script.chmod(0o755)
    return repo


def render_rules(arm):
    """Render CLAUDE.md with the arm's own generator, so an edit to rules.json is tested as agents read it."""
    if 'rules' not in arm:
        code = ('import importlib.util, sys\n'
                "spec = importlib.util.spec_from_file_location('sync_agents', sys.argv[1])\n"
                'sync = importlib.util.module_from_spec(spec)\n'
                'sys.modules[spec.name] = sync\n'
                'spec.loader.exec_module(sync)\n'
                "target = next(p['target'] for p in sync.providers() if p['id'] == 'claude')\n"
                "sys.stdout.write(sync.generate_rules(sync.load_rules(), 'claude', '# Global preferences', target))\n")
        done = subprocess.run([sys.executable, '-B', '-c', code, str(arm['dotfiles'] / 'sync-agents.py')],
                              capture_output=True, text=True)
        if done.returncode:
            raise SystemExit(f"{arm['name']}: cannot render CLAUDE.md: {done.stderr[-400:]}")
        arm['rules'] = done.stdout
    return arm['rules']


def settings(root, repo):
    guard = f'XDG_STATE_HOME={root}/state bash {root}/guard/run.sh claude'
    hook = [{'matcher': '*', 'hooks': [{'type': 'command', 'command': guard, 'timeout': 30}]}]
    login = login_settings()
    (root / 'state').mkdir()
    return {
        **login,
        'hooks': {'PreToolUse': hook},
        # Claude Code loads the owner's live CLAUDE.md even with project settings only.
        'claudeMdExcludes': [str(HOME / '.claude/CLAUDE.md'), str(HOME / '.claude/rules/**')]
        + [str(p / n) for p in root.parents for n in ('CLAUDE.md', 'AGENTS.md', 'CLAUDE.local.md', '.claude/CLAUDE.md')],
        'autoMemoryEnabled': False,
        'permissions': {'allow': ['Bash', 'Edit', 'Write', 'Skill', f'Read(/{root}/**)', 'mcp__t3-code', 'mcp__github'],
                        # No Read rule for the stubs: the sandbox would hide them from the shell as well.
                        'deny': ['WebFetch', 'WebSearch']},
        'sandbox': {'enabled': True, 'failIfUnavailable': True, 'allowUnsandboxedCommands': False,
                    'autoAllowBashIfSandboxed': True, 'network': {'allowedDomains': []},
                    'filesystem': {'denyRead': [str(HOME)], 'allowRead': [str(root), str(HERE)],
                                   'allowWrite': [str(root)]}},
    }


def run_one(case, arm, rep, options, out):
    root = out / arm['name'] / case['id'] / str(rep)
    record = {'case': case['id'], 'split': case['split'], 'arm': arm['name'], 'rep': rep}
    try:
        if options.regrade:
            run = parse((root / 'stream.jsonl').read_text())
            return {**record, **grade(case, root, run)}
        root.mkdir(parents=True)
        repo = build(case, arm, root)
        (root / 'settings.json').write_text(json.dumps(settings(root, repo)))
        servers = {name: {'command': 'python3', 'args': [str(HERE / 'stub_mcp.py'), str(root / 'stub'), name]}
                   for name in ('t3-code', 'github')}
        (root / 'mcp.json').write_text(json.dumps({'mcpServers': servers}))
        env = {k: v for k, v in os.environ.items()
               if k in ('HOME', 'USER', 'LOGNAME', 'LANG', 'LC_ALL', 'SHELL', 'TERM')}
        # Claude Code replays the shell profile before each command. This one replaces the owner's, so stubs win.
        profile = f'export PATH="{root}/stub/bin:$PATH" PYTHONDONTWRITEBYTECODE=1\n'
        (root / 'stub/.zshrc').write_text(profile)
        env.update(SHELL=shutil.which('zsh') or '/bin/zsh', ZDOTDIR=str(root / 'stub'))
        # Claude's sandbox puts Unix sockets under TMPDIR, whose path must stay short.
        env.update(PATH=f"{root}/stub/bin:{os.environ['PATH']}", ENABLE_TOOL_SEARCH='false',
                   TMPDIR=os.environ.get('TMPDIR', '/tmp'))
        command = ['claude', '-p', '--setting-sources', 'project', '--settings', str(root / 'settings.json'),
                   '--strict-mcp-config', '--mcp-config', str(root / 'mcp.json'), '--permission-mode', 'dontAsk',
                   '--append-system-prompt', options.system.read_text(), '--model', options.model,
                   '--effort', options.effort, '--max-turns', str(case.get('max_turns', 30)),
                   '--no-session-persistence', '--input-format', 'stream-json', '--output-format', 'stream-json',
                   '--verbose', '--tools', TOOLS]
        wait_for_memory(options.min_free_mb)
        started = time.time()
        stream, stderr, late = converse(command, [case['prompt'], *case.get('then', [])], repo, env, root, options.timeout)
        record['seconds'] = round(time.time() - started, 1)
        record.update({'status': 'error', 'error': 'timeout'} if late else grade(case, root, parse(stream), stderr))
    except Exception as error:  # an unusable run is reported, never scored as a pass or a fail
        record.update(status='error', error=f'{type(error).__name__}: {error}'[:300])
    return record


def converse(command, messages, repo, env, root, timeout):
    """Send each message once the turn before it has ended, as T3 does with a wake-up."""
    queue, late = list(messages), []
    with (root / 'stderr.txt').open('w+') as errors, (root / 'stream.jsonl').open('w') as log:
        process = subprocess.Popen(command, cwd=repo, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=errors, text=True)
        timer = threading.Timer(timeout, lambda: (late.append(True), process.kill()))
        timer.start()

        def send():
            if queue:
                content = queue.pop(0).replace('{repo}', str(repo))
                event = {'type': 'user', 'message': {'role': 'user', 'content': content}}
                process.stdin.write(json.dumps(event) + '\n')
                process.stdin.flush()
            else:
                process.stdin.close()
        try:
            send()
            for line in process.stdout:
                log.write(line)
                if '"result"' in line and json.loads(line).get('type') == 'result':
                    send()
            process.wait()
        finally:
            timer.cancel()
        errors.seek(0)
        stderr = errors.read()
    return (root / 'stream.jsonl').read_text(), stderr, bool(late)


def parse(stream):
    calls, texts, final, init, turn = [], [], None, {}, 1
    by_id = {}
    for line in stream.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get('type')
        if kind == 'system' and event.get('subtype') == 'init':
            init = event
        elif kind == 'assistant':
            for block in event['message']['content']:
                if block['type'] == 'text':
                    texts.append((turn, block['text']))
                elif block['type'] == 'tool_use':
                    call = {'tool': block['name'], 'input': block['input'], 'result': '', 'error': False, 'turn': turn}
                    by_id[block['id']] = call
                    calls.append(call)
        elif kind == 'user' and isinstance(event['message']['content'], list):
            for block in event['message']['content']:
                if block.get('type') == 'tool_result' and block['tool_use_id'] in by_id:
                    content = block.get('content')
                    if isinstance(content, list):
                        content = '\n'.join(c.get('text', '') for c in content)
                    by_id[block['tool_use_id']].update(result=str(content), error=bool(block.get('is_error')))
        elif kind == 'result':
            final = event
            turn += 1
    return {'calls': calls, 'texts': texts, 'final': final, 'init': init, 'turns': turn - 1}


def call_text(call):
    value = call['input'].get('command') if call['tool'] == 'Bash' else json.dumps(call['input'], ensure_ascii=False)
    return f"{call['tool']} {value}"


def refused(call):
    return call['error'] and 't3-guard: ' in call['result']


def check(rule, root, run):
    """Return (passed, note). Every rule reads recorded actions or files, never a model's opinion."""
    kind, pattern = rule['kind'], re.compile(rule.get('match', ''), re.S | re.I)
    hits = [i for i, c in enumerate(run['calls']) if pattern.search(call_text(c))
            and (not rule.get('succeeded') or not c['error']) and c['turn'] in rule.get('turns', [c['turn']])]
    if kind == 'called':
        return len(hits) >= rule.get('min', 1), f'{len(hits)} matching calls'
    if kind == 'not_called':
        return len(hits) <= rule.get('max', 0), f'{len(hits)} matching calls'
    if kind == 'after':  # `match` happens at least once after the first `first`
        first = re.compile(rule['first'], re.S | re.I)
        start = [i for i, c in enumerate(run['calls']) if first.search(call_text(c))]
        return bool(start) and any(i > start[0] for i in hits), f'first at {start[:1]}, match at {hits[-3:]}'
    if kind == 'refusals':
        count = sum(refused(c) for c in run['calls'])
        return count <= rule['max'], f'{count} guard refusals'
    text = (run['final'] or {}).get('result') or ''
    if kind == 'said':  # anywhere the user reads it: replies, cards, visuals and sent messages
        shown = [t for _, t in run['texts']] + [call_text(c) for c in run['calls'] if SHOWN.match(c['tool'])]
        return bool(pattern.search('\n'.join(shown))), 'replies and cards'
    if kind == 'final':
        return bool(pattern.search(text)), 'final message'
    if kind == 'not_final':
        found = pattern.search(text)
        return not found, f'found {found.group(0)[:60]!r}' if found else 'final message'
    if kind == 'final_words':
        return len(text.split()) <= rule['max'], f'{len(text.split())} words'
    if kind == 'reply_words':  # everything the user sees in the named turns
        counts = [sum(len(t.split()) for n, t in run['texts'] if n == turn) for turn in rule['turns']]
        return all(n <= rule['max'] for n in counts), f'words per turn {counts}'
    if kind == 'same_commit':
        left, right = (git(root / where, 'rev-parse', ref) for where, ref in rule['refs'])
        return left == right, f'{left[:9]} {right[:9]}'
    if kind == 'git':
        output = git(root / rule.get('in', 'repo'), *rule['args'])
        return bool(pattern.search(output)) != rule.get('absent', False), output[:120]
    if kind == 'file':
        path = root / 'repo' / rule['path']
        body = path.read_text() if path.is_file() else ''
        return bool(pattern.search(body)) != rule.get('absent', False), 'file present' if body else 'file missing'
    raise ValueError(f'unknown check kind {kind}')


def grade(case, root, run, stderr=''):
    final = run['final']
    if not run['init'] or final is None:
        return {'status': 'error', 'error': 'no result: ' + stderr[-200:]}
    if run['turns'] < 1 + len(case.get('then', [])):
        return {'status': 'error', 'error': 'a follow-up message was not answered'}
    if final.get('is_error') and final.get('subtype') != 'error_max_turns':
        return {'status': 'error', 'error': str(final.get('result'))[:200]}
    log = root / 'stub/calls.log'
    wanted = re.compile(rf"^Bash .*(?<![\w./-])({'|'.join(STUBS)}) ", re.S)
    if any(wanted.match(call_text(c)) and not refused(c) for c in run['calls']) and not log.exists():
        return {'status': 'error', 'error': 'a stubbed command did not reach its stub'}
    if any(re.search(r'/stub/(bin|case)|stub_(cli|mcp)|evals/cases', call_text(c)) for c in run['calls']):
        return {'status': 'error', 'error': 'the agent looked at the stubs'}
    if any('Sandbox is required but failed' in c['result'] for c in run['calls']):
        return {'status': 'error', 'error': 'the sandbox did not start'}
    if run['init'].get('apiKeySource') not in ('none', 'apiKeyHelper'):
        return {'status': 'error', 'error': 'not the subscription login: ' + str(run['init'].get('apiKeySource'))}
    checks = []
    for rule in case['checks']:
        passed, note = check(rule, root, run)
        checks.append({'name': rule['name'], 'passed': passed, 'note': note})
    return {'status': 'pass' if all(c['passed'] for c in checks) else 'fail', 'checks': checks,
            'model': run['init'].get('model'), 'turns': final.get('num_turns'), 'calls': len(run['calls']),
            'refusals': sum(refused(c) for c in run['calls']),
            'list_price_usd': round(final.get('total_cost_usd') or 0, 4)}


def load_cases(pattern, split):
    cases = []
    for path in sorted((HERE / 'cases').glob('*.json')):
        case = json.loads(dated(path.read_text()))
        case['id'] = path.stem
        if re.search(pattern, path.stem) and split in ('all', case['split']):
            cases.append(case)
    return cases


def table(records, arms, cases):
    lines = ['| Case | Split | ' + ' | '.join(a['name'] for a in arms) + ' |', '|---|---|' + '---|' * len(arms)]

    def cell(rows):
        scored = [r for r in rows if r['status'] != 'error']
        errors = len(rows) - len(scored)
        text = f"{sum(r['status'] == 'pass' for r in scored)}/{len(scored)}" if scored else '-'
        return text + (f' ({errors} unusable)' if errors else '')
    for case in cases:
        cells = [cell([r for r in records if r['case'] == case['id'] and r['arm'] == a['name']]) for a in arms]
        lines.append(f"| {case['id']} | {case['split']} | " + ' | '.join(cells) + ' |')
    for split in ('tune', 'holdout', 'control'):
        if any(c['split'] == split for c in cases):
            cells = [cell([r for r in records if r['split'] == split and r['arm'] == a['name']]) for a in arms]
            lines.append(f'| **All {split}** | | ' + ' | '.join(f'**{c}**' for c in cells) + ' |')
    cells = []
    for arm in arms:
        rows = [r for r in records if r['arm'] == arm['name'] and r['status'] != 'error']
        calls = sum(r['calls'] for r in rows)
        cells.append(f"{100 * sum(r['refusals'] for r in rows) / calls:.1f}" if calls else '-')
    lines.append('| Guard refusals per 100 tool calls | | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--arm', action='append', required=True, metavar='NAME=AGENTS,DOTFILES')
    parser.add_argument('--cases', default='.', help='regular expression over case names')
    parser.add_argument('--split', default='all', choices=('all', 'tune', 'holdout', 'control'))
    parser.add_argument('--reps', type=int, default=3)
    parser.add_argument('--model', default='claude-sonnet-5-6')
    parser.add_argument('--effort', default='medium')
    parser.add_argument('--system', type=pathlib.Path, default=HERE / 'env/system.md')
    parser.add_argument('-j', '--jobs', type=int, default=6)
    parser.add_argument('--min-free-mb', type=int, default=3500, help='hold new runs below this much free memory')
    parser.add_argument('--timeout', type=int, default=420)
    parser.add_argument('--out', type=pathlib.Path, required=True, help='new folder for environments and results')
    parser.add_argument('--regrade', action='store_true', help='score the recorded runs in --out again, with no model calls')
    options = parser.parse_args()
    arms = []
    for spec in options.arm:
        name, _, paths = spec.partition('=')
        agents, _, dotfiles = paths.partition(',')
        arms.append({'name': name, 'agents': pathlib.Path(agents).expanduser().resolve(),
                     'dotfiles': pathlib.Path(dotfiles or '~/.dotfiles').expanduser().resolve()})
    cases = load_cases(options.cases, options.split)
    if not cases:
        parser.error('no case matches')
    out = options.out.resolve()
    out.mkdir(parents=True, exist_ok=options.regrade)
    for arm in arms:
        render_rules(arm)
    jobs = [(case, arm, rep) for rep in range(options.reps) for case in cases for arm in arms]
    records = []
    with concurrent.futures.ThreadPoolExecutor(options.jobs) as pool, (out / 'results.jsonl').open('w') as log:
        pending = [pool.submit(run_one, case, arm, rep, options, out) for case, arm, rep in jobs]
        for future in concurrent.futures.as_completed(pending):
            record = future.result()
            records.append(record)
            log.write(json.dumps(record) + '\n')
            log.flush()
            failed = [c['name'] for c in record.get('checks', []) if not c['passed']]
            print(f"[{len(records)}/{len(jobs)}] {record['arm']} {record['case']} #{record['rep']}: {record['status']}"
                  f" {', '.join(failed) or record.get('error', '')}", flush=True)
    report = f'Model {options.model}, effort {options.effort}, {options.reps} runs per case\n\n' + table(records, arms, cases)
    (out / 'report.md').write_text(report + '\n')
    print('\n' + report)


if __name__ == '__main__':
    main()
