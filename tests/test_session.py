"""dayplan session: which session of the agreed day plan fits the hour, for "let's start"."""
import unittest

from morning_fixture import Fixture, event

OTHERS = 'The other sessions of today'


class SessionTestCase(unittest.TestCase):
    def setUp(self):
        self.f = Fixture(self)

    def said(self, clock, *hour, day='2026-11-25'):
        return self.f.launch('dayplan', 'session', *hour, at=f'{day}T{clock}:00+07:00').stdout

    def test_on_time_it_gives_the_session_of_this_hour_with_its_subject_and_what_it_must_produce_then_the_others_and_changes_nothing(self):
        self.f.agree()
        before = self.f.git('status', '--porcelain', '--untracked-files=all'), self.f.show()

        proposed, others = self.said('15:20').split(OTHERS)

        self.assertEqual(before, (self.f.git('status', '--porcelain', '--untracked-files=all'), self.f.show()))
        self.assertIn('Planned for this hour: 15:00-16:30, "Start the steering deck" (block deck)', proposed)
        self.assertIn('Prepare the steering deck [C-2026-003]', proposed)
        self.assertIn('Sample credit service [sample-credit-service]', proposed)
        self.assertIn('Draft the decision narrative; the complete deck remains open.', proposed)
        self.assertIn('10:00-10:15, "Chase the missing dataset" (block chase)', others)
        self.assertIn('17:00-18:00, "Prepare tomorrow\'s follow-through" (block close-day)', others)
        self.assertNotIn('"Start the steering deck"', others)
        for not_a_session in ('Lunch', 'Buffer', 'Architecture review'):
            self.assertNotIn(not_a_session, proposed + others)

    def test_late_or_early_it_gives_the_nearest_session_and_says_when_it_ended_or_starts(self):
        self.f.agree()

        for clock, nearest in (('11:10', 'It ended at 10:45: 10:15-10:45, "Confirm test scope"'),
                               ('12:30', 'It starts at 13:00: 13:00-14:00, "Prepare the two decision inputs"'),
                               ('09:15', 'It starts at 10:00: 10:00-10:15, "Chase the missing dataset"'),
                               ('19:00', 'It ended at 18:00: 17:00-18:00, "Prepare tomorrow\'s follow-through"')):
            with self.subTest(clock=clock):
                self.assertIn(f'No session is planned for this hour. The nearest one. {nearest}', self.said(clock).split(OTHERS)[0])

        # On the hour, the session that starts, not the one that ends.
        self.assertIn('Planned for this hour: 10:15-10:45, "Confirm test scope"', self.said('10:15'))

    def test_a_session_done_is_never_proposed_and_stands_with_the_others_as_done(self):
        self.f.agree()
        self.f.progress(event())
        self.f.complete('C-2026-002')

        proposed, others = self.said('10:20').split(OTHERS)

        self.assertIn('It starts at 13:00: 13:00-14:00, "Prepare the two decision inputs"', proposed)
        self.assertIn('10:00-10:15, "Chase the missing dataset" (block chase): done', others)
        self.assertIn('10:15-10:45, "Confirm test scope" (block scope): done', others)

    def test_when_a_meeting_stands_at_the_hour_it_says_so_and_names_the_nearest_session(self):
        self.f.agree()

        for clock, hour, nearest in (('10:50', ['11:00'], 'It ended at 10:45: 10:15-10:45, "Confirm test scope"'),
                                     ('09:00', ['11'], 'It starts at 10:15: 10:15-10:45, "Confirm test scope"'),
                                     ('11:55', [], 'It starts at 13:00: 13:00-14:00, "Prepare the two decision inputs"')):
            with self.subTest(clock=clock, hour=hour):
                proposed = self.said(clock, *hour).split(OTHERS)[0]
                self.assertIn('there is a meeting, "Architecture review", 11:00-12:00', proposed)
                self.assertIn(nearest, proposed)

    def test_the_hour_the_po_names_is_the_one_looked_at_and_one_that_cannot_be_read_is_refused(self):
        self.f.agree()

        proposed = self.said('09:15', '15:00').split(OTHERS)[0]
        self.assertIn('Planned for 15:00: 15:00-16:30, "Start the steering deck"', proposed)
        self.assertNotIn('meeting', proposed)
        self.f.launch('dayplan', 'session', 'eleven', success=False)

    def test_a_bare_hour_below_the_working_hours_is_the_afternoon_when_a_session_is_there_and_is_refused_otherwise(self):
        self.f.agree()

        self.assertIn('Planned for 15:00: 15:00-16:30, "Start the steering deck"', self.said('09:15', '3'))
        self.assertIn('No session is planned for 03:00', self.said('09:15', '03:00'))
        refused = self.f.launch('dayplan', 'session', '7', at='2026-11-25T09:15:00+07:00', success=False)
        self.assertIn('07:00 or 19:00', refused.stdout)

    def test_with_no_plan_for_today_it_says_so_whether_none_was_ever_agreed_or_the_last_is_of_another_day(self):
        self.assertIn('No day plan was agreed for today, 2026-11-25.', self.said('10:20'))
        self.f.agree()

        said = self.said('10:20', day='2026-11-26')

        self.assertIn('No day plan was agreed for today, 2026-11-26.', said)
        self.assertNotIn('Confirm test scope', said)


if __name__ == '__main__':
    unittest.main()
