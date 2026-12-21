"""The shared helpers of the tests: a temporary workspace like the one the PowerShell tests built, the
old kit taken from the repository's history, and a refused proposal through the launcher."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

from helpers import (KIT, KIT_ROOT, OLD_KIT, assert_refused, git, new_workspace, old_kit, read_json, set_proposal, snapshot,
                     subject_operation, temporary_folder, workspace_with_week)


class NewWorkspaceTests(unittest.TestCase):
    def test_the_workspace_is_the_kits_template_under_version_control_and_goes_away_after_the_test(self):
        workspace = new_workspace(self)

        template = snapshot(KIT / 'workspace-template', leave_out=())
        self.assertIn('tools/definitions/subject.json', template)
        self.assertEqual(template, snapshot(workspace, leave_out=()))
        self.assertEqual(sorted(template), sorted(git(workspace, 'ls-files').splitlines()))
        self.assertEqual('', git(workspace, 'status', '--porcelain'))
        self.assertEqual(1, len(git(workspace, 'log', '--format=%H').splitlines()))

        self.doCleanups()
        self.assertFalse(workspace.exists())

    def test_the_workspace_of_a_week_holds_the_records_of_two_collects_and_each_test_has_its_own_copy(self):
        first, second = workspace_with_week(self), workspace_with_week(self)

        self.assertNotEqual(first, second)
        self.assertEqual('closed', read_json(first / 'register' / 'subjects' / 'paper-statements.json')['status'])
        self.assertEqual('C-2026-001', read_json(first / 'register' / 'decisions' / '2026' / 'D-2026-005.json')['supersedes'])
        self.assertEqual(snapshot(first), snapshot(second))
        self.assertEqual(['Apply proposal: 7 operation(s)', 'Apply proposal: 16 operation(s)', 'Empty workspace'],
                         git(first, 'log', '--format=%s').splitlines())

    def test_the_workspaces_built_once_for_all_tests_leave_the_temporary_folder_when_the_run_ends(self):
        """The week and the steering workspace, git's read-only files included."""
        temporary = temporary_folder(self)
        run = subprocess.run([sys.executable, '-B', '-c', 'import helpers, test_steering; print(helpers.built_week()); print(test_steering.built_steering())'],
                             cwd=Path(__file__).parent, env=dict(os.environ, TMP=str(temporary), TEMP=str(temporary), TMPDIR=str(temporary)),
                             capture_output=True, encoding='utf-8')

        self.assertEqual(0, run.returncode, run.stderr)
        built = [Path(line) for line in run.stdout.splitlines()]
        self.assertEqual(2, len(built), f'workspaces built, with output: {run.stdout}')
        for workspace in built:
            self.assertTrue(workspace.is_relative_to(temporary), f'{workspace} is built outside the temporary folder {temporary}')
        self.assertEqual([], os.listdir(temporary), 'what the run left in the temporary folder')


class LauncherHelperTests(unittest.TestCase):
    def test_a_proposal_refused_by_preview_and_apply_through_the_launcher_writes_nothing(self):
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(horizon='someday')]})

        assert_refused(self, workspace, 'horizon')
        with self.assertRaises(AssertionError):
            assert_refused(self, workspace, 'horizon', 'a reason the kit does not give')



class OldKitTests(unittest.TestCase):
    def test_the_old_kit_is_a_clone_of_the_kit_at_the_fixed_point_with_its_launcher_in_powershell(self):
        kit = old_kit()

        self.assertEqual(OLD_KIT, git(kit, 'describe', '--tags', '--always', '--dirty').strip())
        self.assertTrue((kit / 'workspace-template' / 'tools' / 'po.ps1').is_file())
        self.assertFalse((kit / 'workspace-template' / 'tools' / 'po.py').exists())
        self.assertTrue((kit / 'install.ps1').is_file() and (kit / 'scenarios' / 'run.ps1').is_file())
        self.assertNotEqual(KIT_ROOT, kit)


if __name__ == '__main__':
    unittest.main()
