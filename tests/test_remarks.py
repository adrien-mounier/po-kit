"""A remark about a person's performance or career: left out and marked, unless the PO's own rules keep it; then whole in the
wiki and its raw sources, and in nothing else the kit makes. Driven as the agent does, on the fictional work of Example Bank."""
import json
import re
import unittest

from helpers import KIT, edit_json, git, po, read_json, record_operation, snapshot, succeeded, temporary_folder, write_file
from test_kept_messages import COPY, MAIL, NOW, KeptMessageCase, body, collect, copies, line, message

PERSON = 'the tech lead'
SAID = 'is late with every review this month'
MAILED = f'The reviews of the pilot are done on Mondays.\nBetween us, {PERSON} {SAID}, so plan for it.\nThe next one is on the consent screen.\n'
CUT = '[cut: a remark about a person]'
CUT_FR = '[coup\u00e9 : une remarque sur une personne]'
PRIVATE = f'[private: {PERSON}; only when the PO asks]'
REMARK = {'after': f'Between us, {PERSON}', 'until': ', so plan', 'person': PERSON}
LABELS = {language: read_json(KIT / f'workspace-template/tools/labels/{language}.json').get('remarks', {}) for language in ('en', 'fr')}
LINES = {language: labels.get('rule', '') for language, labels in LABELS.items()}


class RemarkCase(KeptMessageCase):
    def setUp(self):
        super().setUp()
        self.received(MAIL, MAILED)

    def rules(self, text):
        write_file(self.workspace / 'workspace-context.md', text)

    def keep(self):
        self.rules(f'# My context\n\nI am a PO of Example Bank.\n\n- {LINES["en"]}\n')

    def taken(self):
        return self.apply(collect([line(title='Prepare the review')], message(why='when the reviews are', cut=[REMARK])))

    def written(self):
        """The files of the workspace that hold the remark."""
        return sorted(name for name, data in snapshot(self.workspace).items() if SAID.encode() in data)

    def page(self, text):
        """The page of the person, with what it holds about them, listed and logged."""
        write_file(self.workspace / 'wiki/tech-lead.md', f'# The tech lead\n\nDate: 2026-03-31\n\nChooses the design ([mail](../{COPY})).\n\n{text}\n')
        write_file(self.workspace / 'wiki/index.md', '# The pages of the wiki\n\n- [The tech lead](tech-lead.md): what they decide. 2026-03-31\n')
        write_file(self.workspace / 'wiki/log.md', '# The log of the wiki\n\n## [2026-04-01] source | A note on the tech lead\nChanged: tech-lead.md\n')


class CopyTests(RemarkCase):
    def test_without_a_word_from_the_po_it_is_cut_from_the_copy_the_gap_is_marked_and_the_agent_is_told_to_say_so(self):
        said = self.taken()

        self.assertEqual(MAILED.replace(SAID, CUT), body(self.workspace / COPY))
        self.assertEqual([MAIL], self.written())
        self.assertNotIn('private:', (self.workspace / COPY).read_text(encoding='utf-8'))
        self.assertIn(f'Left out of {COPY}: a remark about a person. Tell the PO', said)

    def test_with_the_line_of_the_po_it_is_kept_whole_under_the_mark_whichever_the_language_of_the_line(self):
        for language, rule in LINES.items():
            with self.subTest(language=language):
                self.setUp()
                self.rules('# Mes r\u00e8gles\r\n\r\n* ' + rule.replace("'", '\u2019') + '\r\n')
                said = self.taken()

                self.assertEqual(MAILED, body(self.workspace / COPY))
                self.assertIn(f'\n- {PRIVATE}\n', (self.workspace / COPY).read_text(encoding='utf-8').split('\n---\n')[0])
                self.assertIn(f'opens with {PRIVATE}', said)
                self.assertEqual([MAIL, COPY], self.written())

    def test_a_remark_whose_words_before_it_stand_in_other_lines_is_told_apart_before_anything_is_cut(self):
        self.received(MAIL, 'The tech lead owns the build.\n' + MAILED)
        self.refused(collect([line()], message(cut=[{'after': PERSON, 'person': PERSON}])), f"'{PERSON}' stands in 2 lines")

    def test_only_the_exact_line_lifts_the_ban(self):
        for text in (f'Never: {LINES["en"]}\n', f'~~{LINES["en"]}~~\n', LINES['en'].replace('career', 'work') + '\n'):
            with self.subTest(text=text):
                self.setUp()
                self.rules(text)
                self.taken()
                self.assertEqual([MAIL], self.written())

    def test_neither_lifting_the_ban_nor_setting_it_again_changes_what_was_copied(self):
        self.taken()
        self.keep()
        self.taken()
        self.assertEqual([COPY], copies(self.workspace))
        self.assertEqual([MAIL], self.written())

        other = 'exports/mail/received/other.txt'
        self.received(other, MAILED)
        for rule in (LINES['en'], ''):
            self.rules(rule + '\n')
            self.apply(collect([line(other)], message(other, about='other', cut=[REMARK])))
            self.assertEqual(MAILED, body(self.workspace / 'raw/messages/2026-03-31-other.md'))
        self.assertEqual(2, len(copies(self.workspace)))


class NowhereElseTests(RemarkCase):
    def test_the_register_refuses_a_line_that_holds_the_mark_with_the_ban_or_without_it(self):
        for lift in (False, True):
            if lift:
                self.keep()
            for mark in (PRIVATE, CUT, '[coup\u00e9 : une remarque sur une personne]', '[priv\u00e9 : le chef ; seulement quand le PO le demande]'):
                with self.subTest(mark=mark, lift=lift):
                    self.refused({'operations': [record_operation('commitment', notes=f'{mark} Late.')]}, 'Line 1: it holds a remark about a person')
            self.refused({'collected_at': NOW, 'operations': [], 'unclassified': [{'source': 'a mail', 'text': f'{PRIVATE} Late.'}]},
                         'it holds a remark about a person')

    def test_a_text_of_the_agent_that_holds_the_mark_enters_no_page_pack_nor_ticket(self):
        state = self.workspace / 'state'
        write_file(state / 'morning.json', json.dumps({'headline': f'{PRIVATE} Late.'}))
        run = po(self.workspace, 'morning', '-Now', NOW)
        self.assertIn('a remark about a person', run.stdout + (self.workspace / 'views/morning.html').read_text(encoding='utf-8'))
        self.assertNotIn('Late.', (self.workspace / 'views/morning.html').read_text(encoding='utf-8'))
        write_file(state / 'steering.json', json.dumps({'headline': f'{PRIVATE} Late.'}))
        write_file(state / 'backlog-changes.json', json.dumps({'changes': [{
            'id': '1', 'kind': 'create', 'project': 'ONB', 'after': {'title': f'{CUT} Review'}, 'reason': 'Asked.',
            'source': {'where': 'the PO', 'read_on': '2026-04-01'}, 'state': 'proposed'}]}))
        write_file(self.workspace / 'views/weekly/2026-04-01.md', f'{PRIVATE} Late.\n')
        for command in (('steering', '2026-04-03'), ('backlog', 'check'), ('verify', 'views/weekly/2026-04-01.md')):
            with self.subTest(command=command):
                run = po(self.workspace, *command, '-Now', NOW)
                self.assertEqual(1, run.returncode, run.stdout)
                self.assertIn('a remark about a person', run.stdout)

    def test_nothing_the_kit_writes_or_prints_for_a_text_holds_what_the_wiki_keeps(self):
        self.keep()
        self.taken()
        self.page(f'{PRIVATE} Quillwort {SAID} ([mail](../{COPY})).')
        succeeded(self, self.workspace, 'wiki', 'save', '-Now', NOW)
        edit_json(self.workspace / 'connections.json', lambda connections: connections.update(calendar={'mode': 'folder', 'folder': 'exports/calendar'}))
        write_file(self.workspace / 'state/calendar.json', json.dumps({'read_at': NOW, 'from': '2026-04-01', 'to': '2026-04-15', 'meetings': [
            {'title': 'Review with the tech lead', 'start': '2026-04-01T14:00:00+01:00', 'end': '2026-04-01T15:00:00+01:00', 'attendees': [PERSON],
             'status': 'accepted'}]}))

        printed = ''.join(po(self.workspace, *command, '-Now', NOW).stdout for command in (
            ('morning',), ('brief',), ('export', '2026-03-01'), ('steering', '2026-04-03'), ('view', 'ranking'), ('view', 'objectives'), ('check',),
            ('wiki', 'check')))

        self.assertIn('Prepare the review', printed)
        self.assertIn('Review with the tech lead', printed)
        self.assertNotRegex(printed, f'Quillwort|{SAID}')
        self.assertEqual([MAIL, COPY, 'wiki/tech-lead.md'], self.written())


class WikiTests(RemarkCase):
    LATE = f'{PRIVATE} Late with every review of March, all of them ([mail](../{COPY})).'

    def setUp(self):
        super().setUp()
        self.keep()
        self.taken()

    def test_wiki_check_says_that_remarks_are_kept_only_while_the_line_stands(self):
        self.assertIn('Remarks about people are kept', succeeded(self, self.workspace, 'wiki', 'check').stdout)
        self.rules('# My context\n')
        self.assertNotIn('Remarks about people', succeeded(self, self.workspace, 'wiki', 'check').stdout)

    def test_a_check_of_the_wiki_never_quotes_a_remark_that_a_page_lost(self):
        self.page(self.LATE)
        succeeded(self, self.workspace, 'wiki', 'save')
        self.page('')
        with open(self.workspace / 'wiki/log.md', 'a', encoding='utf-8', newline='\n') as log:
            log.write('\n## [2026-04-01] check | 1 link added\nChanged: tech-lead.md\n')

        self.assertNotIn('Late with every review', succeeded(self, self.workspace, 'wiki', 'check').stdout)

    def test_with_the_ban_set_again_what_was_kept_stays_and_a_page_that_gains_a_remark_is_not_saved(self):
        self.page(self.LATE)
        succeeded(self, self.workspace, 'wiki', 'save')
        self.rules('# My context\n')
        self.page(self.LATE + '\n\nLikes a short agenda.')
        succeeded(self, self.workspace, 'wiki', 'save')

        before = git(self.workspace, 'rev-parse', 'HEAD')
        self.page(f'{self.LATE}\n\n{PRIVATE} Hopes for another post ([mail](../{COPY})).')
        run = po(self.workspace, 'wiki', 'save')

        self.assertEqual(1, run.returncode, run.stdout)
        self.assertRegex(run.stdout, r'(?s)Nothing was saved\..*wiki/tech-lead\.md')
        self.assertNotIn('another post', run.stdout)
        self.assertEqual(before, git(self.workspace, 'rev-parse', 'HEAD'))

    def test_the_line_and_the_marks_the_agent_is_given_are_those_the_program_reads(self):
        routine = (KIT / 'routines/po-kit-change-settings/SKILL.md').read_text(encoding='utf-8')
        for rule in LINES.values():
            self.assertRegex(routine, rf'(?m)^ +{re.escape(rule)}$')
        rules = (KIT / 'workspace-template/AGENTS.md').read_text(encoding='utf-8')
        self.assertIn(f"`{PRIVATE.replace(PERSON, '<person>')}`", rules)
        self.assertIn(f'`{CUT}`', rules)


class OlderWikiTests(RemarkCase):
    """An older wiki is copied whole, before anyone read it: its remarks are cut from the copy as each page is taken in."""
    PAGE = f'# Reviews\r\n\r\n- They are done on Mondays.\r\n- Caf\u00e9 talk: {PERSON} {SAID}.\r\n- The next is on the consent screen.'
    COPIED = 'raw/older/team-wiki/reviews.md'

    def setUp(self):
        super().setUp()
        self.folder = temporary_folder(self) / 'team wiki'
        write_file(self.folder / 'reviews.md', self.PAGE)
        self.copied = self.older(self.folder)

    def older(self, *args):
        return succeeded(self, self.workspace, 'wiki', 'older', *args, '-Now', NOW).stdout

    def write(self, text):
        write_file(self.workspace / self.COPIED, text)
        return po(self.workspace, 'wiki', 'save', '-Now', NOW)

    def test_the_agent_is_given_the_mark_in_the_language_of_the_workspace(self):
        edit_json(self.workspace / 'settings.json', lambda settings: settings['languages'].update(default='fr'))
        self.assertIn(f'`{CUT_FR}` in place of its words', self.older(self.COPIED.rpartition('/')[0]))
        write_file(self.workspace / 'wiki/chef.md', f'# Le chef\n\nDate : 2026-04-01\n\n[priv\u00e9 : le chef ; seulement quand le PO le demande] {SAID}.\n')
        self.assertIn(CUT_FR, po(self.workspace, 'wiki', 'save', '-Now', NOW).stdout)

    def test_the_cut_of_a_remark_is_saved_and_stays_and_the_folder_of_the_po_is_not_touched(self):
        self.assertIn(f'`{CUT}` in place of its words', self.copied)
        for mark in (CUT, CUT_FR):
            with self.subTest(mark=mark):
                self.setUp()
                # An agent's editor may write other line ends, and end the last line.
                cut = self.PAGE.replace(f'{PERSON} {SAID}', mark).replace('\r\n', '\n') + '\n'
                run = self.write(cut)

                self.assertEqual(0, run.returncode, run.stdout)
                self.assertIn(f'Cut from {self.COPIED}: a remark about a person. Tell the PO', run.stdout)
                self.assertNotIn(SAID, run.stdout)
                self.assertEqual('', git(self.workspace, 'status', '--porcelain', '--', 'raw'))
                self.assertIn('Nothing new to copy', self.older(self.folder))
                self.assertEqual([MAIL], self.written())
                self.assertEqual(self.PAGE.encode(), (self.folder / 'reviews.md').read_bytes())
                self.assertNotIn('Cut from', succeeded(self, self.workspace, 'wiki', 'save', '-Now', NOW).stdout)

    def test_any_other_change_is_refused_beside_a_cut_or_without_one_and_so_is_a_cut_elsewhere(self):
        cut = self.PAGE.replace(f'{PERSON} {SAID}', CUT)
        for name, text in {'another word': self.PAGE.replace('Mondays', 'Fridays'), 'a cut and another word': cut.replace('Mondays', 'Fridays'),
                           'a cut and more': cut + '\r\n- One more.', 'a mark added': f'{self.PAGE} {CUT}', 'a line gone': cut.replace('- They are done on Mondays.\r\n', ''),
                           'another mark': self.PAGE.replace(SAID, '[cut: a price]'), 'no mark': self.PAGE.replace(SAID, '')}.items():
            with self.subTest(change=name):
                run = self.write(text)
                self.assertEqual(1, run.returncode, run.stdout)
                self.assertIn(f'{self.COPIED} was changed since it was saved.', run.stdout)
        self.assertEqual(0, self.write(cut).returncode)
        self.assertEqual(1, self.write(self.PAGE).returncode, 'the remark does not come back')
        self.write(cut)

        write_file(self.workspace / 'raw/mine.md', self.PAGE)
        succeeded(self, self.workspace, 'wiki', 'save', '-Now', NOW)
        write_file(self.workspace / 'raw/mine.md', cut)
        self.assertIn('raw/mine.md was changed', po(self.workspace, 'wiki', 'save', '-Now', NOW).stdout)

    def test_a_note_filed_before_the_wiki_stays_as_it_is_and_nothing_is_said_of_a_cut_once_the_po_keeps_the_remarks(self):
        write_file(self.workspace / 'inbox/done/2026-02/call.md', 'The reviews are on Mondays.\n')
        self.assertIn('write no copy of it in raw/. A remark', self.older())
        self.keep()
        self.assertNotIn('A remark', self.older() + self.older('raw/older/team-wiki'))


if __name__ == '__main__':
    unittest.main()
