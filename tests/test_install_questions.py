"""The installation questions: the working hours, the backup and the connected tools, which the PO may
skip at the installation. installquestions says what the daily review asks now, and records an answer."""
import json
import os
import re
import unittest

from helpers import (IDENTITY, KIT, edit_json, git, install, new_workspace, po, read_json, set_proposal, start, subject_operation, succeeded,
                     temporary_folder, write_file, write_json)

# The tour on Monday 2 March 2026, then a daily review each day.
TOUR, SECOND, THIRD = '2026-03-02', '2026-03-03', '2026-03-04'
EVERY = ['working_hours', 'backup', 'tools']


class InstallQuestionTests(unittest.TestCase):
    def setUp(self):
        self.workspace = new_workspace(self)

    def questions(self, *args, day=TOUR):
        return succeeded(self, self.workspace, 'installquestions', *args, '-Today', day).stdout

    def due(self, day=TOUR):
        """The questions the command says to ask now, in its order."""
        return re.findall(r'(?m)^Ask the PO, (\w+): \S', self.questions(day=day))

    def review(self, *args):
        run = start(self.workspace / 'tools' / 'review.py', *args)
        self.assertEqual(0, run.returncode, run.stdout)
        return json.loads(run.stdout)

    def begin_daily(self, day, hour=8):
        """The receipt of the preparation of a daily, as the routine asks for it."""
        return self.review('prepare', '--at', f'{day}T{hour:02}:00:00+01:00')

    def close_daily(self, day):
        coverage = temporary_folder(self) / 'coverage.json'
        write_json(coverage, [{'source': source, 'status': 'off', 'detail': 'Off in this test.'}
                              for source in read_json(self.workspace / 'connections.json') if source != 'on_request_tools'])
        self.review('prepared', coverage)
        self.review('finish', 'complete', '--at', f'{day}T09:00:00+01:00')

    def hold_the_tour(self):
        self.begin_daily(TOUR)
        self.close_daily(TOUR)

    def test_what_was_skipped_at_the_installation_is_not_due_in_the_tour_is_due_at_the_next_daily_and_a_second_skip_a_no_or_an_answer_closes_it(self):
        for name in EVERY:
            self.questions('skipped', name)
        self.assertEqual([], self.due(), 'before the tour')
        self.begin_daily(TOUR)
        self.assertEqual([], self.due(), 'in the tour')
        self.close_daily(TOUR)
        self.assertEqual([], self.due(), 'at the end of the tour')

        self.begin_daily(SECOND)
        self.assertEqual(EVERY, self.due(SECOND), 'at the second daily')
        self.assertRegex(self.questions(day=SECOND), r'Ask the PO, tools: .*First read the reference po-kit-connected-tools\.md, .* sorted')
        self.assertIn('while they have not replied, record nothing', self.questions(day=SECOND))
        self.questions('skipped', 'working_hours', day=SECOND)
        self.assertEqual(['backup', 'tools'], self.due(SECOND), 'after a second skip')
        self.questions('declined', 'backup', day=SECOND)
        self.assertEqual(['tools'], self.due(SECOND), 'after a no')
        self.assertIn('Do not ask the PO about the working hours, the backup.', self.questions(day=SECOND), 'what is closed, said to the agent')
        self.questions('answered', 'tools', day=SECOND)
        self.assertEqual([], self.due(SECOND), 'after an answer')
        self.close_daily(SECOND)

        self.begin_daily(THIRD)
        self.assertEqual([], self.due(THIRD), 'at the third daily')
        kept = read_json(self.workspace / 'state' / 'install-questions.json')['questions']
        self.assertEqual({'working_hours': {'state': 'skipped', 'on': SECOND, 'times': 2}, 'backup': {'state': 'declined', 'on': SECOND},
                          'tools': {'state': 'answered', 'on': SECOND}}, kept)

    def test_the_first_daily_is_the_tour_until_one_finishes_complete_and_its_preparation_sends_the_agent_to_the_tours_reference(self):
        first = self.begin_daily(TOUR)
        self.assertIs(True, first['tour'])
        self.assertIn('po-kit-tour.md', first['next'])
        self.assertTrue((KIT / 'routines' / 'po-kit-tour.md').is_file())
        self.close_daily(TOUR)

        second = self.begin_daily(SECOND)
        self.assertNotIn('tour', second)
        self.assertNotIn('tour', second['next'])

    def test_the_proposals_the_tours_reference_shows_are_taken_as_they_are_and_nothing_in_them_waits_but_what_adds_to_a_watch_list(self):
        shown = (KIT / 'routines' / 'po-kit-tour.md').read_text(encoding='utf-8')
        example = lambda start: json.JSONDecoder().raw_decode(shown, shown.index(start))[0]
        write_file(self.workspace / 'inbox' / '2026-03-02-supplier-portal.md', 'Notes.')
        set_proposal(self.workspace, example('{ "collected_at"'))
        said = succeeded(self, self.workspace, 'apply', 'plain', '-DeferMorning', '-Today', TOUR).stdout
        self.assertNotIn('Waiting for the PO', said)
        self.assertEqual({'supplier-portal', 'C-2026-001', 'D-2026-001'}, {path.stem for path in (self.workspace / 'register').rglob('*.json')})

        set_proposal(self.workspace, {'operations': [example('{ "op": "update"')]})
        self.assertIn('the 1 line(s) of the proposal wait for the PO', succeeded(self, self.workspace, 'apply', 'plain', '-DeferMorning', '-Today', TOUR).stdout)
        succeeded(self, self.workspace, 'apply', '1', '-DeferMorning', '-Today', TOUR)
        write_json(self.workspace / 'state' / 'morning.json', example('{ "meetings"'))
        self.assertNotIn('Not verified', succeeded(self, self.workspace, 'morning', '-Today', TOUR).stdout)

    def test_a_workspace_made_before_this_version_keeps_the_daily_it_has(self):
        (self.workspace / 'state' / 'install-questions.json').unlink()
        self.assertNotIn('tour', self.begin_daily(TOUR))

    def test_an_interrupted_tour_is_taken_up_by_the_next_daily_with_the_subjects_recorded_since_the_day_it_is_and_the_question_that_waits(self):
        first = self.begin_daily(TOUR)
        set_proposal(self.workspace, {'operations': [subject_operation()]})
        succeeded(self, self.workspace, 'apply', '-Today', TOUR)
        self.review('dialogue', 'waiting', '--question', 'Any meetings today?', '--question-id', 'chat')

        same_day = self.begin_daily(TOUR, hour=9)
        self.assertEqual((True, ['mobile-onboarding']), (same_day['tour'], same_day['scope']), 'later the same day')
        resumed = self.begin_daily(TOUR, hour=10)
        self.assertEqual((True, same_day['review_id']), (resumed['resumed'], resumed['review_id']), 'nothing changed since')

        self.review('finish', 'partial', '--at', f'{TOUR}T11:00:00+01:00')
        next_day = self.begin_daily(SECOND)
        self.assertEqual((True, f'{SECOND}T08:00:00+01:00'), (next_day['tour'], next_day['cutoff']), 'the next day')
        self.assertNotIn(next_day['review_id'], (first['review_id'], same_day['review_id']))
        self.assertEqual({'phase': 'waiting', 'question': 'Any meetings today?', 'question_id': 'chat'},
                         read_json(self.workspace / 'state' / 'daily-review.json')['dialogue'])
        self.assertEqual([], self.due(SECOND), 'what was skipped at the installation')

    def test_an_answer_at_any_other_moment_closes_the_question_and_a_skip_said_again_before_it_is_due_does_not(self):
        self.questions('answered', 'working_hours')
        self.questions('declined', 'backup')
        self.questions('skipped', 'tools')
        self.questions('skipped', 'tools')
        self.questions('skipped', 'working_hours')
        self.hold_the_tour()

        self.begin_daily(SECOND)
        self.assertEqual(['tools'], self.due(SECOND))
        self.questions('skipped', 'tools', day=SECOND)
        self.questions('answered', 'tools', day=THIRD)
        kept = read_json(self.workspace / 'state' / 'install-questions.json')['questions']
        self.assertEqual({'working_hours': 'answered', 'backup': 'declined', 'tools': 'answered'}, {name: kept[name]['state'] for name in EVERY})

    def test_a_workspace_made_before_this_version_has_the_backup_due_once_from_its_first_daily_after_the_update_and_nothing_else(self):
        git(self.workspace, 'rm', '-q', 'state/install-questions.json')
        git(self.workspace, 'commit', '-q', '-m', 'A workspace of the kit before')
        update = install(KIT, '-Workspace', self.workspace, '-SkillsFolder', temporary_folder(self) / 'skills', env=dict(os.environ, **IDENTITY))
        self.assertEqual(0, update.returncode, update.stdout)

        self.begin_daily(TOUR)
        self.assertEqual(['backup'], self.due())
        self.assertRegex(self.questions(), r'The copy is not encrypted.* as backup_folder in settings\.json.* then run backup')
        self.assertNotIn('assume', self.questions(), 'the hours of a workspace that never asked them')
        self.questions('skipped', 'working_hours')
        self.assertEqual(['backup'], self.due(), 'after a question this workspace does not ask was skipped')
        self.questions('skipped', 'backup')
        self.assertEqual([], self.due(), 'after one skip')
        self.close_daily(TOUR)
        self.begin_daily(SECOND)
        self.assertEqual([], self.due(SECOND), 'at the next daily')
        self.questions('answered', 'working_hours', day=SECOND)
        self.assertEqual([], self.due(SECOND), 'after the PO gave the working hours')

    def test_a_question_whose_setting_the_po_filled_is_not_asked_and_the_hours_of_the_template_are_no_answer(self):
        for name in EVERY:
            self.questions('skipped', name)
        self.hold_the_tour()
        self.begin_daily(SECOND)
        edit_json(self.workspace / 'settings.json', lambda settings: settings.update(backup_folder='../Backups'))
        self.assertEqual(read_json(KIT / 'workspace-template' / 'settings.json')['working_hours'], read_json(self.workspace / 'settings.json')['working_hours'])
        self.assertEqual(['working_hours', 'tools'], self.due(SECOND), 'the hours are still those of the template')

        edit_json(self.workspace / 'settings.json', lambda settings: settings.update(
            working_hours=[{'from': '10:00', 'to': '12:00'}, {'from': '14:00', 'to': '18:00'}]))
        self.assertEqual(['tools'], self.due(SECOND))
        self.assertIn('Do not ask the PO about the working hours, the backup.', self.questions(day=SECOND))

        # A workspace made before the kit asked these questions, whose PO already chose a place.
        (self.workspace / 'state' / 'install-questions.json').unlink()
        self.assertEqual([], self.due(SECOND))

    def test_until_the_working_hours_are_answered_the_command_has_the_agent_say_which_hours_it_assumes(self):
        assumed = 'say that you assume the working hours 09:00 to 18:00,'
        self.assertIn(assumed, self.questions(), 'in the tour')
        self.questions('declined', 'working_hours')
        self.assertIn(assumed, self.questions(), 'after a no')

        edit_json(self.workspace / 'settings.json', lambda settings: settings.update(
            working_hours=[{'from': '10:00', 'to': '12:00'}, {'from': '14:00', 'to': '18:00'}]))
        self.assertIn('10:00 to 12:00 and 14:00 to 18:00,', self.questions(), 'hours set by hand')
        self.questions('answered', 'working_hours')
        self.assertNotIn('assume', self.questions(), 'after an answer')

    def new_tools(self, *names, day=SECOND):
        """The tools the command says to offer the PO, of those the agent found."""
        offer = re.search(r'(?m)^Offer the PO, once: (.+)\.$', self.questions('newtools', *names, day=day))
        return offer[1].split('; ') if offer else []

    def looks_for_new_tools(self, day=SECOND):
        return 'installquestions newtools' in self.questions(day=day)

    def test_a_tool_offered_once_is_not_offered_again_and_one_that_appears_later_is_once(self):
        said = self.questions('listed', 'document library', 'mail connector', day=TOUR)
        self.assertNotIn('Offer', said, 'the list the PO was shown is their offer')
        self.assertIn('these tools are not offered again', said)
        self.questions('answered', 'tools')
        self.hold_the_tour()
        self.assertTrue(self.looks_for_new_tools())
        self.assertEqual([], self.new_tools('Mail Connector', 'document library'))
        self.assertEqual(['design boards'], self.new_tools('mail connector', 'document library', 'design boards', 'Design boards'))
        self.assertEqual([], self.new_tools('mail connector', 'design boards', day=THIRD))
        self.assertEqual([], self.new_tools('document library', day=THIRD), 'one that was gone and is back')

    def test_a_tool_that_a_list_shows_once_the_question_is_settled_is_not_offered_again(self):
        self.questions('answered', 'tools')
        self.hold_the_tour()
        self.assertNotIn('Offer', self.questions('listed', 'design boards', day=SECOND), 'as when the PO says "connect my calendar"')
        self.assertEqual(['ticket wall'], self.new_tools('design boards', 'ticket wall'))

    def test_a_tool_already_in_the_connections_is_not_offered(self):
        edit_json(self.workspace / 'connections.json', lambda connections: connections.update(
            mail={'mode': 'connector', 'connector': 'mail connector'}, on_request_tools=[{'tool': 'document library', 'what': 'documents'}]))
        self.questions('answered', 'tools')
        self.assertEqual(['design boards'], self.new_tools('mail connector', 'document library', 'design boards'))

    def test_no_tool_is_looked_for_while_the_question_on_the_tools_is_open_nor_once_the_po_wants_none(self):
        self.assertFalse(self.looks_for_new_tools(TOUR), 'in the tour')
        self.hold_the_tour()
        self.begin_daily(SECOND)
        self.assertEqual(EVERY, self.due(SECOND))
        self.assertFalse(self.looks_for_new_tools(), 'while it is due')
        self.questions('skipped', 'tools', day=SECOND)
        self.assertTrue(self.looks_for_new_tools(), 'after a second skip')
        self.questions('declined', 'tools', day=SECOND)
        self.assertFalse(self.looks_for_new_tools(), 'after a no')
        self.assertEqual([], self.new_tools('design boards'))

    def test_a_workspace_made_before_this_version_is_offered_only_the_tools_that_appear_after_the_first_look(self):
        (self.workspace / 'state' / 'install-questions.json').unlink()
        self.assertTrue(self.looks_for_new_tools())
        self.assertEqual([], self.new_tools('mail connector'))
        self.assertEqual(['backup'], self.due(SECOND), 'the backup is still due')
        self.assertEqual(['design boards'], self.new_tools('mail connector', 'design boards', day=THIRD))

    def offers_the_documents(self, day=SECOND):
        return 'document library (the documents)' in self.questions(day=day)

    def read_on_request(self, *tools):
        edit_json(self.workspace / 'connections.json', lambda connections: connections.update(
            on_request_tools=[{'tool': tool, 'what': what} for tool, what in tools]))

    def test_a_po_whose_documents_are_read_when_they_ask_is_offered_once_to_have_the_daily_read_them(self):
        self.read_on_request(('document library', 'the documents'))
        self.questions('answered', 'tools')
        self.assertFalse(self.offers_the_documents(TOUR), 'in the tour')
        self.hold_the_tour()
        self.begin_daily(SECOND)
        self.assertTrue(self.offers_the_documents())
        self.assertEqual('document library', read_json(self.workspace / 'connections.json')['on_request_tools'][0]['tool'], 'kept so until their yes')
        self.assertFalse(self.offers_the_documents())
        self.assertFalse(self.offers_the_documents(THIRD))

    def test_a_workspace_made_before_the_documents_were_a_source_gets_that_offer_too_beside_what_it_kept(self):
        (self.workspace / 'state' / 'install-questions.json').unlink()
        self.read_on_request(('document library', 'the documents'))
        self.assertTrue(self.offers_the_documents())
        self.assertEqual(['backup'], self.due(THIRD))
        self.assertFalse(self.offers_the_documents(THIRD))

    def test_the_documents_are_not_offered_to_a_po_who_has_them_read_who_chose_from_the_list_or_who_has_no_tool_read_when_they_ask(self):
        self.questions('answered', 'tools')
        self.hold_the_tour()
        self.begin_daily(SECOND)
        self.assertNotIn('documents', self.questions(day=SECOND))
        self.read_on_request(('document library', 'the documents'))
        edit_json(self.workspace / 'connections.json', lambda connections: connections.update(documents={'mode': 'connector', 'connector': 'paper-shelf'}))
        self.assertFalse(self.offers_the_documents())
        edit_json(self.workspace / 'connections.json', lambda connections: connections.pop('documents'))
        self.questions('listed', 'document library')
        self.assertFalse(self.offers_the_documents(), 'the list offered them')

    def test_what_is_no_question_or_no_answer_is_refused_and_nothing_is_recorded(self):
        path = self.workspace / 'state' / 'install-questions.json'
        before = path.read_bytes()
        for args in (['answered', 'language'], ['later', 'backup'], ['answered'], ['newtools'], ['newtools', ' '], ['listed'], ['listed', ' ']):
            run = po(self.workspace, 'installquestions', *args)
            self.assertEqual(1, run.returncode, run.stdout)
            self.assertIn('answered, declined or skipped, then one of working_hours, backup, tools', run.stdout)
            self.assertIn('or listed or newtools, then the name of each tool', run.stdout)
        self.assertEqual(before, path.read_bytes())


if __name__ == '__main__':
    unittest.main()
