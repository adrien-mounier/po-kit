"""wiki forget: what the PO takes back leaves the raw sources and the wiki, once they said yes to exactly what they were shown.
Driven as the agent does, on the fictional work of Example Bank."""
import re
import unittest

from helpers import (edit_json, git, new_workspace, po, record_operation, set_proposal, snapshot, subject_operation, succeeded, update_operation,
                     write_file, write_json)
from test_backup import names, unpacked, with_place
from test_problem_report import report
from test_wiki import add, head, page, saved_files

NOW = ('-Now', '2026-04-02T10:00:00+01:00')
MEETING, CALL = 'raw/2026-03-02-supplier-meeting.md', 'raw/2026-03-30-price-call.md'
BEFORE = 'Supplier meeting, 2 March. Présents : the buyer, the architect.\r\n\r\n- The buyer asks for the access.\r\n'
SAID = '- The buyer has 40,000 euros\r\n  at most for the lot.\r\n'
AFTER = '- The architects meet on Thursdays.  \r\n\r\n\r\nEnd of the notes'
WORDS = ['40,000 euros', 'forty thousand']


def workspace_with_a_figure(test):
    """A workspace where a figure stands in two raw sources, on two pages, in the list, in the log and in one record."""
    workspace = new_workspace(test)
    write_file(workspace / MEETING, BEFORE + SAID + AFTER)
    write_file(workspace / CALL, 'The buyer, by phone: forty thousand, no more.\n')
    write_file(workspace / 'wiki' / 'buyer.md', page(
        'The buyer', f'Asks for the [access](access.md) ([supplier meeting, 2026-03-02](../{MEETING})). Has 40,000 euros at most ([call, 2026-03-30](../{CALL})).'))
    write_file(workspace / 'wiki' / 'access.md', page(
        'Access', f'Asked for by the [buyer](buyer.md) ([supplier meeting, 2026-03-02](../{MEETING})).\n\nThe lot costs **40,000**\neuros at most.'))
    write_file(workspace / 'wiki' / 'index.md', '# The pages of the wiki\n\n- [The buyer](buyer.md): what he asks for, and his 40,000 euros. 2026-04-01\n- [Access](access.md): who asks for it. 2026-04-01\n')
    write_file(workspace / 'wiki' / 'log.md', f'# The log of the wiki\n\n## [2026-04-01] source | The price\nChanged: buyer.md, access.md, from {CALL}\n')
    set_proposal(workspace, {'operations': [subject_operation(), record_operation('commitment', subject='line 1', title='Sign the lot, 40,000 euros at most'),
                                           record_operation('commitment', subject='line 1')]})
    succeeded(test, workspace, 'apply', *NOW)
    succeeded(test, workspace, 'wiki', 'save', *NOW)
    return workspace


def ask(workspace, *remove, words=WORDS):
    write_json(workspace / 'state' / 'forget.json', {'words': words, 'remove': list(remove)})


PASSAGE = {'file': MEETING, 'passage': '- The buyer has 40,000 euros\n  at most for the lot.'}
WHOLE = {'file': CALL, 'whole': True}


def correct_by_hand(workspace):
    """What the agent does once the PO said yes: the pages, the list and the log say it no more."""
    for name, old, new in (('buyer.md', f' Has 40,000 euros at most ([call, 2026-03-30](../{CALL})).', ''), ('access.md', '\n\nThe lot costs **40,000**\neuros at most.', ''),
                           ('index.md', ', and his 40,000 euros', ''), ('log.md', f', from {CALL}', '')):
        path = workspace / 'wiki' / name
        text = path.read_text(encoding='utf-8')
        assert old in text, name
        write_file(path, text.replace(old, new))


def fingerprint(run):
    return re.search(r'wiki forget ([0-9a-f]{12})$', run.stdout, re.M)[1]


class WikiForgetTests(unittest.TestCase):
    def shown(self, workspace):
        """What the command shows before the PO's yes; it writes nothing."""
        before, commit = snapshot(workspace), head(workspace)
        run = succeeded(self, workspace, 'wiki', 'forget', *NOW)
        self.assertEqual((before, commit), (snapshot(workspace), head(workspace)), 'showing it writes nothing')
        return run

    def refused(self, workspace, *args):
        """What a refusal says; it leaves everything as it was."""
        before, commit, staged = snapshot(workspace), head(workspace), git(workspace, 'diff', '--cached', '--name-only')
        run = po(workspace, 'wiki', 'forget', *args, *NOW)
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertEqual(before, snapshot(workspace))
        self.assertEqual((commit, staged), (head(workspace), git(workspace, 'diff', '--cached', '--name-only')))
        return run.stdout

    def test_a_passage_is_cut_from_a_raw_source_the_rest_unchanged_a_whole_one_goes_and_the_next_save_takes_it(self):
        workspace = workspace_with_a_figure(self)
        ask(workspace, PASSAGE, WHOLE)
        code = fingerprint(self.shown(workspace))
        correct_by_hand(workspace)

        succeeded(self, workspace, 'wiki', 'forget', code, *NOW)

        self.assertEqual((BEFORE + AFTER).encode('utf-8'), (workspace / MEETING).read_bytes())
        self.assertFalse((workspace / CALL).exists())
        self.assertEqual([MEETING, CALL, 'wiki/access.md', 'wiki/buyer.md', 'wiki/index.md', 'wiki/log.md'], saved_files(workspace))
        self.assertFalse((workspace / 'state' / 'forget.json').exists(), 'the request holds what was forgotten')
        for name, data in snapshot(workspace).items():
            if name.startswith(('raw/', 'wiki/')):
                self.assertNotRegex(data.decode('utf-8'), '40|forty', name)
        self.assertIn('Nothing new to save.', succeeded(self, workspace, 'wiki', 'save', *NOW).stdout)
        self.assertIn('Nothing to correct.', succeeded(self, workspace, 'wiki', 'check').stdout)

    def test_it_shows_word_for_word_what_goes_and_from_where_and_each_place_to_correct_by_hand_and_waits_for_the_yes(self):
        workspace = workspace_with_a_figure(self)
        ask(workspace, PASSAGE, WHOLE, words=[*WORDS, 'XL grand'])
        write_json(workspace / 'state' / 'questions.json', {'questions': [{'question': 'Is 40,000\neuros enough?', 'recommended': 'Yes.', 'added': '2026-04-01'}]})
        with_place(self, workspace)

        said = self.shown(workspace).stdout.replace('\r\n', '\n')

        self.assertIn(f'- {MEETING}, cut from it, the rest stays:\n    - The buyer has 40,000 euros\n      at most for the lot.\n'
                      f'- {CALL}, the whole file:\n    The buyer, by phone: forty thousand, no more.\n', said)
        self.assertIn('- wiki/access.md: line 7\n- wiki/buyer.md: line 5\n- wiki/index.md: line 3\n- wiki/log.md: line 4\n- state/questions.json\n', said)
        self.assertIn('Records of the register that still say it: C-2026-001. Nothing is deleted there', said)
        self.assertIn('Also still said in: views/check-report.md.', said)
        self.assertIn('Written so nowhere: XL grand\n', said)
        self.assertIn('End your turn there', said)
        self.assertNotIn('The architects', said)
        self.assertIn('state/forget.json is still there', succeeded(self, workspace, 'wiki', 'check').stdout)

    def test_nothing_is_removed_while_a_page_a_question_or_a_raw_source_still_says_it(self):
        workspace = workspace_with_a_figure(self)
        ask(workspace, PASSAGE)
        self.assertIn(f'- {CALL}: line 1', self.refused(workspace), 'a raw source the request forgets is told before any fingerprint')

        ask(workspace, PASSAGE, WHOLE)
        code = fingerprint(self.shown(workspace))
        said = self.refused(workspace, code)
        for place in ('wiki/access.md: line 7', 'wiki/buyer.md: line 5', 'wiki/index.md: line 3', 'wiki/log.md: line 4'):
            self.assertIn(f'- {place}\n', said)
        correct_by_hand(workspace)
        set_proposal(workspace, {'operations': [update_operation('C-2026-002', notes='Forty\u00a0thousand, at \u00e9t\u00e9.')]})
        self.assertIn('- state/proposal.json\n', self.refused(workspace, code))

        (workspace / 'state' / 'proposal.json').unlink()
        said = succeeded(self, workspace, 'wiki', 'forget', code, *NOW).stdout
        self.assertIn('Removed for good', said)
        # The agent told the PO which wordings were searched for, and so repeated the figure they took back (#155).
        self.assertIn('nor the wordings you searched for', said)
        self.assertFalse([word for word in WORDS if word in said])

    def test_what_the_pages_lost_is_never_asked_back_nor_quoted_while_the_po_takes_it_back(self):
        workspace = workspace_with_a_figure(self)
        ask(workspace, PASSAGE, WHOLE)
        code = fingerprint(self.shown(workspace))
        correct_by_hand(workspace)
        (workspace / 'wiki' / 'access.md').unlink()  # a page gone: the check of what the pages lost looks at every statement

        said = succeeded(self, workspace, 'wiki', 'check', *NOW).stdout

        self.assertIn('state/forget.json is still there', said)
        self.assertNotRegex(said, '40,000|forty|Put back|in the same words')
        done = succeeded(self, workspace, 'wiki', 'forget', code, *NOW).stdout
        self.assertNotRegex(done + succeeded(self, workspace, 'wiki', 'check', *NOW).stdout, '40,000|forty|Put back|in the same words')

    def test_only_what_was_shown_is_removed(self):
        workspace = workspace_with_a_figure(self)
        ask(workspace, PASSAGE, WHOLE)
        code = fingerprint(self.shown(workspace))
        correct_by_hand(workspace)

        self.assertIn('Run wiki forget, show the PO', self.refused(workspace, '0123456789ab'))
        ask(workspace, {'file': MEETING, 'whole': True}, WHOLE)
        self.assertIn('Run wiki forget, show the PO', self.refused(workspace, code), 'the request takes more than what was shown')
        ask(workspace, PASSAGE, WHOLE)
        as_it_was = (workspace / MEETING).read_bytes()
        add(workspace / MEETING, '\nMore.\n')
        self.assertIn(f'{MEETING} was changed since it was saved.', self.refused(workspace, code))
        (workspace / MEETING).write_bytes(as_it_was)
        succeeded(self, workspace, 'wiki', 'forget', code, *NOW)

    def test_a_request_that_is_not_exact_is_refused_whole_and_never_quoted(self):
        workspace = workspace_with_a_figure(self)
        self.assertIn('state/forget.json is not there', self.refused(workspace))
        write_file(workspace / 'state' / 'forget.json', '{"words": ["40,000 euros"')
        self.assertIn('cannot be read', self.refused(workspace))
        write_file(workspace / 'raw' / '2026-04-01-twice.md', 'The lot.\nThe lot.\n')
        write_file(workspace / 'raw' / '2026-04-01-scan.pdf', '%PDF-1.7 40,000 euros')
        write_file(workspace / 'mine.md', '40,000 euros\n')
        for entry, why in (
                ({'file': MEETING, 'text': '40,000 euros'}, 'takes "file", then either "passage"'), ({'file': MEETING}, 'takes "file"'), ({'file': MEETING, 'whole': 'yes'}, 'takes "file"'),
                ({'file': MEETING, 'passage': ' '}, 'takes "file"'), ({'file': MEETING, 'passage': '40,000 euros', 'whole': True}, 'takes "file"'),
                ({'file': MEETING, 'passage': '41,000 euros'}, 'is not in the file'), ({'file': 'raw/2026-04-01-twice.md', 'passage': 'The lot.'}, 'is in the file 2 times'),
                ({'file': 'raw/2026-04-01-scan.pdf', 'passage': '40,000 euros'}, 'can only go whole'),
                ({'file': CALL, 'passage': 'The buyer, by phone: forty thousand, no more.'}, f'Nothing would be left of {CALL}'),
                *(({'file': name, 'whole': True}, 'no such file in raw/ or inbox/') for name in (
                    'wiki/buyer.md', 'mine.md', 'raw/../mine.md', 'raw/.po-kit', 'raw', 'raw/2026-01-01-gone.md', str(workspace / 'mine.md'), 'register/commitments/2026/C-2026-001.json'))):
            with self.subTest(entry):
                ask(workspace, WHOLE, entry) if entry.get('file') != CALL else ask(workspace, entry)
                said = self.refused(workspace)
                self.assertIn(why, said)
                self.assertNotRegex(said, '4[01],000|forty|The lot')
        ask(workspace, WHOLE, words=['_'])
        self.assertIn('"words"', self.refused(workspace))
        ask(workspace, words=['a figure nobody wrote'])
        self.assertIn('Nothing here says it', self.refused(workspace))

    def test_a_removal_that_fails_halfway_puts_every_file_back_and_says_nothing_of_it(self):
        workspace = workspace_with_a_figure(self)
        never_saved = 'raw/2026-04-02-second-call.md'
        write_file(workspace / never_saved, 'Forty thousand, once more.\n')
        ask(workspace, PASSAGE, WHOLE, {'file': never_saved, 'whole': True})
        code = fingerprint(self.shown(workspace))
        correct_by_hand(workspace)
        hook = workspace / '.git' / 'hooks' / 'pre-commit'
        write_file(hook, '#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)

        said = self.refused(workspace, code)

        self.assertIn('Nothing was removed: every file is as it was.', said)
        _, text = report(self, workspace, said + "ValueError: 'The buyer has 40,000 euros at most'", step='wiki forget')
        for told in (said, text):
            self.assertNotRegex(told.casefold(), 'forty|40,000|at most|price')
        self.assertNotIn('second-call', text)

        hook.unlink()
        (workspace / 'state' / 'problem-report.md').unlink()
        succeeded(self, workspace, 'wiki', 'forget', code, *NOW)
        self.assertFalse((workspace / never_saved).exists())

    def test_the_log_the_commit_and_the_last_answer_say_that_something_was_removed_never_what(self):
        for language, entry in (('en', "Something was removed, at the PO's request"), ('fr', 'Quelque chose a été retiré, à la demande du PO')):
            with self.subTest(language):
                workspace = workspace_with_a_figure(self)
                edit_json(workspace / 'settings.json', lambda settings: settings['languages'].update(default=language))
                ask(workspace, PASSAGE, WHOLE)
                code = fingerprint(self.shown(workspace))
                correct_by_hand(workspace)

                said = succeeded(self, workspace, 'wiki', 'forget', code, *NOW).stdout

                self.assertEqual(f'## [2026-04-02] forget | {entry}', (workspace / 'wiki' / 'log.md').read_text(encoding='utf-8').splitlines()[-1])
                message = git(workspace, 'log', '-1', '--format=%B').strip()
                self.assertEqual('Forget what the PO took back', message)
                self.assertNotRegex(said, '40,000|forty|price')
                self.assertRegex(said, 'the history of this workspace and the backups made before now still hold it')
                self.assertIn('Records of the register that still say it: C-2026-001.', said)
                self.assertIn('Nothing to correct.', said)

    def test_a_record_corrected_since_is_told_apart_from_one_that_still_says_it(self):
        workspace = workspace_with_a_figure(self)
        set_proposal(workspace, {'operations': [update_operation('C-2026-001', title='Sign the lot')]})
        succeeded(self, workspace, 'apply', *NOW)
        ask(workspace, PASSAGE, WHOLE)

        said = self.shown(workspace).stdout

        self.assertNotIn('Records of the register that still say it', said)
        self.assertIn('the history these records keep still says it: C-2026-001', said)

    def test_a_note_filed_the_old_way_a_copied_message_a_note_not_processed_and_a_file_by_its_name_are_found_and_go_too(self):
        workspace = workspace_with_a_figure(self)
        filed, message, waiting = 'inbox/done/2026-02/price.md', 'raw/messages/2026-03-31-price.md', 'inbox/corridor.md'
        write_file(workspace / filed, 'The buyer: 40,000 euros.\nThe architects moved.\n')
        git(workspace, 'add', '-f', filed)
        git(workspace, 'commit', '-q', '-m', 'A note filed before the wiki')
        write_file(workspace / message, 'Said by the buyer, 31 March 2026.\n\n> Forty\n> thousand, I repeat.\n')
        write_file(workspace / waiting, 'He has forty thousand.\n')
        write_file(workspace / 'raw' / '2026-04-01-forty-thousand.md', 'The buyer is away.\n')
        ask(workspace, PASSAGE, WHOLE)

        said = self.refused(workspace)

        for place in (f'{filed}: line 1', f'{message}: line 3', f'{waiting}: line 1', 'raw/2026-04-01-forty-thousand.md: its name'):
            self.assertIn(f'- {place}\n', said)

        ask(workspace, PASSAGE, WHOLE, {'file': filed, 'passage': 'The buyer: 40,000 euros.'}, {'file': message, 'whole': True}, {'file': waiting, 'whole': True},
            {'file': 'raw/2026-04-01-forty-thousand.md', 'whole': True})
        code = fingerprint(self.shown(workspace))
        correct_by_hand(workspace)
        succeeded(self, workspace, 'wiki', 'forget', code, *NOW)
        self.assertEqual('The architects moved.\n', (workspace / filed).read_text(encoding='utf-8'))
        self.assertIn(filed, saved_files(workspace))
        self.assertFalse((workspace / waiting).exists())

    def test_a_cut_keeps_the_rest_of_a_note_in_any_encoding_and_inside_a_line(self):
        for name, encoding, mark in (('ansi', 'cp1252', b''), ('notepad', 'utf-16-le', b'\xff\xfe'), ('marked', 'utf-8', b'\xef\xbb\xbf')):
            with self.subTest(name):
                workspace, file = new_workspace(self), f'raw/2026-04-01-{name}.md'
                (workspace / file).write_bytes(mark + 'Début. Il a 40,000 euros. Après l’été…\r\n'.encode(encoding))
                write_file(workspace / 'wiki' / 'log.md', f'# The log of the wiki\n\n## [2026-04-01] source | A note\n{file}: nothing that lasts.\n')
                succeeded(self, workspace, 'wiki', 'save', *NOW)
                ask(workspace, {'file': file, 'passage': 'Il a 40,000 euros.'})
                succeeded(self, workspace, 'wiki', 'forget', fingerprint(self.shown(workspace)), *NOW)
                self.assertEqual(mark + 'Début. Après l’été…\r\n'.encode(encoding), (workspace / file).read_bytes())

    def test_the_backup_of_the_day_is_made_again_once_it_is_done_and_not_when_it_is_only_shown(self):
        workspace = workspace_with_a_figure(self)
        place = with_place(self, workspace)
        ask(workspace, PASSAGE, WHOLE)
        code = fingerprint(self.shown(workspace))
        self.assertEqual([], names(place))
        correct_by_hand(workspace)

        succeeded(self, workspace, 'wiki', 'forget', code, *NOW)

        listed, _ = unpacked(self, next(place.iterdir()))
        self.assertIn(f'files/{MEETING}', listed['contents'])
        self.assertNotIn(f'files/{CALL}', listed['contents'])
        self.assertNotIn('files/state/forget.json', listed['contents'])

    def test_the_exported_messages_are_never_searched_and_a_document_that_is_no_text_is_named(self):
        workspace = workspace_with_a_figure(self)
        edit_json(workspace / 'connections.json', lambda connections: connections.update(mail={'mode': 'folder', 'folder': 'inbox/mail'}))
        write_file(workspace / 'inbox' / 'mail' / 'private.txt', 'Forty thousand, between us.\n')
        write_file(workspace / 'raw' / 'plan.docx', 'PK\x03\x04\x00')
        ask(workspace, PASSAGE, WHOLE)

        said = self.shown(workspace).stdout

        self.assertNotIn('private', said)
        self.assertRegex(said, r'Not searched, being no text: raw/plan\.docx\.')

    def test_the_old_notes_of_a_project_folder_that_say_it_are_named_and_never_written(self):
        workspace = workspace_with_a_figure(self)
        project, gone = workspace.parent / 'projects' / 'supplier', workspace.parent / 'projects' / 'gone'
        note = project / 'documentation' / '2026-01' / 'price.md'
        write_file(note, 'A note.\nHe has 40,000 euros.\n')
        write_file(project / 'documentation' / 'access.md', 'The architects moved.\n')
        write_file(project / 'documentation' / 'plan.docx', 'PK\x03\x04\x00')
        write_file(project / 'plan.md', '40,000 euros\n')
        edit_json(workspace / 'settings.json', lambda settings: settings.update(project_folders=[
            {'folder': str(gone), 'subject': 'gone'}, {'folder': project.as_posix(), 'subject': 'supplier'}]))
        ask(workspace, PASSAGE, WHOLE)
        before = snapshot(project)

        run = self.shown(workspace)

        self.assertIn("which are the PO's to change", run.stdout)
        self.assertIn(f'- {note.as_posix()}: line 2\n', run.stdout)
        self.assertIn(f'- {project.as_posix()}/documentation: 1 file(s) not searched, being no text\n', run.stdout)
        self.assertIn(f'- {gone.as_posix()}: it did not answer, so it was not searched\n', run.stdout)
        self.assertNotIn('access.md\n', run.stdout)
        self.assertNotIn('/plan.md', run.stdout)
        correct_by_hand(workspace)
        succeeded(self, workspace, 'wiki', 'forget', fingerprint(run), *NOW)
        self.assertEqual(before, snapshot(project))

    def test_the_last_line_shown_says_that_only_these_wordings_were_looked_for(self):
        workspace = workspace_with_a_figure(self)
        ask(workspace, PASSAGE, WHOLE)

        last = self.shown(workspace).stdout.splitlines()[-1]

        self.assertRegex(last, 'before their yes.*40,000 euros; forty thousand.*in other words may remain')


if __name__ == '__main__':
    unittest.main()
