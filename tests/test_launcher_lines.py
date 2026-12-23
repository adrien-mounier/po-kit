"""The launcher prints its own messages as the launcher in PowerShell printed them with Write-Host:
each line ended with a line feed alone (#59, QA gate of phase 1)."""
import subprocess
import sys
import unittest

from helpers import new_workspace

sys.dont_write_bytecode = True


class LauncherLineTests(unittest.TestCase):
    def test_a_message_of_the_launcher_ends_with_a_line_feed_alone(self):
        tools = new_workspace(self) / 'tools'

        done = subprocess.run([sys.executable, '-B', str(tools / 'po.py'), 'check', '-DeferMorning'], capture_output=True)

        self.assertEqual(1, done.returncode)
        self.assertEqual(b'-DeferMorning goes with a save only: apply, wiki save, dayplan agree or dayplan progress. Nothing was done. '
                         b'To write the day page, run morning.\n', done.stdout)


if __name__ == '__main__':
    unittest.main()
