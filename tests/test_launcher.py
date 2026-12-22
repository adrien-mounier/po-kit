"""The launcher, tools/po.py, and its lock, tools/operation_lock.py: every command of the kit starts
through the launcher, from any folder, and one operation at a time runs on a workspace. Then the one
workspace: how a session opened in any folder finds the workspace and
starts its commands, and the project folders a subject may be tied to."""
import subprocess
import sys
import time
import unittest

from helpers import KIT, git, new_kit_only, new_workspace, operation_lock, po, read_json, register, snapshot, subject_operation, succeeded, temporary_folder, write_json
from test_operation_lock import HOLD

sys.dont_write_bytecode = True
RUNNING = 'A PO Kit operation is running on this workspace. Nothing was done. Run the command again once it has ended.'
# The program that starts a tool and waits for it, as uv does in the start the routines name.
STARTER = [sys.executable, '-c', 'import subprocess, sys; sys.exit(subprocess.call(sys.argv[1:]))']


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.workspace = new_workspace(self)
        self.elsewhere = temporary_folder(self)

    def test_from_any_folder_the_launcher_runs_a_command_of_the_register_tool_and_gives_back_its_output_and_exit_code(self):
        # A command that succeeds, then one that fails: both write nothing.
        for args, code in ((['backlog', 'template', 'fr'], 0), (['preview'], 1)):
            run = po(self.workspace, *args, cwd=self.elsewhere)
            direct = register(self.workspace, *args)
            self.assertEqual(code, run.returncode, run.stdout)
            self.assertEqual(direct.returncode, run.returncode)
            self.assertTrue(run.stdout.strip())
            self.assertEqual(direct.stdout, run.stdout)
        self.assertIn('No proposal is pending.', run.stdout)

    def hold(self, *args, starter=(), tool=('po.py', 'hold'), command='hold'):
        """Starts an operation that runs until the test releases it, and returns once it holds the
        lock. tool is the program of the workspace's tools that starts it, with its command: the
        launcher's hold by default. command is the command the operation runs until then, written in
        Python and added to this workspace only, in place of the kit's when there is one. starter is
        the program that starts the tool, when the tool is not started directly."""
        (self.workspace / 'tools' / 'commands' / f'{command}.py').write_text(HOLD, encoding='ascii')
        process = subprocess.Popen([*starter, sys.executable, '-B', str(self.workspace / 'tools' / tool[0]), *tool[1:], *args],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
        self.addCleanup(lambda: process.poll() is None and process.kill())
        self.addCleanup(lambda: (self.workspace / 'state' / 'release').write_text(''))
        deadline = time.monotonic() + 60
        while not (self.workspace / 'state' / 'held').exists():
            self.assertIsNone(process.poll(), process.stdout.read() if process.poll() is not None else '')
            self.assertLess(time.monotonic(), deadline, 'the operation never started')
            time.sleep(0.1)
        return process

    def release(self, process):
        (self.workspace / 'state' / 'release').write_text('')
        output, _ = process.communicate(timeout=60)
        return process.returncode, output

    @new_kit_only('the new lock: the test holds it with a command written in Python, which the old register tool cannot run')
    def test_an_operation_started_while_another_runs_is_refused_and_does_nothing(self):
        holding = self.hold()

        run = po(self.workspace, 'check', cwd=self.elsewhere)
        self.assertEqual(1, run.returncode)
        self.assertEqual(RUNNING, run.stdout.strip())
        self.assertFalse((self.workspace / 'views' / 'check-report.md').exists())

        with self.assertRaisesRegex(FileExistsError, 'A PO Kit operation is running on this workspace'):
            with operation_lock(self.workspace):
                pass

        self.assertEqual(0, self.release(holding)[0])
        self.assertEqual(0, po(self.workspace, 'check').returncode)
        self.assertTrue((self.workspace / 'views' / 'check-report.md').exists())

    def test_the_file_the_lock_leaves_is_never_saved_in_the_history_of_the_workspace(self):
        po(self.workspace, 'check')
        self.assertTrue((self.workspace / 'state' / 'operation.lock').exists())
        status = git(self.workspace, 'status', '--porcelain', '--untracked-files=all')
        self.assertNotIn('operation.lock', status)

    @new_kit_only('the new lock: the test holds it with a command written in Python, which the old register tool cannot run')
    def test_a_command_the_running_operation_starts_itself_is_let_through(self):
        # Started by an operation of the launcher.
        code, output = self.release(self.hold('nested'))
        self.assertEqual(0, code, output)
        self.assertIn('nested exit 0', output)
        self.assertNotIn('is running', output)

        # Started by an operation of a tool in Python, with the environment the lock gives.
        with operation_lock(self.workspace) as env:
            self.assertEqual(0, po(self.workspace, 'check', env=env).returncode)
            refused = po(self.workspace, 'check', env={k: v for k, v in env.items() if k != 'PO_KIT_LOCK_TOKEN'})
            self.assertEqual(1, refused.returncode)
            self.assertIn('A PO Kit operation is running', refused.stdout)
            stranger = po(self.workspace, 'check', env=dict(env, PO_KIT_LOCK_TOKEN='0' * 32))
            self.assertEqual(1, stranger.returncode)

    @new_kit_only('the new lock: the test holds it with a command written in Python, which the old register tool cannot run')
    def test_a_crash_leaves_nothing_that_blocks_the_next_operation(self):
        # An operation of the launcher, killed while it runs.
        holding = self.hold()
        holding.kill()
        holding.wait(timeout=60)
        holding.stdout.close()  # the register tool it started still runs, until the test releases it
        succeeded(self, self.workspace, 'check')

        # An operation of a tool in Python, killed while it holds the lock.
        python = subprocess.Popen(
            [sys.executable, '-c',
             'import sys, time; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]); '
             'from operation_lock import operation_lock; '
             'lock = operation_lock(sys.argv[2]); lock.__enter__(); print("held", flush=True); time.sleep(120)',
             str(self.workspace / 'tools'), str(self.workspace)],
            stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: python.poll() is None and python.kill())
        self.assertEqual('held', python.stdout.readline().strip())
        self.assertEqual(1, po(self.workspace, 'check').returncode)
        python.kill()
        python.communicate(timeout=60)
        self.assertTrue((self.workspace / 'state' / 'operation.lock').exists())
        self.assertEqual(0, po(self.workspace, 'check').returncode)
        with operation_lock(self.workspace):
            pass

        # The command the killed launcher started ends before the workspace goes: once it is gone,
        # the command would wait for ever.
        (self.workspace / 'state' / 'release').write_text('')
        deadline = time.monotonic() + 60
        while (self.workspace / 'state' / 'held').exists():
            self.assertLess(time.monotonic(), deadline, 'the command the launcher started never ended')
            time.sleep(0.1)

    @new_kit_only('the new lock: the test holds it with a command written in Python, which the old register tool cannot run')
    def test_killing_the_program_that_started_the_launcher_frees_the_lock(self):
        # The start the routines name is uv, which starts the launcher and waits for it: an agent
        # that kills the start, at the end of its time limit, kills uv and not the launcher.
        self.assert_killing_the_starter_frees_the_lock(self.hold(starter=STARTER))

    @new_kit_only("the daily's helper ending with the program that started it, new in #107")
    def test_killing_the_program_that_started_the_daily_s_helper_frees_the_lock(self):
        # The helper holds the lock while its append previews the draft: here, a preview that runs
        # until the test releases it.
        draft = self.elsewhere / 'draft.json'
        write_json(draft, {'operations': [subject_operation(title='Branch finder')]})
        self.assert_killing_the_starter_frees_the_lock(
            self.hold(starter=STARTER, tool=('review.py', 'append', str(draft), '--expected-proposal-hash', 'absent'), command='preview'))

    def assert_killing_the_starter_frees_the_lock(self, starter):
        starter.kill()
        starter.wait(timeout=60)
        starter.stdout.close()  # the launcher and the command it started write to it

        deadline = time.monotonic() + 60
        while (run := po(self.workspace, 'check')).returncode:
            self.assertEqual(RUNNING, run.stdout.strip())
            self.assertLess(time.monotonic(), deadline, 'the lock outlived the program that started its holder')
            time.sleep(0.5)


class OneWorkspaceTests(unittest.TestCase):
    def test_a_workspace_with_no_project_folder_listed_runs_as_before_the_setting_is_there_empty(self):
        workspace = new_workspace(self)
        settings = read_json(workspace / 'settings.json')

        self.assertEqual([], settings['project_folders'], 'project folders listed by default')
        succeeded(self, workspace, 'check')

    def test_a_project_folder_listed_is_tied_to_exactly_one_subject_one_tied_to_two_or_listed_without_its_one_subject_is_refused_and_nothing_is_done(self):
        # The same folder written another way: on Windows with backslashes, in capitals and with a
        # final separator; on a Mac, which has no drive and reads a backslash as a letter, in
        # capitals and with a final separator.
        root, other_way = ('C:/projects', 'C:\\projects\\Credit-Memo\\') if sys.platform == 'win32' else ('/projects', '/projects/Credit-Memo/')
        workspace = new_workspace(self)
        settings = read_json(workspace / 'settings.json')
        settings['project_folders'] = [{'folder': f'{root}/mobile-onboarding', 'subject': 'mobile-onboarding'},
                                       {'folder': f'{root}/credit-memo', 'subject': 'credit-memo'},
                                       {'folder': f'{root}/credit-memo/annex', 'subject': 'credit-memo'}]
        write_json(workspace / 'settings.json', settings)
        succeeded(self, workspace, 'check')

        cases = (
            ('the same folder, two subjects', rf"The project folder '{root}/credit-memo' is tied to two subjects, branch-finder and credit-memo\.",
             [{'folder': f'{root}/credit-memo', 'subject': 'credit-memo'}, {'folder': other_way, 'subject': 'branch-finder'}]),
            ('a folder under the folder of another subject', rf"The project folder '{root}/credit-memo/branch' is tied to two subjects, credit-memo and branch-finder\.",
             [{'folder': f'{root}/credit-memo', 'subject': 'credit-memo'}, {'folder': f'{root}/credit-memo/branch', 'subject': 'branch-finder'}]),
            ('two subjects in one entry', 'Each project folder gives its folder and the one subject it is tied to',
             [{'folder': f'{root}/credit-memo', 'subject': ['credit-memo', 'branch-finder']}]),
            ('no subject', 'Each project folder gives its folder and the one subject it is tied to', [{'folder': f'{root}/credit-memo'}]))
        for why, says, folders in cases:
            settings['project_folders'] = folders
            write_json(workspace / 'settings.json', settings)
            before = snapshot(workspace)
            for command in ('check', 'preview', 'morning'):
                with self.subTest(why=why, command=command):
                    run = po(workspace, command)
                    self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
                    self.assertRegex(run.stdout, rf'(?i){says}.* Nothing was done\. It is project_folders in settings\.json\.')
                    self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    @new_kit_only('the start in Python, new at the switch (#81): the old rules start the launcher through Windows PowerShell')
    def test_the_workspace_rules_tell_the_agent_to_start_every_command_through_the_launcher_by_its_full_path_from_any_folder(self):
        rules = (KIT / 'workspace-template' / 'AGENTS.md').read_text(encoding='utf-8')

        # With a forward slash, the command runs the same in a Unix-style shell, which eats a backslash.
        for pattern in ('Start every command through the launcher', r'uv run --no-project --python 3\.12 python <workspace>/tools/po\.py <command>',
                        'when it says an operation is running, nothing was done',
                        'During a daily review, `-DeferMorning` at the end of a save saves and verifies now and leaves the page to the next `morning`',
                        'the save holds but the day page could not be written, correct the cause it gives and run `morning` again; never run the save again',
                        '`morningview start` shows the day page through a small server on this machine',
                        r'`project_folders`: .*\[\{ "folder": "[^"]+", "subject": "[^"]+" \}\]`, empty by default'):
            self.assertRegex(rules, '(?i)' + pattern)

    @new_kit_only('the start in Python, new at the switch (#81): the old resolution starts the launcher through Windows PowerShell')
    def test_the_workspace_resolution_says_how_a_session_opened_in_any_folder_finds_the_workspace_starts_its_commands_and_keeps_to_the_subject_of_a_project_folder(self):
        resolution = (KIT / 'routines' / 'po-kit-workspace-resolution.md').read_text(encoding='utf-8')

        for pattern in ('whatever folder the session was opened in', 'the path the PO gave you', 'the agent instructions a project folder keeps',
                        'then each folder above it', r'uv run --no-project --python 3\.12 python <workspace>/tools/po\.py <command>',
                        '`project_folders`.*you write to the register about that subject only'):
            self.assertRegex(resolution, '(?i)' + pattern)
        self.assertNotRegex(resolution, '(?i)parent folder|configuration of a parent', 'the resolution still relies on a parent folder')


if __name__ == '__main__':
    unittest.main()
