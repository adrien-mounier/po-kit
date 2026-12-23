"""The backup: one dated copy of the workspace per day, in the place the PO chose, made by the launcher's
command backup."""
from datetime import date, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import unittest
import zipfile

from helpers import (LAUNCHER_FILES, MESSAGE, commit_all, committed, edit_json, git, link, new_workspace, operation_lock, po, read_json, set_proposal,
                     snapshot, subject_operation, succeeded, temporary_folder, workspace_with_week, write_file, write_json)

DAY = '2026-03-11'


def set_place(workspace, place):
    edit_json(workspace / 'settings.json', lambda settings: settings.update(backup_folder=str(place)))


def with_place(test, workspace):
    """Gives the workspace a backup place, an empty folder, and returns it."""
    place = temporary_folder(test) / 'Backups'
    place.mkdir()
    set_place(workspace, place)
    return place


def names(place):
    return sorted(path.name for path in place.iterdir())


def unpacked(test, copy):
    """A copy unpacked in a folder of its own, as anyone would without the kit: its list, and the folder."""
    folder = temporary_folder(test) / 'unpacked'
    with zipfile.ZipFile(copy) as archive:
        test.assertIsNone(archive.testzip())
        archive.extractall(folder)
    return read_json(folder / 'backup.json'), folder


def carried(test, copy):
    """Everything a copy holds, its history opened to the last object, and its list."""
    listed, folder = unpacked(test, copy)
    held = b''.join(snapshot(folder, []).values()).decode('utf-8', 'replace')
    if listed['history']:
        git(folder, 'clone', '-q', '--mirror', folder / 'history.bundle', folder / 'history')
        held += subprocess.run(['git', '-C', str(folder / 'history'), 'cat-file', '--batch', '--batch-all-objects'], stdout=subprocess.PIPE,
                               check=True).stdout.decode('utf-8', 'replace')
    return held, listed


def exports(workspace, **folders):
    """Declares sources as read from the folders given: exports(workspace, mail='exports/mail')."""
    edit_json(workspace / 'connections.json', lambda connections: connections.update(
        {source: {'mode': 'folder', 'folder': str(folder)} for source, folder in folders.items()}))


class BackupTests(unittest.TestCase):
    def backup(self, workspace, day=DAY, time='18:10'):
        return succeeded(self, workspace, 'backup', '-Now', f'{day}T{time}:00+01:00').stdout

    def refused(self, workspace, *reasons, day=DAY):
        run = po(workspace, 'backup', '-Now', f'{day}T18:10:00+01:00')
        self.assertEqual(1, run.returncode, run.stdout)
        for reason in reasons:
            self.assertIn(reason, run.stdout)
        return run.stdout

    def only_copy(self, place):
        self.assertEqual(1, len(names(place)), names(place))
        return next(place.iterdir())

    def test_a_copy_unpacked_elsewhere_holds_every_file_of_the_workspace_saved_or_not_its_history_and_what_a_restore_checks_and_says(self):
        workspace = workspace_with_week(self)
        place = with_place(self, workspace)
        write_file(workspace / 'inbox' / 'réunion du 11 mars.md', 'The tech lead moves the pilot.\r\n')
        write_file(workspace / 'state' / 'proposal.json', '{"operations": []}')
        write_file(workspace / 'state' / 'daily-review' / 'working.json', '{}')
        (workspace / 'register' / 'risks' / '.gitkeep').unlink()

        said = self.backup(workspace)

        copy = self.only_copy(place)
        self.assertRegex(copy.name, rf'^po-kit-backup-[0-9a-f]{{32}}-{DAY}\.zip$')
        self.assertIn(str(copy), said)
        listed, folder = unpacked(self, copy)
        not_kept = ['state/operation.lock', 'state/morning-update.json', 'state/morning-view.json', 'state/daily-review/working.json', 'state/backup-status.json']
        self.assertEqual(snapshot(workspace, not_kept), snapshot(folder / 'files', []))

        clone = temporary_folder(self) / 'clone'
        git(place, 'clone', '-q', folder / 'history.bundle', clone)
        self.assertEqual(git(workspace, 'log', '--format=%H %s'), git(clone, 'log', '--format=%H %s'))
        git(clone, 'fsck', '--strict')

        head = git(workspace, 'rev-parse', 'HEAD').strip()
        self.assertEqual((1, copy.name[14:46], f'{DAY}T18:10:00+01:00', head, 'main', 3, True, []),
                         tuple(listed[name] for name in ('format', 'workspace', 'made_at', 'commit', 'branch', 'changes', 'history', 'left_out')))
        contents = {name: content for name, content in snapshot(folder, []).items() if name != 'backup.json'}
        self.assertEqual({name: hashlib.sha256(content).hexdigest() for name, content in contents.items()},
                         {name: entry['sha256'] for name, entry in listed['contents'].items()})
        # The age of a note of the inbox is counted from the day its file was written.
        note = listed['contents']['files/inbox/réunion du 11 mars.md']
        self.assertEqual(int((workspace / 'inbox' / 'réunion du 11 mars.md').stat().st_mtime), note['modified'])

    def test_exported_mail_chat_messages_and_tickets_are_left_out_however_the_connections_name_their_folder_and_the_calendar_is_kept(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        for file in ('exports/Mail/2026/about the head of retail.md', 'exports/chat/one-to-one/the tech lead/1.md', 'Échanges/tickets/ONB-1.md'):
            write_file(workspace / file, MESSAGE)
        write_file(workspace / 'exports' / 'calendar' / 'monday.md', 'Steering committee')
        write_file(workspace / 'exports' / 'mailing list.md', 'My own note')
        for how, mail, chat, tracker in (
                ('with backslashes and in another case', 'EXPORTS\\mail\\', '.\\exports\\Chat', 'échanges/TICKETS'),
                ('by its full path', workspace / 'exports' / 'Mail', str(workspace / 'exports' / 'chat').upper(), workspace / 'Échanges'),
                ('through a folder above', f'../{workspace.name}/exports/mail', 'exports/calendar/../chat', './Échanges//tickets/')):
            with self.subTest(how):
                exports(workspace, mail=mail, chat=chat, tracker=tracker, calendar='exports/calendar')
                said = self.backup(workspace)
                held, listed = carried(self, self.only_copy(place))
                self.assertNotIn(MESSAGE, held)
                self.assertNotIn('about the head of retail', held)
                self.assertTrue({'files/exports/calendar/monday.md', 'files/exports/mailing list.md'} <= set(listed['contents']))
                self.assertTrue(listed['history'])
                self.assertIn('Left out: 3 file(s) of the exported mail, chat messages and tickets', said)

    def test_exported_mail_is_never_kept_in_silence_once_the_workspace_has_come_from_a_windows_machine_to_a_mac(self):
        there = 'C:\\Users\\po\\PO workspace'
        for how, places in (('the old place known', [there]), ('the old place unknown', [])):
            with self.subTest(how):
                workspace = new_workspace(self)
                write_file(workspace / 'exports' / 'mail' / '1.md', MESSAGE)
                # What the kit on Windows remembered, and what the connections still say.
                write_file(workspace / '.git' / 'po-kit-message-folders.json',
                           json.dumps({'folders': [f'{there}\\exports\\mail'], 'places': places, 'own': []}))
                exports(workspace, mail='C:/Users/po/PO workspace/exports/mail')
                place = with_place(self, workspace)

                run = po(workspace, 'backup')
                if places:
                    self.assertEqual(0, run.returncode, run.stdout)
                else:
                    self.assertEqual(1, run.returncode, run.stdout)
                    self.assertIn('backup own "exports/mail"', run.stdout)
                    succeeded(self, workspace, 'backup', 'exported', 'exports/mail')

                with zipfile.ZipFile(next(place.iterdir())) as archive:
                    self.assertNotIn('files/exports/mail/1.md', archive.namelist())

    def test_exported_mail_is_left_out_once_the_workspace_has_moved_however_its_folder_was_named_and_whatever_became_of_the_old_place(self):
        for how, named, by_a_command, copied, saved in (
                ('moved, a command having run before', '{}/exports/mail', True, False, False),
                ('moved, no command having run before but the installer', '{}/exports/mail', False, False, False),
                ('copied, the first still there', '{}/exports/mail', True, True, False),
                ('moved, the message saved in the history', '{}/exports/mail', True, False, True),
                ('renamed, named through the folder above', '../workspace/exports/mail', True, False, False)):
            with self.subTest(how):
                first = new_workspace(self)
                # Under a name of its own, the folder above being the same after a renaming.
                workspace = first.rename(temporary_folder(self) / 'workspace')
                write_file(workspace / 'exports' / 'mail' / '1.md', MESSAGE)
                write_file(workspace / 'exports' / 'mine.md', 'My own note')
                succeeded(self, workspace, 'check')  # As the installer does, it leaves where the workspace is.
                exports(workspace, mail=named.format(workspace.as_posix()))
                if by_a_command:
                    succeeded(self, workspace, 'check')
                if saved:
                    git(workspace, 'add', '-A')
                    commit_all(workspace, 'By hand')
                moved = workspace.with_name('moved')
                (shutil.copytree if copied else shutil.move)(workspace, moved)
                place = with_place(self, moved)

                said = self.backup(moved)

                held, listed = carried(self, self.only_copy(place))
                self.assertNotIn(MESSAGE, held)
                self.assertIn('files/exports/mine.md', listed['contents'])
                self.assertEqual(not saved, listed['history'])
                self.assertIn('Left out: 1 file(s) of the exported mail', said)

    def test_a_folder_that_has_the_name_of_an_outside_one_is_asked_about_once_and_the_answer_is_kept(self):
        # The last one is known by its last name alone: exported as archive/post there, kept in documents/post here.
        for name, there in (('mail', 'mail'), ('inbox/mail', 'inbox/mail'), ('exports/mail', 'exports/mail'), ('documents/post', 'archive/Post')):
            for whose in ('own', 'exported'):
                with self.subTest(name, whose=whose):
                    # Moved before the kit kept where a workspace has been, or a name that is alike by chance: it cannot tell.
                    workspace, elsewhere = new_workspace(self), temporary_folder(self) / 'elsewhere'
                    place = with_place(self, workspace)
                    self.backup(workspace)
                    first = self.only_copy(place).read_bytes()
                    write_file(workspace / name / '1.md', MESSAGE)
                    write_file(elsewhere / there / '1.md', MESSAGE)
                    exports(workspace, mail=elsewhere / there)

                    said = self.refused(workspace, f"the folder '{name}' of this workspace", 'Ask the PO', f'backup own "{name}"', f'backup exported "{name}"')
                    self.assertNotIn(MESSAGE, said or '')
                    self.assertEqual(first, self.only_copy(place).read_bytes())

                    succeeded(self, workspace, 'backup', whose, name.replace('/', '\\'), '-Now', f'{DAY}T18:10:00+01:00')
                    # Whatever becomes of the outside folder and of its name in the connections.
                    elsewhere.rename(elsewhere.with_name('away'))
                    self.backup(workspace)
                    exports(workspace, mail=elsewhere.with_name('away') / 'renamed')
                    self.backup(workspace)
                    self.assertEqual(whose == 'own', f'files/{name}/1.md' in carried(self, self.only_copy(place))[1]['contents'])

    def answer(self, workspace, whose, folder):
        return succeeded(self, workspace, 'backup', whose, folder, '-Now', f'{DAY}T18:10:00+01:00').stdout

    def held(self, place):
        """The files of the workspace that the one backup of the place holds."""
        return {name.removeprefix('files/') for name in unpacked(self, self.only_copy(place))[0]['contents']}

    def test_the_most_precise_answer_wins_whichever_was_given_first(self):
        for order in ((('exported', 'documents'), ('own', 'documents/retail')), (('own', 'documents/retail'), ('exported', 'documents'))):
            with self.subTest(order):
                workspace = new_workspace(self)
                place = with_place(self, workspace)
                write_file(workspace / 'documents' / '1.md', MESSAGE)
                write_file(workspace / 'documents' / 'retail' / 'plan.md', 'My own plan')
                write_file(workspace / 'documents' / 'retail' / 'mail' / '2.md', MESSAGE)
                for whose, folder in (*order, ('exported', 'documents/retail/mail')):
                    said = self.answer(workspace, whose, folder)
                    if folder == 'documents' and order[0][0] == 'own':
                        self.assertIn('documents/retail stays in the backups', said)

                self.assertIn('documents/retail/plan.md', self.held(place))
                self.assertNotIn(MESSAGE, carried(self, self.only_copy(place))[0])

    def test_the_line_the_question_gives_names_the_folder_when_it_is_pasted_in_the_shell_of_the_machine(self):
        workspace, old = new_workspace(self), temporary_folder(self) / 'old'
        place = with_place(self, workspace)
        windows = os.name == 'nt' and shutil.which('powershell')
        for name in ('team $q mail', 'a`b', "Dana's mail", "l\u2019\u00e9quipe", "Dana's $q `mail`", "l\u2019\u00e9quipe $q"):
            write_file(workspace / name / 'plan.md', 'My own plan')
            exports(workspace, mail=old / name)
            line = re.search('then run: (backup own .+?) when they are', self.refused(workspace, 'Ask the PO'))[1]
            command = f'{"& " if windows else ""}"{Path(sys.executable).as_posix()}" -B "{(workspace / "tools" / "po.py").as_posix()}" {line} -Now {DAY}T18:10:00+01:00'
            with self.subTest(command):
                run = subprocess.run([*((windows, '-NoProfile', '-Command') if windows else ('sh', '-c')), command], stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace')
                self.assertIn('Backup made', run.stdout)
                self.assertIn(f'{name}/plan.md', self.held(place))

    def test_an_outside_folder_that_has_the_name_of_one_below_a_folder_of_the_pos_is_asked_about(self):
        workspace, old = new_workspace(self), temporary_folder(self) / 'old'
        place = with_place(self, workspace)
        write_file(workspace / 'documents' / 'plan.md', 'My own plan')
        exports(workspace, mail=old / 'documents')
        self.answer(workspace, 'own', 'documents')
        write_file(workspace / 'documents' / 'mail' / '1.md', MESSAGE)
        exports(workspace, mail=old / 'documents' / 'mail')

        self.refused(workspace, "the folder 'documents/mail' of this workspace")

        self.answer(workspace, 'exported', 'documents/mail')
        self.assertIn('documents/plan.md', self.held(place))
        self.assertNotIn(MESSAGE, carried(self, self.only_copy(place))[0])

    def test_an_outside_folder_named_as_one_that_the_kit_makes_never_stops_a_backup(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        for file in ('inbox/mine.md', 'inbox/done/2026-02/note.md', 'outbox/tracker/1.md', 'views/intake/mobile-onboarding.md', 'views/steering/2026-03-09.html', 'templates/steering.html'):
            write_file(workspace / file, 'My own')
        made = {folder.name for folder in workspace.rglob('*') if folder.is_dir() and '.git' not in folder.parts}
        self.assertTrue({'Inbox'.lower(), 'done', 'tracker', 'weekly', 'intake', 'commands'} <= made)
        exports(workspace, mail=temporary_folder(self) / 'away' / 'Mail',
                **{f'source {name}': temporary_folder(self) / 'away' / name.title() for name in made})
        self.backup(workspace)
        self.assertIn('inbox/mine.md', self.held(place))

    def test_what_the_po_says_of_a_folder_can_be_changed_and_names_a_folder_of_the_workspace(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        write_file(workspace / 'documents' / 'plan.md', 'My own plan')
        # Named for the mail by mistake, then corrected: the PO's word gives it back.
        exports(workspace, mail='documents')
        self.backup(workspace)
        exports(workspace, mail='exports/mail')
        self.backup(workspace)
        self.assertNotIn('files/documents/plan.md', carried(self, self.only_copy(place))[1]['contents'])
        for whose, inside in (('own', True), ('exported', False), ('own', True)):
            succeeded(self, workspace, 'backup', whose, 'documents', '-Now', f'{DAY}T18:10:00+01:00')
            self.assertEqual(inside, 'files/documents/plan.md' in carried(self, self.only_copy(place))[1]['contents'])
        for words in (('own', '../elsewhere'), ('own', str(place)), ('own', '.'), ('own', ''), ('exported', 'inbox'), ('exported', '.'), ('own',), ('other', 'documents'),
                      ('own', 'no such folder'), ('exported', 'documents/no such folder')):
            run = po(workspace, 'backup', *words, '-Now', f'{DAY}T18:10:00+01:00')
            self.assertEqual(1, run.returncode, (words, run.stdout))
            self.assertIn('Nothing was done.', run.stdout)
        self.assertIn("There is no folder 'documents/no such folder' in this workspace", run.stdout)
        # With the place away, the answer is kept all the same, and the PO told so.
        place.rename(place.with_name('unplugged'))
        run = po(workspace, 'backup', 'exported', 'documents')
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn("The answer is kept: 'documents' holds exported messages.", run.stdout)

    def test_a_folder_that_only_the_history_holds_is_asked_about_and_its_answer_taken(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        write_file(workspace / 'mail' / '1.md', MESSAGE)
        git(workspace, 'add', 'mail')
        commit_all(workspace, 'By hand')
        shutil.rmtree(workspace / 'mail')
        exports(workspace, mail=temporary_folder(self) / 'old' / 'mail')
        self.refused(workspace, "the folder 'mail' of this workspace")
        self.answer(workspace, 'exported', 'mail')
        held, listed = carried(self, self.only_copy(place))
        self.assertNotIn(MESSAGE, held)
        self.assertFalse(listed['history'])

    def test_a_folder_the_connections_name_now_is_not_the_pos_until_they_are_corrected_and_one_named_after_an_answer_holds_messages(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        write_file(workspace / 'documents' / 'plan.md', 'My own plan')
        self.answer(workspace, 'own', 'documents')
        exports(workspace, mail='documents')
        run = po(workspace, 'backup', 'own', 'documents', '-Now', f'{DAY}T18:10:00+01:00')
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn("connections.json names 'documents' for mail", run.stdout)
        self.assertIn('Nothing was done.', run.stdout)

        # The messages exported there since stay out once the mail is read another way.
        write_file(workspace / 'documents' / '1.md', MESSAGE)
        self.backup(workspace)
        exports(workspace, mail='exports/mail')
        self.assertIn('Left out: 2 file(s)', self.backup(workspace))
        self.assertNotIn(MESSAGE, carried(self, self.only_copy(place))[0])

    def test_an_answer_corrected_to_exported_says_that_the_backups_of_earlier_days_still_hold_the_messages(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        write_file(workspace / 'documents' / 'mail' / '1.md', MESSAGE)
        warned = 'The backups of earlier days'
        self.assertNotIn(warned, self.answer(workspace, 'exported', 'documents/mail'))
        self.assertNotIn(warned, self.answer(workspace, 'own', 'documents/mail'))
        self.assertIn(warned, self.answer(workspace, 'exported', 'documents/mail'))
        # Said of a folder that is in one said to be the PO's.
        self.answer(workspace, 'own', 'documents')
        write_file(workspace / 'documents' / 'chat' / '1.md', MESSAGE)
        self.assertIn(warned, self.answer(workspace, 'exported', 'documents/chat'))
        self.assertNotIn(MESSAGE, carried(self, self.only_copy(place))[0])

    def test_a_backup_that_the_place_did_not_keep_as_written_is_refused_and_the_first_stays(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        self.backup(workspace)
        first = self.only_copy(place).read_bytes()
        # A disk that changes one byte of what it is given.
        tool = workspace / 'tools' / 'commands' / 'backup.py'
        tool.write_text(tool.read_text(encoding='utf-8') + """

whole = write_archive


def write_archive(path, about, files):
    contents = whole(path, about, files)
    data = bytearray(path.read_bytes())
    data[len(data) // 2] ^= 255
    path.write_bytes(data)
    return contents
""", encoding='utf-8')

        self.refused(workspace, 'The backup could not be written', 'the ones already there are as they were')

        self.assertEqual(first, self.only_copy(place).read_bytes())

    @unittest.skipUnless(os.name == 'nt', 'only Windows keeps a file that another program holds from being read')
    def test_a_file_that_another_program_holds_is_named_with_what_to_do(self):
        import msvcrt
        workspace = new_workspace(self)
        with_place(self, workspace)
        write_file(workspace / 'inbox' / 'open note.md', 'A note open elsewhere.')
        with open(workspace / 'inbox' / 'open note.md', 'r+b') as held:
            msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 5)
            try:
                self.refused(workspace, 'inbox/open note.md', 'another program', 'Close it')
            finally:
                held.seek(0)
                msvcrt.locking(held.fileno(), msvcrt.LK_UNLCK, 5)

    def test_exported_mail_outside_the_workspace_is_left_out_when_a_link_in_the_workspace_leads_to_it(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        outside = temporary_folder(self) / 'mail'
        write_file(outside / '1.md', MESSAGE)
        link(outside, workspace / 'archive')
        exports(workspace, mail=outside)

        self.backup(workspace)

        self.assertNotIn(MESSAGE, carried(self, self.only_copy(place))[0])

    def test_a_share_slow_to_answer_is_waited_for_when_a_link_in_the_workspace_may_lead_to_it(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        outside = temporary_folder(self) / 'post'
        write_file(outside / '1.md', MESSAGE)
        link(outside, workspace / 'archive')
        # The share, named another way than the link names it.
        link(outside, outside.with_name('slow share'))
        exports(workspace, mail=outside.with_name('slow share'))
        command = workspace / 'tools' / 'commands' / 'backup.py'
        write_file(command, command.read_bytes().decode('utf-8').replace('PATIENCE = 10', 'PATIENCE = 0.2') + '''

real = os.path.realpath
os.path.realpath = lambda path, **options: ('slow share' in os.fspath(path) and time.sleep(2)) or real(path, **options)
''')
        self.backup(workspace)
        self.assertNotIn(MESSAGE, carried(self, self.only_copy(place))[0])

    def test_a_folder_of_exported_mail_the_connections_no_longer_name_is_still_left_out(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        write_file(workspace / 'old mail' / '1.md', MESSAGE)
        exports(workspace, mail='old mail')
        commit_all(workspace, 'The mail is read from a folder')
        edit_json(workspace / 'connections.json', lambda connections: connections.update(mail={'mode': 'connector', 'connector': 'mail'}))

        self.backup(workspace)

        held, listed = carried(self, self.only_copy(place))
        self.assertNotIn(MESSAGE, held)
        self.assertTrue(listed['history'], 'a history that never held the mail goes in the copy')

    def test_a_folder_of_exported_mail_named_once_and_never_saved_in_the_history_is_left_out_of_every_later_backup_and_so_is_a_history_that_holds_it(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        exports(workspace, mail='exports/mail', chat='state\\chat')
        succeeded(self, workspace, 'check')
        write_file(workspace / 'exports' / 'mail' / '1.md', MESSAGE)
        # Changed by hand before any save: neither the connections nor a commit names the folders any more.
        git(workspace, 'checkout', '-q', '--', 'connections.json')

        self.backup(workspace)

        held, listed = carried(self, self.only_copy(place))
        self.assertNotIn(MESSAGE, held)
        self.assertTrue(listed['history'])

        # apply saves the whole of state/, the chat exported there with it, then makes the backup of the day.
        write_file(workspace / 'state' / 'chat' / '1.md', MESSAGE)
        set_proposal(workspace, {'operations': [subject_operation()]})
        succeeded(self, workspace, 'apply', '-Now', f'{DAY}T18:20:00+01:00')

        self.assertIn('state/chat/1.md', git(workspace, 'log', '--name-only', '--format='))
        held, listed = carried(self, self.only_copy(place))
        self.assertEqual(f'{DAY}T18:20:00+01:00', listed['made_at'])
        self.assertNotIn(MESSAGE, held)
        self.assertFalse(listed['history'])

    def test_when_the_history_holds_an_exported_message_the_history_is_left_out_too_and_the_command_says_so(self):
        # apply commits the whole of inbox/ and state/: mail exported there is in the history from the next save on.
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        write_file(workspace / 'state' / 'Mail' / '1.md', MESSAGE)
        exports(workspace, mail='state\\mail')
        set_proposal(workspace, {'operations': [subject_operation()]})
        succeeded(self, workspace, 'apply', '-Today', DAY)
        self.assertIn('state/Mail/1.md', committed(workspace))
        # Taken out since: the commit before still holds it.
        git(workspace, 'rm', '-q', '-r', 'state/Mail')
        git(workspace, 'commit', '-q', '-m', 'No more mail')

        said = self.backup(workspace)

        held, listed = carried(self, self.only_copy(place))
        self.assertNotIn(MESSAGE, held)
        self.assertNotIn('state/Mail', held)
        self.assertFalse(listed['history'])
        self.assertIn('The history is left out too', said)
        self.assertIn('files/register/subjects/mobile-onboarding.json', listed['contents'])
        self.assertEqual((git(workspace, 'rev-parse', 'HEAD').strip(), 3), (listed['commit'], listed['changes']),
                         'what a restore says is lost is counted all the same')

    def test_a_source_said_to_be_read_from_a_folder_that_holds_the_workspaces_own_files_is_refused_rather_than_leaving_them_out(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        for folder in ('.', '..', 'inbox', 'Register', workspace.parent):
            with self.subTest(folder=folder):
                exports(workspace, chat=folder)
                self.refused(workspace, 'connections.json', 'chat', 'No backup was made.')
        self.assertEqual([], names(place))
        exports(workspace, chat='')
        self.backup(workspace)
        self.assertIn('files/connections.json', unpacked(self, self.only_copy(place))[0]['contents'])

    def test_a_folder_with_a_history_of_its_own_is_named_as_left_out(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        git(workspace, 'init', '-q', workspace / 'prototype')
        write_file(workspace / 'prototype' / 'page.html', '<p>')

        said = self.backup(workspace)

        self.assertIn('prototype', said)
        self.assertEqual(['prototype'], unpacked(self, self.only_copy(place))[0]['left_out'])

    def test_a_place_that_is_not_there_is_refused_with_the_reason_and_not_created_and_so_are_a_file_the_workspace_itself_and_no_place_at_all(self):
        workspace = new_workspace(self)
        gone = temporary_folder(self) / 'unplugged' / 'Backups'
        a_file = temporary_folder(self) / 'Backups'
        a_file.write_bytes(b'no folder')
        set_place(workspace, '')
        aside = [*LAUNCHER_FILES, 'settings.json', 'state/backup-status.json']
        before = snapshot(workspace, aside)
        for place, reason in ((gone, f'The backup place cannot be reached: {gone}'), (a_file, 'The backup place cannot be reached'),
                              (workspace / 'state', 'is in the workspace itself'), (workspace, 'is in the workspace itself'), ('', 'No backup place is set')):
            with self.subTest(place=place):
                set_place(workspace, place)
                self.refused(workspace, reason, 'No backup was made.')
        # The settings of a workspace made before this version name no place.
        edit_json(workspace / 'settings.json', lambda settings: settings.pop('backup_folder'))
        self.refused(workspace, 'No backup place is set')
        self.assertFalse(gone.parent.exists(), 'a place that is not there was created')
        self.assertEqual(before, snapshot(workspace, aside))

    def test_a_place_in_the_kits_own_folder_is_refused_since_it_goes_when_the_kit_is_removed(self):
        workspace, kit = new_workspace(self), temporary_folder(self) / 'PO Kit'
        (kit / 'Backups').mkdir(parents=True)
        write_json(kit.parent / 'skills' / 'po-kit-installation.json', {'workspace': workspace.as_posix(), 'kit': kit.as_posix(), 'installed': []})
        git(workspace, 'config', 'po-kit.skills-folder', (kit.parent / 'skills').as_posix())
        for place in (kit / 'Backups', kit):
            set_place(workspace, place)
            self.refused(workspace, f"The backup place, {place}, is in the kit's own folder, which is deleted when the kit is removed.", 'No backup was made.')
        self.assertEqual(['Backups'], names(kit))
        self.assertEqual([], names(kit / 'Backups'))
        set_place(workspace, kit.parent)
        self.assertIn('Backup made', self.backup(workspace))

    def test_a_second_copy_the_same_day_replaces_the_first_and_the_day_is_the_pos_in_their_time_zone(self):
        workspace = new_workspace(self)
        place = workspace.parent / 'Backups'
        place.mkdir()
        set_place(workspace, '..\\Backups')
        self.backup(workspace, time='09:00')
        write_file(workspace / 'inbox' / 'afternoon.md', 'The pilot moves to April.')
        self.backup(workspace, time='15:30')

        listed, _ = unpacked(self, self.only_copy(place))
        self.assertEqual(f'{DAY}T15:30:00+01:00', listed['made_at'])
        self.assertIn('files/inbox/afternoon.md', listed['contents'])

        # 18:10 in Paris is 02:10 the next day in Tokyo.
        edit_json(workspace / 'settings.json', lambda settings: settings.update(timezone='Asia/Tokyo'))
        self.backup(workspace)
        self.assertEqual([DAY, '2026-03-12'], [name[-14:-4] for name in names(place)])
        self.assertEqual('2026-03-12T02:10:00+09:00', unpacked(self, place / names(place)[-1])[0]['made_at'])

    def test_a_copy_that_fails_halfway_leaves_the_first_whole_and_nothing_half_written(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        self.backup(workspace)
        first = self.only_copy(place).read_bytes()
        # The files go in first, then the history, which can no longer be read whole.
        lost = git(workspace, 'rev-parse', 'HEAD:AGENTS.md').strip()
        lost = workspace / '.git' / 'objects' / lost[:2] / lost[2:]
        held = lost.read_bytes()
        os.chmod(lost, stat.S_IWRITE | stat.S_IREAD)
        lost.unlink()

        self.refused(workspace, 'No backup was made.')
        self.assertEqual(first, self.only_copy(place).read_bytes())

        # What a run that was killed left behind goes with the next copy, and another workspace's stays.
        final = self.only_copy(place).name
        (place / (final.replace(DAY, '2026-03-10') + '.partial')).write_bytes(first[:1000])
        other = f'po-kit-backup-{"0" * 32}-2026-03-10.zip.partial'
        (place / other).write_bytes(b'half')
        lost.write_bytes(held)
        self.backup(workspace)
        self.assertEqual(sorted((other, final)), names(place))

    def test_a_backup_is_refused_while_another_operation_runs_on_the_workspace(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        with operation_lock(workspace):
            self.refused(workspace, 'A PO Kit operation is running on this workspace. Nothing was done.')
        self.assertEqual([], names(place))

    def test_over_14_months_of_dates_what_remains_is_the_last_14_days_and_the_last_copy_of_each_month_for_12_months_and_nothing_else_is_touched(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        self.backup(workspace, day='2026-03-11')
        mine = self.only_copy(place).name[:-len('2026-03-11.zip')]
        for days in range(1, 429):
            (place / f'{mine}{date(2026, 3, 11) + timedelta(days)}.zip').write_bytes(b'a copy')
        # April's last days had no copy: the last there is stands for the month.
        for day in ('2027-04-29', '2027-04-30'):
            (place / f'{mine}{day}.zip').unlink()
        foreign = ['holidays 2026-03-12.zip', f'po-kit-backup-{"0" * 32}-2026-03-12.zip', f'{mine}2026-03-12 (1).zip', f'{mine}2026-03-12.zip.bak',
                   f'{mine}2026-02-30.zip', f'{mine}2026-3-12.zip', f'copy of {mine}2026-03-12.zip', f'{mine}2026-03-12-before.zip',
                   f'{mine[:-1]}a-2026-03-12.zip', f'{mine.replace("po-kit", "PO-Kit")}2026-01-05.zip']
        for name in foreign:
            (place / name).write_bytes(b'not a copy the kit made of this workspace')
        # A folder is no copy, whatever its name.
        folder = f'{mine}2026-01-04.zip'
        (place / folder).mkdir()

        self.backup(workspace, day='2027-05-14')

        kept = ['2026-05-31', '2026-06-30', '2026-07-31', '2026-08-31', '2026-09-30', '2026-10-31', '2026-11-30', '2026-12-31', '2027-01-31',
                '2027-02-28', '2027-03-31', '2027-04-28', *(f'2027-05-{day:02d}' for day in range(1, 15))]
        self.assertEqual(sorted([*(f'{mine}{day}.zip' for day in kept), *foreign, folder]), names(place))

    def test_the_latest_copy_stays_even_when_it_was_dated_by_a_clock_that_ran_ahead_and_a_copy_that_fails_deletes_none(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        self.backup(workspace, day='2026-03-11')
        mine = self.only_copy(place).name[:-len('2026-03-11.zip')]
        (place / f'{mine}2031-01-01.zip').write_bytes(b'made while the clock was ahead')
        write_file(workspace / 'state' / 'workspace-id.json', '{"id": "*"}')
        self.refused(workspace, 'state/workspace-id.json', 'No backup was made.', day='2028-01-01')
        self.assertEqual(2, len(names(place)))
        write_file(workspace / 'state' / 'workspace-id.json', json.dumps({'id': mine[-33:-1]}))
        self.backup(workspace, day='2028-01-01')
        self.assertEqual([f'{mine}2028-01-01.zip', f'{mine}2031-01-01.zip'], names(place))


if __name__ == '__main__':
    unittest.main()
