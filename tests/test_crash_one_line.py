"""A program of the kit that meets an unexpected error says so in one line, its message, on the error
output, and fails with exit code 1, as Windows PowerShell's error did in the old tool (#59). Since
the move to Python the same errors printed a Python traceback of a dozen lines, which an agent may
read as the kit being broken. This is a listed difference from the old tool, not a copy: PowerShell
printed its error with the line of the script that failed."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import KIT_ROOT, git, new_kit_only, new_workspace

sys.dont_write_bytecode = True
NOW = '2026-03-02T08:30:00+01:00'
IDENTITY = {'GIT_AUTHOR_NAME': 'PO Kit tests', 'GIT_COMMITTER_NAME': 'PO Kit tests',
            'GIT_AUTHOR_EMAIL': 'tests@example.com', 'GIT_COMMITTER_EMAIL': 'tests@example.com'}


def start(program, *args, env=None):
    return subprocess.run([sys.executable, '-B', str(program), *map(str, args)], capture_output=True, env=dict(os.environ, **(env or {})))


@new_kit_only("a listed difference: the new kit says an unexpected error in one line, where the old tool printed "
              "Windows PowerShell's error with the line of the script and where it stood")
class CrashTests(unittest.TestCase):
    def assertOneLine(self, done, holds):
        said = done.stderr.decode('utf-8', 'replace')
        self.assertEqual(1, done.returncode, said)
        self.assertNotIn('Traceback', said)
        lines = said.strip().splitlines()
        self.assertEqual(1, len(lines), said)
        self.assertIn(holds, lines[0])

    def test_the_register_tool_says_in_one_line_that_a_record_file_cannot_be_read(self):
        workspace = new_workspace(self)
        broken = workspace / 'register' / 'subjects' / 'mobile-onboarding.json'
        broken.parent.mkdir(parents=True, exist_ok=True)
        broken.write_text('{ "id": "mobile-onboarding", ', encoding='utf-8')
        git(workspace, 'add', '-A')
        git(workspace, 'commit', '-qm', 'A record edited by hand')

        for program in ('register.py', 'po.py'):
            with self.subTest(program):
                self.assertOneLine(start(workspace / 'tools' / program, 'export', '2026-03-01', '-Now', NOW), 'Expecting')

    def test_the_dailys_helper_says_in_one_line_that_a_record_cannot_be_read(self):
        workspace = new_workspace(self)
        (workspace / 'register' / 'subjects' / 'mobile-onboarding.json').mkdir(parents=True)

        self.assertOneLine(start(workspace / 'tools' / 'review.py', 'context'), 'mobile-onboarding.json')

    def test_the_launcher_says_in_one_line_that_it_cannot_open_the_lock(self):
        workspace = new_workspace(self)
        (workspace / 'state' / 'operation.lock').mkdir(parents=True)

        done = start(workspace / 'tools' / 'po.py', 'check', '-Now', NOW)

        self.assertOneLine(done, 'operation.lock')

    def test_the_installer_says_in_one_line_that_it_cannot_create_the_workspace(self):
        temporary = tempfile.TemporaryDirectory(prefix='po-kit-tests-crash ')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / 'a file').write_text('not a folder', encoding='utf-8')

        done = start(KIT_ROOT / 'workspace-template' / 'tools' / 'install.py', '-Workspace', root / 'a file' / 'workspace',
                     '-SkillsFolder', root / 'skills', env=IDENTITY)

        self.assertOneLine(done, 'workspace')

    def test_the_scenario_runner_says_in_one_line_that_it_cannot_print_the_name_of_a_scenario(self):
        # A lone surrogate: a name no text in UTF-8 can hold, which the runner prints before it runs the scenario.
        done = start(KIT_ROOT / 'scenarios' / 'run.py', '-Agent', 'no agent', 'scenario-\udc80')

        self.assertOneLine(done, 'surrogates not allowed')


if __name__ == '__main__':
    unittest.main()
