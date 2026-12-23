"""The messages copied among the raw sources, in raw/messages: no backup holds one before the PO was told that backups
hold them, and none is lost for it. Driven as the agent does, on the fictional work of Example Bank."""
import re
import unittest

from helpers import (KIT, MESSAGE, edit_json, git, new_workspace, po, read_json, read_page, records_written, set_proposal, start, subject_operation, succeeded, temporary_folder,
                     text, write_file)
from test_backup import DAY, carried, exports, with_place
from test_restore import LATER, WEDNESDAY, RestoreCase, contents

COPY = 'raw/messages/2026-03-10-access-delay.md'
WORDS = 'Five days in place of ten, says the security lead.'
LATER_COPY = 'raw/messages/2026-03-11-release-date.md'
NOTE = 'raw/2026-03-10-supplier-meeting.md'
CLOCK = ('-Now', f'{DAY}T18:10:00+01:00')
NEXT_DAY = ('-Now', '2026-03-12T09:00:00+01:00')


def with_a_copy(test, saved=True):
    """A workspace that holds a note of the PO's and a copied message, both raw sources."""
    workspace = new_workspace(test)
    write_file(workspace / NOTE, 'The buyer asks for the access, never the supplier.\n')
    write_file(workspace / COPY, f'Said by the security lead, 10 March 2026.\n\n{WORDS}\n')
    if saved:
        succeeded(test, workspace, 'wiki', 'save', *CLOCK)
    return workspace


class ToldOfTheCopiesTests(unittest.TestCase):
    def held(self, place):
        """What the latest backup of the place holds, its history opened, and its list."""
        return carried(self, max(place.iterdir()))

    def test_no_backup_holds_a_copied_message_before_the_po_was_told_and_each_holds_all_the_rest_and_says_what_it_leaves_out(self):
        for saved in (False, True):
            with self.subTest(saved_in_the_history=saved):
                workspace = with_a_copy(self, saved)
                place = with_place(self, workspace)

                said = succeeded(self, workspace, 'backup', *CLOCK).stdout

                held, listed = self.held(place)
                self.assertFalse(WORDS in held, 'a copied message is in the backup')
                self.assertIn(f'files/{NOTE}', listed['contents'])
                self.assertIn('files/settings.json', listed['contents'])
                self.assertEqual(not saved, listed['history'])
                self.assertIn('Left out until the PO has been told', said)

                # An agent records it, then saves on, all before the PO reads its message: that day changes nothing.
                self.assertIn('Recorded', succeeded(self, workspace, 'installquestions', 'told', 'backup', *CLOCK).stdout)
                said = succeeded(self, workspace, 'backup', *CLOCK).stdout
                self.assertFalse(WORDS in self.held(place)[0], 'a copied message is in the backup of the day the PO was told')
                self.assertIn('Left out until tomorrow', said)

                said = succeeded(self, workspace, 'backup', *NEXT_DAY).stdout

                held, listed = self.held(place)
                self.assertTrue(WORDS in held, 'the copied message is not in the backup')
                self.assertTrue(listed['history'])
                self.assertNotIn('Left out', said)

    def test_a_po_who_has_a_place_is_told_once_in_their_language_and_one_who_has_none_when_they_choose_one(self):
        workspace = new_workspace(self)
        write_file(workspace / 'state' / 'install-questions.json', '{ "tour": false, "questions": { "backup": { "state": "declined" } } }')
        ask = lambda *args: succeeded(self, workspace, 'installquestions', *args, *CLOCK).stdout
        self.assertNotIn('Tell the PO', ask())
        run = po(workspace, 'installquestions', 'told', 'backup')
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('Nothing was recorded', run.stdout)

        with_place(self, workspace)
        for language, words in (('en', ('From tomorrow', 'also hold whole copies', 'not encrypted', 'your employer must accept', 'we choose another')),
                                ('fr', ('À partir de demain', 'la copie entière', "n'est pas chiffrée", 'votre employeur doit accepter', 'nous en choisirons un autre'))):
            edit_json(workspace / 'settings.json', lambda settings: settings['languages'].update(default=language))
            for said in (ask(), ask('answered', 'backup')):
                self.assertIn('Tell the PO', said)
                for word in words:
                    self.assertIn(word, said)

        self.assertIn('votre employeur', ask('told', 'backup'), 'the words, once more, for the message that follows')
        said = ask()
        self.assertNotIn('Tell the PO', said)
        self.assertIn('Do not tell the PO again', said)

    def test_the_tour_and_a_practice_workspace_tell_the_po_nothing_of_it(self):
        workspace = new_workspace(self)
        with_place(self, workspace)
        self.assertNotIn('Tell the PO', succeeded(self, workspace, 'installquestions').stdout)
        write_file(workspace / 'state' / 'install-questions.json', '{ "tour": false, "questions": {} }')
        self.assertIn('Tell the PO', succeeded(self, workspace, 'installquestions').stdout)
        write_file(workspace / '.git' / 'po-kit-practice-workspace.json', '{}')
        self.assertNotIn('Tell the PO', succeeded(self, workspace, 'installquestions').stdout)

    def test_an_exported_mailbox_is_still_left_out_once_the_po_was_told_and_a_folder_of_the_same_name_asks_them_nothing(self):
        workspace = with_a_copy(self)
        place = with_place(self, workspace)
        write_file(workspace / 'exports' / 'mail' / '1.md', MESSAGE)
        exports(workspace, mail='exports/mail', chat=temporary_folder(self) / 'messages')
        succeeded(self, workspace, 'installquestions', 'told', 'backup', *CLOCK)

        said = succeeded(self, workspace, 'backup', *NEXT_DAY).stdout

        held, listed = self.held(place)
        self.assertIn('Left out: 1 file(s) of the exported mail', said)
        self.assertNotIn('files/exports/mail/1.md', listed['contents'])
        self.assertFalse(MESSAGE in held)
        self.assertIn(f'files/{COPY}', listed['contents'])

    def test_a_remote_that_the_saves_are_pushed_to_gets_no_copied_message_before_the_po_was_told(self):
        workspace = with_a_copy(self)
        remote = temporary_folder(self) / 'remote.git'
        git(workspace, 'init', '-q', '--bare', remote)
        git(workspace, 'remote', 'add', 'copy', remote)

        def saved(title, clock=CLOCK):
            set_proposal(workspace, {'operations': [subject_operation(title=title)]})
            return succeeded(self, workspace, 'apply', *clock).stdout
        self.assertIn('Not pushed: the history holds messages copied in raw/messages', saved('Branch finder'))
        self.assertEqual('', git(remote, 'for-each-ref'))

        write_file(workspace / 'state' / 'install-questions.json', '{ "tour": false, "questions": {} }')
        self.assertIn('Tell the PO', succeeded(self, workspace, 'installquestions').stdout)
        succeeded(self, workspace, 'installquestions', 'told', 'backup', *CLOCK)
        self.assertIn('Not pushed', saved('Card limits'))
        self.assertIn("Pushed to 'copy'.", saved('Payment alerts', NEXT_DAY))

    def test_the_day_page_says_that_the_backup_leaves_the_copies_out_until_the_po_was_told(self):
        workspace = with_a_copy(self)

        def line(language):
            succeeded(self, workspace, 'morning', language, *CLOCK)
            found = re.search('<span class="backup[^"]*">(.*?)</span>', read_page(workspace))
            return text(found[1]) if found else ''
        self.assertEqual('No backup', line('en'))
        with_place(self, workspace)
        self.assertEqual('The backup leaves out the messages copied for the wiki, until your next daily', line('en'))
        self.assertEqual("La copie de sauvegarde laisse de côté les messages copiés pour le wiki, jusqu'à votre prochain daily", line('fr'))
        succeeded(self, workspace, 'installquestions', 'told', 'backup', *CLOCK)
        self.assertEqual('', line('en'))


class RestoreOfTheCopiesTests(RestoreCase):
    def setUp(self):
        super().setUp()
        write_file(self.workspace / COPY, WORDS)
        succeeded(self, self.workspace, 'wiki', 'save', '-Now', WEDNESDAY)
        write_file(self.workspace / LATER_COPY, 'Not saved yet.')

    def told(self, now=WEDNESDAY):
        succeeded(self, self.workspace, 'installquestions', 'told', 'backup', '-Now', now)

    def copies(self):
        return {path.relative_to(self.workspace).as_posix() for path in (self.workspace / 'raw' / 'messages').rglob('*') if path.is_file()}

    def assert_the_copies_stand(self, *others):
        """The copies are there, and as the history of the workspace holds them."""
        self.assertEqual({COPY, LATER_COPY, *others}, self.copies())
        self.assertEqual(WORDS, (self.workspace / COPY).read_text(encoding='utf-8'))
        self.assertNotIn('since it was saved', succeeded(self, self.workspace, 'wiki', 'save', '-Now', LATER).stdout)

    def restored_without_the_copies(self, told_since):
        """Restores a backup made before the PO was told, then undoes it: the copies never move."""
        copy = self.backup()
        if told_since:
            self.told()
        self.save('commitment', '2026-03-12T10:00:00+01:00')
        self.assertIn('C-2026-001', records_written(self.workspace))

        _, undo = self.restore(copy)

        self.assertNotIn('C-2026-001', records_written(self.workspace))
        self.assert_the_copies_stand()
        self.restore(undo, LATER)
        self.assertIn('C-2026-001', records_written(self.workspace))
        self.assert_the_copies_stand()

    def test_a_backup_without_the_copies_is_restored_and_they_stay(self):
        self.restored_without_the_copies(told_since=False)

    def test_a_backup_without_the_copies_is_restored_and_they_stay_when_the_po_was_told_since(self):
        self.restored_without_the_copies(told_since=True)

    def test_the_preview_says_that_the_backup_holds_no_copied_message_and_that_those_of_the_workspace_stay(self):
        said, _ = self.preview(self.backup())
        self.assertIn('This backup does not hold the messages copied in raw/messages', said)
        self.assertIn('stay as they are', said)
        self.assertIn('exported or copied messages', said)

    def test_on_a_new_computer_the_po_is_told_before_their_yes_that_the_backup_lacks_the_copies(self):
        said = start(KIT / 'workspace-template' / 'tools' / 'restore.py', '-Workspace', self.root / 'new' / 'PO workspace', '-SkillsFolder',
                     self.root / 'new' / 'skills', self.place / self.backup()).stdout
        self.assertIn('This backup does not hold the messages copied in raw/messages', said)

    def test_a_backup_that_holds_the_copies_gives_back_those_that_are_gone_and_never_loses_one_that_no_backup_may_hold(self):
        self.told('2026-03-10T10:00:00+01:00')
        copy = self.backup()
        (self.workspace / LATER_COPY).unlink()
        # As a workspace gone back to a day before the PO was told.
        edit_json(self.workspace / 'state' / 'install-questions.json', lambda kept: kept.pop('backup_told'))
        since = 'raw/messages/2026-03-12-badge-desk.md'
        write_file(self.workspace / since, 'Copied since.')

        self.assertIn('stay as they are', self.preview(copy)[0])
        _, undo = self.restore(copy)

        self.assert_the_copies_stand(since)
        self.assertFalse(b'Copied since.' in b''.join(contents(undo).values()))


if __name__ == '__main__':
    unittest.main()
