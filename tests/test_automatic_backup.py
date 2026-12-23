"""The backup the PO never has to think of: the launcher makes or refreshes the one of the day after each
verified save and each writing of the day page, and says when it could not, on the day page too."""
import re
import time
import unittest

from helpers import (new_workspace, po, read_json, read_page, set_proposal, start, subject_operation, succeeded, text,
                     workspace_with_subject, write_file, write_json)
from test_backup import DAY, exports, names, unpacked, with_place

STATUS = 'state/backup-status.json'
RECEIPT = 'state/morning-update.json'


class AutomaticBackupTests(unittest.TestCase):
    def save(self, workspace, title, *options, day=DAY, time='10:00'):
        """Records a subject, as any capture does."""
        set_proposal(workspace, {'operations': [subject_operation(title=title)]})
        return succeeded(self, workspace, 'apply', *options, '-Now', f'{day}T{time}:00+01:00').stdout

    def only_copy(self, place):
        """What the one backup of the place holds, and the folder it was unpacked in."""
        self.assertEqual(1, len(names(place)), names(place))
        return unpacked(self, next(place.iterdir()))

    def line(self, workspace):
        """What the header of the day page says of the backup, '' when it says nothing."""
        found = re.search('<span class="backup[^"]*">(.*?)</span>', read_page(workspace))
        return text(found[1]) if found else ''

    def test_a_save_makes_the_backup_of_the_day_with_the_page_it_wrote_and_a_second_save_refreshes_it(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)

        self.save(workspace, 'Branch finder')
        listed, folder = self.only_copy(place)
        self.assertEqual(f'{DAY}T10:00:00+01:00', listed['made_at'])
        self.assertEqual(read_page(workspace), (folder / 'files' / 'views' / 'morning.html').read_text(encoding='utf-8'))

        self.save(workspace, 'Card limits', time='15:30')
        listed, _ = self.only_copy(place)
        self.assertEqual(f'{DAY}T15:30:00+01:00', listed['made_at'])
        self.assertIn('files/register/subjects/card-limits.json', listed['contents'])
        self.assertEqual(f'{DAY}T15:30:00+01:00', read_json(workspace / STATUS)['last_good'])
        self.assertFalse(read_json(workspace / RECEIPT)['backup']['failing'])

    def test_with_the_place_gone_the_save_holds_and_the_launcher_the_receipt_and_the_page_give_the_date_of_the_last_backup_until_it_is_back(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        self.save(workspace, 'Branch finder', day='2026-03-10')
        self.assertEqual('', self.line(workspace), 'all is well')
        away = place.rename(place.with_name('unplugged'))

        said = self.save(workspace, 'Card limits')

        self.assertIn('The backup place cannot be reached', said)
        self.assertIn('The last good one is of 2026-03-10T10:00:00+01:00', said)
        self.assertTrue((workspace / 'register' / 'subjects' / 'card-limits.json').exists())
        self.assertFalse(place.exists(), 'the place was created')
        receipt = read_json(workspace / RECEIPT)
        self.assertEqual(('saved', 0, True, '2026-03-10T10:00:00+01:00'),
                         (receipt['phase'], receipt['exit_code'], receipt['backup']['failing'], receipt['backup']['last_good']))
        self.assertIn('cannot be reached', receipt['backup']['last_failure']['reason'])
        self.assertEqual('Backup not made. Last backup: 10 Mar 2026', self.line(workspace))

        away.rename(place)
        self.save(workspace, 'Loan simulator', time='11:00')
        self.assertEqual('', self.line(workspace), 'the place is back')
        self.assertEqual(['2026-03-10', DAY], [name[-14:-4] for name in names(place)])

    def test_the_page_says_that_the_backup_waits_for_an_answer_until_it_is_given_in_english_and_in_french(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        write_file(workspace / 'documents' / 'plan.md', 'My own plan')
        exports(workspace, mail=place.parent / 'old' / 'documents')
        self.save(workspace, 'Branch finder', day='2026-03-10')
        self.assertEqual('Backup waiting for your answer: whose files are in the folder documents? There is none yet', self.line(workspace))
        succeeded(self, workspace, 'backup', 'own', 'documents', '-Now', '2026-03-10T11:00:00+01:00')

        # The place goes away, then comes back once another folder is in question: the page follows the reason.
        away = place.rename(place.with_name('unplugged'))
        self.save(workspace, 'Card limits')
        self.assertEqual('Backup not made. Last backup: 10 Mar 2026', self.line(workspace))
        away.rename(place)
        write_file(workspace / 'archive' / 'mail' / '1.md', 'Whose?')
        exports(workspace, mail=place.parent / 'old' / 'mail')
        self.save(workspace, 'Loan simulator', time='11:00')
        self.assertEqual('Backup waiting for your answer: whose files are in the folder archive/mail? Last backup: 10 Mar 2026', self.line(workspace))
        succeeded(self, workspace, 'morning', 'fr', '-Now', f'{DAY}T11:30:00+01:00')
        self.assertEqual('La copie de sauvegarde attend votre réponse : à qui sont les fichiers du dossier archive/mail ? Dernière copie : 10 mars 2026',
                         self.line(workspace))

        succeeded(self, workspace, 'backup', 'exported', 'archive/mail', '-Now', f'{DAY}T11:40:00+01:00')
        self.save(workspace, 'Travel notice', time='12:00')
        self.assertEqual('', self.line(workspace))

    def test_shares_that_do_not_answer_are_waited_for_together_and_never_take_the_backup_past_its_limit(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        write_file(workspace / 'documents' / 'plan.md', 'My own plan')
        shares = workspace.parent / 'does-not-answer'
        exports(workspace, mail=shares / 'a' / 'post', chat=shares / 'b' / 'talk', tracker=shares / 'c' / 'tickets')
        write_json(workspace / '.git' / 'po-kit-message-folders.json', {'folders': [], 'places': [str(workspace.parent / f'place {n}') for n in range(3)]})
        # As a share whose server is off: the system answers, by an error, after a long while.
        command = workspace / 'tools' / 'commands' / 'backup.py'
        kit = command.read_bytes().decode('utf-8')
        self.assertIn('PATIENCE = 10', kit)
        write_file(command, kit.replace('PATIENCE = 10', 'PATIENCE = 1') + '''

import time
real = os.path.realpath


def slow(path, **options):
    if 'does-not-answer' in os.fspath(path):
        time.sleep(20)
    return real(path, **options)


os.path.realpath = slow
''')
        started = time.monotonic()
        self.save(workspace, 'Branch finder')
        self.assertLess(time.monotonic() - started, 18, 'less than one share takes to fail')
        self.assertIn('files/documents/plan.md', self.only_copy(place)[0]['contents'])

    def test_a_backup_too_slow_or_that_breaks_never_changes_the_save_nor_its_exit_code(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        launcher, command = workspace / 'tools' / 'po.py', workspace / 'tools' / 'commands' / 'backup.py'
        kit = launcher.read_bytes().decode('utf-8')
        self.assertIn('BACKUP_SECONDS = 60', kit)
        for title, broken, seconds, reason in (('Too slow', 'import time\ntime.sleep(60)', 1, 'took longer than 1 seconds'),
                                               ('Killed', 'import os\nos._exit(9)', 60, 'stopped before its end'),
                                               ('Broken', 'raise ValueError("no such thing")', 60, 'stopped before its end')):
            with self.subTest(title):
                write_file(launcher, kit.replace('BACKUP_SECONDS = 60', f'BACKUP_SECONDS = {seconds}'))
                write_file(command, broken)
                (workspace / STATUS).unlink(missing_ok=True)
                said = self.save(workspace, title)
                self.assertIn('Only the backup is missing: everything else stands. There is none yet.', said)
                self.assertEqual('saved', read_json(workspace / RECEIPT)['phase'])
                self.assertIn(reason, read_json(workspace / STATUS)['last_failure']['reason'])
                self.assertEqual('Backup not made. There is none yet', self.line(workspace))
        self.assertEqual([], names(place))

    def test_the_page_says_no_backup_when_no_place_is_set_and_nothing_when_the_po_said_none_in_english_and_in_french(self):
        workspace = workspace_with_subject(self)
        clock = ('-Now', f'{DAY}T10:00:00+01:00')
        succeeded(self, workspace, 'morning', *clock)
        self.assertEqual('No backup', self.line(workspace))
        succeeded(self, workspace, 'morning', 'fr', *clock)
        self.assertEqual('Aucune copie de sauvegarde', self.line(workspace))
        # A workspace made before the kit asked the question holds no answer of the PO's.
        (workspace / 'state' / 'install-questions.json').unlink()
        succeeded(self, workspace, 'morning', *clock)
        self.assertEqual('No backup', self.line(workspace))

        succeeded(self, workspace, 'installquestions', 'declined', 'backup')
        for language in ('en', 'fr'):
            succeeded(self, workspace, 'morning', language, *clock)
            self.assertEqual('', self.line(workspace), language)

        # A place set since is the PO's last word; when it is gone, the page says so in its own language.
        place = with_place(self, workspace)
        succeeded(self, workspace, 'morning', 'fr', *clock)
        self.assertEqual('', self.line(workspace), 'all is well')
        place.rename(place.with_name('unplugged'))
        run = succeeded(self, workspace, 'morning', 'fr', *clock)
        self.assertIn(f'The last good one is of {DAY}T10:00:00+01:00', run.stdout)
        self.assertEqual('Copie de sauvegarde non faite. Dernière copie : 11 mars 2026', self.line(workspace))

    def test_a_daily_makes_one_backup_at_its_end_which_holds_all_it_recorded_and_a_save_that_fails_makes_none(self):
        workspace = new_workspace(self)
        place = with_place(self, workspace)
        set_proposal(workspace, {'operations': [{'op': 'create'}]})
        self.assertEqual(1, po(workspace, 'apply', '-Now', f'{DAY}T09:00:00+01:00').returncode)
        helper = workspace / 'tools' / 'review.py'
        self.assertEqual(0, start(helper, 'begin', '--at', f'{DAY}T09:00:00+01:00').returncode)
        self.save(workspace, 'Branch finder', '-DeferMorning')
        self.save(workspace, 'Card limits', '-DeferMorning', time='10:20')
        self.assertEqual([], names(place), 'a backup in the middle of the review')
        coverage = workspace.parent / 'coverage.json'
        write_json(coverage, [{'source': source, 'status': 'off', 'detail': 'Off'} for source in read_json(workspace / 'connections.json')])
        for args in (('prepared', coverage), ('finish', 'complete', '--at', f'{DAY}T10:30:00+01:00')):
            run = start(helper, *args)
            self.assertEqual(0, run.returncode, run.stdout)

        succeeded(self, workspace, 'morning', '-Now', f'{DAY}T10:31:00+01:00')

        listed, folder = self.only_copy(place)
        self.assertTrue({'files/register/subjects/branch-finder.json', 'files/register/subjects/card-limits.json'} <= set(listed['contents']))
        self.assertEqual('complete', read_json(folder / 'files' / 'state' / 'daily-review.json')['status'])
        self.assertFalse(read_json(workspace / RECEIPT)['backup']['failing'])


if __name__ == '__main__':
    unittest.main()
