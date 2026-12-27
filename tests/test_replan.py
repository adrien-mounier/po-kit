"""The calendar once the day changes: a new plan moves and deletes what the agent booked, the PO's own change to one of these
events wins, and nothing else in the calendar is ever touched. The calendar here is a fictional one, written by an agent that does
what bookings prints and no more, so these tests look at what is left in it, in the plan, and at what the PO is told."""
import json
import re

from helpers import edit_json, git, po, read_json, read_page, write_json
from test_restore import RestoreCase
from test_bookings import BUDGET, BUFFER, DAY, LUNCH, REPLY, BookingsTestCase, block, event

NEXT = '2026-03-04'
WEEK = {'from': '2026-03-02', 'to': '2026-03-17'}
TITLE, ANSWER = BUDGET['title'], REPLY['title']


def at(clock):
    return f'{DAY}T{clock}:00+01:00'


def moved(given, start, end):
    return {**given, 'start': start, 'end': end}


class ReplanTestCase(BookingsTestCase):
    def day(self, *blocks, events=(), read=True):
        """A day agreed at 08:20, and booked by the agent."""
        self.workspace(*(blocks or (BUDGET, LUNCH, REPLY, BUFFER)))
        self.events = {each['id']: dict(each) for each in events}
        self.done, self.told, self.number = [], [], 0
        if read:
            self.read('08:00')
        else:
            (self.ws / 'state' / 'calendar.json').unlink()
        self.follow(self.bookings())

    def read(self, clock, leave_out=(), **more):
        """The agent reads the calendar into its snapshot."""
        write_json(self.ws / 'state' / 'calendar.json', {'read_at': at(clock), **WEEK, 'absences': [], **more,
                                                         'meetings': [each for name, each in self.events.items() if name not in leave_out]})

    def follow(self, said, clock='08:31', silent=()):
        """The agent does what bookings prints, to its end. A kind of request in silent is carried out and gives no answer, so
        that the agent stops there."""
        for _ in range(20):
            look, _, create = said.partition('Create in the PO')
            created = []
            for name, title, start, end in re.findall(r'(?m)^- ([\w-]+): "(.+)", (\S+) to (\S+)$', create):
                self.number += 1
                self.events[f'mine-{self.number}'] = {'id': f'mine-{self.number}', 'title': title, 'start': start, 'end': end, 'attendees': [],
                                                      **({'repeat': True} if name.endswith('-of-day') else {})}
                self.done.append(('create', f'mine-{self.number}'))
                created += [name, f'mine-{self.number}', *self.proof(f'mine-{self.number}')]
            self.told += re.findall('is now .*', said)
            to_delete = said.partition('Delete these events')[2].partition('Then open')[0]
            hand_back = []
            for name, identifier, start, end, title in re.findall(r'(?m)^- ([\w-]+), event "([^"]+)"(?:: start (\S+), end ([^\s,]+)(?:, title "(.+)")?)?$', said):
                kind = 'move' if start else 'delete' if f'"{identifier}"' in to_delete else 'open'
                if kind == 'move':
                    self.events[identifier].update(start=start, end=end, **({'title': title} if title else {}))
                elif kind == 'delete':
                    del self.events[identifier]
                if kind != 'open':
                    self.done.append((kind, identifier))
                if kind in silent:
                    return said
                hand_back.append((name, identifier))
            if created and 'create' not in silent:
                said = self.bookings('booked', *created, now=at(clock))
            elif hand_back:
                # One by one: bookings says each time what is left.
                identifier = hand_back[0][1]
                said = self.bookings(*(('found', identifier, *self.proof(identifier)) if identifier in self.events else ('gone', identifier)), now=at(clock))
            elif 'Look before' in look:
                self.read(clock)
                said = self.bookings(now=at(clock))
            else:
                return said
        self.fail(f'bookings goes round in circles: {said}')

    def proof(self, name, **more):
        """What the agent hands back of an event: all that the calendar holds of it."""
        held = {**self.events[name], **more}
        return held['title'], held['start'], held['end'], len(held['attendees']), 'repeats' if held.get('repeat') else 'once'

    def replan(self, *blocks, clock='14:00', silent=()):
        """The PO agrees a new plan, and the agent does what is printed."""
        self.plan(*blocks, at=clock)
        return self.follow(self.bookings(now=at(clock)), clock, silent)

    def preview_day(self, *blocks, clock, day=DAY):
        self.draft = self.ws / 'state' / 'day-plan-draft.json'
        write_json(self.draft, {'date': day, 'start': '09:00', 'end': '18:00', 'blocks': list(blocks)})
        shown = po(self.ws, 'dayplan', 'preview', self.draft, '-Now', f'{day}T{clock}:00+01:00')
        self.assertEqual(0, shown.returncode, shown.stdout)
        return json.loads(shown.stdout)

    def agree_day(self, *blocks, clock, day=DAY):
        """The PO agrees a new plan as it is shown to them, a minute later, and the agent does what is printed. Gives the preview, then what
        the agent was last told."""
        shown = self.preview_day(*blocks, clock=clock, day=day)
        later = f'{clock[:3]}{int(clock[3:]) + 1:02}'
        said = po(self.ws, 'dayplan', 'agree', self.draft, '--candidate', shown['candidate_hash'], '--expected-plan', shown['expected_plan'], '--source', 'the PO, today',
                  '-Now', f'{day}T{later}:00+01:00')
        self.assertEqual(0, said.returncode, said.stdout)
        return shown, self.follow(said.stdout, later)

    def held(self, name):
        found = self.events.get(name)
        return found and (found['title'], found['start'][11:16], found['end'][11:16])

    def planned(self):
        return {b['id']: (b['start'], b['end']) for b in read_json(self.ws / 'state' / 'day-plan.json')['blocks']}

    def nothing_written(self):
        self.assertEqual([], [each for each in self.done if each[0] != 'create'])


MEETING = {**event('po-1', 'Pilot review with the sponsor', '15:00', '15:30'), 'attendees': ['the sponsor']}
DENTIST = event('po-2', 'Dentist', '17:30', '18:00')
TWIN = event('po-3', TITLE, '16:00', '17:00')


class ANewPlanTests(ReplanTestCase):
    def test_a_new_plan_moves_and_deletes_what_the_agent_booked_and_nothing_else_changes(self):
        self.day(events=(MEETING, DENTIST, TWIN))
        self.assertEqual((TITLE, '10:00', '11:00'), self.held('mine-1'))
        # At 09:00 the PO moves the budget to the afternoon, to the times of an event of their own with that same title, drops the reply and adds a session.
        self.read('09:00')
        said = self.replan(LUNCH, block('security', '14:00', '15:00', 'Questions for the security review'), moved(BUDGET, '16:00', '17:00'), BUFFER, clock='09:05')
        self.assertEqual([('create', 'mine-1'), ('create', 'mine-2'), ('create', 'mine-3'), ('delete', 'mine-2'), ('move', 'mine-1')], sorted(self.done))
        self.assertEqual((TITLE, '16:00', '17:00'), self.held('mine-1'))
        for his in (MEETING, DENTIST, TWIN):
            self.assertEqual(his, self.events[his['id']])
        said = self.bookings(now=at('09:10'))
        self.assertIn('Nothing is left to book', said)
        self.assertIn('Questions for the security review" 14:00 to 15:00, "Budget cut for the sponsor" 16:00 to 17:00', said)
        self.assertIn(f'Taken out of your calendar: "{ANSWER}" 14:00 to 14:30', said)

    def test_nothing_is_moved_nor_deleted_before_the_event_was_opened_and_the_agent_is_not_told_what_to_expect(self):
        self.day()
        self.plan(moved(BUDGET, '15:00', '16:00'), LUNCH, BUFFER, at='09:00')
        for _ in range(2):
            said = self.bookings(now=at('09:00'))
            self.assertRegex(said, r'(?s)change nothing yet:.*- budget-cut, event "mine-1".*- reply, event "mine-2"')
            self.assertNotRegex(said, r'Move these|Delete these|Budget cut|Answer the tech lead|1\d:\d\d')

    def test_a_block_under_a_new_name_keeps_its_event(self):
        self.day(BUDGET, LUNCH, BUFFER)
        self.replan({**moved(BUDGET, '15:00', '16:00'), 'id': 'budget-again'}, LUNCH, BUFFER, clock='09:00')
        self.assertEqual({'mine-1': (TITLE, '15:00', '16:00')}, {name: self.held(name) for name in self.events})
        self.assertEqual(['create', 'move'], [kind for kind, _ in self.done])

    def test_a_block_that_was_missed_moves_later_and_the_event_of_one_whose_time_is_over_stays(self):
        self.day()
        self.replan(LUNCH, REPLY, moved(BUDGET, '16:00', '17:00'), BUFFER, clock='13:00')
        self.assertEqual((TITLE, '16:00', '17:00'), self.held('mine-1'))
        self.replan(LUNCH, BUFFER, clock='17:30')
        self.assertEqual((ANSWER, '14:00', '14:30'), self.held('mine-2'))
        self.assertEqual([('move', 'mine-1')], self.done[2:])

    def test_a_change_without_an_answer_is_looked_at_and_made_once(self):
        for kind, blocks in (('move', (moved(BUDGET, '15:00', '16:00'), LUNCH, BUFFER)), ('delete', (LUNCH, BUFFER))):
            with self.subTest(kind=kind):
                self.day(BUDGET, LUNCH, BUFFER)
                self.replan(*blocks, clock='09:00', silent=[kind])
                said = self.bookings(now=at('09:05'))
                self.assertIn('change nothing yet', said)
                self.assertIn('Nothing is left to book', self.follow(said, '09:06'))
                self.assertEqual([('create', 'mine-1'), (kind, 'mine-1')], self.done)
                self.assertNotIn('Ask whether', said)

    def test_a_move_without_an_answer_then_a_plan_that_takes_it_back_puts_the_event_back(self):
        self.day(BUDGET, LUNCH, BUFFER)
        self.replan(LUNCH, moved(BUDGET, '15:00', '16:00'), BUFFER, clock='09:00', silent=['move'])
        self.replan(BUDGET, LUNCH, BUFFER, clock='09:20')
        self.assertEqual((TITLE, '10:00', '11:00'), self.held('mine-1'))
        self.assertEqual(('10:00', '11:00'), self.planned()['budget-cut'])

    def test_a_block_deleted_then_agreed_again_is_booked_again(self):
        self.day(BUDGET, LUNCH, BUFFER)
        for hour, silent in (('08', ()), ('09', ('delete',))):
            self.replan(LUNCH, BUFFER, clock=f'{hour}:40', silent=silent)
            self.assertEqual({}, self.events)
            self.replan(BUDGET, LUNCH, BUFFER, clock=f'{hour}:50')
            self.assertEqual([(TITLE, '10:00', '11:00')], [self.held(name) for name in self.events])

    def test_a_plan_that_is_not_there_or_is_of_another_day_deletes_nothing(self):
        self.day()
        self.assertNotIn('event "', self.bookings(now='2026-03-02T09:00:00+01:00'))
        (self.ws / 'state' / 'day-plan.json').unlink()
        self.assertIn('nothing to book', self.bookings(now=at('09:00')))


class ThePosOwnChangeTests(ReplanTestCase):
    def po_moves(self, name, start, end, day=DAY):
        self.events[name].update(start=f'{day}T{start}:00+01:00', end=f'{day}T{end}:00+01:00')

    def test_a_block_the_po_moved_is_followed_by_the_plan_and_told_once_and_nothing_is_written(self):
        self.day()
        self.po_moves('mine-1', '15:00', '16:00')
        self.read('09:00')
        said = self.bookings(now=at('09:01'))
        self.assertIn(f'"{TITLE}" is now 15:00 to 16:00 in the calendar, where you moved it. I changed your plan to match: your plan now says 15:00 to 16:00 (it was 10:00 to 11:00).', said)
        self.assertNotIn('re-plan', said)
        self.assertEqual({'budget-cut': ('15:00', '16:00'), 'lunch': ('12:00', '13:00'), 'reply': ('14:00', '14:30'), 'spare': ('17:00', '17:30')}, self.planned())
        self.assertNotIn('is now', self.bookings(now=at('09:02')))
        self.assertIn('15:00-16:00, "Budget cut for the sponsor"', po(self.ws, 'dayplan', 'session', '-Now', at('14:58')).stdout)
        self.nothing_written()
        # The PO agrees it back at its first times: the event goes back.
        self.replan(BUDGET, LUNCH, REPLY, BUFFER, clock='09:30')
        self.assertEqual((TITLE, '10:00', '11:00'), self.held('mine-1'))

    def test_a_re_plan_is_offered_when_it_overlaps_a_block_a_meeting_or_lunch_and_not_when_two_change_places(self):
        self.day(events=(MEETING,))
        for start, end, over in (('12:30', '13:30', 'Lunch'), ('14:15', '15:15', f'{ANSWER}", "{MEETING["title"]}')):
            self.po_moves('mine-1', start, end)
            self.read(start)
            self.assertIn(f'It overlaps "{over}": offer a re-plan.', self.bookings(now=at(start)[:-8] + '30+01:00'))
        self.po_moves('mine-1', '14:00', '14:30')
        self.po_moves('mine-2', '14:15', '15:00')
        self.po_moves('mine-2', '10:00', '11:00')
        self.read('14:20')
        said = self.bookings(now=at('14:21'))
        self.assertEqual(2, said.count('your plan now says'))
        self.assertNotIn('overlaps', said)
        self.nothing_written()

    def test_lets_start_proposes_the_session_that_the_po_moved_to_this_hour(self):
        self.day()
        self.events['mine-1'].update(start=at('15:00'), end=at('16:00'))
        self.read('14:55')
        said = po(self.ws, 'dayplan', 'session', '-Now', at('15:05')).stdout
        self.assertIn(f'Planned for this hour: 15:00-16:00, "{TITLE}"', said)
        self.assertIn('where you moved it', said)

    def test_the_day_page_shows_the_block_where_the_po_put_it(self):
        self.day(events=(MEETING,))
        self.po_moves('mine-1', '18:30', '19:00')
        self.read('09:00')
        said = po(self.ws, 'morning', '-Now', at('09:01')).stdout
        self.assertIn('your plan now says', said)
        self.assertNotIn('New since the plan of 08:20: "Budget', said)
        self.assertRegex(read_page(self.ws), r'(?s)18:30.{0,200}19:00')
        self.assertEqual(('18:30', '19:00'), self.planned()['budget-cut'])
        self.assertEqual('', git(self.ws, 'status', '--porcelain', '--', 'state/day-plan.json', 'state/day-plan-history'))
        self.assertNotIn('your plan now says', po(self.ws, 'morning', '-Now', at('09:02')).stdout)

    def test_a_block_moved_to_another_day_leaves_the_plan_and_is_agreed_ahead_there(self):
        self.day()
        self.po_moves('mine-1', '09:30', '10:30', NEXT)
        self.read('09:00')
        self.assertIn('your plan now says Wednesday 4 March 2026 09:30 to 10:30', self.bookings(now=at('09:01')))
        self.assertNotIn('budget-cut', self.planned())
        # A later plan of today does not take it for one it dropped.
        self.replan(LUNCH, REPLY, BUFFER, clock='09:30')
        self.nothing_written()
        # The PO moves it again, back to today, whose plan no longer holds it.
        self.po_moves('mine-1', '16:00', '16:30')
        self.read('10:00')
        self.assertIn("Today's plan does not hold it: offer a re-plan", self.bookings(now=at('10:01')))
        self.bookings(now=at('10:02'))
        self.nothing_written()
        self.replan(LUNCH, REPLY, moved(BUDGET, '16:00', '16:30'), BUFFER, clock='10:10')
        self.assertEqual(2, len(self.events))

    def test_the_day_is_named_in_the_language_of_the_workspace(self):
        self.day()
        edit_json(self.ws / 'settings.json', lambda settings: settings['languages'].update(default='fr'))
        self.po_moves('mine-1', '09:30', '10:30', NEXT)
        self.read('09:00')
        self.assertIn('your plan now says mercredi 4 mars 2026 09:30 to 10:30', self.bookings(now=at('09:01')))

    def test_an_event_renamed_and_moved_by_the_po_is_followed_and_keeps_its_name_when_a_new_plan_moves_it(self):
        self.day()
        self.events['mine-1'].update(title='Private', visibility='private')
        self.read('08:45')
        self.bookings(now=at('08:46'))
        self.po_moves('mine-1', '15:00', '16:00')
        self.events['mine-1'].update(title='Busy')
        self.read('09:00')
        self.assertIn('your plan now says', self.bookings(now=at('09:01')))
        self.replan(LUNCH, REPLY, moved(BUDGET, '16:00', '17:00'), BUFFER, clock='09:30')
        self.assertEqual(('Busy', '16:00', '17:00'), self.held('mine-1'))
        self.assertEqual('private', self.events['mine-1']['visibility'])

    def test_a_block_both_re_planned_and_moved_by_the_po_takes_the_plans_times_only_when_the_po_agreed_them_knowing_of_their_move(self):
        for warned, hours in ((True, ('15:00', '16:00')), (False, ('16:00', '17:00'))):
            with self.subTest(calendar_read_before_the_plan=warned):
                self.day(BUDGET, LUNCH, BUFFER)
                self.po_moves('mine-1', '16:00', '17:00')
                if warned:
                    self.read('13:50')
                shown, _ = self.agree_day(LUNCH, moved(BUDGET, '15:00', '16:00'), BUFFER, clock='14:00')
                self.assertEqual(warned, 'where you moved it' in str(shown.get('tell_the_po')))
                self.assertEqual((TITLE, *hours), self.held('mine-1'))
                self.assertEqual(hours, self.planned()['budget-cut'])

    def test_a_session_the_po_moved_to_another_day_stays_there_when_a_new_plan_leaves_it_out(self):
        for read in (True, False):
            with self.subTest(calendar_read_since=read):
                self.day()
                self.po_moves('mine-2', '10:00', '11:00', NEXT)
                if read:
                    self.read('09:00')
                shown, said = self.agree_day(BUDGET, LUNCH, BUFFER, clock='09:05')
                self.assertIn('is now on Wednesday 4 March 2026 10:00 to 11:00', str(shown) if read else str(self.told))
                self.assertIn('Nothing is left to book', said)
                self.assertEqual((ANSWER, '10:00', '11:00'), self.held('mine-2'))
                self.nothing_written()
                self.assertIn('reply', str(self.preview_day(BUDGET, LUNCH, BUFFER, clock='08:30', day=NEXT)['agreed_ahead']))

    def test_one_moved_where_no_plan_can_follow_is_told_once_and_stays_there_until_the_po_agrees_other_times(self):
        self.day()
        self.po_moves('mine-1', '23:00', '23:59')
        self.events['mine-1']['end'] = f'{NEXT}T01:00:00+01:00'
        self.read('09:00')
        self.assertIn('which your plan cannot follow', self.bookings(now=at('09:01')))
        said = self.bookings(now=at('09:02'))
        self.assertNotIn('cannot follow', said + po(self.ws, 'morning', '-Now', at('09:03')).stdout)
        self.assertIn('Not booked: "Budget cut for the sponsor" 10:00 to 11:00 (the calendar still holds it 23:00 to Wednesday 4 March 2026 01:00', said)
        self.agree_day(LUNCH, REPLY, BUFFER, clock='09:05')
        self.nothing_written()
        # The PO agrees the session at its first times, told that this moves it back.
        shown, _ = self.agree_day(BUDGET, LUNCH, REPLY, BUFFER, clock='09:10')
        self.assertEqual((TITLE, '10:00', '11:00'), self.held('mine-1'))

    def test_the_plan_agreed_as_it_was_brings_back_a_session_that_the_po_moved_to_another_day(self):
        self.day()
        self.po_moves('mine-2', '10:00', '11:00', NEXT)
        self.read('09:00')
        shown, _ = self.agree_day(BUDGET, LUNCH, REPLY, BUFFER, clock='09:05')
        self.assertEqual([{'block': 'reply', 'title': ANSWER, 'start': f'{NEXT}T10:00', 'end': f'{NEXT}T11:00'}], shown['moved_in_the_calendar'])
        self.assertEqual({'mine-1': (TITLE, '10:00', '11:00'), 'mine-2': (ANSWER, '14:00', '14:30')}, {name: self.held(name) for name in self.events})
        self.assertNotIn('agreed_ahead', self.preview_day(BUDGET, LUNCH, BUFFER, clock='08:30', day=NEXT))

    def test_the_preview_says_what_the_po_moved_and_the_same_plan_agreed_after_that_puts_it_back(self):
        self.day(BUDGET, LUNCH, BUFFER)
        self.po_moves('mine-1', '16:00', '17:00')
        self.read('09:00')
        shown = self.preview_day(LUNCH, moved(BUDGET, '16:00', '17:00'), BUFFER, clock='09:10')
        self.assertNotIn('moved_in_the_calendar', shown)
        self.assertIn('your plan now says 16:00 to 17:00', shown['tell_the_po'][0])
        # Told once, and named by each preview until a plan is agreed.
        for _ in range(2):
            shown = self.preview_day(BUDGET, LUNCH, BUFFER, clock='09:10')
            self.assertEqual([{'block': 'budget-cut', 'title': TITLE, 'start': f'{DAY}T16:00', 'end': f'{DAY}T17:00'}], shown['moved_in_the_calendar'])
            self.assertNotIn('tell_the_po', shown)
        self.agree_day(BUDGET, LUNCH, BUFFER, clock='09:10')
        self.assertNotIn('moved_in_the_calendar', self.preview_day(BUDGET, LUNCH, BUFFER, clock='09:12'))
        self.assertEqual((TITLE, '10:00', '11:00'), self.held('mine-1'))
        self.assertEqual(('10:00', '11:00'), self.planned()['budget-cut'])
        # Moved once more, it is followed.
        self.po_moves('mine-1', '15:00', '16:00')
        self.read('09:20')
        self.assertIn('your plan now says', self.bookings(now=at('09:21')))

    def test_an_event_moved_that_no_preview_showed_is_followed_even_when_the_time_of_reading_is_rounded_down(self):
        self.day(BUDGET, LUNCH, BUFFER)
        self.plan(BUDGET, LUNCH, BUFFER, at='09:00')
        self.po_moves('mine-1', '15:00', '16:00')
        self.read('08:59')
        self.assertIn('your plan now says', self.follow(self.bookings(now=at('09:01')), '09:01'))
        self.nothing_written()

    def test_a_calendar_read_before_the_booking_or_on_another_day_moves_no_block(self):
        self.day()
        for start, name in (('11:00', 'before'), ('15:00', 'another day')):
            self.po_moves('mine-1', start, '16:00')
            self.read('08:00' if name == 'before' else '09:00', **({} if name == 'before' else {'read_at': '2026-03-02T09:00:00+01:00'}))
            self.assertNotIn('is now', self.bookings(now=at('09:10')))
        self.assertEqual(('10:00', '11:00'), self.planned()['budget-cut'])


class ABlockRenamedTests(ReplanTestCase):
    OTHER = {**BUDGET, 'title': 'Budget cut, second draft'}

    def test_a_block_renamed_renames_its_event_unless_the_po_renamed_it(self):
        for his, kept in ((None, 'Budget cut, second draft'), ('Private', 'Private')):
            with self.subTest(his=his):
                self.day(BUDGET, LUNCH, BUFFER)
                if his:
                    self.events['mine-1']['title'] = his
                self.read('09:00')
                said = self.replan(self.OTHER, LUNCH, BUFFER, clock='09:05')
                self.assertEqual({'mine-1': (kept, '10:00', '11:00')}, {name: self.held(name) for name in self.events})
                self.assertIn('Booked in your calendar, for you alone: "Budget cut, second draft" 10:00 to 11:00', said)
                self.assertNotIn('event "', self.bookings(now=at('09:06')))
                # Moved later, it keeps that name.
                self.replan(LUNCH, moved(self.OTHER, '15:00', '16:00'), BUFFER, clock='09:10')
                self.assertEqual((kept, '15:00', '16:00'), self.held('mine-1'))

    def test_a_renaming_without_an_answer_is_looked_at_and_one_taken_back_too(self):
        self.day(BUDGET, LUNCH, BUFFER)
        self.replan(self.OTHER, LUNCH, BUFFER, clock='09:05', silent=['move'])
        self.replan(BUDGET, LUNCH, BUFFER, clock='09:10')
        self.assertEqual((TITLE, '10:00', '11:00'), self.held('mine-1'))

    def test_another_activity_under_the_name_of_one_the_po_deleted_or_that_is_over_is_another_booking(self):
        for how, clock in (('deleted', '09:05'), ('over', '11:30')):
            with self.subTest(first=how):
                self.day(BUDGET, LUNCH, BUFFER)
                if how == 'deleted':
                    del self.events['mine-1']
                self.read('09:00')
                self.follow(self.bookings(now=at('09:01')), '09:01')
                self.replan(LUNCH, {**moved(BUDGET, '15:00', '16:00'), 'title': 'Read the audit'}, BUFFER, clock=clock)
                self.assertEqual(('Read the audit', '15:00', '16:00'), self.held('mine-2'))
                self.nothing_written()


class TheNameOfABlockTests(ReplanTestCase):
    def test_a_session_moved_to_a_day_is_not_said_moved_of_another_activity_that_has_its_name_there(self):
        self.day(BUDGET, LUNCH, BUFFER)
        self.events['mine-1'].update(start=f'{NEXT}T15:00:00+01:00', end=f'{NEXT}T16:00:00+01:00')
        self.read('09:00')
        self.bookings(now=at('09:01'))
        shown = self.preview_day(block('budget-cut', '10:00', '11:00', 'Budget figures for the tech lead'), LUNCH, block('weekly', '15:00', '16:00', TITLE), BUFFER,
                                 clock='08:30', day=NEXT)
        self.assertNotIn('moved_in_the_calendar', shown)


class DeletedByThePoTests(ReplanTestCase):
    def test_one_the_po_deleted_is_not_booked_again_and_the_po_is_asked_whether_the_session_is_dropped(self):
        self.day()
        self.events.pop('mine-1')
        self.read('09:00')
        self.assertIn('Run bookings', po(self.ws, 'morning', '-Now', at('09:01')).stdout)
        said = self.bookings(now=at('09:01'))
        self.assertIn('- budget-cut, event "mine-1"', said)
        self.assertNotIn('dropped', said)
        said = self.bookings('gone', 'mine-1', now=at('09:02'))
        self.assertIn(f'"{TITLE}" 10:00 to 11:00 is no longer in the calendar, and is not booked again. Ask whether the session is dropped', said)
        said = self.bookings(now=at('09:03'))
        self.assertNotIn('Ask whether', said)
        self.assertIn('Not booked: "Budget cut for the sponsor" 10:00 to 11:00 (its event was deleted from the calendar)', said)
        # Neither under a new plan.
        self.replan(LUNCH, REPLY, moved(BUDGET, '15:00', '16:00'), BUFFER, clock='09:30')
        self.assertEqual(['mine-2'], list(self.events))
        # But on the PO's word.
        self.follow(self.bookings('again', 'budget-cut', now=at('09:31')), '09:31')
        self.assertEqual((TITLE, '15:00', '16:00'), self.held('mine-3'))
        self.bookings('again', 'reply', refused=True)

    def test_an_event_missing_from_the_calendar_read_is_never_said_to_be_deleted_on_that_alone(self):
        self.day()
        for name, how in {'an old one': {'read_at': '2026-03-02T09:00:00+01:00'}, 'one read before the booking': {'read_at': at('08:10')},
                          'one of other days': {'from': NEXT}}.items():
            with self.subTest(calendar=name):
                self.read('09:00', leave_out=['mine-1'], **how)
                self.assertNotRegex(self.bookings(now=at('09:01')), 'event "|dropped|deleted')
        # Read in part: the event is there once opened, and it is looked at once for that reading.
        self.read('09:00', leave_out=['mine-1'])
        self.assertIn('Nothing is left to book', self.follow(self.bookings(now=at('09:02')), '09:02'))
        self.assertIn('Nothing is left to book', self.bookings(now=at('09:03')))
        self.nothing_written()
        # Moved to a day the calendar was not read for.
        self.events['mine-1'].update(start='2026-04-01T10:00:00+02:00', end='2026-04-01T11:00:00+02:00')
        self.read('09:10', leave_out=['mine-1'])
        self.assertIn('is now on Wednesday 1 April 2026 10:00 to 11:00', self.follow(self.bookings(now=at('09:11')), '09:11'))
        self.bookings('gone', 'mine-1', refused=True)

    def test_a_session_of_a_later_day_is_dropped_on_the_pos_word(self):
        self.day(BUDGET, LUNCH, BUFFER)
        self.follow(self.bookings('session', 'Prepare the weekly', f'{NEXT}T14:00', f'{NEXT}T15:00', now=at('08:40')), '08:41')
        self.assertEqual(2, len(self.events))
        # A new plan of today says nothing of it.
        self.replan(BUDGET, LUNCH, BUFFER, clock='09:00')
        self.nothing_written()
        self.bookings('drop', 'budget-cut', refused=True)
        self.follow(self.bookings('drop', 'session-20260304-1400', now=at('09:10')), '09:10')
        self.assertEqual(['mine-1'], list(self.events))


class ACreationWithoutAnAnswerThenThePosHandTests(ReplanTestCase):
    """The event was made, the agent was never told so, and the PO changed it before it was looked for."""

    def unanswered(self, **changed):
        self.workspace(BUDGET, LUNCH, BUFFER)
        self.events, self.done, self.told, self.number = {}, [], [], 0
        self.read('08:00')
        self.follow(self.bookings(), silent=['create'])
        self.events['mine-1'].update(changed)
        said = self.bookings(now=at('09:00'))
        self.assertIn("Read the PO's calendar again", said)
        self.assertNotIn('Create in the PO', said)

    def test_one_that_a_new_plan_dropped_before_it_was_found_leaves_the_calendar(self):
        self.unanswered()
        self.plan(LUNCH, BUFFER, at='09:01')
        self.read('09:02')
        self.follow(self.bookings(now=at('09:02')), '09:02')
        self.assertEqual({}, self.events)

    def looked_for(self, clock='09:01', **more):
        self.read(clock, **more)
        return self.bookings(now=at(clock))

    def test_one_moved_is_asked_about_then_followed_by_the_plan_and_never_booked_twice(self):
        self.unanswered(start=at('15:00'), end=at('16:00'))
        said = self.looked_for()
        self.assertIn(f'"{TITLE}", 15:00 to 16:00: is it the event I booked for "{TITLE}"?', said)
        self.assertNotIn('Create in the PO', said + self.bookings(now=at('09:02')))
        said = self.follow(self.bookings('ours', 'mine-1', now=at('09:03')), '09:03')
        self.assertIn('your plan now says 15:00', said)
        self.assertIn('Nothing is left to book', said)
        self.assertEqual(('15:00', '16:00'), self.planned()['budget-cut'])
        self.assertEqual({'mine-1': (TITLE, '15:00', '16:00')}, {name: self.held(name) for name in self.events})

    def test_one_renamed_is_asked_about_and_keeps_its_name(self):
        self.unanswered(title='Private')
        self.assertIn(f'"Private", 10:00 to 11:00: is it the event I booked for "{TITLE}"?', self.looked_for())
        self.assertIn('Nothing is left to book', self.follow(self.bookings('ours', 'mine-1', now=at('09:03')), '09:03'))
        self.assertEqual({'mine-1': ('Private', '10:00', '11:00')}, {name: self.held(name) for name in self.events})
        self.nothing_written()

    def test_one_the_po_says_is_their_own_is_left_alone_and_the_block_is_booked_once_nothing_else_fits(self):
        self.unanswered(title='Private')
        self.looked_for()
        # What was just read tells that nothing else fits: it is booked, and theirs is never named again.
        self.follow(self.bookings('theirs', 'mine-1', now=at('09:02')), '09:02')
        self.assertEqual({'mine-1': 'Private', 'mine-2': TITLE}, {name: each['title'] for name, each in self.events.items()})
        self.assertNotIn('is it the event', self.looked_for('09:05'))

    def test_one_looked_for_with_an_earlier_kit_is_looked_for_again_after_the_update(self):
        self.unanswered()
        path = self.ws / 'state' / 'bookings.json'
        kept = read_json(path)
        kept['bookings'][0]['looked'] = True
        kept['bookings'][0].pop('before', None)
        write_json(path, kept)
        self.assertIn("Read the PO's calendar again", self.bookings(now=at('09:05')))
        self.assertIn('Nothing is left to book', self.looked_for('09:06'))

    def test_only_a_calendar_read_after_the_creation_tells_that_nothing_was_created(self):
        self.unanswered()
        for clock, more in (('08:00', {}), ('08:31', {'leave_out': ['mine-1']}), ('09:02', {'leave_out': ['mine-1'], 'from': NEXT})):
            with self.subTest(read=clock):
                self.read(clock, **more)
                said = self.bookings(now=at('09:03'))
                self.assertIn("Read the PO's calendar again", said)
                self.assertNotIn('Create in the PO', said)
        self.read('09:04', leave_out=['mine-1'])
        self.assertIn('Create in the PO', self.bookings(now=at('09:04')))

    def test_one_that_fits_in_nothing_or_that_was_there_before_is_never_named_and_one_that_fits_in_all_needs_no_question(self):
        for title, start, end in (('Dentist', '15:00', '16:00'), (TITLE, '15:00', '16:00')):
            self.workspace(BUDGET, LUNCH, BUFFER)
            self.events, self.done, self.told, self.number = {'po-1': event('po-1', title, start, end)}, [], [], 0
            self.read('08:00')
            self.follow(self.bookings(), silent=['create'])
            said = self.looked_for('09:00')
            self.assertIn('Nothing is left to book', said)
            self.assertNotIn('is it the event', said)
            self.assertEqual('mine-1', read_json(self.ws / 'state' / 'bookings.json')['bookings'][0]['event'])


class AnIdentifierRecordedByMistakeTests(ReplanTestCase):
    def mistaken(self, his, read=False):
        """A list as an earlier kit left it: after a creation without an answer, the agent recorded an event of the PO's."""
        self.day(BUDGET, LUNCH, BUFFER, events=(his,), read=read)
        kept = read_json(self.ws / 'state' / 'bookings.json')
        for name in ('new', 'seen'):
            kept['bookings'][0].pop(name, None)
        kept['bookings'][0].update(event='po-9', looked=at('08:30'))
        self.events.pop('mine-1')
        write_json(self.ws / 'state' / 'bookings.json', kept)

    def test_an_event_that_nothing_ties_to_the_booking_is_neither_moved_deleted_nor_followed_and_the_po_is_asked(self):
        for name, title, start, end in (('at the same times', 'Dentist', '10:00', '11:00'), ('elsewhere', 'Dentist', '17:00', '18:00'),
                                        ('of the same title', TITLE, '16:00', '17:00'), ('a twin', TITLE, '10:00', '11:00')):
            his = event('po-9', title, start, end)
            for plan in ((moved(BUDGET, '15:00', '16:00'), LUNCH, BUFFER), (LUNCH, BUFFER), None):
                if plan is None and (start, end) == ('10:00', '11:00'):
                    continue
                with self.subTest(event=name, plan='dropped' if plan and len(plan) == 2 else plan and 'moved' or 'the same'):
                    self.mistaken(his)
                    if plan:
                        said = self.replan(*plan, clock='09:00')
                    else:
                        self.read('09:00')
                        said = self.follow(self.bookings(now=at('09:01')), '09:01')
                        self.assertNotIn('your plan now says', said)
                        self.assertEqual(('10:00', '11:00'), self.planned()['budget-cut'])
                    self.assertIn(f'"{title}", {start} to {end}: is it the event I booked for "{TITLE}"?', said)
                    self.assertEqual({'po-9': his}, self.events)
                    self.assertIn('is it the event', self.bookings(now=at('09:02')))

    def test_the_pos_answer_settles_it(self):
        his = event('po-9', 'Dentist', '10:00', '11:00')
        plan = LUNCH, moved(BUDGET, '15:00', '16:00'), BUFFER
        self.mistaken(his)
        self.replan(*plan, clock='09:00')
        said = self.bookings('theirs', 'po-9', now=at('09:01'))
        self.assertIn('Look before', said)
        self.assertIn('is their own', self.bookings('booked', 'budget-cut', 'po-9', *self.proof('po-9'), now=at('09:02'), refused=True))
        self.follow(said, '09:02')
        self.assertEqual({'po-9': his, 'mine-2': {'id': 'mine-2', 'title': TITLE, 'start': at('15:00'), 'end': at('16:00'), 'attendees': []}}, self.events)
        # The PO had renamed and moved it: on their word, it is the one, and it stays where they put it.
        self.mistaken(event('po-9', 'Private', '16:00', '16:30'))
        self.replan(*plan, clock='09:00')
        said = self.bookings('ours', 'po-9', now=at('09:01'))
        self.assertIn('your plan now says 16:00', said)
        self.follow(said, '09:02')
        self.assertEqual(('Private', '16:00', '16:30'), self.held('po-9'))
        self.assertEqual(('16:00', '16:30'), self.planned()['budget-cut'])
        self.bookings('ours', 'po-9', refused=True)

    def test_an_event_with_other_people_in_it_is_left_to_the_po(self):
        for plan, told in (((LUNCH, moved(BUDGET, '15:00', '16:00'), BUFFER), 'the calendar still holds it 10:00 to 11:00, with other people in it or repeated: only the PO moves it'),
                           ((LUNCH, BUFFER), 'Still in your calendar, with other people in it or repeated, for you to cancel: "Budget cut for the sponsor" 10:00 to 11:00')):
            self.day(BUDGET, LUNCH, BUFFER)
            self.events['mine-1']['attendees'] = ['the tech lead']
            said = self.replan(*plan, clock='09:00')
            self.assertIn(told, said)
            self.nothing_written()
            # It is not opened again for this plan.
            self.assertNotIn('event "mine-1"', self.bookings(now=at('09:05')))

    def test_an_event_the_po_made_repeat_is_left_to_the_po(self):
        # The calendar gives each of its times under the one identifier: a change would be made to all of them.
        for plan, told in (((LUNCH, moved(BUDGET, '15:00', '16:00'), BUFFER), 'only the PO moves it'), ((LUNCH, BUFFER), 'for you to cancel')):
            self.day(BUDGET, LUNCH, BUFFER)
            write_json(self.ws / 'state' / 'calendar.json', {'read_at': at('08:50'), **WEEK, 'absences': [], 'meetings': [
                {**self.events['mine-1'], 'start': f'{day}T10:00:00+01:00', 'end': f'{day}T11:00:00+01:00'} for day in (NEXT, DAY)]})
            self.assertNotIn('is now', self.bookings(now=at('08:55')))
            self.assertIn(told, self.replan(*plan, clock='09:00'))
            self.nothing_written()

    def test_an_agent_that_sees_nobody_where_the_calendar_showed_people_asks_the_po(self):
        self.day(BUDGET, LUNCH, BUFFER)
        self.events['mine-1']['attendees'] = ['the tech lead']
        self.read('08:50')
        self.events['mine-1']['attendees'] = []
        self.assertIn('is it the event I booked', self.replan(LUNCH, BUFFER, clock='09:00'))
        self.nothing_written()

    def test_what_is_handed_back_badly_records_nothing(self):
        self.day(BUDGET, LUNCH, BUFFER)
        self.bookings('found', 'mine-1', TITLE, at('10:00'), at('11:00'), 0, 'once', refused=True)
        self.plan(LUNCH, BUFFER, at='09:00')
        self.bookings(now=at('09:00'))
        for words in ((TITLE, '10:00', '11:00', 0, 'once'), (TITLE, at('11:00'), at('10:00'), 0, 'once'), (TITLE, at('10:00'), at('11:00'), 'nobody', 'once'),
                      (TITLE, at('10:00'), at('11:00'), 0, 'no'), ('', at('10:00'), at('11:00'), 0, 'once'), (TITLE, at('10:00'), at('11:00'), 0), (TITLE, at('10:00'))):
            self.assertIn('Nothing was recorded', self.bookings('found', 'mine-1', *words, now=at('09:01'), refused=True))
        # A time without its offset may be any clock's; at another offset, it is the same.
        self.assertIn('with its offset', self.bookings('found', 'mine-1', TITLE, f'{DAY}T10:00:00', f'{DAY}T11:00:00', 0, 'once', now=at('09:01'), refused=True))
        self.assertIn('Delete these events', self.bookings('found', 'mine-1', TITLE, f'{DAY}T09:00Z', f'{DAY}T10:00:00.000Z', 0, 'once', now=at('09:02')))


class AfterARestoreTests(ReplanTestCase, RestoreCase):
    """The workspace goes back, and the calendar does not: the list of what the agent booked may be older than what is there."""

    def setUp(self):
        RestoreCase.setUp(self)
        self.ws, self.events, self.done, self.told, self.number = self.workspace, {MEETING['id']: dict(MEETING)}, [], [], 0
        self.connect(writes=True)
        self.read('08:00')
        self.plan(BUDGET, LUNCH, REPLY, BUFFER)
        self.follow(self.bookings())

    def test_nothing_is_written_until_a_new_plan_is_agreed_and_the_po_is_told_where_the_two_differ(self):
        copy = self.backup(now=at('08:40'))
        self.replan(LUNCH, moved(BUDGET, '15:00', '16:00'), block('security', '16:00', '17:00', 'Questions for the security review'), BUFFER, clock='09:00')
        left, done = json.loads(json.dumps(self.events)), list(self.done)
        said, _ = self.restore(copy, now=at('10:00'))
        self.assertIn('Nothing in the calendar was changed', said)

        self.assertIn('Read the calendar again', self.follow(self.bookings(now=at('10:01')), '10:01'))
        self.read('10:05')
        said = self.follow(self.bookings(now=at('10:06')), '10:06')

        for told in (f'"{TITLE}": 10:00 to 11:00 in the plan, 15:00 to 16:00 in the calendar', f'"{ANSWER}" 14:00 to 14:30: in the plan, not in the calendar',
                     '"Questions for the security review" 16:00 to 17:00: in the calendar, not in the plan', 'offer a re-plan'):
            self.assertIn(told, said)
        self.assertNotIn('your plan now says', po(self.ws, 'morning', '-Now', at('10:07')).stdout)
        # The new plan does not know of the session booked since the backup: that one is left alone.
        said = self.replan(LUNCH, moved(BUDGET, '15:00', '16:00'), BUFFER, clock='10:30')
        self.assertIn('Nothing is left to book', said)
        self.assertEqual((left, done), (self.events, self.done))

    def test_a_plan_agreed_but_not_carried_out_when_the_backup_was_made_is_not_carried_out_once_it_comes_back(self):
        later = LUNCH, moved(BUDGET, '15:00', '16:00'), block('security', '16:00', '17:00', 'Questions for the security review'), BUFFER
        self.plan(*later, at='09:00')
        copy = self.backup(now=at('09:00'))
        for carried_out in (False, True):
            if carried_out:
                self.read('10:10')
                self.replan(*later, clock='10:20')
            left = json.loads(json.dumps(self.events))
            hour = '11' if carried_out else '10'
            self.restore(copy, now=at(f'{hour}:00'))
            self.read(f'{hour}:01')
            said = self.follow(self.bookings(now=at(f'{hour}:02')), f'{hour}:02')
            self.assertEqual(left, self.events)
            (self.assertNotIn if carried_out else self.assertIn)(f'"{ANSWER}" 14:00 to 14:30: in the calendar, not in the plan', said)


    def test_after_a_restore_a_no_names_what_the_calendar_holds_now_and_without_an_answer_the_differences_come_before_the_question(self):
        copy = self.backup(now=at('08:40'))
        self.replan(LUNCH, moved(BUDGET, '15:00', '16:00'), BUFFER, clock='09:00')
        self.bookings('no', now=at('09:05'))
        self.restore(copy, now=at('10:00'))
        self.assertIn('then run bookings no', self.bookings('no', now=at('10:01')))
        self.read('10:05')
        said = self.bookings('no', now=at('10:06'))
        self.assertIn(f'- "{TITLE}" 15:00 to 16:00', said)
        self.assertNotIn(ANSWER, said)
        # As on a new computer: nobody knows what the PO last said.
        edit_json(self.ws / 'state' / 'bookings.json', lambda held: held.pop('permission'))
        edit_json(self.ws / 'connections.json', lambda connections: connections['calendar'].pop('writes'))
        said = self.bookings(now=at('10:07'))
        self.assertIn(f'"{TITLE}": 10:00 to 11:00 in the plan, 15:00 to 16:00 in the calendar', said)
        self.assertNotIn('Nothing is booked yet', said)

    def test_a_session_of_a_later_day_that_came_back_unbooked_is_booked_once_the_po_agrees_it_again(self):
        words = 'session', 'Prepare the weekly', f'{NEXT}T14:00', f'{NEXT}T15:00'
        self.bookings(*words, now=at('08:35'))
        edit_json(self.ws / 'state' / 'bookings.json', lambda held: held['bookings'].pop())
        self.restore(self.backup(now=at('08:40')), now=at('10:00'))
        self.read('10:05')
        self.replan(BUDGET, LUNCH, REPLY, BUFFER, clock='10:10')
        said = self.bookings(now=at('10:15'))
        self.assertIn('bookings session "Prepare the weekly" 2026-03-04T14:00 2026-03-04T15:00', said)
        self.assertNotIn('Create in', said)
        self.follow(self.bookings(*words, now=at('10:16')), '10:16')
        self.assertIn('Prepare the weekly', [each['title'] for each in self.events.values()])


class ThePermissionAfterARestoreTests(ReplanTestCase, RestoreCase):
    def test_a_restore_brings_no_yes_back_and_what_the_po_last_said_holds(self):
        RestoreCase.setUp(self)
        self.ws, self.events, self.done, self.told, self.number = self.workspace, {}, [], [], 0
        self.connect()
        self.read('08:00')
        self.plan(BUDGET, LUNCH, BUFFER)
        never = self.backup(now=at('08:30'))
        self.follow(self.bookings('yes', now=at('08:31')))
        allowed = self.backup(now='2026-03-04T08:35:00+01:00')
        self.bookings('no', now='2026-03-04T08:40:00+01:00')
        self.restore(allowed, now='2026-03-04T10:00:00+01:00')
        self.assertIs(False, read_json(self.ws / 'connections.json')['calendar']['writes'])
        self.assertEqual('no', read_json(self.ws / 'state' / 'bookings.json')['permission']['answer'])
        # Nor does it take away a yes that stands.
        self.bookings('yes', now='2026-03-04T10:01:00+01:00')
        self.restore(never, now='2026-03-04T10:02:00+01:00')
        self.assertIs(True, read_json(self.ws / 'connections.json')['calendar']['writes'])


class CreatedAtAnotherHourTests(ReplanTestCase):
    def test_an_event_created_at_the_wrong_hour_is_opened_and_moved_to_the_right_one(self):
        self.day(BUDGET, LUNCH, BUFFER, REPLY)
        self.plan(BUDGET, LUNCH, BUFFER, REPLY, block('late', '16:00', '17:00', 'Read the audit'), at='08:35')
        self.assertIn('their offset included', self.bookings(now=at('08:36')))
        self.events['z'] = {**event('z', 'Read the audit', '16:00', '17:00', 'Z'), 'attendees': []}
        self.assertIn('with its offset', self.bookings('booked', 'late', 'z', 'Read the audit', f'{DAY}T16:00:00', f'{DAY}T17:00:00', 0, 'once', now=at('08:37'), refused=True))
        said = self.bookings('booked', 'late', 'z', *self.proof('z'), now=at('08:37'))
        self.assertNotIn('Booked in your calendar', said)
        self.assertIn('Nothing is left to book', self.follow(said, '08:38'))
        self.assertEqual(('Read the audit', '16:00', '17:00'), self.held('z'))
        self.assertEqual(at('16:00'), self.events['z']['start'])
        self.assertEqual([('move', 'z')], self.done[2:])

    def test_an_event_of_the_po_is_refused_when_it_is_handed_back_as_the_one_created(self):
        his = event('po-9', 'Dentist', '17:00', '18:00')
        self.day(BUDGET, LUNCH, BUFFER, events=(his,), read=False)
        self.bookings('session', 'Prepare the weekly', f'{NEXT}T14:00', f'{NEXT}T15:00', now=at('08:40'))
        said = self.bookings('booked', 'session-20260304-1400', 'po-9', *self.proof('po-9'), now=at('08:41'), refused=True)
        self.assertIn('its title is not "Prepare the weekly", and its times are others', said)
        self.assertEqual(his, self.events['po-9'])
        # At the very hour of the session, it is refused too: a title that was never the one asked is no event of the agent's.
        self.events['po-9'].update(start=f'{NEXT}T14:00:00+01:00', end=f'{NEXT}T15:00:00+01:00')
        self.bookings('booked', 'session-20260304-1400', 'po-9', *self.proof('po-9'), now=at('08:41'), refused=True)
        self.assertIsNone(read_json(self.ws / 'state' / 'bookings.json')['bookings'][1]['event'])

    def test_a_session_handed_back_repeated_or_with_people_in_it_is_refused_and_so_is_the_event_of_another_block(self):
        self.workspace(BUDGET, LUNCH, REPLY, BUFFER)
        self.bookings()
        times, reply = (at('10:00'), at('11:00')), (ANSWER, at('14:00'), at('14:30'), 0, 'once')
        self.assertIn('it repeats', self.bookings('booked', 'budget-cut', 'a', TITLE, *times, 0, 'repeats', refused=True))
        self.assertIn('other people are in it', self.bookings('booked', 'budget-cut', 'a', TITLE, *times, 2, 'once', refused=True))
        # Two identifiers in each other's place.
        self.bookings('booked', 'budget-cut', 'b', *reply, 'reply', 'a', TITLE, *times, 0, 'once', refused=True)
        self.assertEqual([None, None], [b['event'] for b in self.kept()])
        # Capitals, spaces and signs copied otherwise are the same title.
        self.assertIn('Nothing is left to book', self.bookings('booked', 'budget-cut', 'a', TITLE.upper() + ' .', *times, 0, 'once', 'reply', 'b', *reply))

    def test_two_identifiers_swapped_in_the_list_move_neither_event(self):
        self.day(BUDGET, LUNCH, REPLY, BUFFER)
        path = self.ws / 'state' / 'bookings.json'
        kept = read_json(path)
        kept['bookings'][0]['event'], kept['bookings'][1]['event'] = 'mine-2', 'mine-1'
        write_json(path, kept)
        self.assertIn('is it the event', self.replan(LUNCH, REPLY, BUFFER, clock='09:00'))
        self.nothing_written()


class WhatColleaguesMayReadTests(ReplanTestCase):
    def test_a_title_that_holds_a_password_is_refused_before_the_plan_is_agreed_and_so_is_that_of_a_later_session(self):
        self.day(BUDGET, LUNCH, BUFFER)
        for title in ('Reset the test account, password: Zebra-4417-kite', 'Budget\nsession'):
            with self.subTest(title=title):
                write_json(self.ws / 'state' / 'day-plan-draft.json', {'date': DAY, 'start': '09:00', 'end': '18:00',
                                                                       'blocks': [{**BUDGET, 'title': title}, LUNCH, BUFFER]})
                shown = po(self.ws, 'dayplan', 'preview', self.ws / 'state' / 'day-plan-draft.json', '-Now', at('09:00'))
                self.assertEqual(1, shown.returncode, shown.stdout)
                self.assertIn('cannot go in the calendar', shown.stdout)
                self.assertNotIn('Zebra', shown.stdout)
                if '\n' not in title:
                    self.bookings('session', title, f'{NEXT}T14:00', f'{NEXT}T15:00', refused=True)
        # In a plan agreed before, it stays out of the calendar all the same.
        self.replan({**REPLY, 'title': 'Reset the test account, password: Zebra-4417-kite'}, LUNCH, BUFFER, clock='09:10')
        self.assertNotIn('Zebra', json.dumps(list(self.events.values())) + self.bookings(now=at('09:11')))

    def test_a_block_takes_no_name_of_a_margin(self):
        self.day(BUDGET, LUNCH, BUFFER)
        write_json(self.ws / 'state' / 'day-plan-draft.json', {'date': DAY, 'start': '09:00', 'end': '18:00', 'blocks': [{**BUDGET, 'id': 'end-of-day'}, LUNCH, BUFFER]})
        shown = po(self.ws, 'dayplan', 'preview', self.ws / 'state' / 'day-plan-draft.json', '-Now', at('09:00'))
        self.assertEqual(1, shown.returncode, shown.stdout)
        self.assertIn('another ID', shown.stdout)


class TheWordOfThePoTests(ReplanTestCase):
    def test_a_no_says_what_stays_and_offers_once_to_take_it_out(self):
        self.day(BUDGET, LUNCH, REPLY, BUFFER)
        self.follow(self.bookings('hours', 'yes', now=at('08:35')), '08:36')
        said = self.bookings('no', now=at('09:00'))
        for told in (f'"{TITLE}" 10:00 to 11:00', f'"{ANSWER}" 14:00 to 14:30', 'Kept free: start of the day', 'Kept free: end of the day', 'Shall I take these out'):
            self.assertIn(told, said)
        self.assertNotIn('Shall I take', self.bookings(now=at('09:01')))
        # The next plan says that it is not in the calendar, and what is.
        self.plan(LUNCH, moved(BUDGET, '15:00', '16:00'), BUFFER, at='09:05')
        said = self.follow(self.bookings(now=at('09:05')), '09:05')
        self.assertIn('This plan is not in your calendar', said)
        self.assertIn(f'"{TITLE}" 10:00 to 11:00', said)
        self.nothing_written()
        self.events['po-1'] = dict(DENTIST)
        said = self.follow(self.bookings('remove', now=at('09:10')), '09:10')
        self.assertIn('Taken out of your calendar', said)
        self.assertEqual(['po-1'], list(self.events))
        self.assertNotIn('This plan is not', self.bookings(now=at('09:11')))
        # A new yes books the plan again, and not the margins.
        self.read('09:12')
        self.follow(self.bookings('yes', now=at('09:12')), '09:12')
        self.assertEqual(['Dentist', TITLE], [each['title'] for each in self.events.values()])
        self.bookings('remove', refused=True)

    def test_the_permission_is_asked_on_one_day_and_waits_for_the_po_after(self):
        self.workspace(writes=None)
        for _ in range(2):
            self.assertIn('May I write', self.bookings())
        self.plan(BUDGET, LUNCH, BUFFER, day=NEXT)
        said = self.bookings(now=f'{NEXT}T08:30:00+01:00')
        self.assertNotIn('May I write', said)
        self.assertIn('ask nothing', said)
        said = self.bookings('yes', now=f'{NEXT}T08:31:00+01:00')
        self.assertEqual(([], ['budget-cut']), self.asked(said))
        self.assertNotIn('Tell the PO in one line: colleagues', said)

    def test_a_yes_that_no_question_came_before_says_who_reads_the_titles(self):
        self.workspace(writes=None)
        self.assertIn('Tell the PO in one line: colleagues who may see the details of your calendar will read the titles', self.bookings('yes'))
        self.assertNotIn('Tell the PO in one line: colleagues', self.bookings())

    def test_a_question_on_an_event_ends_with_the_day_it_is_about(self):
        self.day(BUDGET, LUNCH, BUFFER)
        self.read('08:50')
        self.events['mine-1']['attendees'] = []
        path = self.ws / 'state' / 'bookings.json'
        kept = read_json(path)
        kept['bookings'][0]['question'] = {'title': 'Private', 'start': at('15:00'), 'end': at('16:00')}
        write_json(path, kept)
        self.assertIn('is it the event', self.bookings(now=at('20:00')))
        self.plan(REPLY, LUNCH, BUFFER, day=NEXT)
        self.assertNotIn('is it the event', self.bookings(now=f'{NEXT}T08:30:00+01:00'))

    def test_the_po_is_asked_about_one_event_at_a_time(self):
        self.day(BUDGET, LUNCH, REPLY, BUFFER)
        path = self.ws / 'state' / 'bookings.json'
        kept = read_json(path)
        for booking in kept['bookings']:
            booking['question'] = {'title': 'Private', 'start': at('15:00'), 'end': at('16:00')}
        write_json(path, kept)
        self.assertEqual(1, self.bookings(now=at('09:00')).count('is it the event'))
        self.assertEqual(1, self.bookings('ours', 'mine-1', now=at('09:01')).count('is it the event'))

    def test_again_books_the_last_one_deleted_and_no_older_one_of_the_same_name(self):
        self.day(BUDGET, LUNCH, BUFFER)
        path = self.ws / 'state' / 'bookings.json'
        kept = read_json(path)
        now = kept['bookings'][0]
        old = {**now, 'event': 'older', 'start': '2026-03-02T10:00:00+01:00', 'end': '2026-03-02T11:00:00+01:00', 'closed': 'deleted', 'closed_at': '2026-03-02T09:00:00+01:00'}
        kept['bookings'] = [old, {**now, 'closed': 'deleted', 'closed_at': at('08:40')}]
        write_json(path, kept)
        self.assertEqual(([], ['budget-cut']), self.asked(self.bookings('again', 'budget-cut', now=at('09:00'))))
        self.bookings('again', 'budget-cut', now=at('09:01'), refused=True)

    def test_an_event_deleted_that_the_po_took_back_is_a_meeting_of_theirs(self):
        self.day(BUDGET, LUNCH, REPLY, BUFFER)
        back = dict(self.events['mine-1'])
        self.read('09:00')
        self.replan(LUNCH, REPLY, BUFFER, clock='09:05')
        self.assertNotIn('mine-1', self.events)
        self.assertNotIn('New since the plan', po(self.ws, 'morning', '-Now', at('09:06')).stdout)
        self.events['mine-1'] = {**back, 'attendees': ['the tech lead']}
        self.read('09:10')
        self.assertIn('New since the plan', po(self.ws, 'morning', '-Now', at('09:11')).stdout)


class NoToolCanWriteTests(BookingsTestCase):
    def test_a_calendar_no_tool_can_write_is_no_refusal_of_the_pos_and_one_connected_later_is_asked_about(self):
        self.workspace(writes=None)
        self.assertIn('run bookings cannot', self.bookings())
        said = self.bookings('cannot')
        self.assertIn('say nothing of it', said)
        self.assertNotIn('does not want', said)
        self.assertEqual(([], []), self.asked(said))
        self.connect()
        self.assertIn('Ask the PO this one question', self.bookings())
        self.assertEqual(([], ['budget-cut', 'reply']), self.asked(self.bookings('yes')))
