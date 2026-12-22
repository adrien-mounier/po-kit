"""The migration: when a workspace made by an earlier kit updates, its data moves to the kit's new shape,
in one commit after the update's.

The workspace it starts from is tests/fixtures/workspace-before-step-4: saved once by the kit as it
stood before step 4, at format 1, and opened here with git clone. make.py beside it says how it was
made and what it holds. A move of the migration proves itself in a test file of its own,
tests/test_migration_<move>.py, from fixture_workspace and updated below."""
import os
import stat
import sys
import unittest

from helpers import (FIXTURES, IDENTITY, KIT, committed, edit_json, git, install, read_json, snapshot, subject_record, succeeded,
                     temporary_folder, write_file)
from test_install import new_kit, save_kit

sys.dont_write_bytecode = True


def fixture_workspace(test):
    """A clone of the workspace saved before step 4, for one test, with no remote to push to."""
    workspace = temporary_folder(test) / 'workspace'
    git(workspace.parent, 'clone', '-q', '-c', 'core.autocrlf=false', FIXTURES / 'workspace-before-step-4' / 'workspace.bundle', workspace)
    git(workspace, 'remote', 'remove', 'origin')
    return workspace


def updated(workspace, kit=KIT):
    """Runs the installer of a kit over the workspace, as the PO updates it."""
    return install(kit, '-Workspace', workspace, '-SkillsFolder', workspace.parent / 'skills', env=dict(os.environ, **IDENTITY))


def subjects(workspace, since):
    """The subjects of the commits made since a commit, oldest first."""
    return git(workspace, 'log', '--reverse', '--format=%s', f'{since}..HEAD').splitlines()


class MigrationTests(unittest.TestCase):
    def test_updating_a_workspace_at_format_1_commits_one_migration_after_the_update_prints_its_summary_and_moves_the_settings_to_format_2_and_check_passes(self):
        workspace = fixture_workspace(self)
        before = git(workspace, 'rev-parse', 'HEAD').strip()

        run = updated(workspace)

        self.assertEqual(0, run.returncode, f'exit code of the update, with output: {run.stdout}')
        made = subjects(workspace, before)
        self.assertEqual(2, len(made), f'commits of the update: {made}')
        self.assertRegex(made[0], '^Update PO Kit to ')
        self.assertEqual('Migrate the workspace to format 2', made[1])
        self.assertIn('The workspace moved to format 2, in a commit after the update.', run.stdout)
        self.assertEqual(2, read_json(workspace / 'settings.json')['format_version'], 'format of the settings')
        moved = git(workspace, 'show', '--name-only', '--format=', 'HEAD').split()
        self.assertIn('settings.json', moved, 'files of the migration commit')
        self.assertEqual([], [name for name in moved if name.startswith('tools/') or name in ('AGENTS.md', 'CLAUDE.md', '.gitignore')],
                         'files the kit owns in the migration commit')
        self.assertEqual('', git(workspace, 'status', '--porcelain'), 'changes left out of the commits')
        succeeded(self, workspace, 'check', '-Today', '2026-03-05')
        succeeded(self, workspace, 'verify', 'views/sent/portfolio-harbour-bank.md', '--historical')

        # A second update finds the format at 2: it moves nothing and commits nothing.
        files, head = snapshot(workspace), git(workspace, 'rev-parse', 'HEAD')
        again = updated(workspace)
        self.assertEqual(0, again.returncode, f'exit code of the second update, with output: {again.stdout}')
        self.assertNotIn('format 2', again.stdout)
        self.assertEqual(head, git(workspace, 'rev-parse', 'HEAD'), 'commits of the second update')
        self.assertEqual(files, snapshot(workspace), 'files of the workspace after the second update')

    def test_with_an_unsaved_change_in_the_register_the_update_stops_with_the_reason_and_changes_nothing(self):
        workspace = fixture_workspace(self)
        subject = workspace / 'register' / 'subjects' / 'mobile-onboarding.json'
        subject.write_bytes(subject.read_bytes().replace(b'"Mobile onboarding"', b'"Mobile onboarding, edited by hand"'))
        files, head = snapshot(workspace, leave_out=()), git(workspace, 'rev-parse', 'HEAD')

        run = updated(workspace)

        self.assertEqual(1, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)The register differs from its last commit')
        self.assertIn('register/subjects/mobile-onboarding.json', run.stdout)
        self.assertIn('Nothing was updated.', run.stdout)
        self.assertEqual(files, snapshot(workspace, leave_out=()), 'files of the workspace')
        self.assertEqual(head, git(workspace, 'rev-parse', 'HEAD'), 'commits of the workspace')
        self.assertFalse((workspace.parent / 'skills').exists(), 'the routines were installed')

    def test_with_an_unsaved_change_in_a_file_the_migration_writes_the_update_stops_naming_it_but_not_for_the_open_questions_which_it_commits_as_apply_does(self):
        workspace = fixture_workspace(self)
        edit_json(workspace / 'settings.json', lambda settings: settings.update(sponsor={'name': 'The new sponsor', 'email': 'sponsor@example.com'}))
        # The agent rewrites its open questions at any time, and the next apply commits them.
        edit_json(workspace / 'state' / 'questions.json', lambda questions: questions.update(last_briefing='2026-03-04'))
        files, head = snapshot(workspace, leave_out=()), git(workspace, 'rev-parse', 'HEAD').strip()

        run = updated(workspace)

        self.assertEqual(1, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertIn('- settings.json', run.stdout)
        self.assertNotIn('questions.json', run.stdout)
        self.assertIn('Nothing was updated.', run.stdout)
        self.assertEqual(files, snapshot(workspace, leave_out=()), 'files of the workspace')
        self.assertEqual(head, git(workspace, 'rev-parse', 'HEAD').strip(), 'commits of the workspace')
        self.assertFalse((workspace.parent / 'skills').exists(), 'the routines were installed')

        # The settings saved by the PO, the update goes on, and the migration commits the open questions as they are.
        git(workspace, 'commit', '-q', '-m', 'The new sponsor', '--', 'settings.json')

        run = updated(workspace)

        self.assertEqual(0, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertIn('state/questions.json', committed(workspace), 'files of the migration commit')
        self.assertEqual('2026-03-04', read_json(workspace / 'state' / 'questions.json')['last_briefing'], 'the open questions')
        self.assertEqual('', git(workspace, 'status', '--porcelain'), 'changes left out of the commits')

    def test_a_failure_inside_the_migration_leaves_the_workspace_as_it_was_and_the_installer_run_again_once_the_cause_is_fixed_migrates_it(self):
        workspace = fixture_workspace(self)
        files, head = snapshot(workspace, leave_out=()), git(workspace, 'rev-parse', 'HEAD').strip()
        # A kit with one more move, which renames a subject; it fails at first.
        kit = new_kit(self)
        move = kit / 'workspace-template' / 'tools' / 'moves' / 'zz-test.py'
        renames = ('"""Renames a subject, for the test of the migration."""\n'
                   'def move(w):\n'
                   "    w.records['register/subjects/mobile-onboarding.json']['title'] += ' (moved)'\n")
        write_file(move, renames + "    raise RuntimeError('The move fails on purpose.')\n")
        save_kit(kit, 'v1')

        run = updated(workspace, kit)

        self.assertEqual(1, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertIn('The move fails on purpose.', run.stdout)
        self.assertIn('Nothing was updated.', run.stdout)
        self.assertEqual(files, snapshot(workspace, leave_out=()), 'files of the workspace after a move failed')
        self.assertEqual(head, git(workspace, 'rev-parse', 'HEAD').strip(), 'commits of the workspace after a move failed')

        # The move corrected, the settings cannot be written: the update is undone too, so that the old kit keeps working on its data.
        write_file(move, renames + "    return ['Mobile onboarding was renamed.']\n")
        save_kit(kit, 'v2')
        settings = workspace / 'settings.json'
        os.chmod(settings, stat.S_IREAD)

        run = updated(workspace, kit)

        self.assertEqual(1, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertIn('The update was undone', run.stdout)
        self.assertEqual(files, snapshot(workspace, leave_out=()), 'files of the workspace after the migration failed to write')
        self.assertEqual(head, git(workspace, 'rev-parse', 'HEAD').strip(), 'commits of the workspace after the migration failed to write')
        self.assertFalse((workspace.parent / 'skills').exists(), 'the routines were installed')

        # Run again once the settings can be written: the update and the migration are committed, with what the move says.
        os.chmod(settings, stat.S_IREAD | stat.S_IWRITE)

        run = updated(workspace, kit)

        self.assertEqual(0, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertIn('  Mobile onboarding was renamed.', run.stdout)
        self.assertEqual(['Update PO Kit to v2', 'Migrate the workspace to format 2'], subjects(workspace, head), 'commits of the update run again')
        self.assertEqual('Mobile onboarding (moved)', subject_record(workspace)['title'])
        self.assertTrue({'register/subjects/mobile-onboarding.json', 'settings.json'} <= set(committed(workspace)), 'files of the migration commit')


if __name__ == '__main__':
    unittest.main()
