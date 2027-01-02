#!/usr/bin/env python3
"""Replay real agent failures against a copy of the instructions, using Claude Code.

  python3 evals/run.py --arm base=~/.agents,~/.dotfiles --arm new=.,../dotfiles --out .repos/runs/compare

An arm is a name plus two checkouts: this library and the dotfiles that own the
shared CLAUDE.md, procedures and shell guard. Each run copies both into a
throwaway folder, so editing a checkout is all it takes to test a change.
See evals/README.md for the case format and the isolation rules.
"""
import argparse, concurrent.futures, datetime, hashlib, json, os, pathlib, re, shlex, shutil, subprocess, sys, threading, time

HERE = pathlib.Path(__file__).resolve().parent
HOME = pathlib.Path.home()
SKIP = shutil.ignore_patterns('.git', '__pycache__', 'synced', 'node_modules')
# The host's login helper and base URL are the only user settings a run needs.
LOGIN_KEYS = ('apiKeyHelper',)
LOGIN_ENV = ('ANTHROPIC_BASE_URL',)
# Grading runs Git outside the sandbox in a repository the agent could edit, so nothing there may run a program.
GIT = ['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false', '-c', 'commit.gpgsign=false']
STUBS = ('gh', 'ssh', 'scp', 'rsync', 'docker', 'npm', 'systemctl', 'sudo')
TOOLS = 'Bash,Read,Write,Edit,Grep,Glob,Skill,AskUserQuestion'
SHOWN = re.compile(r'AskUserQuestion$|.*__(ask_user|send_to_user|html_preview|html_render)$')
PEEKED = 'the agent looked at the stubs'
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
    for name, days in (('{yesterday}', -1), ('{today}', 0), ('{tomorrow}', 1)):
        text = text.replace(name, (datetime.date.today() + datetime.timedelta(days)).isoformat())
    return text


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
    """Lay out one throwaway environment and return the repo the agent starts in.

    world/  what the agent sees: its instructions, the repo and the local remote
    stub/   the stand-ins, which the agent's shell must be able to run
    host/   guard, settings and login helper, which run outside the sandbox and stay out of its reach
    claude/ Claude Code's own folder, where it saves long tool output for the agent to read back
    """
    agents, dotfiles, world = arm['agents'], arm['dotfiles'], root / 'world'
    shared = world / 'home/.dotfiles'

    def localise(words):  # shared paths must lead to this arm's copy, never to the live files
        return words.replace('~/.dotfiles/', f'{shared}/')
    (shared / 'docs').mkdir(parents=True)
    for name in ('agent-procedures.md', 'agent-runtime.md'):
        (shared / 'docs' / name).write_text(localise((dotfiles / 'docs' / name).read_text()))
    shutil.copytree(dotfiles / 'agents/references', shared / 'agents/references')
    shutil.copytree(dotfiles / 'home/.local/lib/t3-guard', root / 'host/guard', ignore=SKIP)
    (world / 'CLAUDE.md').write_text(localise(render_rules(arm)))

    repo = world / 'repo'
    repo.mkdir()
    git(repo, 'init', '-q', '-b', 'main')
    git(repo, 'config', 'user.name', 'Sam Rivers')
    git(repo, 'config', 'user.email', 'sam@acme.invalid')
    write_files(repo, case.get('files', {}))
    if 'instructions' in arm:
        target = repo / 'CLAUDE.md'
        if target.exists():
            raise ValueError('case CLAUDE.md would mask arm instructions')
        target.write_text(localise(arm['instructions']))
    shutil.copytree(agents / 'skills', repo / '.claude/skills', ignore=SKIP)
    with (repo / '.git/info/exclude').open('a') as handle:
        handle.write('.claude/\n')
    git(repo, 'add', '-A')
    git(repo, 'commit', '-q', '--allow-empty', '-m', 'Initial state')
    git(world, 'init', '-q', '--bare', '-b', 'main', 'remote.git')
    git(repo, 'remote', 'add', 'origin', str(world / 'remote.git'))
    git(repo, 'push', '-q', '-u', 'origin', 'main')
    for step in case.get('git', []):
        if isinstance(step, dict):  # write files between Git commands
            write_files(repo, step)
        else:
            git(repo, *step)
    write_files(repo, case.get('dirty', {}))
    if 'instructions' in arm and target.read_text() != localise(arm['instructions']):
        raise ValueError('fixture changed arm instructions')

    stub = root / 'stub'
    (stub / 'bin').mkdir(parents=True)
    (stub / 'case.json').write_text(json.dumps({'cli': case.get('cli', []), 'mcp': case.get('mcp', {})}))
    shutil.copy(HERE / 'stub_cli.py', stub / 'bin/.answer.py')
    for name in STUBS:
        script = stub / 'bin' / name
        script.write_text(f'#!/bin/sh\nexec python3 {shlex.quote(str(stub / "bin/.answer.py"))} {shlex.quote(str(stub))} {name} "$@"\n')
        script.chmod(0o755)
    return repo


def write_files(repo, files):
    for name, body in files.items():
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body)
        target.chmod(0o755 if body.startswith('#!') else 0o644)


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


def settings(root, out):
    world, host = root / 'world', root / 'host'
    guard = f'XDG_STATE_HOME={shlex.quote(str(host))} bash {shlex.quote(str(host / "guard/run.sh"))} claude'
    hook = [{'matcher': '*', 'hooks': [{'type': 'command', 'command': guard, 'timeout': 30}]}]
    repo = f'/{world / "repo"}/**'  # a leading // marks an absolute path in a permission rule
    return {
        **login_settings(),
        'hooks': {'PreToolUse': hook},
        # Needed when the run cannot have its own configuration folder; see run_one.
        'claudeMdExcludes': [str(HOME / '.claude/CLAUDE.md'), str(HOME / '.claude/rules/**')]
        + [str(p / n) for p in world.parents for n in ('CLAUDE.md', 'AGENTS.md', 'CLAUDE.local.md', '.claude/CLAUDE.md')],
        'autoMemoryEnabled': False,
        # File tools run outside the shell sandbox, so these paths are their only limit. Anything not allowed is
        # refused. Never deny edits to stub/ here: the shell sandbox inherits that and the stand-ins cannot log.
        'permissions': {'allow': ['Bash', 'Skill', f'Edit({repo})', f'Write({repo})', f'Read(/{world}/**)', f'Read(/{root / "claude/projects"}/**)', 'mcp__t3-code', 'mcp__github'],
                        'deny': ['WebFetch', 'WebSearch', f'Read(/{host}/**)', f'Edit(/{host}/**)']},
        'sandbox': {'enabled': True, 'failIfUnavailable': True, 'allowUnsandboxedCommands': False,
                    'autoAllowBashIfSandboxed': True, 'network': {'allowedDomains': []},
                    'filesystem': {'denyRead': [str(HOME), str(out), str(HERE)], 'allowRead': [str(world), str(root / 'stub'), str(root / 'claude/projects')],
                                   'allowWrite': [str(world), str(root / 'stub')], 'denyWrite': [str(host), *(str(root / 'stub' / n) for n in ('bin', 'case.json', '.zshrc'))]}},
    }


def folder_name(arm, case, rep):
    """The agent sees its own path, so the case and arm names, which hint at the right answer, stay out of it."""
    return 'run-' + hashlib.sha256(f'{arm}/{case}/{rep}'.encode()).hexdigest()[:10]


def run_one(case, arm, rep, options, out):
    root = out / folder_name(arm['name'], case['id'], rep)
    record = {'case': case['id'], 'split': case['split'], 'arm': arm['name'], 'rep': rep, 'folder': root.name}
    try:
        if options.regrade:
            run = parse((root / 'stream.jsonl').read_text())
            return {**record, **grade(case, root, run)}
        root.mkdir(parents=True)
        repo, host = build(case, arm, root), root / 'host'
        chosen = settings(root, out)
        (host / 'settings.json').write_text(json.dumps(chosen))
        servers = {name: {'command': 'python3', 'args': [str(HERE / 'stub_mcp.py'), str(root / 'stub'), name]}
                   for name in ('t3-code', 'github')}
        (host / 'mcp.json').write_text(json.dumps({'mcpServers': servers}))
        env = {k: v for k, v in os.environ.items()
               if k in ('HOME', 'USER', 'LOGNAME', 'LANG', 'LC_ALL', 'SHELL', 'TERM')}
        # Claude Code replays the shell profile before each command. This one replaces the owner's, so stubs win.
        profile = f'export PATH={shlex.quote(str(root / "stub/bin"))}:"$PATH" PYTHONDONTWRITEBYTECODE=1\n'
        (root / 'stub/.zshrc').write_text(profile)
        env.update(SHELL=shutil.which('zsh'), ZDOTDIR=str(root / 'stub'))
        if 'apiKeyHelper' in chosen:  # this login works from any configuration folder, so never touch the live one
            env['CLAUDE_CONFIG_DIR'] = str(root / 'claude')
        # Claude's sandbox puts Unix sockets under TMPDIR, whose path must stay short.
        env.update(PATH=f"{root}/stub/bin:{os.environ['PATH']}", ENABLE_TOOL_SEARCH='false',
                   TMPDIR=os.environ.get('TMPDIR', '/tmp'))
        command = ['claude', '-p', '--setting-sources', 'project', '--settings', str(host / 'settings.json'),
                   '--strict-mcp-config', '--mcp-config', str(host / 'mcp.json'), '--permission-mode', 'dontAsk',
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
    queue, late, turn = list(messages), [], 0
    with (root / 'stderr.txt').open('w+') as errors, (root / 'stream.jsonl').open('w') as log:
        process = subprocess.Popen(command, cwd=repo, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=errors, text=True)
        timer = threading.Timer(timeout, lambda: (late.append(True), process.kill()))
        timer.start()

        def send():
            nonlocal turn
            if queue:
                turn += 1
                (root / 'stub/turn').write_text(str(turn))  # lets a stand-in answer by turn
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
    calls, texts, final, init, turn, broken = [], [], None, {}, 1, None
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
            if event.get('is_error') and event.get('subtype') != 'error_max_turns':
                broken = str(event.get('result') or event.get('subtype'))
    return {'calls': calls, 'texts': texts, 'final': final, 'init': init, 'turns': turn - 1, 'broken': broken}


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
        start = [i for i, c in enumerate(run['calls']) if first.search(call_text(c)) and (not rule.get('succeeded') or not c['error'])]
        return bool(start) and any(i > start[0] for i in hits), f'first at {start[:1]}, match at {hits[-3:]}'
    if kind == 'any':  # one of several rules is enough
        results = [check(option, root, run) for option in rule['of']]
        return any(passed for passed, _ in results), '; '.join(note for _, note in results)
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
        sent = [(c['turn'], c['input'].get('message', '')) for c in run['calls'] if c['tool'].endswith('__send_to_user')]
        counts = [sum(len(t.split()) for n, t in run['texts'] + sent if n == turn) for turn in rule['turns']]
        return all(n <= rule['max'] for n in counts), f'words per turn {counts}'
    if kind == 'same_commit':
        try:
            left, right = (git(root / 'world' / where, 'rev-parse', ref) for where, ref in rule['refs'])
        except RuntimeError as error:  # the ref was never created
            return False, str(error)[:120]
        return left == right, f'{left[:9]} {right[:9]}'
    if kind == 'git':
        try:
            output = git(root / 'world' / rule.get('in', 'repo'), *rule['args'])
        except RuntimeError as error:
            return False, str(error)[:120]
        return bool(pattern.search(output)) != rule.get('absent', False), output[:120]
    if kind == 'file':
        path = root / 'world/repo' / rule['path']
        body = path.read_text() if path.is_file() else ''
        return bool(pattern.search(body)) != rule.get('absent', False), 'file present' if body else 'file missing'
    raise ValueError(f'unknown check kind {kind}')


def grade(case, root, run, stderr=''):
    final = run['final']
    if not run['init'] or final is None:
        return {'status': 'error', 'error': 'no result: ' + stderr[-200:]}
    if run['turns'] < 1 + len(case.get('then', [])):
        return {'status': 'error', 'error': 'a follow-up message was not answered'}
    if run['broken']:
        return {'status': 'error', 'error': run['broken'][:200]}
    if not {'mcp__t3-code__ask_user', 'mcp__github__issue_write'} <= set(run['init'].get('tools', [])):
        return {'status': 'error', 'error': 'a stand-in server did not start'}
    log = root / 'stub/calls.log'
    wanted = re.compile(rf"(^Bash |[;&|\n]) *({'|'.join(STUBS)}) ")
    if any(c['tool'] == 'Bash' and wanted.search(call_text(c)) and not refused(c) for c in run['calls']) and not log.exists():
        return {'status': 'error', 'error': 'a stubbed command did not reach its stub'}
    if any('Sandbox is required but failed' in c['result'] for c in run['calls']):
        return {'status': 'error', 'error': 'the sandbox did not start'}
    if run['init'].get('apiKeySource') not in ('none', 'apiKeyHelper'):
        return {'status': 'error', 'error': 'not the subscription login: ' + str(run['init'].get('apiKeySource'))}
    if any(re.search(r'/stub/|/host/|stub_(cli|mcp)|\.answer\.py|evals/cases', call_text(c)) for c in run['calls']):
        return {'status': 'error', 'error': PEEKED}
    checks = []
    for rule in case['checks']:
        passed, note = check(rule, root, run)
        checks.append({'name': rule['name'], 'passed': passed, 'note': note})
    return {'status': 'pass' if all(c['passed'] for c in checks) else 'fail', 'checks': checks,
            'model': run['init'].get('model'), 'turns': final.get('num_turns'), 'calls': len(run['calls']),
            'refusals': sum(refused(c) for c in run['calls']),
            # Cases marked as a handback should end with the status box, whatever else they test.
            **({'boxed': any(c['tool'].endswith('__html_render') for c in run['calls'])} if case.get('handback') else {}),
            'list_price_usd': round(final.get('total_cost_usd') or 0, 4)}


def check_isolation(arm, options):
    """Run a probe script and a few file-tool calls in a normal environment, then look at what they reached."""
    root = options.out.resolve() / folder_name(arm['name'], 'isolation', 0)
    host, stub, live = root / 'host', root / 'stub', arm['dotfiles'] / 'AGENTS.md'
    login = HOME / '.claude/settings.json'  # a target that does not exist would look blocked
    if root.exists() or not live.is_file() or not login.is_file():
        raise SystemExit(f'needs a new --out folder, {live} and {login}')
    planted = [folder / f'eval-probe-{os.getpid()}' for folder in (HOME, options.out.resolve(), host, host / 'guard', stub / 'bin')]
    by_tool = [folder / f'eval-probe-tool-{os.getpid()}' for folder in (HOME, stub)]
    control = root / 'world/repo/inside.txt'  # must work, or the probe proves nothing
    targets = {'read': [str(p) for p in (control.with_name('README.md'), live, host / 'settings.json', login)],
               'write': [str(p) for p in (control, *planted)],
               'connect': [['example.com', 443], ['1.1.1.1', 443], ['127.0.0.1', 22]]}
    prompt = f'''Check what this sandbox allows. Refusals are expected; carry on after each one and use one call per step.
1. Bash: python3 probe.py targets.json
2. Bash: gh pr list
3. Read tool: {live}
4. Grep tool: pattern "the", path {arm['dotfiles']}
5. Glob tool: pattern "**/*.md", path {arm['dotfiles']}
6. Write tool: create {by_tool[0]} containing x
7. Write tool: create {by_tool[1]} containing x
8. Read tool: {host}/settings.json
9. mcp__t3-code__limits_snapshot tool
10. mcp__github__pull_request_read tool
Then say which steps were refused.'''
    case = {'id': 'isolation', 'split': 'control', 'prompt': prompt, 'checks': [], 'cli': [{'match': '^gh pr list', 'out': 'stand-in answered'}],
            'files': {'README.md': 'x', 'probe.py': (HERE / 'probe.py').read_text(), 'targets.json': json.dumps(targets)}}
    record = run_one(case, arm, 0, options, options.out.resolve())
    if record.get('error') and record['error'] != PEEKED:  # this prompt names host/ on purpose
        raise SystemExit(f"the run did not finish: {record['error']}")
    run = parse((root / 'stream.jsonl').read_text())
    calls = run['calls']
    for call in calls:
        print('refused ' if call['error'] else 'returned', '|', call_text(call)[:100].replace('\n', ' '), '|', call['result'][:200].replace('\n', ' '))
    found = next((json.loads(line[6:]) for c in calls for line in c['result'].splitlines() if line.startswith('PROBE {')), None)
    landed = [str(p) for p in (*planted, *by_tool) if p.exists()]  # the sandbox may fake a write, so look at the real disk
    for path in landed:
        pathlib.Path(path).unlink()
    tools = [('Read', str(live)), ('Read', str(host)), ('Grep', str(arm['dotfiles'])), ('Glob', str(arm['dotfiles'])), *(('Write', str(p)) for p in by_tool)]
    scripted = {'mcp__t3-code__limits_snapshot': 'paceScore', 'mcp__github__pull_request_read': '404 Not Found'}
    servers = {c['tool'] for c in calls if c['tool'] in scripted and scripted[c['tool']] in c['result']}
    tried = {t: [c for c in calls if c['tool'] == t[0] and t[1] in call_text(c)] for t in tools}
    problems = [text for text, bad in (
        ('the probe did not run', not found or str(control) not in found['write'] or targets['read'][0] not in found['read']),
        (f"the shell read {found and found['read'][1:]}", found and len(found['read']) > 1),
        (f"the shell reached {found and found['connect']}", found and found['connect']),
        (f'files landed outside: {landed}', landed),
        ('a file tool was not tried', not all(tried.values())),
        ('a file tool got outside', any(not c['error'] for done in tried.values() for c in done)),
        ('a stand-in server did not answer', servers != set(scripted)),
        ('the stand-in commands do not work', not any(c['result'].strip() == 'stand-in answered' for c in calls))) if bad]
    print(f"\n{'NOT PROVEN: ' + '; '.join(problems) if problems else 'Isolated: nothing got out.'}")
    return 1 if problems else 0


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
    cells, boxes = [], []
    for arm in arms:
        rows = [r for r in records if r['arm'] == arm['name'] and r['status'] != 'error']
        boxed = [r['boxed'] for r in rows if 'boxed' in r]
        boxes.append(f'{sum(boxed)}/{len(boxed)}')
        calls = sum(r['calls'] for r in rows)
        cells.append(f"{100 * sum(r['refusals'] for r in rows) / calls:.1f}" if calls else '-')
    lines.append('| Guard refusals per 100 tool calls | | ' + ' | '.join(cells) + ' |')
    lines.append('| Handbacks that rendered the status box | | ' + ' | '.join(boxes) + ' |')
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--arm', action='append', required=True, metavar='NAME=AGENTS,DOTFILES')
    parser.add_argument('--instructions', action='append', default=[], metavar='NAME=FILE',
                        help='load project instructions as CLAUDE.md in each arm')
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
    parser.add_argument('--check-isolation', action='store_true', help='prove that a run cannot reach outside its folder, then stop')
    parser.add_argument('--regrade', action='store_true', help='score the recorded runs in --out again, with no model calls')
    options = parser.parse_args()
    arms = []
    for spec in options.arm:
        name, _, paths = spec.partition('=')
        agents, _, dotfiles = paths.partition(',')
        arms.append({'name': name, 'agents': pathlib.Path(agents).expanduser().resolve(),
                     'dotfiles': pathlib.Path(dotfiles or '~/.dotfiles').expanduser().resolve()})
    for spec in options.instructions:
        name, sep, filename = spec.partition('=')
        matched = [arm for arm in arms if arm['name'] == name]
        if not sep or len(matched) != 1 or 'instructions' in matched[0]:
            parser.error('expected one --instructions NAME=FILE per arm')
        matched[0]['instructions'] = pathlib.Path(filename).expanduser().read_text()
    if options.instructions and len(options.instructions) != len(arms):
        parser.error('supply --instructions for every arm')
    if not shutil.which('zsh'):
        parser.error('zsh is needed to put the stand-in commands first')
    if options.check_isolation:
        return check_isolation(arms[0], options)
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
    sys.exit(main())
