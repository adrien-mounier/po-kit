"""Two protections around the register: it refuses outside edits, and it is pushed to the backup. Ported
from protections.tests.ps1."""
import os
import re
import subprocess
import unittest

from helpers import (applied, new_workspace, po, read_json, set_proposal, snapshot, subject_operation, temporary_folder,
                     write_file, write_json)
from test_view import committed, unsaved


def git(*args):
    return subprocess.run(['git', *map(str, args)], capture_output=True, encoding='utf-8', check=True).stdout.strip()


def workspace_with_pending_subject(test):
    """A workspace whose register holds one committed subject, and where a new proposal is pending."""
    workspace = new_workspace(test)
    set_proposal(workspace, {'operations': [subject_operation()]})
    applied(test, workspace)
    set_proposal(workspace, {'operations': [subject_operation(title='Branch appointment booking')]})
    return workspace


def workspace_with_backup(test):
    """A new workspace whose remote, backup, is a folder: no network is needed. Gives the workspace and the backup."""
    workspace = new_workspace(test)
    backup = temporary_folder(test) / 'backup'
    git('init', '-q', '--bare', backup)
    git('-C', workspace, 'remote', 'add', 'backup', backup)
    set_proposal(workspace, {'operations': [subject_operation()]})
    return workspace, backup


def assert_refused_for_outside_edits(test, workspace, *files):
    """preview and apply must both refuse to run: every file listed and no other, a failure exit code, no
    file written and no commit made."""
    before = snapshot(workspace)
    head = git('-C', workspace, 'rev-parse', 'HEAD')
    for command in ('preview', 'apply'):
        run = po(workspace, command)
        test.assertEqual(1, run.returncode, f'exit code of {command}, with output: {run.stdout}')
        for file in files:
            test.assertRegex(run.stdout, '(?im)^- ' + re.escape(file) + '$', f'file listed by {command}')
        test.assertEqual(len(files), sum(line.startswith('- ') for line in run.stdout.splitlines()),
                         f'number of files listed by {command}, with output: {run.stdout}')
        test.assertEqual(before, snapshot(workspace), f'files of the workspace after {command}')
        test.assertEqual(head, git('-C', workspace, 'rev-parse', 'HEAD'), f'last commit after {command}')


class ProtectionsTests(unittest.TestCase):
    def test_preview_and_apply_refuse_to_run_when_a_record_was_modified_outside_the_register_tool_and_list_it(self):
        """Ported from protections.tests.ps1."""
        workspace = workspace_with_pending_subject(self)
        record = workspace / 'register' / 'subjects' / 'mobile-onboarding.json'
        record.write_bytes(record.read_bytes().replace(b'"now"', b'"later"'))

        assert_refused_for_outside_edits(self, workspace, 'modified: register/subjects/mobile-onboarding.json')

    def test_a_record_added_or_deleted_outside_the_register_tool_is_refused_the_same_way_each_file_named_with_what_happened_to_it(self):
        """Ported from protections.tests.ps1."""
        workspace = workspace_with_pending_subject(self)
        (workspace / 'register' / 'subjects' / 'mobile-onboarding.json').unlink()
        write_file(workspace / 'register' / 'commitments' / '2026' / '2026-001.json', '{}')
        write_file(workspace / 'register' / 'commitments' / '2026' / '2026-002.json', '{}')

        assert_refused_for_outside_edits(self, workspace, 'deleted: register/subjects/mobile-onboarding.json',
                                         'added: register/commitments/2026/2026-001.json', 'added: register/commitments/2026/2026-002.json')

    def test_differences_outside_the_register_such_as_a_new_inbox_note_or_a_pending_proposal_do_not_cause_the_refusal(self):
        """Ported from protections.tests.ps1."""
        workspace = workspace_with_pending_subject(self)
        write_file(workspace / 'inbox' / 'call-with-the-tech-lead.md', 'The tech lead confirms the release date on Friday.')
        with open(workspace / 'settings.json', 'ab') as settings:
            settings.write(b'\n')
        (workspace / 'views' / 'weekly' / '.gitkeep').unlink()

        for command in ('preview', 'apply'):
            run = po(workspace, command)
            self.assertEqual(0, run.returncode, f'exit code of {command}, with output: {run.stdout}')
        self.assertTrue((workspace / 'register' / 'subjects' / 'branch-appointment-booking.json').exists(), 'the proposal was not applied')

    def test_after_apply_the_commit_is_pushed_to_the_backup_when_the_workspace_has_a_remote(self):
        """Ported from protections.tests.ps1."""
        workspace, backup = workspace_with_backup(self)

        run = applied(self, workspace)

        self.assertEqual(git('-C', workspace, 'rev-parse', 'HEAD'), git('--git-dir', backup, 'rev-parse', 'refs/heads/main'), 'last commit of the backup')
        self.assertIn('register/subjects/mobile-onboarding.json', git('--git-dir', backup, 'show', '--name-only', '--format=', 'refs/heads/main').splitlines(),
                      'the last commit of the backup')
        self.assertRegex(run.stdout, "(?i)Pushed to 'backup'", 'output')

    def test_the_push_to_the_backup_cannot_wait_for_a_password_git_and_its_credential_manager_are_told_not_to_ask(self):
        """Ported from protections.tests.ps1."""
        workspace, backup = workspace_with_backup(self)
        # The hook that git runs before a push writes down what the push was told.
        hook = workspace / '.git' / 'hooks' / 'pre-push'
        write_file(hook, '#!/bin/sh\necho "$GIT_TERMINAL_PROMPT $GCM_INTERACTIVE" > .git/told-to-the-push.txt\n')
        hook.chmod(0o755)

        # On a machine that lets them ask.
        run = po(workspace, 'apply', env=dict(os.environ, GIT_TERMINAL_PROMPT='1', GCM_INTERACTIVE='always'))

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, "(?i)Pushed to 'backup'", 'output')
        self.assertEqual('0 never', (workspace / '.git' / 'told-to-the-push.txt').read_text(encoding='utf-8').strip(),
                         'whether git may ask in the terminal, and its credential manager in a window')

    def test_apply_commits_the_settings_and_the_connections_with_the_rest_so_that_a_change_to_them_reaches_the_backup(self):
        """Ported from protections.tests.ps1."""
        workspace = new_workspace(self)
        settings = read_json(workspace / 'settings.json')
        settings['sponsor']['name'] = 'The sponsor'
        write_json(workspace / 'settings.json', settings)
        # A collect writes there what the verification of a connector gave.
        connections = read_json(workspace / 'connections.json')
        connections['tracker'] = {'mode': 'connector', 'connector': 'Example Bank tracker', 'verified': {'result': 'ok', 'on': '2026-03-02'}}
        write_json(workspace / 'connections.json', connections)
        set_proposal(workspace, {'operations': [subject_operation()]})

        applied(self, workspace)

        for file in ('settings.json', 'connections.json'):
            self.assertIn(file, committed(workspace), 'the last commit')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_with_no_remote_apply_does_not_try_to_push_and_says_so_without_alarm(self):
        """Ported from protections.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation()]})

        run = applied(self, workspace)

        self.assertRegex(run.stdout, r'(?im)^Not pushed: the workspace has no remote\.$', 'output')
        # The summary of the check counts errors and warnings: it is not about the push.
        said = '\n'.join(line for line in run.stdout.splitlines() if not line.startswith('Check: '))
        self.assertNotRegex(said, '(?i)warning|fail|fatal|error', 'the output is alarming')

    def test_when_the_push_fails_apply_warns_and_still_succeeds_the_commit_exists_in_the_workspace(self):
        """Ported from protections.tests.ps1."""
        workspace = new_workspace(self)
        git('-C', workspace, 'remote', 'add', 'backup', temporary_folder(self) / 'backup-that-does-not-exist')
        set_proposal(workspace, {'operations': [subject_operation()]})

        run = applied(self, workspace)

        self.assertRegex(run.stdout, "(?im)^Warning: the push to 'backup' failed", 'output')
        self.assertIn('register/subjects/mobile-onboarding.json', committed(workspace), 'the last commit')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')


if __name__ == '__main__':
    unittest.main()
