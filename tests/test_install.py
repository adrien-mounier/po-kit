"""What the installer in Python brings that the old one did not: it stops with its reason when git
is missing, and it prints the PO's own folder names whole, accents included, whatever the console.
The rest of the installer is judged by install.tests.ps1, unchanged. Each test starts the installer
with the Python the tests run on, so that it runs the same on Windows and on a Mac."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import KIT_ROOT

sys.dont_write_bytecode = True
INSTALLER = KIT_ROOT / 'workspace-template' / 'tools' / 'install.py'
# The installer commits as whoever git knows on the machine; a test machine may know nobody.
IDENTITY = {'GIT_AUTHOR_NAME': 'PO Kit tests', 'GIT_COMMITTER_NAME': 'PO Kit tests',
            'GIT_AUTHOR_EMAIL': 'tests@example.com', 'GIT_COMMITTER_EMAIL': 'tests@example.com'}


def install(workspace, skills, env):
    return subprocess.run([sys.executable, '-B', str(INSTALLER), '-Workspace', str(workspace), '-SkillsFolder', str(skills)],
                          capture_output=True, env=env)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='po-kit-tests-install ')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_on_a_machine_without_git_the_installer_stops_before_it_writes_anything_and_says_the_kit_needs_it(self):
        git = {'git', 'git.exe'}
        path = os.pathsep.join(folder for folder in os.environ['PATH'].split(os.pathsep)
                               if folder and not any((Path(folder) / name).is_file() for name in git))
        workspace, skills = self.root / 'Example Bank workspace', self.root / 'agent skills'

        run = install(workspace, skills, dict(os.environ, PATH=path, **IDENTITY))

        said = run.stdout.decode('utf-8')
        self.assertEqual(1, run.returncode, said + run.stderr.decode('utf-8', 'replace'))
        self.assertIn('The kit needs git', said)
        self.assertIn('Nothing was installed.', said)
        self.assertFalse(workspace.exists(), 'a workspace was created')
        self.assertFalse(skills.exists(), 'a skills folder was created')

    def test_a_workspace_whose_folder_names_hold_accents_installs_and_the_installer_prints_them_whole(self):
        workspace, skills = self.root / "Réunion d'équipe" / 'espace PO', self.root / 'compétences'

        run = install(workspace, skills, dict(os.environ, **IDENTITY))

        said = run.stdout.decode('utf-8')
        self.assertEqual(0, run.returncode, said + run.stderr.decode('utf-8', 'replace'))
        self.assertIn(f'  Workspace: {workspace}\n', said.replace('\r\n', '\n'))
        self.assertIn(f', in {skills}\n', said.replace('\r\n', '\n'))
        self.assertTrue((workspace / 'tools' / 'register.ps1').is_file(), 'the register tool was not installed')


if __name__ == '__main__':
    unittest.main()
