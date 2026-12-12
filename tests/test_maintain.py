"""Exercise personal publishing with local Git remotes and fake Codex/SSH."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Maintenance(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root, self.remote = self.base / 'author', self.base / 'remote.git'
        tools = self.base / 'tools'
        tools.mkdir()
        environment = patch.dict(os.environ, {
            'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1',
            'GIT_AUTHOR_NAME': 'Fixture', 'GIT_AUTHOR_EMAIL': 'fixture@example.invalid',
            'GIT_COMMITTER_NAME': 'Fixture', 'GIT_COMMITTER_EMAIL': 'fixture@example.invalid',
            'PATH': str(tools) + os.pathsep + os.environ['PATH'], 'FIXTURE': str(self.base),
            'TMPDIR': str(self.base),
        })
        environment.start()
        self.addCleanup(environment.stop)
        self.call(self.base, 'git', 'init', '-q', '--bare', '--initial-branch=main', str(self.remote))
        self.call(self.base, 'git', 'clone', '-q', str(self.remote), str(self.root))
        (self.root / 'scripts').mkdir()
        (self.root / 'tests').mkdir()
        shutil.copyfile(ROOT / 'scripts/maintain.py', self.root / 'scripts/maintain.py')
        (self.root / 'scripts/check_library.py').write_text(
            'from pathlib import Path\nraise SystemExit(int(Path("fail-check").exists()))\n')
        (self.root / 'tests/test_fixture.py').write_text(
            'import unittest\nclass Fixture(unittest.TestCase):\n def test_ok(self): self.assertTrue(True)\n')
        shutil.copyfile(ROOT / '.gitignore', self.root / '.gitignore')
        shutil.copyfile(ROOT / '.env.example', self.root / '.env.example')
        (self.root / '.env').write_text('MAINTAIN_SYNC_HOSTS="receiver-a receiver-b"\n')
        self.call(self.root, 'git', 'add', '.')
        self.call(self.root, 'git', 'commit', '-qm', 'Initial')
        self.call(self.root, 'git', 'push', '-q', 'origin', 'main')
        self.initial = self.call(self.root, 'git', 'rev-parse', 'HEAD')
        for host in ('receiver-a', 'receiver-b'):
            home = self.base / host
            self.call(self.base, 'git', 'clone', '-q', str(self.remote), str(home / '.agents'))
            registrar = home / '.dotfiles/scripts/t3-workflow-skills.py'
            registrar.parent.mkdir(parents=True)
            (registrar.parent / 'fleet.py').write_text(
                'import sys\nassert sys.argv[1:] == ["agent-delivery"]\nprint("workflows-v1")\n')
            registrar.write_text('from pathlib import Path\nimport sys\n'
                                 'with (Path.home()/"actions").open("a") as out: out.write(sys.argv[1]+"\\n")\n')
            installer = home / '.dotfiles/scripts/t3-workflows.py'
            installer.write_text('from pathlib import Path\nimport sys\n'
                                 'assert sys.argv[2:] == ["--source", str(Path.home()/".agents/workflows")]\n'
                                 'with (Path.home()/"actions").open("a") as out: out.write("workflows "+sys.argv[1]+"\\n")\n')
        for name, body in {
            'codex': 'assert "diff --git" in sys.stdin.read()\n'
                     'with (Path(os.environ["FIXTURE"])/"messages").open("a") as out: out.write("message\\n")\n'
                     'print("Update fixture")\n',
            'ssh': 'home=Path(os.environ["FIXTURE"])/sys.argv[-2]\n'
                   'shell=os.environ.get("FIXTURE_SSH_SHELL", "bash")\n'
                   'shell_args=[shell, "-f", "-c"] if Path(shell).name=="zsh" else [shell, "-c"]\n'
                   'sys.exit(subprocess.call(shell_args+[sys.argv[-1]], env=dict(os.environ, HOME=str(home))))\n',
        }.items():
            command = tools / name
            command.write_text('#!' + sys.executable + '\nimport os, sys, subprocess\nfrom pathlib import Path\n'
                               'assert os.environ.get("FIXTURE_ENV_ONLY_VALUE") != "synthetic-private-value"\n' + body)
            command.chmod(0o755)

    def call(self, cwd, *args, expected=0):
        result = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return (result.stdout + result.stderr).strip()

    def publish(self, expected=0):
        return self.call(self.base, sys.executable, '-B', str(self.root / 'scripts/maintain.py'), expected=expected)

    def log(self, output):
        path = Path(next(line[5:] for line in output.splitlines() if line.startswith('Log: ')))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        return path.read_text()

    def test_rejected_push_retries_without_another_commit_then_updates_both_hosts(self):
        hook = self.remote / 'hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)
        (self.root / 'new.txt').write_text('edit\n')
        output = self.publish(expected=1)
        self.assertIn('FAIL Push main (exit 1)', output)
        self.assertIn('Log: ', output)
        self.assertIn('git push origin HEAD:refs/heads/main', self.log(output))
        head = self.call(self.root, 'git', 'rev-parse', 'HEAD')
        self.assertNotEqual(head, self.initial)
        self.assertEqual(self.call(self.base, 'git', '--git-dir', str(self.remote), 'rev-parse', 'main'), self.initial)
        hook.unlink()
        self.publish()
        self.assertEqual(self.call(self.root, 'git', 'rev-parse', 'HEAD'), head)
        self.assertEqual((self.base / 'messages').read_text(), 'message\n')
        for host in ('receiver-a', 'receiver-b'):
            self.assertEqual(self.call(self.base / host / '.agents', 'git', 'rev-parse', 'HEAD'), head)
            self.assertEqual((self.base / host / 'actions').read_text(),
                             'install\ncheck\nworkflows install\n')

    def test_skills_only_refreshes_discovery_without_a_workflow_installer(self):
        home = self.base / 'receiver-a'
        (home / '.dotfiles/scripts/fleet.py').write_text('print("skills-v1")\n')
        (home / '.dotfiles/scripts/t3-workflows.py').unlink()
        skill = self.root / 'skills/sample/SKILL.md'
        skill.parent.mkdir(parents=True)
        skill.write_text('---\nname: sample\ndescription: Test skill.\n---\n')
        workflow = self.root / 'workflows/sample.ts'
        workflow.parent.mkdir()
        workflow.write_text('// @start manual\n')
        output = self.publish()
        self.assertIn('workflows intentionally skipped', self.log(output))
        self.assertEqual((home / 'actions').read_text(), 'install\ncheck\n')
        self.assertEqual((home / '.agents/skills/sample/SKILL.md').read_bytes(), skill.read_bytes())
        self.assertEqual((self.base / 'receiver-b/actions').read_text(), 'install\ncheck\nworkflows install\n')

    def test_old_and_unknown_contracts_stop_before_fetch_then_retry_same_commit(self):
        home = self.base / 'receiver-a'
        probe = home / '.dotfiles/scripts/fleet.py'
        probe.unlink()
        (self.root / 'new.txt').touch()
        self.assertIn('dotfiles delivery preflight', self.publish(expected=1))
        args = (sys.executable, '-B', str(self.root / 'scripts/maintain.py'), 'sync')
        probe.write_text('print("skills-v9")\n')
        self.assertIn('Unsupported dotfiles delivery version', self.call(self.base, *args, expected=1))
        for ref in ('HEAD', 'origin/main'):
            self.assertEqual(self.call(home / '.agents', 'git', 'rev-parse', ref), self.initial)
        self.assertFalse((home / 'actions').exists())
        probe.write_text('print("workflows-v1")\n')
        self.call(self.base, *args)
        self.assertEqual(self.call(home / '.agents', 'git', 'rev-parse', 'HEAD'),
                         self.call(self.root, 'git', 'rev-parse', 'HEAD'))
        self.assertEqual((self.base / 'messages').read_text(), 'message\n')

    def test_workflow_delivery_failure_is_labelled_and_other_host_still_updates(self):
        installer = self.base / 'receiver-a/.dotfiles/scripts/t3-workflows.py'
        installer.write_text('import sys\nsys.exit("vote.ts: WorkflowDefinitionsLoadError after copy")\n')
        (self.root / 'new.txt').touch()
        output = self.publish(expected=1)
        self.assertIn('FAIL Update receiver-a', output)
        self.assertIn('T3 workflow delivery; source updated, tests passed and discovery refreshed', output)
        self.assertIn('WorkflowDefinitionsLoadError after copy', self.log(output))
        self.assertIn('OK Update receiver-b', output)
        self.assertEqual((self.base / 'receiver-a/actions').read_text(), 'install\ncheck\n')

    def test_failed_validation_does_not_commit_or_generate_a_message(self):
        (self.root / 'fail-check').touch()
        output = self.publish(expected=1)
        self.assertIn('FAIL Validate local changes (exit 1)', output)
        self.assertIn('Command:', output)
        self.assertEqual(self.call(self.root, 'git', 'rev-parse', 'HEAD'), self.initial)
        self.assertFalse((self.base / 'messages').exists())

    def test_receiver_retiring_external_skills_stops_before_deleting_them(self):
        self.assert_receiver_migration_hold(('bro', 'unslop'))

    def test_receiver_retiring_ketchup_requires_migration(self):
        self.assert_receiver_migration_hold(('ketchup',))

    def test_receiver_retiring_agent_docs_requires_migration(self):
        self.assert_receiver_migration_hold(('agent-docs',))

    def assert_receiver_migration_hold(self, names):
        originals = {}
        for name in names:
            folder = self.root / 'skills' / name
            folder.mkdir(parents=True)
            (folder / 'SKILL.md').write_text(
                f'---\nname: {name}\ndescription: Synthetic legacy copy.\n---\nDo the task.\n')
            originals[name] = (folder / 'SKILL.md').read_bytes()
        self.call(self.root, 'git', 'add', '-f',
                  *(f'skills/{name}' for name in names))
        self.call(self.root, 'git', 'commit', '-qm', 'Legacy skill copies')
        self.call(self.root, 'git', 'push', '-q', 'origin', 'main')
        legacy = self.call(self.root, 'git', 'rev-parse', 'HEAD')
        for host in ('receiver-a', 'receiver-b'):
            self.call(self.base / host / '.agents', 'git', 'pull', '--ff-only')
        self.call(self.root, 'git', 'rm', '--',
                  *(f'skills/{name}/SKILL.md' for name in names))
        output = self.publish(expected=1)
        self.assertIn('external skill migration preflight', self.log(output))
        self.assertIn('left untouched', self.log(output))
        for host in ('receiver-a', 'receiver-b'):
            receiver = self.base / host / '.agents'
            self.assertEqual(self.call(receiver, 'git', 'rev-parse', 'HEAD'), legacy)
            self.assertFalse((self.base / host / 'actions').exists())
            for name in names:
                self.assertEqual((receiver / 'skills' / name / 'SKILL.md').read_bytes(),
                                 originals[name])
            # Simulate the documented update and reinstall using local fixtures.
            self.call(receiver, 'git', 'pull', '--ff-only')
            for name in names:
                installed_name = 'writing-for-agents' if name == 'agent-docs' else name
                folder = receiver / 'skills' / installed_name
                folder.mkdir(parents=True)
                (folder / 'SKILL.md').write_bytes(originals[name].replace(
                    f'name: {name}\n'.encode(), f'name: {installed_name}\n'.encode()))
        self.call(self.base, sys.executable, '-B', str(self.root / 'scripts/maintain.py'), 'sync')
        for host in ('receiver-a', 'receiver-b'):
            self.assertEqual((self.base / host / 'actions').read_text(),
                             'install\ncheck\nworkflows install\n')

    def test_explicit_log_is_private_relocatable_and_never_overwrites(self):
        log = self.root / 'owned.log'
        args = (sys.executable, '-B', str(self.root / 'scripts/maintain.py'),
                'check', '--log-file', str(log))
        output = self.call(self.base, *args)
        self.assertIn('Checks passed.', output)
        self.assertIn('COMPLETE: checks passed', self.log(output))
        self.assertIn(f'Log: {log.resolve()}', output)
        original = log.read_bytes()
        self.call(self.base, *args, expected=1)
        self.assertEqual(log.read_bytes(), original)
        self.assertEqual(self.call(self.root, 'git', 'rev-parse', 'HEAD'), self.initial)
        self.assertFalse((self.base / 'messages').exists())

    def test_dirty_receiver_is_preserved_and_other_host_still_updates(self):
        dirty = self.base / 'receiver-a/.agents/local.txt'
        dirty.write_text('local work')
        (self.root / 'new.txt').touch()
        output = self.publish(expected=1)
        self.assertIn('Host updates failed: receiver-a', output)
        self.assertIn('Published ', output)
        self.assertIn('Receiver has local edits; left untouched', output)
        self.assertIn('OK Update receiver-b', output)
        self.assertIn('FAILED [preflight]', self.log(output))
        self.assertEqual(dirty.read_text(), 'local work')
        self.assertEqual(self.call(dirty.parent, 'git', 'rev-parse', 'HEAD'), self.initial)
        self.assertEqual(self.call(self.base / 'receiver-b/.agents', 'git', 'rev-parse', 'HEAD'),
                         self.call(self.root, 'git', 'rev-parse', 'HEAD'))

    def test_noisy_commands_are_logged_in_full_and_panel_stays_compact(self):
        (self.root / 'scripts/check_library.py').write_text(
            'import sys\nprint("NOISY_STDOUT\\n"*200); print("NOISY_STDERR", file=sys.stderr)\n')
        output = self.publish()
        self.assertNotIn('NOISY_', output)
        self.assertNotIn('Ran 1 test', output)
        self.assertLess(len(output.splitlines()), 30)
        log = self.log(output)
        self.assertGreaterEqual(log.count('NOISY_STDOUT'), 600)  # Author plus both receivers.
        self.assertIn('NOISY_STDERR', log)
        self.assertIn('Ran 1 test', log)
        self.assertIn('Update fixture', log)  # Captured Codex output.
        self.assertIn('Deployment complete.', output)

    def test_discovery_failure_reports_source_success_and_continues_other_host(self):
        registrar = self.base / 'receiver-a/.dotfiles/scripts/t3-workflow-skills.py'
        registrar.write_text('import sys\nsys.exit("Existing cutover receipt blocks discovery")\n')
        (self.root / 'new.txt').touch()
        output = self.publish(expected=1)
        self.assertIn('FAIL Update receiver-a', output)
        self.assertIn('discovery refresh; source updated and tests passed', output)
        self.assertIn('Existing cutover receipt blocks discovery', self.log(output))
        self.assertIn('OK Update receiver-b', output)
        self.assertEqual(self.call(self.base / 'receiver-a/.agents', 'git', 'rev-parse', 'HEAD'),
                         self.call(self.root, 'git', 'rev-parse', 'HEAD'))

    @unittest.skipUnless(shutil.which('zsh'), 'zsh is not installed')
    def test_zsh_receivers_succeed_and_label_discovery_failure(self):
        with patch.dict(os.environ, {'FIXTURE_SSH_SHELL': shutil.which('zsh')}):
            (self.root / 'new.txt').touch()
            self.assertIn('Deployment complete.', self.publish())
            registrar = self.base / 'receiver-a/.dotfiles/scripts/t3-workflow-skills.py'
            registrar.write_text('import sys\nsys.exit("Synthetic discovery failure")\n')
            output = self.call(self.base, sys.executable, '-B',
                               str(self.root / 'scripts/maintain.py'), 'sync', expected=1)
            self.assertIn('discovery refresh; source updated and tests passed', output)
            self.assertIn('OK Update receiver-b', output)
            self.assertNotIn('read-only variable', self.log(output))

    def test_ssh_timeout_names_host_and_reason_without_script_noise(self):
        script = self.root / 'scripts/maintain.py'
        script.write_text(script.read_text().replace('timeout=300', 'timeout=0.05'))
        (self.base / 'tools/ssh').write_text(
            '#!' + sys.executable + '\nimport time\ntime.sleep(5)\n')
        output = self.publish(expected=1)
        self.assertRegex(output, r'FAIL Update receiver-a \(timed out after [0-9.]+s\)')
        self.assertIn('Command: ssh receiver-a', output)
        self.assertRegex(output, r'FAIL Update receiver-b \(timed out after [0-9.]+s\)')
        self.assertRegex(self.log(output), r'Timed out after [0-9.]+s')
        self.assertNotIn('step=preflight', output)

    def test_detached_head_failure_has_command_and_diagnostic(self):
        self.call(self.root, 'git', 'checkout', '--detach', '-q')
        output = self.publish(expected=1)
        self.assertIn('git symbolic-ref --short HEAD', output)
        self.assertIn('not a symbolic ref', output)
        self.assertNotIn('See the failed stage', output)

    def test_local_env_selects_receivers_without_publishing_or_exporting_it(self):
        (self.root / '.env').write_text(
            '\ufeff# Synthetic local configuration\nFIXTURE_ENV_ONLY_VALUE=synthetic-private-value\n'
            'export\tMAINTAIN_SYNC_HOSTS="receiver-b" # Only this destination\n')
        (self.root / 'new.txt').touch()
        output = self.publish()
        head = self.call(self.root, 'git', 'rev-parse', 'HEAD')
        self.assertEqual(self.call(self.base / 'receiver-b/.agents', 'git', 'rev-parse', 'HEAD'), head)
        self.assertEqual(self.call(self.base / 'receiver-a/.agents', 'git', 'rev-parse', 'HEAD'), self.initial)
        self.assertFalse((self.base / 'receiver-a/actions').exists())
        self.assertNotIn('.env', self.call(self.root, 'git', 'ls-tree', '--name-only', 'HEAD').splitlines())
        self.assertNotIn('synthetic-private-value', output + self.log(output))

    def test_missing_or_invalid_host_configuration_stops_before_publication(self):
        (self.root / 'new.txt').touch()
        for content in (None, '', 'MAINTAIN_SYNC_HOSTS=""\n',
                        b'MAINTAIN_SYNC_HOSTS=\xff\n',
                        'MAINTAIN_SYNC_HOSTS="-oProxyCommand=bad"\n',
                        'MAINTAIN_SYNC_HOSTS="unterminated\n',
                        'MAINTAIN_SYNC_HOSTS=receiver-a#backup\n',
                        'MAINTAIN_SYNC_HOSTS="$(touch injected-config-command)"\n',
                        'MAINTAIN_SYNC_HOSTS="receiver-a receiver-a"\n',
                        'MAINTAIN_SYNC_HOSTS=receiver-a\nMAINTAIN_SYNC_HOSTS=receiver-b\n'):
            with self.subTest(content=content):
                config = self.root / '.env'
                if content is None:
                    config.unlink()
                elif isinstance(content, bytes):
                    config.write_bytes(content)
                else:
                    config.write_text(content)
                output = self.publish(expected=1)
                self.assertIn('MAINTAIN_SYNC_HOSTS', output)
                self.assertNotIn('Traceback', output)
                self.assertNotIn('Fetch main', output)
                self.assertEqual(self.call(self.root, 'git', 'rev-parse', 'HEAD'), self.initial)
                self.assertEqual(self.call(self.base, 'git', '--git-dir', str(self.remote),
                                           'rev-parse', 'main'), self.initial)
                self.assertFalse((self.base / 'messages').exists())
                self.assertFalse((self.base / 'injected-config-command').exists())
                self.assertFalse((self.root / 'injected-config-command').exists())

    def test_real_ignore_rules_cover_private_configs_but_allow_example(self):
        for name in ('.env', '.env.local', '.env.bak', '.env~', '.env.swp', '.env.save'):
            with self.subTest(name=name):
                self.call(self.root, 'git', 'check-ignore', '--no-index', '--', name)
        self.call(self.root, 'git', 'check-ignore', '--no-index', '--', '.env.example', expected=1)

    def test_checks_and_hooks_need_no_local_configuration(self):
        (self.root / '.env').unlink()
        script = str(self.root / 'scripts/maintain.py')
        self.assertIn('Checks passed.', self.call(self.base, sys.executable, '-B', script, 'check'))
        self.call(self.base, sys.executable, '-B', script, 'hook')


if __name__ == '__main__':
    unittest.main()
