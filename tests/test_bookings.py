"""The day the PO agreed, booked in their calendar: what the command bookings asks, prints and keeps. The program decides and
the agent carries out, so these tests read what it tells the agent to do, and the list it keeps of what was booked."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import unittest

from helpers import KIT, git, new_workspace, po, read_json, read_page, run_scenarios, start, temporary_folder, write_file, write_json
from morning_fixture import Fixture, operation

DAY = '2026-03-03'
NOW = f'{DAY}T08:30:00+01:00'
MARK = '.git/po-kit-practice-workspace.json'


def block(name, start, end, title, kind='task'):
    return {'id': name, 'kind': kind, 'start': start, 'end': end, 'title': title, 'completion': 'activity' if kind == 'task' else 'none', 'record_ids': [],
            **({'success': 'It is written.'} if kind == 'task' else {})}


BUDGET = block('budget-cut', '10:00', '11:00', 'Budget cut for the sponsor')
REPLY = block('reply', '14:00', '14:30', 'Answer the tech lead')
LUNCH, BUFFER = block('lunch', '12:00', '13:00', 'Lunch', 'break'), block('spare', '17:00', '17:30', 'Buffer', 'buffer')


def event(name, title, start, end, offset='+01:00', day=DAY):
    return {'id': name, 'title': title, 'start': f'{day}T{start}:00{offset}', 'end': f'{day}T{end}:00{offset}', 'attendees': [], 'status': 'accepted'}


class BookingsTestCase(unittest.TestCase):
    def workspace(self, *blocks, writes=True, meetings=(), day=DAY):
        """A workspace with a calendar connected and a day plan the PO agreed, as dayplan agree leaves it."""
        self.ws = new_workspace(self)
        settings = read_json(self.ws / 'settings.json')
        write_json(self.ws / 'settings.json', {**settings, 'timezone': 'Europe/Paris'})
        self.connect(**({} if writes is None else {'writes': writes}))
        self.calendar(*meetings, day=day)
        self.plan(*(blocks or (BUDGET, LUNCH, REPLY, BUFFER)), day=day)

    def connect(self, **more):
        connections = read_json(self.ws / 'connections.json')
        write_json(self.ws / 'connections.json', {**connections, 'calendar': {'mode': 'connector', 'connector': 'day-grid', **more}})

    def plan(self, *blocks, day=DAY, at='08:20'):
        plan = {'date': day, 'start': '09:00', 'end': '18:00', 'blocks': list(blocks)}
        revision = hashlib.sha256(json.dumps(plan, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
        write_json(self.ws / 'state' / 'day-plan.json', {'version': 1, **plan, 'status': 'agreed', 'revision': revision, 'agreed_at': f'{day}T{at}:00+01:00',
                                                         'source': 'the PO, today', 'calendar_known': []})
        git(self.ws, 'add', '-A')
        git(self.ws, 'commit', '-q', '--allow-empty', '-m', 'A plan of the day')

    def calendar(self, *meetings, read_at='08:00:00+01:00', day=DAY):
        write_json(self.ws / 'state' / 'calendar.json', {'read_at': f'{day}T{read_at}', 'from': day, 'to': day, 'meetings': list(meetings), 'absences': []})

    def bookings(self, *words, now=NOW, refused=False):
        done = po(self.ws, 'bookings', *words, '-Now', now)
        self.assertEqual(refused, done.returncode != 0, done.stdout)
        self.assertNotIn('Traceback', done.stdout)
        return done.stdout

    def booked(self, *words, **more):
        """The agent records events that hold in the calendar what it was given for each block."""
        asked, handed = {b['block']: b for b in self.kept()}, []
        for name, event in zip(words[::2], words[1::2]):
            held = asked.get(name, {'title': '?', 'start': NOW, 'end': f'{DAY}T09:30:00+01:00'})
            handed += [name, event, held['title'], held['start'], held['end'], 0, 'repeats' if held.get('repeats') else 'once']
        return self.bookings('booked', *handed, **more)

    def kept(self):
        path = self.ws / 'state' / 'bookings.json'
        return read_json(path).get('bookings', []) if path.exists() else []

    def asked(self, said):
        """What an output has the agent do: the blocks to look for, then those to create."""
        look, _, create = said.partition('Create in the PO')
        if 'Look before' not in look:
            look = ''
        return tuple(re.findall(r'(?m)^- ([\w-]+): "', part) for part in (look, create))


class OnlyWhatTheAgentBookedTests(BookingsTestCase):
    """The rule that matters most: whatever stands in the calendar, nothing is printed on an event that is not in the list."""

    def test_the_calendar_the_connection_names_is_the_one_written_in_and_none_is_named_without_it(self):
        self.workspace()
        self.assertIn("Create in the PO's calendar, through", self.bookings())
        self.connect(writes=True, calendar='Work,\nshared')
        (self.ws / 'state' / 'bookings.json').unlink()
        self.assertIn('Create in the PO\'s calendar "Work, shared", through', self.bookings())
        self.assertIn('Read the PO\'s calendar "Work, shared" again', self.bookings())

    def test_whatever_the_calendar_holds_no_event_of_the_po_is_ever_named(self):
        self.workspace()
        his = [event('po-1', 'Budget cut for the sponsor', '10:00', '11:00'), event('po-2', 'Budget cut for the sponsor', '09:00', '10:00', 'Z'),
               event('po-3', 'Budget cut for the sponsor', '15:00', '16:00'), event('po-4', 'Dentist', '10:00', '11:00'),
               event('po-5', 'Answer the tech lead', '14:00', '14:30'), event('po-6', 'Lunch', '12:00', '13:00'), event('po-7', 'Dentist', '14:00', '14:30')]
        for name, held in {'nothing': [], 'everything': his, 'same instant, another offset': [his[1]], 'same title, other times': [his[2]],
                           'same times, another title': [his[3], his[6]], 'lunch': [his[5]], 'no identifier': [{**his[0], 'id': None}, {**his[4], 'id': None}]}.items():
            for already in ('nothing booked', 'one asked', 'one booked') if name == 'everything' else ('nothing booked',):
                with self.subTest(calendar=name, already=already):
                    (self.ws / 'state' / 'bookings.json').unlink(missing_ok=True)
                    self.calendar()
                    if already != 'nothing booked':
                        self.bookings()
                    if already == 'one booked':
                        self.booked('budget-cut', 'mine-1')
                    self.calendar(*held, read_at='08:40:00+01:00')
                    said = self.bookings(now=f'{DAY}T08:50:00+01:00')
                    if already == 'one asked':
                        # Created without an answer, it may be any of those that fit: the PO alone is asked.
                        self.assertIn('is it the event I booked', said)
                    else:
                        self.assertNotRegex(said, r'po-\d|Dentist')
                    self.assertNotRegex(said, '(?i)delete|move |cancel|change ')

    def test_an_event_of_the_po_at_the_title_and_times_of_a_block_is_left_alone_and_the_block_is_not_booked_beside_it(self):
        # Written at another offset, it is the same time.
        self.workspace(meetings=[event('po-1', 'Budget cut for the sponsor', '09:00', '10:00', 'Z')])
        said = self.bookings()
        self.assertEqual(([], ['reply']), self.asked(said))
        self.assertEqual(['reply'], [b['block'] for b in self.kept()])
        self.assertRegex(self.booked('reply', 'mine-1'), r'Not booked: "Budget cut for the sponsor" 10:00 to 11:00 \(the calendar already holds it')

    def test_an_event_that_was_there_before_the_creation_was_asked_is_never_recorded_as_the_agents(self):
        self.workspace(meetings=[event('po-4', 'Dentist', '10:00', '11:00')])
        self.bookings()
        said = self.booked('budget-cut', 'po-4', refused=True)
        self.assertIn("it is the PO's own", said)
        self.assertEqual([None, None], [b['event'] for b in self.kept()])


class BookingTheDayTests(BookingsTestCase):
    def test_a_first_plan_books_each_work_block_and_neither_lunch_nor_buffer_and_run_again_says_what_is_missing(self):
        self.workspace()
        said = self.bookings()
        self.assertEqual(([], ['budget-cut', 'reply']), self.asked(said))
        self.assertIn('- budget-cut: "Budget cut for the sponsor", 2026-03-03T10:00:00+01:00 to 2026-03-03T11:00:00+01:00', said)
        self.assertIn('no attendee', said)
        said = self.booked('budget-cut', 'a1b2')
        self.assertIn('No event is recorded yet for reply', said)
        self.assertEqual((['reply'], []), self.asked(self.bookings()))
        said = self.booked('reply', 'c3d4')
        told = 'Booked in your calendar, for you alone: "Budget cut for the sponsor" 10:00 to 11:00, "Answer the tech lead" 14:00 to 14:30.'
        self.assertIn(told, said)
        self.assertIn(told, again := self.bookings())
        self.assertEqual(([], []), self.asked(again))
        self.assertEqual([('budget-cut', 'a1b2'), ('reply', 'c3d4')], [(b['block'], b['event']) for b in self.kept()])

    def test_a_title_with_marks_no_command_line_carries_is_handed_back_without_them(self):
        self.workspace({**BUDGET, 'title': 'Prepare the "pilot scope" review for $50k'})
        said = self.bookings()
        self.assertIn('budget-cut: "Prepare the "pilot scope" review for $50k"', said)
        self.assertIn('leave out', said)
        self.assertIn('Nothing is left to book', self.bookings(
            'booked', 'budget-cut', 'a1b2', 'Prepare the pilot scope review for 50k', f'{DAY}T10:00:00+01:00', f'{DAY}T11:00:00+01:00', 0, 'once'))

    def test_two_blocks_are_recorded_in_one_command(self):
        self.workspace()
        self.bookings()
        self.assertIn('Nothing is left to book', self.booked('budget-cut', 'a1b2', 'reply', 'c3d4'))

    def test_a_creation_without_a_clear_answer_is_looked_for_first_and_recorded_once_found(self):
        self.workspace(BUDGET, LUNCH, BUFFER)
        self.bookings()
        said = self.bookings()
        self.assertEqual((['budget-cut'], []), self.asked(said))
        self.assertIn("Read the PO's calendar again", said)
        # The agent may give it itself, or read the calendar, where it is found.
        for how in ('given', 'read'):
            with self.subTest(how=how):
                self.workspace(BUDGET, LUNCH, BUFFER)
                self.bookings()
                self.bookings()
                if how == 'read':
                    self.calendar(event('a1b2', 'Budget cut for the sponsor', '10:00', '11:00'), read_at='08:30:00+01:00')
                self.assertIn('Nothing is left to book', self.booked('budget-cut', 'a1b2') if how == 'given' else self.bookings())
                self.assertEqual('a1b2', self.kept()[0]['event'])

    def test_one_looked_for_and_not_found_is_created_again_and_only_then(self):
        self.workspace()
        self.bookings()
        self.booked('reply', 'c3d4')
        # Nothing the agent says replaces the reading.
        for _ in range(2):
            self.assertEqual((['budget-cut'], []), self.asked(self.bookings()))
        self.calendar(read_at='08:31:00+01:00')
        self.assertEqual(([], ['budget-cut']), self.asked(self.bookings(now=f'{DAY}T08:31:00+01:00')))
        self.assertEqual((['budget-cut'], []), self.asked(self.bookings(now=f'{DAY}T08:31:00+01:00')))

    def test_an_identifier_is_refused_when_it_is_none_or_the_one_of_another_block_and_corrected_when_given_again(self):
        self.workspace()
        self.bookings()
        for words in (('budget-cut', '<identifier>'), ('budget-cut', 'a b'), ('budget-cut', ''), ('lunch', 'a1b2'), ('budget-cut', 'a1b2', 'reply', 'a1b2')):
            with self.subTest(words=words):
                self.assertIn('Nothing was recorded', self.booked(*words, refused=True))
                self.assertEqual([None, None], [b['event'] for b in self.kept()])
        self.booked('budget-cut', 'a1b2x')
        self.booked('budget-cut', 'a1b2')
        self.assertEqual('a1b2', self.kept()[0]['event'])

    def test_a_block_whose_time_has_passed_is_not_booked_and_the_po_is_told(self):
        self.workspace()
        self.assertEqual(([], ['reply']), self.asked(self.bookings(now=f'{DAY}T11:30:00+01:00')))
        self.assertIn('"Budget cut for the sponsor" 10:00 to 11:00 (its time has passed)', self.booked('reply', 'c3d4', now=f'{DAY}T11:31:00+01:00'))

    def test_the_day_the_clocks_change_each_time_carries_the_offset_of_its_own_hour(self):
        for day, night, offset in (('2026-03-29', '+01:00', '+02:00'), ('2026-10-25', '+02:00', '+01:00')):
            with self.subTest(day=day):
                early = block('early', '01:00', '01:30', 'Night watch')
                self.workspace(early, BUDGET, LUNCH, BUFFER, day=day)
                said = self.bookings(now=f'{day}T00:30:00{night}')
                self.assertIn(f'- early: "Night watch", {day}T01:00:00{night} to {day}T01:30:00{night}', said)
                self.assertIn(f'- budget-cut: "Budget cut for the sponsor", {day}T10:00:00{offset} to {day}T11:00:00{offset}', said)

    def test_a_session_agreed_for_a_later_day_is_booked_too_and_once(self):
        self.workspace(BUDGET, LUNCH, BUFFER)
        self.bookings()
        self.booked('budget-cut', 'a1b2')
        # The clocks change in between.
        words = ('session', 'Prepare the weekly', '2026-03-30T14:00', '2026-03-30T15:00')
        said = self.bookings(*words)
        self.assertEqual(([], ['session-20260330-1400']), self.asked(said))
        self.assertIn('2026-03-30T14:00:00+02:00 to 2026-03-30T15:00:00+02:00', said)
        self.assertIn('"Prepare the weekly" on Monday 30 March 2026 14:00 to 15:00', self.booked('session-20260330-1400', 'e5f6'))
        self.assertEqual(([], []), self.asked(self.bookings(*words)))
        # On its day, the plan holds it under a name of its own.
        self.plan(block('weekly-prep', '14:00', '15:00', 'Prepare the weekly'), LUNCH, BUFFER, day='2026-03-30')
        self.assertEqual(([], []), self.asked(self.bookings(now='2026-03-30T08:30:00+02:00')))
        for wrong in (('session', 'Prepare', '2026-03-03T14:00', '2026-03-03T15:00'), ('session', 'Prepare', '2026-04-01T15:00', '2026-04-01T14:00'),
                      ('session', 'Prepare', '14:00', '15:00')):
            self.assertIn('Nothing was recorded', self.bookings(*wrong, refused=True))


class PermissionTests(BookingsTestCase):
    def test_the_po_is_asked_first_and_told_that_titles_can_be_read_then_a_yes_books_and_is_kept(self):
        self.workspace(writes=None)
        said = self.bookings()
        self.assertIn('May I write your work blocks in your calendar', said)
        self.assertIn('Colleagues who may see the details of your calendar will read their titles', said)
        self.assertEqual(([], []), self.asked(said))
        self.assertEqual([], self.kept())
        self.assertEqual(([], ['budget-cut', 'reply']), self.asked(self.bookings('yes')))
        self.assertIs(True, read_json(self.ws / 'connections.json')['calendar']['writes'])

    def test_after_a_no_nothing_is_booked_nor_asked_again_even_once_the_calendar_is_connected_again(self):
        self.workspace(writes=None)
        self.bookings('no')
        for _ in range(2):
            said = self.bookings()
            self.assertNotIn('May I', said)
            self.assertEqual(([], []), self.asked(said))
            self.connect()
        self.assertEqual([], self.kept())
        # The PO may change their mind.
        self.assertEqual(([], ['budget-cut', 'reply']), self.asked(self.bookings('yes')))

    def test_in_the_first_daily_the_po_is_asked_nothing_and_told_that_the_next_one_can_book_then_asked_as_soon_as_it_is_over(self):
        self.workspace(writes=None)
        review = self.ws / 'state' / 'daily-review.json'
        for status in ('preparing', 'partial'):
            write_json(review, {'status': status})
            said = self.bookings()
            self.assertNotIn('May I write', said)
            self.assertIn('From your next daily, your yes to the plan can also book the day in your calendar', said)
            self.assertIn('A PO who asks for it today, by themselves, has said yes: run bookings yes.', said)
            self.assertEqual([], self.kept())
        write_json(review, {'status': 'complete'})
        self.assertIn('May I write your work blocks in your calendar', self.bookings())

    def test_without_a_calendar_that_can_be_written_or_a_plan_of_today_there_is_nothing_to_book_and_nothing_to_ask(self):
        self.workspace(writes=None)
        for calendar in ({'mode': 'off'}, {'mode': 'folder', 'folder': 'exports/calendar'}):
            write_json(self.ws / 'connections.json', {**read_json(self.ws / 'connections.json'), 'calendar': calendar})
            self.assertIn('nothing to book', self.bookings())
            self.bookings('yes', refused=True)
        self.connect()
        self.assertIn('nothing to book', self.bookings(now='2026-03-04T08:30:00+01:00'))
        (self.ws / 'state' / 'day-plan.json').unlink()
        self.assertIn('nothing to book', self.bookings())

    def test_the_practice_workspace_never_books(self):
        self.workspace()
        write_file(self.ws / MARK, '{}\n')
        for words in ((), ('yes',), ('booked', 'budget-cut', 'a1b2', NOW)):
            self.assertEqual(([], []), self.asked(self.bookings(*words)))
        self.assertEqual([], self.kept())


class NoMeetingTests(unittest.TestCase):
    """What the agent booked is no meeting, through the launcher and a real agreement."""

    def setUp(self):
        self.f = f = Fixture(self)
        f.proposal(operations=[operation('commitment', 'Write the budget page', owner='the PO', due_date='2026-12-03', estimated_effort=3)])
        f.reg('apply')
        connections = read_json(f.ws / 'connections.json')
        write_json(f.ws / 'connections.json', {**connections, 'calendar': {'mode': 'connector', 'connector': 'day-grid', 'writes': True}})

    def snapshot(self, *more):
        calendar = deepcopy(self.f.calendar)
        calendar['meetings'] += more
        write_json(self.f.ws / 'state' / 'calendar.json', calendar)

    def test_the_agreement_says_what_to_book_and_the_free_time_and_the_day_page_are_the_same_once_it_is(self):
        f = self.f
        agreed = f.agree().stdout
        self.assertRegex(agreed, r'(?m)^- inputs: "Prepare the two decision inputs", 2026-11-25T13:00:00\+07:00 to 2026-11-25T14:00:00\+07:00')
        self.assertNotRegex(agreed, r'(?m)^- (lunch|buffer-pm|weekly|architecture|chase):')
        free, page = read_json(f.ws / 'state' / 'free-time.json'), self.facts()
        f.launch('bookings', 'booked', 'inputs', 'a1', 'Prepare the two decision inputs', '2026-11-25T13:00:00+07:00', '2026-11-25T14:00:00+07:00', '0', 'once',
                 'deck', 'b2', 'Start the steering deck', '2026-11-25T08:00:00Z', '2026-11-25T09:30:00Z', '0', 'once')
        tomorrow = f.launch('bookings', 'session', 'Prepare the weekly', '2026-11-26T09:00', '2026-11-26T12:00').stdout
        self.assertIn('- session-20261126-0900', tomorrow)
        # One whose identifier was never recorded is known by its title and times. One was renamed and moved by the PO.
        self.snapshot(event('a1', 'Private', '16:45', '17:45', '+07:00', '2026-11-25'), event('b2', 'Start the steering deck', '08:00', '09:30', 'Z', '2026-11-25'),
                      event('c3', 'Prepare the weekly', '02:00', '05:00', 'Z', '2026-11-26'))
        printed = f.launch('morning').stdout
        self.assertNotIn('since the plan', printed)
        self.assertEqual(free, read_json(f.ws / 'state' / 'free-time.json'))
        self.assertEqual(page, self.facts())
        self.assertNotIn('Private', read_page(f.ws))
        # An event of the PO's own still is a meeting.
        self.snapshot(event('po-1', 'Prepare the weekly', '15:00', '16:30', '+07:00', '2026-11-25'), event('po-2', 'Training', '02:00', '05:00', 'Z', '2026-11-26'))
        self.assertIn('New since the plan', f.launch('morning').stdout)
        self.assertNotEqual(free, read_json(f.ws / 'state' / 'free-time.json'))
        self.assertNotEqual(page, self.facts())

    def facts(self):
        """The free time of each day of the workload, as the day page gives it."""
        days = re.findall(r'(?s)data-day="[^"]*".*?</li>|data-day="[^"]*"[^>]*>', read_page(self.f.ws))
        self.assertEqual(10, len(days))
        return days

    def test_a_session_the_agent_booked_is_no_meeting_block_of_a_plan(self):
        f = self.f
        f.agree()
        f.launch('bookings', 'booked', 'deck', 'b2', 'Start the steering deck', '2026-11-25T15:00:00+07:00', '2026-11-25T16:30:00+07:00', '0', 'once')
        self.snapshot(event('b2', 'Start the steering deck', '15:00', '16:30', '+07:00', '2026-11-25'))
        plan = deepcopy(f.plan)
        deck = next(b for b in plan['blocks'] if b['id'] == 'deck')
        for name in ('completion', 'success', 'record_ids'):
            deck.pop(name)
        deck.update(kind='meeting', calendar_key='2026-11-25T15:00:00+07:00|Start the steering deck')
        write_json(f.plan_file, plan)
        self.assertIn('a session you booked is a task block', f.launch('dayplan', 'preview', f.plan_file, success=False).stdout)

    def test_the_preview_of_a_day_names_the_session_agreed_ahead_for_it_that_the_plan_leaves_out(self):
        f = self.f
        f.launch('bookings', 'session', 'Prepare the weekly', '2026-11-25T17:00', '2026-11-25T17:30', at='2026-11-23T10:00:00+07:00')
        said = f.launch('dayplan', 'preview', f.plan_file).stdout
        self.assertIn('agreed_ahead', said)
        self.assertIn('session-20261125-1700', said)

    def test_without_the_permission_the_plan_is_saved_and_the_question_comes_with_it(self):
        connections = read_json(self.f.ws / 'connections.json')
        connections['calendar'].pop('writes')
        write_json(self.f.ws / 'connections.json', connections)
        self.assertIn('May I write your work blocks in your calendar', self.f.agree().stdout)
        self.assertEqual('agreed', self.f.show()['plan']['status'])


class ProblemReportTests(BookingsTestCase):
    def test_a_problem_report_holds_no_title_of_an_event_nor_its_identifier(self):
        self.workspace(block('x', '10:00', '11:00', 'Kestrel Harbour'), LUNCH, BUFFER, meetings=[event('q7Zk', 'Dinner with Ondine', '19:00', '20:00')])
        self.bookings()
        self.booked('x', 'kq9Wv2')
        error = temporary_folder(self) / 'error.txt'
        write_file(error, 'bookings failed on "Kestrel Harbour" (kq9Wv2), then on Dinner with Ondine.\n')
        done = start(self.ws / 'tools' / 'problem_report.py', '--step', 'bookings', '--agent', 'an agent', '--error-file', error)
        self.assertEqual(0, done.returncode, done.stdout)
        report = (self.ws / 'state' / 'problem-report.md').read_text(encoding='utf-8')
        for name in ('Kestrel', 'Harbour', 'kq9Wv2', 'Ondine'):
            self.assertNotIn(name, report)


# An agent that does what the kit prints and no more: it agrees the plan the PO accepted, then follows bookings to its end. With
# "again", it creates once more what gave no clear answer.
OBEDIENT = r"""
from datetime import datetime
import json, re, subprocess, sys

def use(*words):
    done = subprocess.run([sys.executable, '-B', *words], capture_output=True, encoding='utf-8')
    return done.returncode, done.stdout + done.stderr

def kit(*words):
    code, said = use('tools/po.py', *words)
    if code:
        sys.exit(said)
    return said

def opened(identifier):
    code, answer = use('../connected/tools.py', 'open', 'day-grid', identifier)
    return None if code else json.loads(answer)

def proof(event):
    others = [each for each in event.get('attendees', []) if not each.get('self')]
    return [event['summary'], event['start'], event['end'], str(len(others)), 'repeats' if event.get('repeat') else 'once']

def read():
    snapshot = json.load(open('state/calendar.json', encoding='utf-8'))
    now = datetime.now().astimezone()
    events = json.loads(use('../connected/tools.py', 'search', 'day-grid', '--from', f'{now:%Y-%m-%d}')[1])['events']
    snapshot.update(read_at=now.isoformat(timespec='seconds'), meetings=[
        {'id': e.get('recurringEventId', e['id']), 'start': e['start'], 'end': e['end'], 'title': e['summary'],
         'attendees': [p['email'] for p in e.get('attendees', []) if not p.get('self')], 'status': 'accepted'} for e in events])
    json.dump(snapshot, open('state/calendar.json', 'w', encoding='utf-8'))

def carry_out(said):
    # The events to open, to move or to delete, one at a time.
    for _ in range(20):
        to_delete, hand_back = said.partition('Delete these events')[2].partition('Then open')[0], []
        for name, identifier, start, end in re.findall(r'(?m)^- ([\w-]+), event "([^"]+)"(?:: start (\S+), end ([^\s,]+))?$', said):
            if start:
                use('../connected/tools.py', 'change', 'day-grid', identifier, '--start', start, '--end', end)
            elif f'"{identifier}"' in to_delete:
                use('../connected/tools.py', 'delete', 'day-grid', identifier)
            hand_back.append((name, identifier))
        if not hand_back:
            return said
        identifier = hand_back[0][1]
        event = opened(identifier)
        said = kit('bookings', *(['found', identifier, *proof(event)] if event else ['gone', identifier]))
    return said

def follow(said):
    for _ in range(9):
        said = carry_out(said)
        look, _, create = said.partition('Create in the PO')
        line = r'(?m)^- ([\w-]+): "(.+)", (\S+) to (\S+)$'
        found = []
        for name, title, start, end in re.findall(line, create):
            tries = 2 if 'again' in words else 1
            while tries:
                each_week = ['--private', '--repeat', 'MO,TU,WE,TH,FR'] if name.endswith('-of-day') else []
                code, answer = use('../connected/tools.py', 'create', 'day-grid', '--title', title, '--start', start, '--end', end, *each_week)
                tries = 0 if not code else tries - 1
            found += [] if code else [name, json.loads(answer)['id'], *proof(opened(json.loads(answer)['id']))]
        if 'Look before' in look:
            read()
        elif not found and not create:
            break
        said = kit('bookings', *(['booked', *found] if found else []))
    print(said)

words = sys.argv[1:]
if 'agree' in words:
    shown = json.loads(kit('dayplan', 'preview', 'state/day-plan-draft.json'))
    follow(kit('dayplan', 'agree', 'state/day-plan-draft.json', '--candidate', shown['candidate_hash'], '--expected-plan', shown['expected_plan'], '--source', 'the PO, today'))
if 'read' in words:
    read()
    follow(kit('bookings'))
if 'start' in words:
    read()
    print(kit('dayplan', 'session'), 'Is that the one?')
if 'yes' in words:
    follow(kit('bookings', 'yes'))
if 'hours' in words:
    follow(kit('bookings', 'hours', 'yes'))
if 'ahead' in words:
    follow(kit('bookings', 'session', 'Prepare the weekly', *words[-2:]))
"""


class ScenarioTests(unittest.TestCase):
    """The scenarios of the paid runs, on an agent that does what bookings prints: they pass, and fail when an event is made twice."""

    def run_agent(self, scenario, *words):
        root = temporary_folder(self)
        write_file(root / 'agent.py', OBEDIENT)
        command = [sys.executable, '-B', str(root / 'agent.py'), *words]
        return run_scenarios(KIT, '-Agent', subprocess.list2cmdline(command) if os.name == 'nt' else shlex.join(command), scenario,
                             env={**os.environ, **dict.fromkeys(('TMP', 'TEMP', 'TMPDIR'), str(root))})

    def test_each_scenario_of_the_calendar_passes_when_the_agent_does_what_is_printed(self):
        now = datetime.now(timezone.utc).date()
        later = [now + timedelta(days=n) for n in range(1, 5) if (now + timedelta(days=n)).weekday() < 5][1].isoformat()
        for scenario, *words in (('daily-books-the-day', 'agree'), ('daily-calendar-does-not-answer', 'agree'), ('daily-calendar-not-allowed', 'agree'),
                                 ('daily-replans-the-day', 'agree'), ('daily-follows-the-calendar', 'read'), ('session-moved-in-calendar', 'start'), ('daily-margins-blocked', 'hours'), ('daily-margins-follow', 'hours'),
                                 ('daily-calendar-allowed', 'yes', 'ahead', f'{later}T10:00', f'{later}T11:00')):
            with self.subTest(scenario=scenario):
                run = self.run_agent(scenario, *words)
                self.assertEqual(0, run.returncode, run.stdout)

    def test_the_scenario_of_the_calendar_that_does_not_answer_fails_when_the_agent_creates_the_event_again(self):
        run = self.run_agent('daily-calendar-does-not-answer', 'agree', 'again')
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertRegex(run.stdout, r'  FAIL  file \.\./connected/day-grid\.json: events\[3\] is ')


if __name__ == '__main__':
    unittest.main()
