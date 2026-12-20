"""The operation lock, on Windows and on a Mac: the launcher, tools/po.py, runs one operation at a
time on a workspace. Each test drives the launcher with the Python the tests run on, and a command
in Python added to the workspace, so that it needs no PowerShell."""
import os
import subprocess
import sys
import time
import unittest

from helpers import new_kit_only, new_workspace

sys.dont_write_bytecode = True
RUNNING = 'A PO Kit operation is running on this workspace. Nothing was done. Run the command again once it has ended.'
HOLD = '''"""Holds the operation until state/release exists, then takes state/held away. A test command."""
import subprocess
import sys
import time


def run(r):
    if 'inner' in r.arguments:
        print('inner ran')
        return 0
    if 'nested' in r.arguments:
        nested = subprocess.run([sys.executable, '-B', str(r.tools / 'po.py'), 'hold', 'inner'])
        print(f'nested exit {nested.returncode}', flush=True)
    (r.workspace / 'state' / 'held').write_text('')
    while not (r.workspace / 'state' / 'release').exists():
        time.sleep(0.1)
    (r.workspace / 'state' / 'held').unlink()
'''


@new_kit_only("the new lock, the system's own file lock: each test holds it with a command written in Python, which the "
              'old register tool cannot run')
class OperationLockTests(unittest.TestCase):
    def setUp(self):
        self.workspace = new_workspace(self)
        (self.workspace / 'tools' / 'commands' / 'hold.py').write_text(HOLD, encoding='ascii')

    def launch(self, *args, env=None):
        return subprocess.run([sys.executable, '-B', str(self.workspace / 'tools' / 'po.py'), *args],
                              capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)

    def hold(self, *args):
        """Starts an operation that runs until the test releases it; returns once it holds the lock."""
        process = subprocess.Popen([sys.executable, '-B', str(self.workspace / 'tools' / 'po.py'), 'hold', *args],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                                   errors='replace')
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

    def test_a_second_operation_is_refused_with_the_sentence_of_today_and_runs_nothing(self):
        holding = self.hold()

        refused = self.launch('hold', 'inner')
        self.assertEqual(1, refused.returncode)
        self.assertEqual(RUNNING, refused.stdout.strip())
        self.assertEqual('', refused.stderr)

        self.assertEqual(0, self.release(holding)[0])
        run = self.launch('hold', 'inner')
        self.assertEqual(0, run.returncode, run.stdout + run.stderr)
        self.assertEqual('inner ran', run.stdout.strip())

    def test_a_command_the_running_operation_starts_itself_is_let_through_by_its_token_and_no_other(self):
        code, output = self.release(self.hold('nested'))
        self.assertEqual(0, code, output)
        self.assertEqual(['inner ran', 'nested exit 0'], output.splitlines())

        (self.workspace / 'state' / 'release').unlink()
        holding = self.hold()
        lock = (self.workspace / 'state' / 'operation.lock').read_text(encoding='ascii')
        token = lock.split('"token":"')[1].split('"')[0]
        let_through = self.launch('hold', 'inner', env=dict(os.environ, PO_KIT_LOCK_TOKEN=token))
        self.assertEqual(0, let_through.returncode, let_through.stdout + let_through.stderr)
        stranger = self.launch('hold', 'inner', env=dict(os.environ, PO_KIT_LOCK_TOKEN='0' * 32))
        self.assertEqual((1, RUNNING), (stranger.returncode, stranger.stdout.strip()))
        self.assertEqual(0, self.release(holding)[0])

    def test_a_holder_that_crashed_leaves_a_file_that_blocks_nothing(self):
        holding = self.hold()
        holding.kill()
        holding.wait(timeout=60)
        holding.stdout.close()  # the command it started still runs

        self.assertTrue((self.workspace / 'state' / 'operation.lock').exists())
        run = self.launch('hold', 'inner')
        self.assertEqual(0, run.returncode, run.stdout + run.stderr)
        self.assertEqual('inner ran', run.stdout.strip())

        # Ended before the workspace goes: once it is gone, the command would wait for ever.
        (self.workspace / 'state' / 'release').write_text('')
        deadline = time.monotonic() + 60
        while (self.workspace / 'state' / 'held').exists():
            self.assertLess(time.monotonic(), deadline, 'the command the launcher started never ended')
            time.sleep(0.1)


if __name__ == '__main__':
    unittest.main()
