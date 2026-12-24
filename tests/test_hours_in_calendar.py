"""The first and the last hour of the PO's day, blocked in their calendar by two events that repeat from Monday to Friday: offered
once, theirs to refuse, to delete and to change. The calendar is the fictional one of test_replan, where a repeating event is
given once for each day, under the one identifier of its series."""
from datetime import date, timedelta
import json
import re

from helpers import edit_json, po, read_json, read_page, write_json
from morning_fixture import Fixture, operation
from test_bookings import BUDGET, BUFFER, LUNCH, REPLY, event
from test_replan import NEXT, WEEK, ReplanTestCase, at, moved
from test_restore import RestoreCase

ASKED, CHANGED = 'Shall I also block', 'Your hours changed'
FIRST, LAST = 'Kept free: start of the day', 'Kept free: end of the day'
BOTH = [(FIRST, '09:00', '10:00'), (LAST, '17:00', '18:00')]


def days_of(first, last):
    """The days from Monday to Friday between two days, both included."""
    day, last = date.fromisoformat(first), date.fromisoformat(last)
    while day <= last:
        if day.weekday() < 5:
            yield day.isoformat()
        day += timedelta(days=1)


class HoursTestCase(ReplanTestCase):
    def read(self, clock, leave_out=(), **more):
        super().read(clock, leave_out, **more)

        def every_day(calendar):
            calendar['meetings'] = [
                {**each, 'start': day + each['start'][10:], 'end': day + each['end'][10:]} for each in calendar['meetings']
                for day in (days_of(max(WEEK['from'], each['start'][:10]), WEEK['to']) if each.pop('repeat', False) else [each['start'][:10]])]
        edit_json(self.ws / 'state' / 'calendar.json', every_day)

    def give(self, *said, clock='09:30'):
        done = po(self.ws, 'installquestions', 'answered', 'working_hours', *said, '-Now', at(clock))
        self.assertEqual(0, done.returncode, done.stdout)
        return done.stdout

    def blocked(self):
        """A day booked, then the two hours."""
        self.day()
        self.follow(self.bookings('hours', 'yes', now=at('08:35')), '08:36')
        self.assertEqual(BOTH, self.kept_free())

    def kept_free(self):
        return [self.held(name) for name, each in self.events.items() if 'repeat' in each]

    def named(self, title):
        return next(name for name, each in self.events.items() if each['title'] == title)


class TheOfferTests(HoursTestCase):
    def test_the_offer_comes_once_the_permission_is_given_and_a_yes_creates_two_private_events_from_monday_to_friday(self):
        self.workspace(writes=None)
        self.assertNotIn(ASKED, self.bookings())
        self.assertNotIn(ASKED, self.bookings('yes'))
        said = self.booked('budget-cut', 'a1', 'reply', 'b2')
        self.assertIn(ASKED, said)
        self.assertIn('the start of your day, 09:00 to 10:00, and the end of your day, 17:00 to 18:00', said)
        self.assertIn('others see only "Busy"', said)

        said = self.bookings('hours', 'yes')
        self.assertEqual(([], ['start-of-day', 'end-of-day']), self.asked(said))
        # Tuesday today: from Wednesday on.
        self.assertIn(f'- start-of-day: "{FIRST}", {NEXT}T09:00:00+01:00 to {NEXT}T10:00:00+01:00', said)
        self.assertIn(f'- end-of-day: "{LAST}", {NEXT}T17:00:00+01:00 to {NEXT}T18:00:00+01:00', said)
        for word in ('from Monday to Friday', 'private', 'busy', 'no attendee', 'Europe/Paris'):
            self.assertIn(word, said)
        said = self.booked('start-of-day', 's1', 'end-of-day', 's2')
        self.assertIn(f'"{FIRST}" 09:00 to 10:00, Monday to Friday', said)
        self.assertNotIn(ASKED, said)
        self.assertEqual(([], []), self.asked(self.bookings()))

    def test_they_start_on_the_next_working_day_with_a_title_in_the_language_of_the_workspace(self):
        self.workspace(day='2026-03-06')
        edit_json(self.ws / 'settings.json', lambda settings: settings['languages'].update(default='fr'))
        said = self.bookings('hours', 'yes', now='2026-03-06T08:30:00+01:00')
        self.assertIn('- start-of-day: "Réservé : début de journée", 2026-03-09T09:00:00+01:00', said)

    def test_a_no_is_kept_even_when_the_hours_change(self):
        self.day()
        self.assertIn(ASKED, self.bookings())
        self.assertNotIn(ASKED, self.bookings('hours', 'no'))
        self.assertNotIn('run bookings', self.give('08:00-17:00'))
        self.replan(BUDGET, LUNCH, BUFFER, clock='09:40')
        self.assertNotRegex(self.bookings(now=at('09:50')), f'{ASKED}|{CHANGED}')
        self.assertEqual([], self.kept_free())

    def test_a_no_after_a_yes_creates_nothing_more_and_ends_it_for_a_tool_that_makes_no_event_repeat(self):
        self.day()
        self.assertIn('run bookings hours no', self.bookings('hours', 'yes', now=at('08:35')))
        said = self.bookings('hours', 'no', now=at('08:36'))
        self.assertIn('Create none of these', said)
        for now in (at('08:37'), f'{NEXT}T08:30:00+01:00'):
            said = self.bookings(now=now)
            self.assertNotIn('Kept free', said)
            self.assertNotIn(ASKED, said)
        # One that was created stands, and the other is not wanted any more.
        self.day()
        self.bookings('hours', 'yes', now=at('08:35'))
        self.booked('start-of-day', 's1', now=at('08:36'))
        self.assertEqual(([], []), self.asked(self.bookings('hours', 'no', now=at('08:37'))))
        self.assertNotIn(LAST, self.bookings(now=at('08:38')))

    def test_an_offer_left_without_an_answer_is_not_made_on_another_day(self):
        self.day()
        self.assertIn(ASKED, self.bookings())
        self.plan(BUDGET, LUNCH, BUFFER, day=NEXT)
        now = f'{NEXT}T08:30:00+01:00'
        self.bookings(now=now)
        said = self.bookings('booked', 'budget-cut', 'mine-9', BUDGET['title'], f'{NEXT}T10:00:00+01:00', f'{NEXT}T11:00:00+01:00', 0, 'once', now=now)
        self.assertIn('Nothing is left to book', said)
        self.assertNotIn(ASKED, said)

    def test_no_kept_hours_or_no_permission_and_nothing_is_offered(self):
        for held in ([], None):
            self.workspace(BUDGET, LUNCH, BUFFER)
            edit_json(self.ws / 'settings.json', lambda settings: settings.pop('protected_hours') if held is None else settings.update(protected_hours=held))
            self.bookings()
            said = self.booked('budget-cut', 'a1')
            self.assertIn('Nothing is left to book', said)
            self.assertNotIn(ASKED, said)
            self.assertIn('Nothing was recorded', self.bookings('hours', 'yes', refused=True))
        self.workspace(writes=False)
        self.assertNotIn(ASKED, self.bookings())
        self.assertIn('Nothing was recorded', self.bookings('hours', 'yes', refused=True))

    def test_one_margin_is_one_event(self):
        self.workspace(BUDGET, LUNCH, BUFFER)
        edit_json(self.ws / 'settings.json', lambda settings: settings['protected_hours'].pop(0))
        self.bookings()
        said = self.booked('budget-cut', 'a1')
        self.assertIn('the end of your day, 17:00 to 18:00', said)
        self.assertNotIn('the start of your day', said)
        self.assertEqual(([], ['end-of-day']), self.asked(self.bookings('hours', 'yes')))

    def test_a_creation_without_an_answer_is_looked_for_even_days_after_and_recorded_as_the_series(self):
        self.day()
        self.bookings('hours', 'yes')
        for now in (at('08:40'), '2026-03-10T08:30:00+01:00'):
            said = self.bookings(now=now)
            self.assertEqual((['start-of-day', 'end-of-day'], []), self.asked(said))
            self.assertIn('series', said)
        for identifier, repeats in (('s1_20260304T080000Z', 'repeats'), ('s1', 'once')):
            said = self.bookings('booked', 'start-of-day', identifier, FIRST, at('09:00'), at('10:00'), 0, repeats, refused=True)
            self.assertIn('one day', said)
            self.assertIn('bookings hours no', said)
        # Given at the start of another of its days, once the clocks changed.
        self.bookings('booked', 'start-of-day', 's1', FIRST, '2026-04-01T09:00:00+02:00', '2026-04-01T10:00:00+02:00', 0, 'repeats', now='2026-03-10T08:31:00+01:00')
        self.events['s1'] = {**event('s1', FIRST, '09:00', '10:00', day=NEXT), 'repeat': True}
        self.read('08:32', read_at='2026-03-10T08:32:00+01:00')
        said = self.bookings(now='2026-03-10T08:32:00+01:00')
        self.assertEqual(([], ['end-of-day']), self.asked(said))
        self.assertNotIn('event "', said)

    def test_one_the_po_moved_before_it_was_recorded_is_asked_about_and_stays_where_they_put_it(self):
        self.day()
        self.bookings('hours', 'yes')
        self.assertIn('that of the series', self.bookings(now=at('08:40')))
        self.events['s1'] = {**event('s1', FIRST, '07:00', '08:00', day=NEXT), 'repeat': True}
        self.read('08:41')
        said = self.bookings(now=at('08:41'))
        self.assertIn('07:00 to 08:00', said)
        self.assertIn('is it the event I booked', said)
        self.assertIn('it stays there', self.bookings('ours', 's1', now=at('08:42')))
        said = self.booked('end-of-day', 's2', now=at('08:44'))
        self.assertNotIn('event "', said)
        self.assertIn(f'"{FIRST}" 07:00 to 08:00, Monday to Friday', said)


class TheyAreNoMeetingsTests(HoursTestCase):
    def test_their_days_are_no_meeting_and_change_neither_the_free_time_nor_the_plan(self):
        f = Fixture(self)
        f.proposal(operations=[operation('commitment', 'Write the budget page', owner='the PO', due_date='2026-12-03', estimated_effort=3)])
        f.reg('apply')
        edit_json(f.ws / 'connections.json', lambda connections: connections.update(calendar={'mode': 'connector', 'connector': 'day-grid', 'writes': True}))
        edit_json(f.ws / 'settings.json', lambda settings: settings.update(protected_hours=[
            {'from': '08:00', 'to': '09:00', 'purpose': 'arrival'}, {'from': '18:00', 'to': '19:00', 'purpose': 'overflow'}]))
        f.agree()
        f.launch('morning')

        def facts():
            page = re.findall(r'data-day="[^"]*"[^>]*>|data-start="[^"]*"', read_page(f.ws))
            self.assertGreater(len(page), 10)
            return page, read_json(f.ws / 'state' / 'free-time.json')
        before = facts()
        f.launch('bookings', 'hours', 'yes')
        # Read before today too: each of their days, as the calendar gives them, in UTC.
        edit_json(f.ws / 'state' / 'calendar.json', lambda calendar: calendar['meetings'].extend(
            event(name, title, start, end, 'Z', day) for name, title, start, end in (('s1', FIRST, '01:00', '02:00'), ('s2', LAST, '11:00', '12:00'))
            for day in days_of('2026-11-25', '2026-12-04')))
        # Before their identifiers are recorded too: their title and their hour tell.
        for recorded in (False, True):
            with self.subTest(recorded=recorded):
                if recorded:
                    bookings = read_json(f.ws / 'state' / 'bookings.json')
                    for booking in bookings['bookings']:
                        if booking.get('repeats'):
                            booking.update(event='s1' if booking['title'] == FIRST else 's2', booked_at=booking['asked_at'])
                    write_json(f.ws / 'state' / 'bookings.json', bookings)
                printed = f.launch('morning').stdout
                self.assertNotRegex(printed, 'since the plan|Not verified')
                self.assertNotIn('Kept free', read_page(f.ws))
                self.assertEqual(before, facts())


class ThePoChangesThemTests(HoursTestCase):
    def test_one_the_po_deleted_is_not_created_again_nor_offered_and_comes_back_on_their_word_alone(self):
        self.blocked()
        del self.events[self.named(LAST)]
        self.read('09:00')
        self.assertIn('Run bookings', po(self.ws, 'morning', '-Now', at('09:01')).stdout)
        self.assertNotIn('dropped', self.follow(self.bookings(now=at('09:01')), '09:02'))
        self.assertEqual(BOTH[:1], self.kept_free())
        # Neither when the hours change: the other one alone is offered.
        self.give('08:00-17:00')
        said = self.bookings(now=at('09:31'))
        self.assertIn('the start of your day, 08:00 to 09:00', said)
        self.assertNotIn('the end of your day', said)
        self.follow(self.bookings('hours', 'yes', now=at('09:32')), '09:33')
        self.assertEqual([(FIRST, '08:00', '09:00')], self.kept_free())
        self.follow(self.bookings('again', 'end-of-day', now=at('09:40')), '09:41')
        self.assertEqual([(FIRST, '08:00', '09:00'), (LAST, '16:00', '17:00')], self.kept_free())

    def test_when_the_hours_change_the_events_move_on_a_yes_as_a_whole_and_stay_on_a_no(self):
        for answer in ('yes', 'no'):
            with self.subTest(answer=answer):
                self.blocked()
                self.read('09:00')
                self.assertIn('run bookings', self.give('08:00-17:00'))
                said = self.bookings(now=at('09:31'))
                self.assertIn(CHANGED, said)
                self.assertIn('the start of your day, 08:00 to 09:00, and the end of your day, 16:00 to 17:00', said)
                self.assertNotIn('event "', said)
                done = len(self.done)
                said = self.bookings('hours', answer, now=at('09:32'))
                if answer == 'yes':
                    self.assertIn('change nothing yet', said)
                    self.assertIn('series', said)
                self.assertIn('Nothing is left to book', self.follow(said, '09:33'))
                self.assertNotIn(CHANGED, self.bookings(now=at('09:40')))
                self.assertEqual([(FIRST, '08:00', '09:00'), (LAST, '16:00', '17:00')] if answer == 'yes' else BOTH, self.kept_free())
                self.assertEqual(['move', 'move'] if answer == 'yes' else [], [kind for kind, _ in self.done[done:]])
                self.assertEqual({NEXT}, {each['start'][:10] for each in self.events.values() if 'repeat' in each})

    def test_the_offer_to_move_them_needs_no_plan_and_holds_weeks_after_they_started(self):
        self.blocked()
        self.give('08:00-17:00')
        now = '2026-04-07T09:00:00+02:00'
        self.assertIn(CHANGED, self.bookings(now=now))
        self.assertIn('- start-of-day, event "', self.bookings('hours', 'yes', now=now))
        for title, start, end, new in ((FIRST, '09:00', '10:00', ('08:00', '09:00')), (LAST, '17:00', '18:00', ('16:00', '17:00'))):
            # Handed back as its day of today, at the offset of today.
            said = self.bookings('found', self.named(title), title, f'2026-04-07T{start}:00+02:00', f'2026-04-07T{end}:00+02:00', 0, 'repeats', now=now)
            self.assertIn('Move these events', said)
            self.assertIn(f'start {NEXT}T{new[0]}:00+01:00, end {NEXT}T{new[1]}:00+01:00', said)
            self.bookings('found', self.named(title), title, f'2026-04-07T{new[0]}:00+02:00', f'2026-04-07T{new[1]}:00+02:00', 0, 'repeats', now=now)
        self.assertNotIn('event "', self.bookings(now=now))

    def test_a_po_who_keeps_no_hour_any_more_is_offered_to_delete_them(self):
        self.blocked()
        self.give('margin', '0')
        self.assertIn('Shall I delete', self.bookings(now=at('09:31')))
        self.assertEqual(BOTH, self.kept_free())
        said = self.follow(self.bookings('hours', 'yes', now=at('09:32')), '09:33')
        self.assertEqual([], self.kept_free())
        self.assertIn(f'Taken out of your calendar: "{FIRST}"', said)
        # Kept free again later, they are offered again.
        self.give('margin', '60', clock='10:00')
        self.assertIn(CHANGED, self.bookings(now=at('10:01')))
        self.follow(self.bookings('hours', 'yes', now=at('10:02')), '10:03')
        self.assertEqual(BOTH, self.kept_free())

    def test_one_the_po_moved_in_the_calendar_stays_where_they_put_it(self):
        self.blocked()
        name = self.named(FIRST)
        self.events[name].update(start=f'{NEXT}T07:00:00+01:00', end=f'{NEXT}T08:00:00+01:00')
        # Opened too, when the calendar was read in part.
        for clock, leave_out in (('09:00', []), ('09:10', [name])):
            self.read(clock, leave_out=leave_out)
            said = self.follow(self.bookings(now=at('09:11')), '09:12')
            self.assertNotRegex(said, f'{CHANGED}|I changed your plan')
            self.assertEqual((FIRST, '07:00', '08:00'), self.held(name))
        self.nothing_written()

    def test_a_po_in_another_time_zone_has_their_events_left_as_they_are(self):
        self.blocked()
        edit_json(self.ws / 'settings.json', lambda settings: settings.update(timezone='Asia/Tokyo'))
        self.assertNotIn('event "', self.bookings(now='2026-03-05T09:00:00+09:00'))


class TheGuardStandsTests(HoursTestCase):
    def test_one_that_nothing_ties_to_the_booking_is_not_moved_and_one_with_people_in_it_is_left_to_the_po(self):
        for name, change, told in (('another', {'title': 'Stand-up', 'start': f'{NEXT}T09:15:00+01:00', 'end': f'{NEXT}T09:30:00+01:00'}, 'is it the event I booked'),
                                   ('people', {'attendees': ['the tech lead']}, 'only the PO moves it')):
            with self.subTest(event=name):
                self.day()
                self.follow(self.bookings('hours', 'yes', now=at('08:35')), '08:36')
                its = self.named(FIRST)
                self.events[its].update(change)
                if name == 'another':
                    # In a list of an earlier kit, which recorded an identifier without looking at the event.
                    edit_json(self.ws / 'state' / 'bookings.json', lambda held: next(b for b in held['bookings'] if b['event'] == its).pop('seen'))
                self.give('08:00-17:00')
                self.assertIn(told, self.follow(self.bookings('hours', 'yes', now=at('09:32')), '09:33'))
                self.assertNotIn(('move', its), self.done)

    def test_a_block_of_the_plan_that_the_po_made_repeat_is_still_left_alone(self):
        self.blocked()
        name = self.named(BUDGET['title'])
        self.events[name].update(repeat=True, start=at('10:00'), end=at('11:00'))
        self.read('08:50')
        said = self.replan(LUNCH, REPLY, moved(BUDGET, '15:00', '16:00'), BUFFER, clock='09:00')
        self.assertIn('only the PO moves it', said)
        self.assertNotIn(('move', name), self.done)


class HoursAfterARestoreTests(HoursTestCase, RestoreCase):
    def test_two_events_created_after_the_backup_are_not_created_a_second_time(self):
        RestoreCase.setUp(self)
        self.ws, self.events, self.done, self.told, self.number = self.workspace, {}, [], [], 0
        self.connect(writes=True)
        self.read('08:00')
        self.plan(BUDGET, LUNCH, BUFFER)
        self.follow(self.bookings())
        copy = self.backup(now=at('08:40'))
        self.follow(self.bookings('hours', 'yes', now=at('08:41')), '08:42')
        left = json.loads(json.dumps(self.events))
        self.assertEqual(BOTH, self.kept_free())
        self.restore(copy, now=at('10:00'))
        self.read('10:05')
        self.replan(BUDGET, LUNCH, BUFFER, clock='10:30')
        said = self.follow(self.bookings('hours', 'yes', now=at('10:31')), '10:32')
        self.assertIn('the calendar already holds it', said)
        self.assertEqual(left, self.events)
