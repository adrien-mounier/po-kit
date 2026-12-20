"""The launcher, tools/po.ps1, and its lock, tools/operation_lock.py: every command of the kit starts
through the launcher, from any folder, and one operation at a time runs on a workspace."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from helpers import new_workspace

sys.dont_write_bytecode = True


def launch(workspace, *args, cwd=None, env=None):
    """Runs the launcher of a workspace once, as the agent would, by its full path."""
    return subprocess.run(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-File', str(workspace / 'tools' / 'po.ps1'), *args],
        capture_output=True, text=True, encoding='utf-8', errors='replace', cwd=cwd, env=env)


def register(workspace, *args):
    """Runs the register tool of a workspace directly, for comparison."""
    return subprocess.run(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-File', str(workspace / 'tools' / 'register.ps1'), *args],
        capture_output=True, text=True, encoding='utf-8', errors='replace')


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.workspace = new_workspace(self)
        elsewhere = tempfile.TemporaryDirectory(prefix='po-kit-tests-elsewhere-')
        self.addCleanup(elsewhere.cleanup)
        self.elsewhere = elsewhere.name

    def test_from_any_folder_the_launcher_runs_a_command_of_the_register_tool_and_gives_back_its_output_and_exit_code(self):
        # A command that succeeds, then one that fails: both write nothing.
        for args, code in ((['backlog', 'template', 'fr'], 0), (['preview'], 1)):
            run = launch(self.workspace, *args, cwd=self.elsewhere)
            direct = register(self.workspace, *args)
            self.assertEqual(code, run.returncode, run.stdout + run.stderr)
            self.assertEqual(direct.returncode, run.returncode)
            self.assertTrue(run.stdout.strip())
            self.assertEqual(direct.stdout, run.stdout)
        self.assertIn('No proposal is pending.', run.stdout)

    def hold(self, *args):
        """Starts an operation through the launcher that runs until the test releases it: a command
        added to this workspace only. It returns once the operation holds the lock."""
        (self.workspace / 'tools' / 'commands' / 'hold.ps1').write_text(
            "# Holds the operation until state\\release exists. A test command.\n"
            "if ($Arguments -contains 'nested') {\n"
            "    & powershell.exe -NoProfile -NonInteractive -File (Join-Path $Tools 'po.ps1') backlog template\n"
            "    \"nested exit $LASTEXITCODE\"\n"
            "}\n"
            "[IO.File]::WriteAllText((Join-Path $Workspace 'state\\held'), '')\n"
            "while (-not (Test-Path (Join-Path $Workspace 'state\\release'))) { Start-Sleep -Milliseconds 100 }\n",
            encoding='ascii')
        process = subprocess.Popen(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-File', str(self.workspace / 'tools' / 'po.ps1'), 'hold', *args],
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

    def test_an_operation_started_while_another_runs_is_refused_and_does_nothing(self):
        holding = self.hold()

        run = launch(self.workspace, 'check', cwd=self.elsewhere)
        self.assertEqual(1, run.returncode)
        self.assertEqual('A PO Kit operation is running on this workspace. Nothing was done. '
                         'Run the command again once it has ended.', run.stdout.strip())
        self.assertFalse((self.workspace / 'views' / 'check-report.md').exists())

        with self.assertRaisesRegex(FileExistsError, 'A PO Kit operation is running on this workspace'):
            with operation_lock(self.workspace):
                pass

        self.assertEqual(0, self.release(holding)[0])
        self.assertEqual(0, launch(self.workspace, 'check').returncode)
        self.assertTrue((self.workspace / 'views' / 'check-report.md').exists())

    def test_the_file_the_lock_leaves_is_never_saved_in_the_history_of_the_workspace(self):
        launch(self.workspace, 'check')
        self.assertTrue((self.workspace / 'state' / 'operation.lock').exists())
        status = subprocess.run(['git', '-C', str(self.workspace), 'status', '--porcelain', '--untracked-files=all'],
                                capture_output=True, text=True, check=True).stdout
        self.assertNotIn('operation.lock', status)

    def test_a_command_the_running_operation_starts_itself_is_let_through(self):
        # Started by an operation of the launcher.
        code, output = self.release(self.hold('nested'))
        self.assertEqual(0, code, output)
        self.assertIn('nested exit 0', output)
        self.assertNotIn('is running', output)

        # Started by an operation of a tool in Python, with the environment the lock gives.
        with operation_lock(self.workspace) as env:
            self.assertEqual(0, launch(self.workspace, 'check', env=env).returncode)
            refused = launch(self.workspace, 'check', env={k: v for k, v in env.items() if k != 'PO_KIT_LOCK_TOKEN'})
            self.assertEqual(1, refused.returncode)
            self.assertIn('A PO Kit operation is running', refused.stdout)
            stranger = launch(self.workspace, 'check', env=dict(env, PO_KIT_LOCK_TOKEN='0' * 32))
            self.assertEqual(1, stranger.returncode)

    def test_a_crash_leaves_nothing_that_blocks_the_next_operation(self):
        # An operation of the launcher, killed while it runs.
        holding = self.hold()
        holding.kill()
        holding.wait(timeout=60)
        holding.stdout.close()  # the register tool it started still runs, until the test ends
        run = launch(self.workspace, 'check')
        self.assertEqual(0, run.returncode, run.stdout)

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
        self.assertEqual(1, launch(self.workspace, 'check').returncode)
        python.kill()
        python.communicate(timeout=60)
        self.assertTrue((self.workspace / 'state' / 'operation.lock').exists())
        self.assertEqual(0, launch(self.workspace, 'check').returncode)
        with operation_lock(self.workspace):
            pass


def operation_lock(workspace):
    """The lock of the workspace's tools, as the helper takes it: loaded from the workspace."""
    spec = importlib.util.spec_from_file_location('operation_lock', workspace / 'tools' / 'operation_lock.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.operation_lock(workspace)


if __name__ == '__main__':
    unittest.main()
