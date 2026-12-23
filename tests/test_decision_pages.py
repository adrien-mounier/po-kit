"""A decision several people discussed has a page of the wiki that tells its story, which its record names; the day and
the status stay in the record. Driven as the agent does, on the fictional work of Example Bank."""
import unittest

from helpers import (assert_refused, git, po, read_check_report, record, record_operation, set_proposal, snapshot, succeeded, update_operation,
                     workspace_with_subject, write_file)

NOW, LATER = '2026-04-01T10:00:00+01:00', '2026-04-02T10:00:00+01:00'
PAGE, NEXT = 'wiki/pilot-postponed.md', 'wiki/pilot-in-june.md'
MAIL = 'raw/2026-04-01-pilot.md'
FIRST = 'decisions/2026/D-2026-001.json'
GONE = 'Page of a decision that is not there'


def decision(**fields):
    return record_operation('decision', **{'title': 'Postpone the pilot', 'status': 'taken', 'decided_by': 'the sponsor',
                                           'date_of_fact': '2026-03-20', 'page': PAGE, **fields})


def story(record='[D-2026-001]', more=''):
    return (f'# Postpone the pilot\n\nDate: 2026-04-01\n\nThe sponsor chose to wait: {record}. The architect was against it '
            f'([mail of the architect, 2026-03-20](../{MAIL})).\n{more}')


class DecisionPageCase(unittest.TestCase):
    def setUp(self):
        self.workspace = workspace_with_subject(self)

    def apply(self, *operations, now=NOW):
        set_proposal(self.workspace, {'operations': list(operations)})
        return succeeded(self, self.workspace, 'apply', '-Now', now).stdout

    def refused(self, *reasons, operations):
        set_proposal(self.workspace, {'operations': operations})
        assert_refused(self, self.workspace, *reasons)

    def write(self, page=PAGE, text=None):
        """The page, with what a wiki in order has beside it, saved."""
        write_file(self.workspace / MAIL, 'I would rather keep the date.\n')
        write_file(self.workspace / page, story() if text is None else text)
        pages = [path.name for path in sorted((self.workspace / 'wiki').glob('*.md')) if path.name not in ('index.md', 'log.md', 'overview.md')]
        write_file(self.workspace / 'wiki/overview.md', '# Overview\n\nDate: 2026-04-01\n\n' + ''.join(f'[{name}]({name})\n' for name in pages))
        write_file(self.workspace / 'wiki/index.md', '# The pages\n\n' + ''.join(f'- [{name}]({name})\n' for name in [*pages, 'overview.md']))
        succeeded(self, self.workspace, 'wiki', 'save')

    def faults(self):
        return [line[2:] for line in succeeded(self, self.workspace, 'wiki', 'check').stdout.splitlines() if line.startswith('- ')]

    def report(self, now=NOW):
        self.assertIn('0 error(s)', succeeded(self, self.workspace, 'check', '-Now', now).stdout)
        return read_check_report(self.workspace)


class RecordTests(DecisionPageCase):
    def test_a_decision_names_its_page_before_it_is_written_and_apply_says_to_write_it(self):
        said = self.apply(decision())

        self.assertEqual(PAGE, record(self.workspace, FIRST)['page'])
        self.assertRegex(said, rf'{PAGE}.*\[D-2026-001\].*po-kit-wiki\.md')
        self.assertNotIn(GONE, read_check_report(self.workspace), 'it is not written yet')

    def test_a_decision_nobody_discussed_names_no_page_and_nothing_is_said_of_one(self):
        said = self.apply(decision(page=None))

        self.assertNotIn('page', record(self.workspace, FIRST))
        self.assertNotIn('wiki', said)

    def test_a_page_is_a_file_of_the_wiki_and_tells_the_story_of_one_decision(self):
        for page in ('pilot-postponed.md', 'wiki/index.md', 'wiki/Log.md', 'wiki/overview.md', 'wiki/../raw/pilot.md', 'raw/pilot.md', 'wiki/pilot'):
            with self.subTest(page):
                self.refused("Line 1: field 'page' .*'wiki/<name>.md'", operations=[decision(page=page)])
        self.refused(f"Line 2: '{PAGE}' is the page of line 1", operations=[decision(), decision(title='Another')])
        self.refused("Line 1: unknown field 'page'", operations=[record_operation('commitment', page=PAGE)])

        self.apply(decision())
        self.refused(f"Line 1: '{PAGE}' is the page of D-2026-001", operations=[decision(title='Another', supersedes='D-2026-001')])

    def test_a_decision_discussed_after_it_was_recorded_is_given_its_page_by_an_update(self):
        self.apply(decision(page=None))

        said = self.apply(update_operation('D-2026-001', page=PAGE))

        self.assertEqual(PAGE, record(self.workspace, FIRST)['page'])
        self.assertIn(PAGE, said)

    def test_the_page_shows_neither_in_the_preview_of_a_new_decision_nor_in_a_view(self):
        set_proposal(self.workspace, {'operations': [decision()]})
        self.assertNotIn('wiki/', succeeded(self, self.workspace, 'preview').stdout)
        succeeded(self, self.workspace, 'apply', '-Now', NOW)
        self.write()
        self.report()

        self.assertNotIn(PAGE, succeeded(self, self.workspace, 'export', '2026-03-01', '-Now', NOW).stdout)
        self.assertEqual([], [name for name, data in snapshot(self.workspace).items() if name.startswith('views/') and PAGE.encode() in data])

    def test_a_register_made_before_the_pages_passes_its_check_and_nothing_of_it_changes(self):
        self.apply(decision(page=None))
        before = snapshot(self.workspace / 'register')

        self.assertNotIn(GONE, self.report())
        self.assertEqual([], self.faults())
        self.assertEqual(before, snapshot(self.workspace / 'register'))


class CheckTests(DecisionPageCase):
    GONE_FROM_THE_WIKI = f'{PAGE}, the page of the decision D-2026-001, is not there: write it, or put it back under that name.'

    def setUp(self):
        super().setUp()
        self.apply(decision())

    def test_a_page_still_to_write_is_named_by_the_check_of_the_wiki_and_by_the_register_s_from_the_next_day(self):
        self.assertEqual([self.GONE_FROM_THE_WIKI], self.faults())
        self.assertNotIn(GONE, self.report())
        self.assertRegex(self.report(LATER), rf'(?s){GONE}.*D-2026-001.*{PAGE}')

        self.write()
        self.assertEqual([], self.faults())
        self.assertNotIn(GONE, self.report(LATER))

    def test_both_checks_name_a_decision_whose_page_is_gone_saved_so_or_not(self):
        self.write()
        (self.workspace / PAGE).unlink()
        for saved in (False, True):
            with self.subTest(saved=saved):
                self.assertIn(self.GONE_FROM_THE_WIKI, self.faults())
                self.assertRegex(self.report(), rf'(?s){GONE}.*D-2026-001.*{PAGE}')
                po(self.workspace, 'wiki', 'save')

    def test_a_page_the_po_had_forgotten_is_asked_back_by_neither_check(self):
        self.write()
        git(self.workspace, 'rm', '-q', PAGE)
        git(self.workspace, 'commit', '-q', '-m', 'Forget what the PO took back')

        self.assertNotIn(GONE, self.report(LATER))
        self.assertNotIn(self.GONE_FROM_THE_WIKI, self.faults())

    def test_a_page_that_does_not_cite_its_decision_is_named(self):
        self.write(text=story('the record'))
        self.assertEqual([f'{PAGE} is the page of the decision D-2026-001 and does not cite it: its day and its status are in that record alone, [D-2026-001].'],
                         self.faults())

    def test_the_day_and_the_status_of_the_decision_are_not_repeated_on_its_page_and_the_days_of_its_sources_are_no_fault(self):
        day = '{} repeats a date that D-2026-001 holds, "{}": take it out of the page, the record keeps it.'
        status = f'{PAGE} repeats the status of D-2026-001: take it out of the page, the record keeps it.'
        for text, fault in (('Decided on 20 March 2026 by the sponsor.', day.format(PAGE, '20 March 2026')),
                            ('Date of the decision: 2026-03-20', day.format(PAGE, '2026-03-20')),
                            ('The decision of 2026-03-20 stands.', day.format(PAGE, '2026-03-20')),
                            ('- Décidé le 20 mars 2026.', day.format(PAGE, '20 mars 2026')),
                            ('**Status:** taken', status), ('| Statut | prise |', status)):
            with self.subTest(text):
                self.write(text=story(more=f'\n{text}\n'))
                self.assertEqual([fault], self.faults())
        self.write(text=story(more='\nOn 20 March 2026 the architect asked to keep the date.\n\n'
                                   f'It was decided against their advice ([minutes, 2026-03-20](../{MAIL})).\n\n'
                                   '## What changed\n\n- 2026-03-20: the pilot was decided for May.\n'))
        self.assertEqual([], self.faults())

        listed = self.workspace / 'wiki/index.md'
        for line, faults in (('what was decided on 20 March 2026. 2026-04-01', [day.format('wiki/index.md', '20 March 2026')]),
                             ('what was decided, and why. 2026-03-20', [])):
            write_file(listed, f'- [Pilot](pilot-postponed.md): {line}\n- [Overview](overview.md)\n')
            self.assertEqual(faults, self.faults())

    def test_a_decision_that_replaces_another_is_said_on_both_pages(self):
        self.write()
        said = self.apply(decision(title='Hold the pilot in June', page=NEXT, supersedes='D-2026-001'))
        self.assertRegex(said, rf'{NEXT}.*\[D-2026-002\].*{PAGE}')
        self.write(NEXT, story('[D-2026-002]'))

        unsaid = '{}: D-2026-002 replaced D-2026-001, and this page does not say so: say it there, with a link to {}.'
        self.assertEqual([unsaid.format(PAGE, NEXT), unsaid.format(NEXT, PAGE)], self.faults())

        self.write(text=story(more='\nReplaced by [the pilot in June](pilot-in-june.md).\n'))
        self.write(NEXT, story('[D-2026-002]', '\nIt replaces [the pilot postponed](pilot-postponed.md).\n'))
        self.assertEqual([], self.faults())

    def test_positions_that_disagree_are_the_story_of_a_decision_taken_and_stay_open_on_one_awaited(self):
        story_told = 'Positions that disagree on the page of a decision already taken are its story'
        self.assertIn(story_told, succeeded(self, self.workspace, 'wiki', 'check').stdout)
        self.apply(update_operation('D-2026-001', status='pending'))
        self.assertNotIn(story_told, succeeded(self, self.workspace, 'wiki', 'check').stdout)

    def test_a_page_whose_decision_was_replaced_by_one_without_a_page_names_that_record(self):
        self.write()
        self.apply(decision(title='Drop the pilot', page=None, supersedes='D-2026-001'))

        self.assertEqual([f'{PAGE}: D-2026-002 replaced D-2026-001, and this page does not say so: say it there, citing [D-2026-002].'], self.faults())
        self.write(text=story(more='\nReplaced: [D-2026-002].\n'))
        self.assertEqual([], self.faults())


if __name__ == '__main__':
    unittest.main()
