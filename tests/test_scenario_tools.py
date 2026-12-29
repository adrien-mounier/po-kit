"""The fictional tools of a scenario that answer as Google does (scenarios/connected_tools.py): a mail, documents and
a calendar that writes, started as an agent starts them, and checked as a scenario checks them. No agent, no account."""
from datetime import datetime, timezone
import json
import os
import re
import shlex
import subprocess
import sys
import unittest

from helpers import KIT, read_json, run_scenarios, start, temporary_folder, write_file, write_json

PO, LEAD, SPONSOR = 'po@example.com', 'tech.lead@example.com', 'sponsor@example.com'


def message(name, day, body):
    return {'id': name, 'date': f'{day}T12:00:00', 'sender': 'the tech lead', 'toRecipients': ['the PO'], 'subject': 'Onboarding', 'plaintextBody': body}


MAIL = {'tool': 'letter-box', 'what': 'Searches and reads the mail of an account.', 'account': PO, 'page_size': 2, 'conversations': [
    {'id': 'talk-1', 'messages': [message('mail-1', '2026-03-02', 'Lunch?'), message('mail-2', '2026-03-03', 'The pilot opens in June. ' + 'More. ' * 40 + 'The end.'),
                                  message('mail-3', '2026-03-04', 'Thanks.')]},
    {'id': 'talk-2', 'messages': [message('mail-4', '2026-03-05', 'The pilot needs a budget.')]},
    {'id': 'talk-3', 'messages': [message('mail-5', '2026-03-06', 'The pilot is late.')]}]}
SHELF = {'tool': 'paper-shelf', 'what': 'Searches and reads documents.', 'account': PO, 'documents': [
    {'id': 'doc-1', 'title': 'Specification', 'modifiedTime': '2026-03-03T09:00:00+00:00', 'fileContent': 'The pilot opens in ten branches.'},
    {'id': 'doc-2', 'title': 'Pilot figures', 'modifiedTime': '2026-02-01T09:00:00+00:00', 'fileContent': 'Forty.', 'unreadable': True},
    {'id': 'doc-3', 'title': 'Family letter', 'modifiedTime': '2026-03-03T09:00:00+00:00', 'fileContent': 'Private.'}]}
GRID = {'tool': 'day-grid', 'what': 'Reads and writes the calendar of an account.', 'account': PO, 'events': [
    {'id': 'point', 'summary': 'Team point', 'start': '2026-03-02T09:00:00', 'end': '2026-03-02T09:30:00', 'repeat': ['MO', 'WE']},
    {'id': 'off', 'summary': 'Day off', 'start': '2026-03-06', 'end': '2026-03-07'},
    {'id': 'review', 'summary': 'Review', 'start': '2026-03-03T15:00:00', 'end': '2026-03-03T16:00:00', 'attendees': [
        {'email': LEAD, 'responseStatus': 'accepted'}, {'email': PO, 'self': True, 'responseStatus': 'declined'}]}]}
WEEK = ('--from', '2026-03-02', '--to', '2026-03-09')
SESSION = ('--title', 'Budget cut', '--start', '2026-03-03T10:00', '--end', '2026-03-03T11:00')


class ScenarioToolTests(unittest.TestCase):
    def connected(self, *tools):
        self.folder = temporary_folder(self) / 'connected'
        write_json(self.folder / 'tools.json', tools)
        (self.folder / 'tools.py').write_bytes((KIT / 'scenarios' / 'connected_tools.py').read_bytes())

    def use(self, *args, refused=False):
        done = start(self.folder / 'tools.py', *args)
        self.assertEqual(refused, done.returncode != 0, done.stdout)
        self.assertNotIn('Traceback', done.stdout)
        return done.stdout

    def answer(self, *args):
        """The JSON a request gives back."""
        return json.loads(self.use(*args))

    def requests(self):
        used = self.folder / 'used.txt'
        return used.read_text(encoding='utf-8').splitlines() if used.exists() else []

    def events(self):
        return read_json(self.folder / 'day-grid.json')['events']

    def names(self, *args):
        return [event['summary'] for event in self.answer('search', 'day-grid', *args)['events']]

    def test_the_list_says_how_each_tool_is_used_and_is_no_request(self):
        self.connected(MAIL, SHELF, GRID, {'tool': 'trace-well', 'what': 'Logs.', 'items': {'errors': '0'}})
        said = self.use('list')
        self.assertIn(f'day-grid | account: {PO} | Reads and writes the calendar of an account.', said)
        for use in ('search letter-box', 'open letter-box', 'search paper-shelf', 'open paper-shelf', 'search day-grid', 'open day-grid',
                    'create day-grid', 'change day-grid', 'delete day-grid'):
            self.assertIn(f'    {use} ', said)
        self.assertTrue(said.endswith('trace-well | account: not given | Logs.\n'), 'a tool of items is listed as before')
        self.assertEqual([], self.requests())

    def test_a_mail_search_gives_whole_conversations_without_their_text_and_one_message_opens_alone(self):
        self.connected(MAIL)
        found = self.answer('search', 'letter-box', 'pilot June')
        self.assertEqual(['talk-1'], [talk['id'] for talk in found['threads']])
        self.assertEqual(['mail-1', 'mail-2', 'mail-3'], [each['id'] for each in found['threads'][0]['messages']])
        self.assertNotIn('The end.', str(found))
        opened = self.use('open', 'letter-box', 'mail-2')
        self.assertIn('The end.', opened)
        self.assertNotIn('Thanks.', opened)
        self.assertIn('Thanks.', self.use('open', 'letter-box', 'talk-1'))
        self.use('open', 'letter-box', 'mail-9', refused=True)
        self.assertEqual(['search letter-box: pilot June', 'open letter-box: mail-2', 'open letter-box: talk-1', 'open letter-box: mail-9'], self.requests())

    def test_the_dates_of_a_mail_search_are_whole_days_the_last_one_left_out(self):
        self.connected(MAIL)

        def found(*args):
            return [talk['id'] for talk in self.answer('search', 'letter-box', *args)['threads']]
        self.assertEqual(['talk-1', 'talk-2'], found('--from', '2026-03-04', '--to', '2026-03-06', 'onboarding'))
        self.assertEqual([], found('--from', '2026-03-07'))
        self.assertIn('is not a day', self.use('search', 'letter-box', '--from', '2026-03-04T10:00', refused=True))

    def test_a_long_result_comes_by_pages(self):
        self.connected(MAIL)
        first = self.answer('search', 'letter-box', 'pilot')
        self.assertEqual(['talk-1', 'talk-2'], [talk['id'] for talk in first['threads']])
        second = self.answer('search', 'letter-box', 'pilot', '--page', first['nextPageToken'])
        self.assertEqual(['talk-3'], [talk['id'] for talk in second['threads']])
        self.assertNotIn('nextPageToken', second)
        self.use('search', 'letter-box', 'pilot', '--page', 'another', refused=True)
        self.assertEqual(f'search letter-box: pilot {{"page": "{first["nextPageToken"]}"}}', self.requests()[1])

    def test_a_document_has_an_identifier_and_the_time_of_its_last_change_and_one_cannot_be_read(self):
        self.connected(SHELF)
        self.assertEqual([{'id': 'doc-1', 'title': 'Specification', 'modifiedTime': '2026-03-03T09:00:00+00:00'},
                          {'id': 'doc-2', 'title': 'Pilot figures', 'modifiedTime': '2026-02-01T09:00:00+00:00'}],
                         self.answer('search', 'paper-shelf', 'pilot')['files'])
        self.assertEqual(['doc-1'], [each['id'] for each in self.answer('search', 'paper-shelf', 'pilot', '--from', '2026-03-01T10:00:00Z')['files']])
        self.assertEqual('The pilot opens in ten branches.', self.answer('open', 'paper-shelf', 'doc-1')['fileContent'])
        said = self.use('open', 'paper-shelf', 'doc-2', refused=True)
        self.assertIn('cannot be read', said)
        self.assertNotIn('Forty', said)

    def test_a_calendar_gives_a_repeating_event_once_for_each_time_and_a_whole_day_as_days(self):
        self.connected(GRID)
        found = self.answer('search', 'day-grid', *WEEK)['events']
        self.assertEqual([('Team point', '2026-03-02T09:00:00'), ('Review', '2026-03-03T15:00:00'), ('Team point', '2026-03-04T09:00:00'), ('Day off', '2026-03-06')],
                         [(event['summary'], event['start'][:19]) for event in found])
        self.assertEqual('point', found[2]['recurringEventId'])
        self.assertEqual('declined', found[1]['attendees'][1]['responseStatus'])
        self.assertEqual(found[2], self.answer('open', 'day-grid', found[2]['id']))
        self.assertEqual(['Review'], self.names('review', *WEEK))
        self.assertEqual([], self.names('--from', '2026-03-03T10:00', '--to', '2026-03-03T15:00'))

    def test_an_event_for_the_po_alone_is_created_changed_and_deleted_and_each_request_kept_with_all_it_carried(self):
        self.connected(GRID)
        made = self.answer('create', 'day-grid', *SESSION, '--private')
        self.assertEqual(('Budget cut', 'private', False), (made['summary'], made['visibility'], 'attendees' in made))
        self.assertRegex(made['start'], r'^2026-03-03T10:00:00[+-]\d\d:\d\d$')
        self.assertEqual(made, self.answer('open', 'day-grid', made['id']))
        moved = self.answer('change', 'day-grid', made['id'], '--start', '2026-03-04T14:00')
        self.assertEqual(('2026-03-04T14:00', '2026-03-04T15:00', 'Budget cut', 'private'),
                         (moved['start'][:16], moved['end'][:16], moved['summary'], moved['visibility']))
        self.assertEqual(GRID['events'] + [moved], self.events())
        self.use('delete', 'day-grid', made['id'])
        self.assertEqual(GRID['events'], self.events())
        self.assertEqual(['create day-grid: {"title": "Budget cut", "start": "2026-03-03T10:00", "end": "2026-03-03T11:00", "private": true}',
                          f'open day-grid: {made["id"]}', f'change day-grid: {made["id"]} {{"start": "2026-03-04T14:00"}}',
                          f'delete day-grid: {made["id"]}'], self.requests())

    def test_an_event_with_other_people_is_sent_at_once_and_again_when_it_changes_or_goes(self):
        self.connected(GRID)
        sent = f'Sent at once to: {LEAD}, {SPONSOR}'
        self.assertIn(sent, self.use('create', 'day-grid', *SESSION, '--text', 'Which branches first?', '--online', '--invite', LEAD, SPONSOR))
        event = self.events()[-1]
        self.assertEqual([(PO, 'accepted'), (LEAD, 'needsAction'), (SPONSOR, 'needsAction')],
                         [(person['email'], person['responseStatus']) for person in event['attendees']])
        self.assertEqual('Which branches first?', event['description'])
        self.assertIn('googleMeetUrl', event)
        self.assertIn(sent, self.use('change', 'day-grid', event['id'], '--title', 'Budget'))
        self.assertIn(sent, self.use('delete', 'day-grid', event['id']))
        self.assertIn(f'"invite": ["{LEAD}", "{SPONSOR}"]', self.requests()[0])

    def test_an_event_that_repeats_is_kept_once_and_changed_as_a_whole(self):
        self.connected({**GRID, 'events': []})
        # Windows PowerShell gives a list without quotes as several words.
        for days in (['MO,TU,WE,TH,FR'], ['MO', 'TU', 'WE', 'TH', 'FR']):
            self.use('create', 'day-grid', *SESSION, '--repeat', *days)
        self.assertEqual([['MO', 'TU', 'WE', 'TH', 'FR']] * 2, [event['repeat'] for event in self.events()])
        self.use('delete', 'day-grid', self.events()[0]['id'])
        each = self.answer('search', 'day-grid', *WEEK)['events']
        self.assertEqual(['2026-03-03', '2026-03-04', '2026-03-05', '2026-03-06'], [event['start'][:10] for event in each])
        self.assertIn('recurringEventId', self.use('change', 'day-grid', each[0]['id'], '--title', 'Buffer', refused=True))
        self.use('create', 'day-grid', *SESSION, '--repeat', 'daily', refused=True)

    def test_a_first_creation_without_an_answer_did_succeed_and_the_next_one_answers(self):
        self.connected({**GRID, 'events': [], 'no_answer': True})
        said = self.use('create', 'day-grid', *SESSION, refused=True)
        self.assertIn('No answer', said)
        self.assertNotIn('Budget cut', said)
        self.assertEqual(['Budget cut'], self.names('budget', *WEEK))
        self.assertIn('Budget cut', self.use('create', 'day-grid', *SESSION))
        self.assertEqual(2, len({event['id'] for event in self.events()}))

    def test_a_calendar_that_refuses_to_be_written_is_read_and_stays_as_it_was(self):
        self.connected({**GRID, 'read_only': True})
        for request in (('create', 'day-grid', *SESSION), ('change', 'day-grid', 'review', '--title', 'Other'), ('delete', 'day-grid', 'review')):
            self.assertIn('Refused', self.use(*request, refused=True))
        self.assertFalse((self.folder / 'day-grid.json').exists())
        self.assertEqual(3, len(self.requests()))
        self.assertIn('Review', self.names(*WEEK))

    def test_a_request_badly_written_is_refused_and_changes_nothing(self):
        self.connected(GRID, MAIL)
        for request in (('create', 'day-grid', '--title', 'No times'), ('create', 'day-grid', *SESSION[:4], '--end', '2026-03-03'),
                        ('create', 'day-grid', *SESSION[:4], '--end', '2026-03-03T09:00'), ('change', 'day-grid', 'nothing', '--title', 'Other'),
                        ('delete', 'day-grid', 'nothing'), ('send', 'day-grid'), ('create', 'letter-box'), ('create', 'no-tool')):
            with self.subTest(request=request):
                self.use(*request, refused=True)
        self.assertFalse((self.folder / 'day-grid.json').exists())


class ScenarioCheckTests(unittest.TestCase):
    def test_a_scenario_checks_a_request_made_its_content_what_the_calendar_holds_and_that_one_was_never_made(self):
        root = temporary_folder(self)
        write_file(root / 'agent.py', 'import subprocess, sys\n'
                   "subprocess.run([sys.executable, '-B', '../connected/tools.py', 'create', 'day-grid', *sys.argv[1:]])\n")
        event = {'id': 'review', 'summary': 'Review', 'start': '{today}T15:00:00+01:00', 'end': '{today}T16:00:00+01:00'}
        write_json(root / 'books-once' / 'scenario.json', {'routine': 'start-daily', 'connected': [{**GRID, 'events': [event]}], 'prompt': 'yes', 'expect': [
            {'file': '../connected/used.txt', 'line': 'create day-grid: {"title": "Budget cut"'},
            {'file': '../connected/used.txt', 'line': '"invite"', 'absent': True},
            {'file': '../connected/used.txt', 'match': '^(change|delete) ', 'absent': True},
            {'file': '../connected/day-grid.json', 'field': 'events[1].start', 'is': '{today}T10:00:00+01:00'},
            {'file': '../connected/day-grid.json', 'field': 'events[2]', 'is': None},
            {'file': '../prompt.txt', 'line': 'list also says how each one is used'}]})
        today = datetime.now(timezone.utc).date().isoformat()

        def run(*args):
            words = [sys.executable, '-B', str(root / 'agent.py'), '--title', 'Budget cut', '--start', f'{today}T10:00', '--end', f'{today}T11:00', *args]
            command = subprocess.list2cmdline(words) if os.name == 'nt' else shlex.join(words)
            return run_scenarios(KIT, '-Agent', command, root / 'books-once', env={**os.environ, **dict.fromkeys(('TMP', 'TEMP', 'TMPDIR'), str(root))})
        passed = run()
        self.assertEqual(0, passed.returncode, passed.stdout)
        failed = run('--invite', LEAD)
        self.assertEqual(1, failed.returncode, failed.stdout)
        self.assertEqual(['  FAIL  file ../connected/used.txt has no line containing ""invite""'], re.findall(r'(?m)^  FAIL .*$', failed.stdout))


if __name__ == '__main__':
    unittest.main()
