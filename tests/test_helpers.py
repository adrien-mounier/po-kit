"""The shared helper of the Python tests: a temporary workspace like the one helpers.ps1 builds."""
import subprocess
import unittest

from helpers import KIT_ROOT, new_workspace


def files_under(folder):
    """Every file under a folder, as a path relative to it, with its bytes; git's own folder aside."""
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob('*')
        if path.is_file() and '.git' not in path.relative_to(folder).parts
    }


class NewWorkspaceTests(unittest.TestCase):
    def test_the_workspace_is_the_kits_template_under_version_control_and_goes_away_after_the_test(self):
        workspace = new_workspace(self)

        template = files_under(KIT_ROOT / 'workspace-template')
        self.assertIn('tools/register.ps1', template)
        self.assertEqual(template, files_under(workspace))
        git = lambda *args: subprocess.run(['git', '-C', str(workspace), *args], capture_output=True, text=True, check=True).stdout
        self.assertEqual(sorted(template), sorted(git('ls-files').splitlines()))
        self.assertEqual('', git('status', '--porcelain'))
        self.assertEqual(1, len(git('log', '--format=%H').splitlines()))

        self.doCleanups()
        self.assertFalse(workspace.exists())


if __name__ == '__main__':
    unittest.main()
