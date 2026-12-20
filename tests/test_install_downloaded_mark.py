"""On Windows, a file of the kit marked as downloaded from the internet keeps that mark once installed
(#59): the mark is what the machine's execution policy reads. Python's own copy keeps it from Python
3.12 only, and the installer runs on whichever Python uv picks, so it copies the mark itself. Run
this file with an older Python, as uv run --python 3.11, to see the copy without it."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import KIT_ROOT

sys.dont_write_bytecode = True
IDENTITY = {'GIT_AUTHOR_NAME': 'PO Kit tests', 'GIT_COMMITTER_NAME': 'PO Kit tests',
            'GIT_AUTHOR_EMAIL': 'tests@example.com', 'GIT_COMMITTER_EMAIL': 'tests@example.com'}
# The mark Windows leaves on a file downloaded from the internet: its stream Zone.Identifier.
MARK = b'[ZoneTransfer]\r\nZoneId=3\r\nHostUrl=https://example.com/po-kit.zip\r\n'


@unittest.skipUnless(os.name == 'nt', "the mark of a downloaded file is Windows' own")
class DownloadedMarkTests(unittest.TestCase):
    def test_a_file_of_the_kit_marked_as_downloaded_keeps_its_mark_in_the_workspace_and_the_skills_folder(self):
        temporary = tempfile.TemporaryDirectory(prefix='po-kit-tests-mark ')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        # A clone of the kit, as the PO downloads it.
        kit = root / 'kit'
        shutil.copytree(KIT_ROOT / 'workspace-template', kit / 'workspace-template', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(KIT_ROOT / 'routines', kit / 'routines')
        env = dict(os.environ, **IDENTITY)
        for args in (['init', '-q'], ['add', '-A'], ['commit', '-q', '-m', 'Kit']):
            subprocess.run(['git', '-C', str(kit), *args], check=True, env=env)
        routine = next(path for path in sorted((kit / 'routines').iterdir()) if path.is_dir())
        reference = next(path for path in sorted((kit / 'routines').iterdir()) if path.is_file())
        marked = {kit / 'workspace-template' / 'tools' / 'templates' / 'steering.html': root / 'workspace' / 'tools' / 'templates' / 'steering.html',
                  routine / 'SKILL.md': root / 'skills' / routine.name / 'SKILL.md',
                  reference: root / 'skills' / reference.name}
        for source in marked:
            Path(f'{source}:Zone.Identifier').write_bytes(MARK)

        done = subprocess.run([sys.executable, '-B', str(kit / 'workspace-template' / 'tools' / 'install.py'),
                               '-Workspace', str(root / 'workspace'), '-SkillsFolder', str(root / 'skills')], capture_output=True, env=env)

        self.assertEqual(0, done.returncode, done.stdout.decode('utf-8', 'replace') + done.stderr.decode('utf-8', 'replace'))
        for installed in marked.values():
            self.assertEqual(MARK, Path(f'{installed}:Zone.Identifier').read_bytes() if Path(f'{installed}:Zone.Identifier').exists() else None,
                             f'{installed} lost the mark of a downloaded file')


if __name__ == '__main__':
    unittest.main()
