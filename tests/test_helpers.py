"""The shared helpers of the tests: a temporary workspace like the one the PowerShell tests built, the
old kit taken from the repository's history, and a refused proposal through the launcher."""
import subprocess
import unittest

from helpers import (KIT, KIT_ROOT, OLD_KIT, assert_refused, new_workspace, old_kit, read_json, set_proposal,
                     snapshot, subject_operation, workspace_with_week)


def git(folder, *args):
    return subprocess.run(['git', '-C', str(folder), *args], capture_output=True, text=True, check=True).stdout


class NewWorkspaceTests(unittest.TestCase):
    def test_the_workspace_is_the_kits_template_under_version_control_and_goes_away_after_the_test(self):
        workspace = new_workspace(self)

        template = snapshot(KIT / 'workspace-template', leave_out=())
        self.assertIn('tools/register.ps1', template)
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
