"""The restore: the PO picks a backup, reads what they would lose, says yes, and has their workspace as
it was that day, or on a new computer. Driven as the agent does, through the launcher's command restore
or, with no workspace yet, through the kit's own program."""
from functools import cache
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import unittest
import zipfile

from helpers import (IDENTITY, KIT, MESSAGE, add_inbox_note, edit_json, folder_of_the_run, git, install, link, po, read_json, record_operation, records_written,
                     set_proposal, snapshot, start, subject_operation, succeeded, temporary_folder, without_identity, write_file,
                     write_json)
from test_backup import exports, set_place
from test_migration import fixture_workspace

sys.dont_write_bytecode = True
MONDAY, WEDNESDAY, FRIDAY = '2026-03-09T18:10:00+01:00', '2026-03-11T18:10:00+01:00', '2026-03-13T09:15:00+01:00'
LATER = '2026-03-13T10:00:00+01:00'
# What .gitignore keeps out of a backup, and a restore leaves as it is: the launcher's own files.
THE_LAUNCHERS = ('state/operation.lock', 'state/morning-update.json', 'state/morning-view.json', 'state/backup-status.json')


@cache
def installed_workspace():
    """A workspace made by the installer, with one subject saved; built once for all tests."""
    root = folder_of_the_run('po-kit-tests-restore-')
    run = install(KIT, '-Workspace', root / 'workspace', '-SkillsFolder', root / 'skills', env=dict(os.environ, **IDENTITY))
    if run.returncode:
        raise AssertionError(f'the kit did not install: {run.stdout}')
    # The PO's days are those of the tests, not of the machine's time zone, which the installer writes.
    edit_json(root / 'workspace' / 'settings.json', lambda settings: settings.update(timezone='Europe/Paris'))
    git(root / 'workspace', 'config', 'user.name', 'PO Kit tests')
    git(root / 'workspace', 'config', 'user.email', 'tests@example.com')
    set_proposal(root / 'workspace', {'operations': [subject_operation()]})
    run = po(root / 'workspace', 'apply', '-Now', MONDAY)
    if run.returncode:
        raise AssertionError(f'the first save failed: {run.stdout}')
    return root / 'workspace'


def history(workspace):
    """The PO's history: every branch and tag, the branch they are on, and the commits."""
    return (git(workspace, 'for-each-ref', 'refs/heads', 'refs/tags'), git(workspace, 'symbolic-ref', '-q', 'HEAD', check=False),
            git(workspace, 'log', '--format=%H %s'))


def state(workspace, leave_out=THE_LAUNCHERS):
    """The whole workspace: every file by its fingerprint, what is not saved, and the history."""
    files = {name: hashlib.sha256(data).hexdigest() for name, data in snapshot(workspace, leave_out).items()}
    return files, git(workspace, 'status', '--porcelain', '--untracked-files=all'), history(workspace)


def whole(workspace):
    """Everything that a refused restore must leave: the files, the launcher's too, the history, with what a
    restore sets aside, git's settings, and nothing prepared."""
    return (*state(workspace, ('state/operation.lock',)), git(workspace, 'for-each-ref'), (workspace / '.git' / 'config').read_bytes(),
            (workspace / '.git' / 'po-kit-restore').exists())


def contents(copy):
    with zipfile.ZipFile(copy) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def write_backup(copy, held, about):
    """Writes a backup from what it holds, by name, its list giving the fingerprints of what is there."""
    listed = {name: {'sha256': hashlib.sha256(data).hexdigest(), 'modified': 1772000000} for name, data in held.items()}
    with zipfile.ZipFile(copy, 'w') as archive:
        for name, data in {**held, 'backup.json': json.dumps({**about, 'contents': listed}).encode()}.items():
            archive.writestr(name, data)


def rewritten(copy, files=None, **about):
    """Writes a backup again as someone could, some of its files and of its list replaced."""
    held = contents(copy)
    listed = json.loads(held.pop('backup.json'))
    write_backup(copy, {**held, **(files or {})}, {**listed, **about})


class RestoreCase(unittest.TestCase):
    after_the_backup = None  # The workspace and its backups once work_on ran, made once for the tests that start there.

    def setUp(self):
        self.root = temporary_folder(self)
        self.workspace, self.place = self.root / 'workspace', self.root / 'Backups'
        shutil.copytree(installed_workspace(), self.workspace)
        self.recorded(self.workspace)
        self.place.mkdir()
        set_place(self.workspace, '../Backups')

    def recorded(self, workspace):
        """Gives a workspace copied from the one installed an installation record of its own, as its installer would."""
        skills = self.root / f'skills of {workspace.name}'
        write_json(skills / 'po-kit-installation.json', {**read_json(installed_workspace().parent / 'skills' / 'po-kit-installation.json'),
                                                         'workspace': workspace.as_posix(), 'skills_folder': skills.as_posix()})
        git(workspace, 'config', 'po-kit.skills-folder', skills.as_posix())

    def worked_on(self):
        """Puts the test after Wednesday's backup and what the PO did since, and gives the backup's name."""
        if not RestoreCase.after_the_backup:
            copy = self.backup()
            self.work_on()
            made = folder_of_the_run('po-kit-tests-restore-') / 'made'
            shutil.copytree(self.root, made)
            RestoreCase.after_the_backup = made, copy
            return copy
        made, copy = RestoreCase.after_the_backup
        for folder in (self.workspace, self.place):
            shutil.rmtree(folder, onexc=lambda function, path, _: (os.chmod(path, stat.S_IWRITE | stat.S_IREAD), function(path)))
            shutil.copytree(made / folder.name, folder)
        self.recorded(self.workspace)
        return copy

    def backup(self, now=WEDNESDAY):
        """Makes the backup of a day, and gives its name."""
        return re.search(r'po-kit-backup-\S+\.zip', succeeded(self, self.workspace, 'backup', '-Now', now).stdout)[0]

    def save(self, kind, now):
        set_proposal(self.workspace, {'operations': [record_operation(kind)]})
        succeeded(self, self.workspace, 'apply', '-Now', now)

    def work_on(self):
        """What the PO does after the backup: two saves, and a note not saved."""
        self.save('commitment', '2026-03-12T10:00:00+01:00')
        self.save('risk', '2026-03-12T16:00:00+01:00')
        add_inbox_note(self.workspace, 'réunion du 12 mars.md')

    def preview(self, copy, now=FRIDAY):
        """What the preview prints, and the fingerprint it gives."""
        said = succeeded(self, self.workspace, 'restore', copy, '-Now', now).stdout
        return said, re.search(r'  restore (?:"[^"]+"|\S+) ([0-9a-f]{12})\b', said)[1]

    def restore(self, copy, now=FRIDAY):
        """Restores a backup, and gives what was printed and the name of the backup made before."""
        said = succeeded(self, self.workspace, 'restore', copy, self.preview(copy, now)[1], '-Now', now).stdout
        return said, re.search('To undo this restore: restore "(.+)"', said)[1]

    def refused(self, *words, reasons, now=FRIDAY):
        """A restore that fails with these reasons and leaves everything as it was; gives what it printed."""
        before = whole(self.workspace)
        run = po(self.workspace, 'restore', *words, '-Now', now)
        self.assertEqual(1, run.returncode, run.stdout)
        for reason in reasons:
            self.assertIn(reason, run.stdout)
        self.assertEqual(before, whole(self.workspace), f'what the refused restore changed; it said: {run.stdout}')
        return run.stdout


class RestoreTests(RestoreCase):
    def test_the_preview_says_the_day_the_time_and_what_is_lost_and_writes_nothing_and_the_restore_brings_the_workspace_back_as_it_was(self):
        write_file(self.workspace / 'inbox' / 'monday' / 'call.md', 'The sponsor called.')
        copy = self.backup()
        then = state(self.workspace)
        shutil.rmtree(self.workspace / 'inbox' / 'monday')
        self.work_on()
        now, backups = whole(self.workspace), sorted(self.place.iterdir())

        said, fingerprint = self.preview(copy)

        self.assertIn('You go back to Wednesday 11 March 2026, 18:10.', said)
        self.assertIn('2 changes saved since then disappear.', said)
        self.assertIn('1 file changed since then and never saved in the history disappears too: inbox/réunion du 12 mars.md', said)
        self.assertIn('Nothing was changed.', said)
        self.assertEqual(now, whole(self.workspace), 'the preview changed the workspace')
        self.assertEqual(backups, sorted(self.place.iterdir()))

        succeeded(self, self.workspace, 'restore', copy, fingerprint, '-Now', FRIDAY)

        self.assertEqual(then, state(self.workspace))
        self.assertFalse((self.workspace / '.git' / 'po-kit-restore').exists(), 'what the restore prepared was left')
        succeeded(self, self.workspace, 'check', '-Now', FRIDAY)
        self.save('decision', FRIDAY)
        self.assertEqual('D-2026-001 mobile-onboarding', records_written(self.workspace))

    def test_an_invitation_approved_before_a_restore_is_never_sent_again_on_that_yes_the_calendar_is_looked_in_first_and_the_po_told(self):
        draft = {'title': 'Pilot scope', 'start': '2026-03-18T14:00', 'end': '2026-03-18T15:00', 'online': True, 'text': '',
                 'people': [{'who': 'the tech lead', 'address': 'tech.lead@example.com', 'from': 'you, just now'}]}
        code_in = lambda said: re.search(r'code: ([0-9A-F]{6})\b', said)[1]
        invite = lambda *words, now, code=0: self.said(code, 'invitation', *words, now=now)
        for shown_in_the_backup in (True, False):
            with self.subTest(shown_in_the_backup=shown_in_the_backup):
                self.setUp()
                edit_json(self.workspace / 'connections.json', lambda connections: connections.update(calendar={'mode': 'connector', 'connector': 'day-grid'}))
                if shown_in_the_backup:
                    write_json(self.workspace / 'state' / 'invitation-draft.json', draft)
                    old = code_in(invite('show', now='2026-03-11T18:00:00+01:00'))
                copy = self.backup()
                write_json(self.workspace / 'state' / 'invitation-draft.json', draft)
                old = code_in(invite('show', now='2026-03-11T18:20:00+01:00'))
                invite('send', old, now='2026-03-11T18:30:00+01:00')
                invite('sent', 'ev-1', '2026-03-18T14:00:00+01:00', '2026-03-18T15:00:00+01:00', 'Pilot scope', 'tech.lead@example.com', now='2026-03-11T18:31:00+01:00')

                self.assertRegex(self.restore(copy)[0], 'Tell the PO.*invitations sent since')
                write_json(self.workspace / 'state' / 'invitation-draft.json', draft)
                self.assertNotIn('Create this one event', invite('send', old, now=LATER, code=1))
                self.assertIn('may have been sent already', invite('show', now=LATER, code=1))
                # None is there: the PO reads it again, and only what they answer now sends it.
                invite('absent', now=LATER)
                new = code_in(invite('show', now=LATER))
                self.assertNotEqual(old, new)
                invite('send', old, now='2026-03-13T10:05:00+01:00', code=1)
                self.assertIn('Create this one event', invite('send', new, now='2026-03-13T10:06:00+01:00'))

    def test_a_change_to_the_tracker_approved_before_a_restore_takes_a_new_code_after_it(self):
        write_file(self.workspace / 'exports' / 'tracker' / 'ONB-142.txt', 'Title: Scan screen\n')
        edit_json(self.workspace / 'connections.json', lambda connections: connections.update(tracker={'mode': 'folder', 'folder': 'exports/tracker'}))
        write_json(self.workspace / 'state' / 'backlog-changes.json', {'changes': [
            {'id': '1', 'kind': 'create', 'project': 'ONB', 'after': {'title': 'Progress bar'}, 'reason': 'Nothing says what is left.',
             'source': {'where': 'the PO, in conversation', 'read_on': '2026-03-11'}, 'state': 'approved'}]})
        code_in = lambda: re.search(r'code: ([0-9A-F]{6})\b', self.said(0, 'backlog', 'show', '1'))[1]
        old, copy = code_in(), self.backup()
        self.said(0, 'backlog', 'apply', '1', old)

        self.assertRegex(self.restore(copy)[0], 'changes to the tracker .*since')
        self.said(1, 'backlog', 'apply', '1', old, now=LATER)
        new = code_in()
        self.assertNotEqual(old, new)
        self.said(1, 'backlog', 'apply', '1', old, now=LATER)
        self.said(0, 'backlog', 'apply', '1', new, now=LATER)
        self.said(1, 'backlog', 'apply', '1', new, now=LATER)

    def said(self, code, *words, now=WEDNESDAY):
        run = po(self.workspace, *words, '-Now', now)
        self.assertEqual(code, run.returncode, run.stdout)
        return run.stdout

    def test_after_a_restore_the_lines_that_wait_for_the_po_are_those_of_the_backup(self):
        first, newer = ({**record_operation('commitment', title=title), 'interpreted': True} for title in ('Send the test plan', 'Order the devices'))
        set_proposal(self.workspace, {'operations': [first]})
        succeeded(self, self.workspace, 'apply', 'plain', '-Now', WEDNESDAY)
        copy = self.backup()
        set_proposal(self.workspace, {'operations': [first, newer]})
        succeeded(self, self.workspace, 'preview', '-Now', FRIDAY)
        said, fingerprint = self.preview(copy)
        succeeded(self, self.workspace, 'restore', copy, fingerprint, '-Now', FRIDAY)

        # The next collect: it is asked for the line of the backup, and not for the newer one, which the PO went back on.
        set_proposal(self.workspace, {'collected_at': FRIDAY, 'operations': []})
        run = po(self.workspace, 'preview', '-Now', FRIDAY)
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('- Send the test plan', run.stdout)
        self.assertNotIn('Order the devices', run.stdout)
        set_proposal(self.workspace, {'collected_at': FRIDAY, 'operations': [first]})
        succeeded(self, self.workspace, 'preview', '-Now', FRIDAY)

    def test_restoring_the_backup_made_before_the_restore_undoes_it_and_no_later_backup_deletes_it(self):
        copy = self.worked_on()
        git(self.workspace, 'branch', 'an-idea')
        git(self.workspace, 'tag', '-a', '-m', 'The pilot', 'pilot')
        os.chmod(self.workspace / 'inbox' / 'réunion du 12 mars.md', stat.S_IREAD)
        before = state(self.workspace)

        _, undo = self.restore(copy)

        self.assertNotEqual(before, state(self.workspace))
        said = succeeded(self, self.workspace, 'restore').stdout
        self.assertIn(f'- Friday 13 March 2026, 09:15, before the restore of Wednesday 11 March 2026, 18:10: {os.path.basename(undo)}', said)
        self.assertIn(f'- Wednesday 11 March 2026: {copy}', said)
        succeeded(self, self.workspace, 'backup', '-Now', '2028-06-01T18:00:00+01:00')
        self.assertTrue(os.path.exists(undo), 'the days kept deleted the backup made before a restore')

        self.assertIn('2 changes that this workspace no longer has come back.', self.preview(undo, LATER)[0])
        self.restore(undo, LATER)

        self.assertEqual(before, state(self.workspace))

    def test_the_copy_an_update_makes_first_is_listed_as_such_and_restored_and_no_later_backup_deletes_it(self):
        copy = self.backup()
        before = state(self.workspace)
        kept = copy.replace('.zip', '-before-update-1.10.zip')
        os.rename(self.place / copy, self.place / kept)
        self.work_on()

        self.assertIn(f'- Wednesday 11 March 2026, before the update to version 1.10: {kept}', succeeded(self, self.workspace, 'restore').stdout)
        self.restore(kept)

        self.assertEqual(before, state(self.workspace))
        succeeded(self, self.workspace, 'backup', '-Now', '2028-06-01T18:00:00+01:00')
        self.assertTrue((self.place / kept).exists(), 'the days kept deleted the copy made before an update')

    def test_with_no_backup_place_the_present_state_is_saved_beside_the_workspace_and_a_backup_is_given_by_its_path(self):
        copy = self.place / self.backup()
        unplugged = self.root / 'unplugged'
        set_place(self.workspace, unplugged)
        before = state(self.workspace)

        previewed = self.preview(copy)[0]
        said, undo = self.restore(copy)
        for text in (previewed, said):
            self.assertIn(f'The backup place cannot be reached: {unplugged}', text)
            self.assertRegex(text, f'saved.* beside the workspace.* {re.escape(str(self.root))}')

        self.assertEqual(self.root.as_posix(), os.path.dirname(undo))
        self.assertIn(f'the backup place with them: it was {unplugged}, it is now ../Backups', said)
        self.assertEqual('../Backups', read_json(self.workspace / 'settings.json')['backup_folder'], 'the settings are those of the backup')
        said, _ = self.restore(undo, LATER)
        self.assertEqual(before, state(self.workspace))
        self.assertIn(f'The backup place is not there: {unplugged}', said)
        self.assertIn(f'The backup place cannot be used: {unplugged}', succeeded(self, self.workspace, 'restore').stdout)

    def test_a_backup_place_that_is_the_folder_which_holds_the_workspace_is_never_said_to_be_unusable(self):
        set_place(self.workspace, self.workspace.parent)
        name = self.backup()
        said = succeeded(self, self.workspace, 'restore').stdout
        self.assertIn(name, said)
        self.assertNotIn('cannot be used', said)

    def test_a_workspace_changed_since_the_preview_is_not_restored(self):
        copy = self.backup()
        _, fingerprint = self.preview(copy)
        add_inbox_note(self.workspace, 'just now.md')
        self.refused(copy, fingerprint, reasons=['changed since the preview', 'Nothing was changed.'])
        self.refused(copy, 'yes', reasons=['Nothing was changed.'])
        self.refused('none.zip', reasons=['There is no backup none.zip'])

    def test_exported_messages_what_gitignore_names_what_lies_behind_a_link_and_the_installation_record_stay_as_they_are(self):
        mail, outside = self.workspace / 'exports' / 'mail', self.root / 'elsewhere'
        exports(self.workspace, mail='exports/mail')
        write_file(mail / 'old.md', MESSAGE)
        write_file(outside / 'note.md', 'As it was.')
        link(outside, self.workspace / 'archive')
        copy = self.backup()
        write_file(mail / 'new.md', 'A new message.')
        write_file(outside / 'note.md', 'As it is.')
        write_file(self.workspace / 'state' / 'capture-draft.json', '{"draft": "of today"}')
        # The connections no longer name the folder: the backup's still do.
        edit_json(self.workspace / 'connections.json', lambda connections: connections.update(mail={'mode': 'off'}))
        skills = self.root / 'skills of workspace'
        record = (skills / 'po-kit-installation.json').read_bytes()
        kept = {path: path.read_bytes() for path in (mail / 'old.md', mail / 'new.md', outside / 'note.md', self.workspace / 'state' / 'capture-draft.json')}

        self.restore(copy)

        self.assertEqual(kept, {path: path.read_bytes() for path in kept})
        self.assertEqual('folder', read_json(self.workspace / 'connections.json')['mail']['mode'])
        self.assertEqual(record, (skills / 'po-kit-installation.json').read_bytes())
        self.assertEqual(skills.as_posix(), git(self.workspace, 'config', 'po-kit.skills-folder').strip())

    def test_mail_exported_after_a_backup_stays_out_of_every_backup_that_follows_its_restore_and_a_later_restore_leaves_it_in_place(self):
        for saved in (True, False):
            with self.subTest('the connections saved in the history' if saved else 'the connections never saved'):
                self.setUp()
                monday = self.backup(MONDAY)
                mail = self.workspace / 'exports' / 'mail' / '1.md'
                exports(self.workspace, mail='exports/mail')
                if saved:
                    git(self.workspace, 'commit', '-q', '-am', 'The mail is read from a folder')
                write_file(mail, MESSAGE)
                self.save('commitment', WEDNESDAY)

                _, undo = self.restore(monday)

                self.assertEqual('off', read_json(self.workspace / 'connections.json')['mail']['mode'])
                self.assertTrue(mail.exists())
                by_hand = self.place / self.backup(FRIDAY)
                self.assertNotIn(MESSAGE.encode(), b''.join(contents(by_hand).values()))
                self.save('risk', LATER)
                held = contents(by_hand)
                self.assertEqual(LATER, json.loads(held['backup.json'])['made_at'], 'the backup the launcher makes after a save')
                self.assertNotIn(MESSAGE.encode(), b''.join(held.values()))
                self.assertNotIn('files/exports/mail/1.md', held)

                self.restore(monday, '2026-03-13T11:00:00+01:00')
                self.assertTrue(mail.exists(), 'a later restore took the mail away')
                self.restore(undo, '2026-03-13T12:00:00+01:00')
                self.assertEqual('folder', read_json(self.workspace / 'connections.json')['mail']['mode'])
                self.assertTrue(mail.exists())

    def test_with_the_skills_folder_in_the_workspace_the_routines_and_the_record_are_in_no_backup_and_no_history_and_a_restore_leaves_them_the_pos_own_skill_comes_back(self):
        skills = self.workspace / '.agents' / 'skills'
        run = install(KIT, '-Workspace', self.workspace, '-SkillsFolder', skills, env=dict(os.environ, **IDENTITY))
        self.assertEqual(0, run.returncode, run.stdout)
        mine, routine, record = skills / 'mine' / 'SKILL.md', skills / 'po-kit-start-daily' / 'SKILL.md', skills / 'po-kit-installation.json'
        write_file(mine, 'Of Wednesday.')
        # Saved by hand, all of it, one of the kit's own files forced in.
        git(self.workspace, 'add', '-A')
        git(self.workspace, 'commit', '-q', '-m', 'My skills')
        self.assertEqual(['.agents/skills/mine/SKILL.md'], git(self.workspace, 'ls-files', '.agents').splitlines())
        git(self.workspace, 'add', '-f', routine)
        git(self.workspace, 'commit', '-q', '-m', 'By mistake')
        copy = self.backup()
        self.assertEqual(['files/.agents/skills/mine/SKILL.md'], [name for name in contents(self.place / copy) if '.agents' in name])
        write_file(mine, 'Of Thursday.')
        write_file(routine, 'What a later version of the kit installed.')
        before = {path: path.read_bytes() for path in skills.rglob('*') if path.is_file() and path != mine}
        self.assertIn(record, before)

        self.restore(copy)

        self.assertEqual('Of Wednesday.', mine.read_text(encoding='utf-8'))
        self.assertEqual(before, {path: path.read_bytes() for path in skills.rglob('*') if path.is_file() and path != mine})

    def test_a_file_the_present_workspace_keeps_out_of_its_backups_is_never_replaced(self):
        write_file(self.workspace / 'drafts' / 'pitch.md', 'Of Wednesday.')
        copy = self.backup()
        write_file(self.workspace / 'drafts' / 'pitch.md', 'Of Thursday.')
        with open(self.workspace / '.gitignore', 'ab') as ignore:
            ignore.write(b'drafts/\n')

        self.refused(copy, self.preview(copy)[1], reasons=['- drafts/pitch.md', 'Nothing was restored.'])

    def test_a_backup_that_holds_the_names_a_search_found_from_before_the_kit_kept_them_out_is_restored_without_them(self):
        found = self.workspace / 'state' / 'documents-matches.json'
        write_file(found, '[ { "where": "documents: Redundancy list, doc-2" } ]')
        git(self.workspace, 'add', '-f', found)
        git(self.workspace, 'commit', '-q', '-m', 'What a search found')
        copy = self.backup()
        self.assertIn('files/state/documents-matches.json', contents(self.place / copy))
        git(self.workspace, 'rm', '-q', '--cached', found)
        git(self.workspace, 'commit', '-q', '-m', 'No longer')
        write_file(found, '[]')

        self.restore(copy)
        self.assertEqual('[]', found.read_text(encoding='utf-8'))
        self.assertEqual(['state/documents-matches.json'], git(self.workspace, 'ls-files', '--others', '--ignored', '--exclude-standard', 'state/documents-matches.json').splitlines())

    def test_a_shortcut_to_a_folder_that_stands_where_the_backup_holds_a_file_is_never_replaced(self):
        write_file(self.workspace / 'archive', 'A file of Wednesday.')
        copy, outside = self.backup(), self.root / 'elsewhere'
        (self.workspace / 'archive').unlink()
        write_file(outside / 'note.md', 'As it is.')
        link(outside, self.workspace / 'archive')

        self.refused(copy, self.preview(copy)[1], reasons=['- archive', 'Nothing was restored.'])

        self.assertTrue(os.path.samefile(outside, self.workspace / 'archive'))
        self.assertEqual('As it is.', (outside / 'note.md').read_text(encoding='utf-8'))

    def test_a_workspace_keeps_its_own_identity_when_it_restores_the_backup_of_another_and_never_replaces_the_backups_of_the_other(self):
        identity = 'state/workspace-id.json'
        other = self.root / 'other'
        shutil.copytree(self.workspace, other)
        self.recorded(other)
        add_inbox_note(other, 'of the other.md')
        theirs = self.place / re.search(r'po-kit-backup-\S+\.zip', succeeded(self, other, 'backup', '-Now', FRIDAY).stdout)[0]
        held = theirs.read_bytes()
        self.backup()
        own, before = read_json(self.workspace / identity), state(self.workspace)

        _, undo = self.restore(theirs.name)

        self.assertTrue((self.workspace / 'inbox' / 'of the other.md').exists())
        self.assertEqual(own, read_json(self.workspace / identity))
        self.backup(FRIDAY)
        self.assertEqual(held, theirs.read_bytes(), 'the backup of the other workspace was replaced')
        self.restore(undo, LATER)
        self.assertEqual(before, state(self.workspace))

    def test_a_workspace_without_an_identity_takes_that_of_the_backup_and_the_undo_gives_it_back_one_of_its_own(self):
        other = self.root / 'other'
        shutil.copytree(self.workspace, other)
        self.recorded(other)
        add_inbox_note(self.workspace, 'mine.md')
        theirs = self.place / re.search(r'po-kit-backup-\S+\.zip', succeeded(self, other, 'backup', '-Now', FRIDAY).stdout)[0]
        held = theirs.read_bytes()

        _, undo = self.restore(theirs.name)

        self.assertEqual(theirs.name[14:46], read_json(self.workspace / 'state' / 'workspace-id.json')['id'])
        self.restore(undo, LATER)
        self.assertTrue((self.workspace / 'inbox' / 'mine.md').exists())
        self.backup(FRIDAY)
        self.assertEqual(held, theirs.read_bytes(), 'the undone restore left the identity of the other workspace')

    def test_a_backup_without_its_history_takes_the_history_this_workspace_still_has_and_the_present_one_is_never_lost(self):
        # apply saves the whole of state/ in the history, mail exported there with it.
        exports(self.workspace, mail='state/mail')
        write_file(self.workspace / 'state' / 'mail' / '1.md', MESSAGE)
        self.save('decision', '2026-03-11T10:00:00+01:00')
        copy = self.backup()
        then = state(self.workspace)
        self.assertNotIn('history.bundle', contents(self.place / copy))
        self.work_on()
        before = state(self.workspace)

        said, _ = self.preview(copy)
        self.assertIn('2 changes saved since then disappear.', said)
        self.assertIn('it goes back to that day with the files', said)
        self.assertIn('This workspace keeps that history, set aside', said)
        _, undo = self.restore(copy)
        self.assertEqual(then, state(self.workspace))

        self.restore(undo, LATER)
        self.assertEqual(before, state(self.workspace))

        # The same backup in a workspace that never had that history.
        stranger = self.root / 'stranger'
        shutil.copytree(installed_workspace(), stranger)
        self.recorded(stranger)
        last = git(stranger, 'rev-parse', 'HEAD').strip()
        self.workspace = stranger
        said, _ = self.preview(self.place / copy)
        self.assertIn('The history starts again from this backup.', said)
        self.assertIn('all the present one holds disappears, 2 saved changes', said)
        self.restore(self.place / copy)
        self.assertEqual('D-2026-001 mobile-onboarding', records_written(stranger))
        self.assertEqual(1, len(git(stranger, 'log', '--format=%H').splitlines()))
        self.assertIn(last, git(stranger, 'for-each-ref', 'refs/po-kit/before-restore'), 'the history before the restore')
        self.assertNotIn(MESSAGE.encode(), b''.join(snapshot(stranger).values()))
        self.save('risk', LATER)

    def test_a_backup_made_before_the_migration_of_step_4_comes_back_in_the_present_format_and_can_be_undone(self):
        old = fixture_workspace(self)
        # A setting the PO had not saved: the migration alone would refuse it.
        edit_json(old / 'settings.json', lambda settings: settings.update(sponsor={'name': 'The new sponsor', 'email': ''}))
        git(old, 'bundle', 'create', '-q', self.root / 'old.bundle', 'HEAD', '--branches', '--tags')
        copy = self.place / f'po-kit-backup-{"a" * 32}-2026-02-27.zip'
        write_backup(copy, {**{f'files/{name}': data for name, data in snapshot(old).items()}, 'history.bundle': (self.root / 'old.bundle').read_bytes()},
                     {'format': 1, 'workspace': 'a' * 32, 'made_at': '2026-02-27T17:00:00+01:00', 'kit': 'v0', 'left_out': [], 'history': True,
                      'commit': git(old, 'rev-parse', 'HEAD').strip(), 'branch': git(old, 'branch', '--show-current').strip(), 'changes': 1})
        self.backup()
        self.work_on()
        before = state(self.workspace)
        said = succeeded(self, self.workspace, 'restore').stdout
        self.assertIn('Backups of another workspace:', said)
        self.assertIn('This backup comes from a history that this workspace does not know', self.preview(copy.name)[0])

        _, undo = self.restore(copy.name)

        settings = read_json(self.workspace / 'settings.json')
        self.assertEqual((2, 'The new sponsor'), (settings['format_version'], settings['sponsor']['name']))
        self.assertEqual(records_written(old), records_written(self.workspace))
        self.assertIn(git(old, 'rev-parse', 'HEAD').strip(), git(self.workspace, 'log', '--format=%H'))
        # The identifier stays the workspace's own, which the history of the backup does not hold.
        self.assertEqual('?? state/workspace-id.json\n', git(self.workspace, 'status', '--porcelain'))
        succeeded(self, self.workspace, 'check', '-Now', FRIDAY)

        self.restore(undo, LATER)
        self.assertEqual(before, state(self.workspace))


class RefusedBackupTests(RestoreCase):
    def test_a_damaged_backup_and_one_whose_paths_leave_their_folder_are_refused(self):
        copy = self.backup()
        path, sound = self.place / copy, (self.place / copy).read_bytes()
        before = whole(self.workspace)

        def refused(*reasons):
            run = po(self.workspace, 'restore', copy, '-Now', FRIDAY)
            self.assertEqual(1, run.returncode, run.stdout)
            for reason in reasons:
                self.assertIn(reason, run.stdout)
        evil = ['../outside.md', 'inbox/../../outside.md', '/outside.md', 'inbox//a.md', './a.md', '.git/hooks/pre-commit', 'inbox/.GIT/config',
                'GIT~1/config', '.g\u200cit/config', '.git./config']
        if os.name == 'nt':
            evil += ['C:/outside.md', 'C:outside.md', 'inbox/a.md:hidden', 'inbox/NUL', 'inbox/a.md.']
        for name in evil:
            with self.subTest(name):
                path.write_bytes(sound)
                rewritten(path, {f'files/{name}': b'echo run'})
                refused('This backup cannot be used', 'leaves its folder', 'Nothing was changed.')

        def a_link():
            entry = zipfile.ZipInfo('files/inbox/link')
            entry.external_attr = (stat.S_IFLNK | 0o777) << 16
            held = contents(path)
            about = json.loads(held.pop('backup.json'))
            about['contents']['files/inbox/link'] = {'sha256': hashlib.sha256(b'../../outside').hexdigest()}
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr(entry, b'../../outside')
                for name, data in {**held, 'backup.json': json.dumps(about).encode()}.items():
                    archive.writestr(name, data)

        def a_file_changed():
            held = contents(path)
            held['files/settings.json'] += b' '
            with zipfile.ZipFile(path, 'w') as archive:
                for name, data in held.items():
                    archive.writestr(name, data)
        for damage, reason in (
                (a_link, 'it holds a link, files/inbox/link'),
                (a_file_changed, 'files/settings.json is not as it was saved'),
                (lambda: path.write_bytes(sound[:len(sound) // 2]), 'This backup cannot be used'),
                (lambda: path.write_bytes(b'a photo'), 'This backup cannot be used'),
                (lambda: rewritten(path, history=False), 'its files are not those of its list'),
                (lambda: rewritten(path, commit='--output=x'), 'its files are not those of its list'),
                (lambda: rewritten(path, format=2), 'made by a newer version of the kit')):
            with self.subTest(reason):
                path.write_bytes(sound)
                damage()
                refused(reason, 'Nothing was changed.')
        self.assertEqual(before, whole(self.workspace))


    def test_no_hook_that_a_backup_carries_is_run_even_where_gits_settings_name_its_folder(self):
        ran = self.root / 'ran'
        git(self.workspace, 'config', 'core.hooksPath', '.githooks')
        copy = self.backup()
        # At format 1, so that the restore commits: the migration moves it.
        settings = json.loads(contents(self.place / copy)['files/settings.json'])
        rewritten(self.place / copy, {'files/.githooks/pre-commit': f'#!/bin/sh\necho ran > "{ran.as_posix()}"\n'.encode(),
                                      'files/settings.json': json.dumps({**settings, 'format_version': 1}).encode()})

        self.restore(copy)

        self.assertIn('Migrate the workspace to format 2', git(self.workspace, 'log', '--format=%s'))
        self.assertFalse(ran.exists())
        self.assertEqual('.githooks', git(self.workspace, 'config', 'core.hooksPath').strip())


class FailureTests(RestoreCase):
    def setUp(self):
        super().setUp()
        self.copy = self.worked_on()
        self.sound = (self.place / self.copy).read_bytes()
        self.minute = 0

    def fails(self, what, *reasons):
        self.minute += 1
        with self.subTest(what):
            self.refused(self.copy, self.preview(self.copy)[1], reasons=reasons, now=f'2026-03-13T09:{self.minute:02d}:00+01:00')

    def branch_lock(self):
        """The file by which git holds the PO's branch, named as git names the first one on this machine."""
        return f'{git(self.workspace, "symbolic-ref", "HEAD").strip()}.lock'

    def settings_at(self, version):
        settings = json.loads(contents(self.place / self.copy)['files/settings.json'])
        return {'files/settings.json': json.dumps({**settings, 'format_version': version}).encode()}

    def test_a_failure_while_the_restore_is_prepared_leaves_the_workspace_as_it_was(self):
        copy = self.place / self.copy
        rewritten(copy, {'history.bundle': b'no history'})
        self.fails('the history', 'could not be rebuilt', 'Nothing was changed.')
        copy.write_bytes(self.sound)
        rewritten(copy, {'files/register/subjects/mobile-onboarding.json': b'{}'})
        self.fails('the check', "does not pass the kit's check", 'Nothing was changed.')
        rewritten(copy, self.settings_at(1))
        self.fails('the installer', 'could not be brought to the present kit', 'Nothing was updated.')
        rewritten(copy, self.settings_at(9))
        self.fails('a later format', 'the shape of a newer version of the kit')

        copy.write_bytes(self.sound)
        blocked = self.place / f'{self.copy[:46]}-2026-03-13-09{self.minute + 1:02d}00-before-2026-03-11-1810.zip.partial'
        blocked.mkdir()
        self.fails('the backup of the present state', 'The present state could not be saved first, so nothing was restored')

        skills = git(self.workspace, 'config', 'po-kit.skills-folder').strip()
        git(self.workspace, 'config', 'po-kit.skills-folder', self.root / 'gone')
        self.fails('the kit', 'The clone of the kit this workspace was installed from cannot be found')
        git(self.workspace, 'config', 'po-kit.skills-folder', skills)
        write_file(self.workspace / 'tools' / 'kit-version.txt', 'v0')
        self.fails('a kit not installed yet', 'and this workspace at v0', 'Run the installer on this workspace')

    def test_a_failure_while_the_workspace_is_replaced_puts_it_back_as_it_was(self):
        put_back = 'The workspace was put back as it was.'
        # A file held by another program or, on a Mac, a folder no one may write in.
        inbox = self.workspace / 'inbox'
        if os.name == 'nt':
            with open(inbox / 'réunion du 12 mars.md', 'rb'):
                self.fails('a file open in another program', 'The restore failed', put_back)
        else:
            inbox.chmod(0o555)
            self.fails('a folder that cannot be written', 'The restore failed', put_back)
            inbox.chmod(0o755)
        # git at work in another program: every file is in place by then.
        for lock in (self.branch_lock(), 'HEAD.lock', 'index.lock'):
            (self.workspace / '.git' / lock).write_bytes(b'')
            self.fails(lock, 'The restore failed: git', put_back)
            (self.workspace / '.git' / lock).unlink()

    def test_a_restore_killed_halfway_blocks_every_operation_until_the_next_restore_puts_the_workspace_back_and_says_so(self):
        # git waits for this lock once every file is in place: long enough to kill the restore there.
        git(self.workspace, 'config', 'core.filesRefLockTimeout', '4000')
        before = whole(self.workspace)
        lock = self.workspace / '.git' / self.branch_lock()
        lock.write_bytes(b'')
        journal = self.workspace / '.git' / 'po-kit-restore' / 'journal.json'
        # The files that go are moved out first: only this one replaced says that the restore is past that.
        view = self.workspace / 'views' / 'portfolio.md'
        replaced = view.stat().st_ino
        fingerprint = self.preview(self.copy)[1]
        running = subprocess.Popen([sys.executable, '-B', str(self.workspace / 'tools' / 'po.py'), 'restore', self.copy, fingerprint, '-Now', FRIDAY],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 60
        while not journal.exists() or view.stat().st_ino == replaced:
            self.assertLess(time.monotonic(), deadline, 'the restore never replaced the workspace')
            time.sleep(0.05)
        running.kill()
        running.wait()
        time.sleep(5)
        lock.unlink()
        self.assertNotEqual(before[0], whole(self.workspace)[0])

        halfway = 'A restore of this workspace stopped halfway'
        run = po(self.workspace, 'check')
        self.assertEqual(1, run.returncode)
        self.assertIn(halfway, run.stdout)
        run = install(KIT, '-Workspace', self.workspace, '-SkillsFolder', self.root / 'skills', env=dict(os.environ, **IDENTITY))
        self.assertEqual(1, run.returncode)
        self.assertIn(halfway, run.stdout)
        self.assertFalse((self.root / 'skills').exists())

        if os.name == 'nt':
            # What is still held then does not lose what puts the rest back.
            with open(view, 'rb'):
                run = po(self.workspace, 'restore')
            self.assertEqual(1, run.returncode, run.stdout)
            self.assertIn('could not be put back whole', run.stdout)
            self.assertTrue(journal.exists())

        run = po(self.workspace, 'restore', self.copy, fingerprint, '-Now', LATER)
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('The workspace was put back as it was before that restore.', run.stdout)
        self.assertEqual(before, whole(self.workspace))
        succeeded(self, self.workspace, 'check', '-Now', LATER)


    def test_a_restore_that_waits_for_the_pos_answer_says_that_nothing_was_restored(self):
        copy = self.worked_on()
        write_file(self.workspace / 'documents' / 'plan.md', 'My own plan')
        exports(self.workspace, mail=self.root / 'old' / 'documents')
        before = whole(self.workspace)
        run = po(self.workspace, 'restore', copy, '-Now', LATER)
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('Nothing was restored', run.stdout)
        self.assertIn('backup own "documents"', run.stdout)
        self.assertEqual(before, whole(self.workspace))
        succeeded(self, self.workspace, 'backup', 'own', 'documents', '-Now', LATER)
        succeeded(self, self.workspace, 'restore', copy, '-Now', LATER)


class NewComputerTests(RestoreCase):
    def test_on_a_new_computer_the_kit_still_knows_the_folders_of_exported_messages_and_what_the_po_said_of_theirs(self):
        exports(self.workspace, mail=self.workspace / 'exports' / 'mail', tracker=self.root / 'share' / 'documents')
        write_file(self.workspace / 'documents' / 'plan.md', 'My own plan')
        succeeded(self, self.workspace, 'backup', 'own', 'documents', '-Now', WEDNESDAY)
        copy, target = next(self.place.iterdir()), self.root / 'new computer' / 'PO workspace'
        words = ('-Workspace', target, '-SkillsFolder', target.parent / 'skills', copy)
        program = KIT / 'workspace-template' / 'tools' / 'restore.py'
        run = start(program, *words, start(program, *words).stdout.split()[-1])
        self.assertEqual(0, run.returncode, run.stdout)
        # The PO brings the messages over by hand, and the connections still give their old path.
        write_file(target / 'exports' / 'mail' / '1.md', MESSAGE)
        set_place(target, self.place)

        said = succeeded(self, target, 'backup', '-Now', FRIDAY).stdout

        self.assertIn('Left out: 1 file(s) of the exported mail', said)
        with zipfile.ZipFile(max(self.place.iterdir())) as archive:
            held = archive.namelist()
        self.assertIn('files/documents/plan.md', held)
        self.assertNotIn('files/exports/mail/1.md', held)

    def test_with_no_workspace_on_the_machine_the_kit_brings_it_back_from_the_backup(self):
        exports(self.workspace, mail='exports/mail')
        write_file(self.workspace / 'exports' / 'mail' / '1.md', MESSAGE)
        add_inbox_note(self.workspace, 'réunion du 11 mars.md')
        copy = self.place / self.backup()
        sound = copy.read_bytes()
        shutil.rmtree(self.workspace / 'exports')
        then = state(self.workspace)
        target, skills = self.root / 'new computer' / 'PO workspace', self.root / 'new computer' / 'skills'
        # A computer where git knows nobody, and with a folder synced to a cloud.
        cloud = self.root / 'cloud'
        cloud.mkdir()
        env = dict(without_identity(self), OneDriveCommercial=str(cloud))

        def bring_back(*words, workspace=target):
            return start(KIT / 'workspace-template' / 'tools' / 'restore.py', '-Workspace', workspace, '-SkillsFolder', skills, *words, env=env)
        run = bring_back(copy, workspace=cloud / 'PO workspace')
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('is in a folder synced to OneDrive', run.stdout)
        run = bring_back(copy, workspace=KIT / 'PO workspace')
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn("is in the kit's own folder", run.stdout)
        run = bring_back(self.place)
        self.assertEqual(0, run.returncode, run.stdout)
        self.assertIn(f'- Wednesday 11 March 2026: {copy.name}', run.stdout)
        run = bring_back(copy)
        self.assertEqual(0, run.returncode, run.stdout)
        self.assertIn('You get your workspace back as it was on Wednesday 11 March 2026, 18:10', run.stdout)
        fingerprint = run.stdout.split()[-1]
        self.assertFalse(target.parent.exists(), 'the preview wrote something')

        # A backup that fails on the way leaves nothing.
        rewritten(copy, {'files/register/subjects/mobile-onboarding.json': b'{}'})
        run = bring_back(copy, bring_back(copy).stdout.split()[-1])
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn("does not pass the kit's check", run.stdout)
        self.assertEqual([], list(target.parent.iterdir()))
        copy.write_bytes(sound)
        self.assertEqual(1, bring_back(copy, 'yes').returncode)

        run = bring_back(copy, fingerprint)

        self.assertEqual(0, run.returncode, run.stdout)
        self.assertEqual(then, state(target))
        self.assertEqual({'PO workspace', 'skills'}, {path.name for path in target.parent.iterdir()})
        self.assertIn('The folder mail is read from is not there: exports/mail', run.stdout)
        self.assertEqual(target.as_posix(), read_json(skills / 'po-kit-installation.json')['workspace'])
        self.assertEqual(skills.as_posix(), git(target, 'config', 'po-kit.skills-folder').strip())
        self.assertTrue((skills / 'po-kit-start-daily' / 'SKILL.md').exists())
        set_proposal(target, {'operations': [record_operation('decision')]})
        succeeded(self, target, 'apply', '-Now', FRIDAY, env=env)

        run = bring_back(copy, fingerprint)
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('is a workspace already', run.stdout)

    @unittest.skipUnless(os.name == 'nt', 'only Windows keeps a file that another program holds from being read, and limits a path')
    def test_a_file_held_elsewhere_or_a_path_too_long_is_said_in_words_the_po_can_act_on(self):
        import msvcrt
        note = self.workspace / 'inbox' / 'open.md'
        write_file(note, 'A note open elsewhere.')
        copy = self.backup()
        with open(note, 'r+b') as held:
            msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 5)
            try:
                run = po(self.workspace, 'restore', copy, '-Now', FRIDAY)
            finally:
                held.seek(0)
                msvcrt.locking(held.fileno(), msvcrt.LK_UNLCK, 5)
        self.assertNotEqual(0, run.returncode, run.stdout)
        self.assertIn('another program holds it. Nothing was changed. Close it there', run.stdout)
        self.assertNotIn('Errno', run.stdout)

        # In the workspace it fits; in the folder where the restore builds it, no longer.
        folder = self.workspace / 'inbox'
        write_file(folder / ('n' * (240 - len(str(folder)) - 4) + '.md'), 'A long name.')
        copy = self.backup('2026-03-12T18:10:00+01:00')
        run = po(self.workspace, 'restore', copy, self.preview(copy)[1], '-Now', FRIDAY)
        # A Windows that was set to take long paths restores it.
        self.assertTrue(run.returncode == 0 or 'too long for Windows' in run.stdout and 'shorter path' in run.stdout, run.stdout)


if __name__ == '__main__':
    unittest.main()
