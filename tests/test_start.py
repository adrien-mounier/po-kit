"""Start soon and the workload on the morning page: the commitments of the PO that must be started now
to be done in time, and the work of the next ten working days set against the free time the calendar
leaves. Ported from start.tests.ps1."""
import re
import unittest

from helpers import applied, new_workspace, po, read_json, record_operation, set_proposal, subject_operation, update_operation, write_json
from test_morning import block, first_match, read_page, text

# Monday 2 March 2026: its week runs Mon 2 to Fri 6, the next one Mon 9 to Fri 13.
NOW = '2026-03-02T07:12:00+01:00'

# C-2026-001..003 are three steering packs done, which teach a ratio of 1.5.
PAST_PACKS = [
    dict(title='January steering pack', owner='the PO', status='done', task_kind='steering pack', estimated_effort=1, real_effort=1.5),
    dict(title='February steering pack', owner='the PO', status='done', task_kind='steering pack', estimated_effort=1, real_effort=1.5),
    dict(title='Pilot steering pack', owner='the PO', status='done', task_kind='steering pack', estimated_effort=2, real_effort=3)]

# Mon 2: an hour accepted, two tentative hours and a tentative hour half under the accepted one.
# Tue 3: four hours accepted. Wed 4: the steering committee all day. Thu 5: on leave.
STEERING_WEEK = ['2026-03-02 10:00 11:00', '2026-03-02 14:00 16:00 tentative', '2026-03-02 10:30 11:30 tentative',
                 '2026-03-03 10:00 12:00', '2026-03-03 14:00 16:00', '2026-03-04 10:00 12:00', '2026-03-04 14:00 18:00']

STEERING_DECK = dict(title='Steering committee deck', owner='the PO', owed_to='the sponsor', due_date='2026-03-05', estimated_effort=2)


def start_block(workspace):
    return block(read_page(workspace), 'start')


def start_row(html_block, record):
    """The HTML of the line of Start soon that names a record."""
    return first_match(f'(?is)<li class="row prow start[^"]*"[^>]*>(?:(?!</li>).)*<span class="ref">{record}</span>.*?</li>', html_block)


def start_workspace(test, commitments, **settings):
    """A workspace of Example Bank seen on Monday 2 March 2026, with the working hours 10:00 to 12:00 and
    14:00 to 18:00, the kind of task steering pack, the subject mobile-onboarding and these commitments,
    given as their fields, attached to it."""
    workspace = new_workspace(test)
    saved = read_json(workspace / 'settings.json')
    saved.update(working_hours=[{'from': '10:00', 'to': '12:00'}, {'from': '14:00', 'to': '18:00'}], task_kinds=['steering pack'], **settings)
    write_json(workspace / 'settings.json', saved)
    set_proposal(workspace, {'operations': [subject_operation(), *(record_operation('commitment', **{'subject': 'line 1', **fields}) for fields in commitments)]})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


def set_calendar(workspace, meetings, absences=()):
    """Declares the calendar as read from a folder, and leaves the snapshot of the ten working days from
    Mon 2 March that the morning routine writes. A meeting is given as its day, its start, its end and,
    when not accepted, its status: '2026-03-02 10:00 11:00 tentative'."""
    connections = read_json(workspace / 'connections.json')
    connections['calendar'] = {'mode': 'folder', 'folder': 'exports\\calendar'}
    write_json(workspace / 'connections.json', connections)
    events = []
    for meeting in meetings:
        day, start, end, *status = meeting.split(' ')
        events.append({'start': f'{day}T{start}:00+01:00', 'end': f'{day}T{end}:00+01:00', 'title': 'Steering committee', 'attendees': ['the sponsor'],
                       'status': status[0] if status else 'accepted'})
    write_json(workspace / 'state' / 'calendar.json', {'read_at': '2026-03-02T07:05:00+01:00', 'from': '2026-03-02', 'to': '2026-03-13', 'meetings': events,
                                                       'absences': [{'date': date, 'title': 'Leave'} for date in absences]})


def day(html_block, date):
    """The HTML of a day of the workload view."""
    return first_match(f'(?is)<li[^>]* data-day="{date}"[^>]*>.*?</li>', html_block)


def day_value(html_block, date, name):
    """What the workload view counts for a day, in days: free, work or over."""
    found = re.search(f'(?i)data-{name}="([0-9.]+)"', day(html_block, date))
    return found[1] if found else None


def day_values(html_block, days, name):
    return ' '.join(day_value(html_block, f'2026-03-{date}', name) or '' for date in days)


class StartTests(unittest.TestCase):
    def morning(self, workspace, *args):
        run = po(workspace, 'morning', *args, '-Now', NOW)
        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        return run

    def test_a_commitment_of_the_po_enters_start_soon_when_its_latest_start_falls_within_a_lead_of_two_working_days(self):
        """Ported from start.tests.ps1: its latest start is its due date minus its adjusted effort in
        working days minus a margin of one day.

        Latest starts, the lead running to Wed 4:
          C-2026-004  due Thu 5, 2 d:                       Thu 5 - 3 = Mon 2, today
          C-2026-005  due Fri 6, 2 d adjusted x1.5 to 3 d:  Fri 6 - 4 = Mon 2, today
          C-2026-006  due Fri 6, 1 d, started:              Fri 6 - 2 = Wed 4
          C-2026-007  due Wed 4, 2 d:                       Wed 4 - 3 = Fri 27 Feb, late
          C-2026-008  due Mon 9, 1 d:                       Mon 9 - 2 = Thu 5, beyond the lead
          C-2026-009  due Tue 3, no estimate
          C-2026-010  the tech lead owes it, due Tue 3"""
        workspace = start_workspace(self, [*PAST_PACKS,
            dict(title='Review the target journey', owner='the PO', due_date='2026-03-05', estimated_effort=2),
            dict(title='March steering pack', owner='the PO', owed_to='the sponsor', due_date='2026-03-06', estimated_effort=2, task_kind='steering pack'),
            dict(title='Draft the pilot timeline', owner='the PO', due_date='2026-03-06', estimated_effort=1, started_on='2026-02-27', started_sign='a draft in the shared folder'),
            dict(title='Score the intake', owner='the PO', due_date='2026-03-04', estimated_effort=2),
            dict(title='Brief the branch managers', owner='the PO', due_date='2026-03-09', estimated_effort=1),
            dict(title='Book the committee room', owner='the PO', due_date='2026-03-03'),
            dict(title='Deliver the test accounts', owner='the tech lead', owed_to='the PO', due_date='2026-03-03')])

        run = self.morning(workspace)

        start = start_block(workspace)
        self.assertTrue(start, 'the page holds no Start soon block')
        self.assertEqual('C-2026-007 C-2026-004 C-2026-005 C-2026-006', ' '.join(re.findall('<span class="ref">([^<]+)</span>', start)),
                         'lines of Start soon, the earliest start first')
        self.assertRegex(start, '(?i)<div class="cols start" aria-hidden="true"><span>Start by</span><span>Task</span><span>Effort<span class="adj-h">, adjusted from your past tasks'
                                '</span></span><span>Due</span><span>Status</span><span></span></div>', 'the named columns')
        self.assertRegex(start_row(start, 'C-2026-007'), '(?i)<li class="row prow start is-late" id="start-C-2026-007">\\s*<span class="when"><svg class="i" aria-hidden="true">'
                                                         '<use href="#i-alert"/></svg><span class="sr k">Start by </span><b>Fri 27</b> <span class="lag">3 days late</span></span>',
                         'a latest start past')
        self.assertRegex(start_row(start, 'C-2026-004'), '(?i)<li class="row prow start is-soon" id="start-C-2026-004">\\s*<span class="when"><svg class="i" aria-hidden="true">'
                                                         '<use href="#i-clock"/></svg><span class="sr k">Start by </span><b>Today</b></span>', 'a latest start today')
        self.assertEqual('Start by Today March steering pack C-2026-005 Effort 3 d est. 2 d, adjusted x1.5 from past steering pack: 3 d Due Fri 6 Not started 3 In Do first , number 3',
                         text(start_row(start, 'C-2026-005')),
                         'a line: start by, task, effort with how it was adjusted, due, status, and its pointer to Do first, where its button is')
        self.assertRegex(start_row(start, 'C-2026-006'), '(?i)<li class="row prow start" id="start-C-2026-006">\\s*<span class="when"><span class="sr k">Start by </span><b>Wed 4</b></span>',
                         'a latest start within the lead, this week, of a task started: neither amber nor red')
        self.assertRegex(start_row(start, 'C-2026-006'), '(?i)<span class="status"><span class="dot on" aria-hidden="true"></span>Started: a draft in the shared folder</span>',
                         'a commitment started, with the sign used')
        self.assertRegex(read_page(workspace), '(?is)<li id="first-3">(?:(?!</li>).)*data-ask="Tell me what C-2026-005 needs: March steering pack"',
                         'the request of a line to start today, in Do first')
        self.assertRegex(start_row(start, 'C-2026-006'), '(?i)data-ask="Show me where I am on C-2026-006: Draft the pilot timeline"', 'the request a line copies')
        self.assertRegex(run.stdout, '(?im)^Start soon 1 late to start, 2 to start today, 1 more, Inbox notes: .*$', 'what morning prints')

    def test_a_task_started_is_not_late_to_start_past_its_latest_start_it_shows_as_started_and_late_only_once_past_its_due_date(self):
        """Ported from start.tests.ps1.
          C-2026-001  due Wed 4, 2 d, started:  latest start Fri 27 Feb, past; due date ahead
          C-2026-002  due Fri 27 Feb, 1 d, started:  latest start Wed 25 Feb; due date past"""
        workspace = start_workspace(self, [
            dict(title='Draft the pilot timeline', owner='the PO', due_date='2026-03-04', estimated_effort=2, started_on='2026-02-20', started_sign='the PO said so'),
            dict(title='Score the intake', owner='the PO', due_date='2026-02-27', estimated_effort=1, started_on='2026-02-20', started_sign='the PO said so')])

        run = self.morning(workspace)

        start = start_block(workspace)
        self.assertRegex(start_row(start, 'C-2026-001'), '(?i)<li class="row prow start" id="start-C-2026-001">\\s*<span class="when"><span class="sr k">Start by </span><b>Fri 27</b></span>',
                         'a latest start past, of a task started: no red, no icon, no days late')
        self.assertEqual('Start by Fri 27 Draft the pilot timeline C-2026-001 Effort 2 d est. 2 d, not adjusted: no kind of task Due Wed 4 Started: the PO said so Where am I',
                         text(start_row(start, 'C-2026-001')), 'the line of a task started, due ahead')
        self.assertRegex(start_row(start, 'C-2026-002'), '(?i)<li class="row prow start" id="start-C-2026-002">\\s*<span class="when"><span class="sr k">Start by </span><b>Wed 25</b></span>',
                         'a task started and past its due date is not late to start')
        self.assertRegex(start_row(start, 'C-2026-002'), '(?i)<span class="due late"><span class="sr k">Due </span><svg class="i" aria-hidden="true"><use href="#i-alert"/></svg>'
                                                         'Fri 27, 3 days late</span>', 'its due date says it is late, in red')
        self.assertNotRegex(start, '(?i)late to start', f'a task started is counted late to start: {start}')
        self.assertRegex(run.stdout, '(?im)^Start soon 2 more, Inbox notes: .*$', 'what morning prints')

    def test_every_task_of_start_soon_is_shown_none_folded_whatever_the_meetings_of_the_day(self):
        """Ported from start.tests.ps1: one whose latest start is next week is not amber. With a lead of
        six working days, running to Tue 10: six tasks to start, the last on Tue 10."""
        workspace = start_workspace(self, [dict(title=f'Steering pack due on the {due}', owner='the PO', due_date=f'2026-03-{due}', estimated_effort=1)
                                           for due in ('05', '06', '09', '10', '11', '12')], start_soon={'margin': 1, 'lead': 6})
        set_calendar(workspace, ['2026-03-02 09:00 09:30', '2026-03-02 09:30 10:00', '2026-03-02 12:00 12:30', '2026-03-02 12:30 13:00',
                                 '2026-03-02 13:00 13:30', '2026-03-02 13:30 14:00'])

        self.morning(workspace)

        start = start_block(workspace)
        self.assertEqual(6, len(re.findall('<li class="row prow start', start)), 'lines of Start soon')
        self.assertNotRegex(start, '(?i)<details', f'a line of Start soon is folded: {start}')
        self.assertRegex(start_row(start, 'C-2026-006'), '(?i)<li class="row prow start" id="start-C-2026-006">\\s*<span class="when"><span class="sr k">Start by </span><b>Tue 10</b></span>',
                         'a latest start next week')

    def test_the_free_time_of_a_day_is_its_working_hours_minus_its_meetings_times_a_usable_share_of_70_percent(self):
        """Ported from start.tests.ps1: a tentative meeting counting half, a day of absence none.
        C-2026-001, due Fri 13 with 1 d, starts on Wed 11 and is planned on Wed 11 and Thu 12."""
        workspace = start_workspace(self, [dict(title='Brief the branch managers', owner='the PO', due_date='2026-03-13', estimated_effort=1)])
        set_calendar(workspace, STEERING_WEEK, ['2026-03-05'])

        self.morning(workspace)

        start = start_block(workspace)
        # Mon 2: 360 minutes, less 60 accepted, 60 for two tentative hours, 15 for the half hour of the
        # third that the accepted one leaves: 225 minutes, 0.625 d, of which 70% usable.
        self.assertEqual('0.44 0.23 0.00 0.00 0.70 0.70', day_values(start, ('02', '03', '04', '05', '06', '09'), 'free'), 'usable free time per day')
        self.assertEqual(10, len(re.findall('data-day="', start)), 'days of the workload')
        self.assertEqual('0.00 0.70 0.30 0.00', day_values(start, ('10', '11', '12', '13'), 'work'),
                         'work planned per day, from the latest start to the day before the due date')
        self.assertRegex(day(start, '2026-03-02'), '(?i)<span class="d">Today</span><span class="sq" aria-hidden="true"><i class="o"></i></span><span class="sr">: '
                                                   '1 half-day\\(s\\) free, 0 planned</span>', 'a day: one square per half-day of usable free time')
        self.assertRegex(day(start, '2026-03-03'), '(?i)<span class="sq" aria-hidden="true"><i class="o"></i></span>',
                         'a day with less than a quarter of a day free shows one square all the same')
        self.assertRegex(day(start, '2026-03-05'), '(?i)<span class="d">Thu 5</span><span class="sq"><span class="none">day off</span></span>', 'a day of absence')
        self.assertRegex(day(start, '2026-03-04'), '(?i)<span class="d">Wed 4</span><span class="sq"><span class="none">none</span></span>', 'a day without free time')
        self.assertRegex(day(start, '2026-03-11'), '(?i)<i class="p"></i></span>', 'a day with work planned')
        self.assertRegex(start, '(?i)<h3 id="h-load">Workload, next 10 working days <span class="note">One square is half a day you can use for tasks: 70% of the time meetings leave, '
                                'the share to start with\\.</span></h3>', 'the heading of the workload')
        self.assertRegex(start, '(?i)<p class="week-cap"><b>This week</b>: no work planned, 1\\.5 days free\\. 1\\.5 days still open\\.</p>', 'the sentence of this week')
        self.assertRegex(start, '(?i)<p class="week-cap"><b>Next week</b>: 1 day of work, 3\\.5 days free\\. 2\\.5 days still open\\.</p>', 'the sentence of next week')

    def test_a_day_that_does_not_fit_is_marked_in_words_an_icon_and_red_and_so_are_its_week_and_the_block(self):
        """Ported from start.tests.ps1. C-2026-001, due Thu 5 with 2 d, starts today: 0.44 d on Mon 2,
        0.23 d on Tue 3, and its 1.33 d left do not fit on Wed 4, the day before it is due, which the
        steering committee fills."""
        workspace = start_workspace(self, [STEERING_DECK])
        set_calendar(workspace, STEERING_WEEK, ['2026-03-05'])

        run = self.morning(workspace)

        start = start_block(workspace)
        self.assertEqual('0.44 0.23 0.00', day_values(start, ('02', '03', '04'), 'work'), 'work planned')
        self.assertEqual('1.33', day_value(start, '2026-03-04', 'over'), 'work that does not fit on Wed 4')
        self.assertRegex(day(start, '2026-03-04'), '(?i)^<li class="over" [^>]*><span class="d">Wed 4</span><span class="late"><svg class="i" aria-hidden="true"><use href="#i-alert"/>'
                                                   '</svg> Does not fit</span><span class="sq" aria-hidden="true"><i class="x"></i><i class="x"></i><i class="x"></i></span>'
                                                   '<span class="sr">: 0 half-day\\(s\\) free, 0 planned, 3 half-day\\(s\\) of work that do not fit</span></li>$', 'the day that does not fit')
        self.assertRegex(start, '(?i)<p class="week-cap"><b>This week</b>: 2 days of work, 1\\.5 days free\\. <span class="late"><svg class="i" aria-hidden="true"><use href="#i-alert"/>'
                                '</svg> 1 day does not fit: Wed 4\\.</span></p>', 'the sentence of the week')
        self.assertRegex(run.stdout, '(?im)^Start soon 1 to start today, Does not fit: Wed 4, Inbox notes: .*$', 'the counts of the block')

    def test_a_week_with_a_day_that_does_not_fit_by_less_than_a_quarter_of_a_day_says_so_in_red_and_never_that_nothing_does_not_fit(self):
        """Ported from start.tests.ps1. C-2026-001, due Wed 4 with 0.7 d, starts today: 0.44 d on Mon 2
        and 0.23 d on Tue 3, its last day, leave 0.03 d that do not fit on Tue 3."""
        workspace = start_workspace(self, [dict(STEERING_DECK, due_date='2026-03-04', estimated_effort=0.7)])
        set_calendar(workspace, STEERING_WEEK, ['2026-03-05'])

        self.morning(workspace)

        start = start_block(workspace)
        self.assertEqual('0.03', day_value(start, '2026-03-03', 'over'), 'work that does not fit on Tue 3')
        self.assertRegex(start, '(?i)<p class="week-cap"><b>This week</b>: half a day of work, 1\\.5 days free\\. <span class="late"><svg class="i" aria-hidden="true">'
                                '<use href="#i-alert"/></svg> 1 day does not fit: Tue 3\\.</span></p>', 'the sentence of the week')
        self.assertNotRegex(start, '(?i)nothing', f'the workload says nothing: {start}')

    def test_the_workload_says_how_many_open_commitments_of_the_po_it_leaves_out_and_why_no_estimate_or_no_due_date(self):
        """Ported from start.tests.ps1."""
        workspace = start_workspace(self, [
            dict(title='Brief the branch managers', owner='the PO', due_date='2026-03-13', estimated_effort=1),
            dict(title='Book the committee room', owner='the PO', due_date='2026-03-06'),
            dict(title='Archive the paper statement templates', owner='the PO'),
            dict(title='Score the intake', owner='the PO', estimated_effort=2),
            dict(title='Deliver the test accounts', owner='the tech lead', owed_to='the PO'),
            dict(title='January steering pack', owner='the PO', status='done')])
        set_calendar(workspace, [])

        self.morning(workspace)

        self.assertRegex(start_block(workspace), '(?i)<p class="free"><b>Left out of the workload:</b> 2 commitment\\(s\\) without an estimate, '
                                                 '1 commitment\\(s\\) without a due date\\.</p>', 'the commitments left out')

        po(workspace, 'morning', 'fr', '-Now', NOW)

        self.assertRegex(read_page(workspace), '(?i)<p class="free"><b>Hors de la charge :</b> 2 engagement\\(s\\) sans estimation, '
                                               '1 engagement\\(s\\) sans &#233;ch&#233;ance\\.</p>', 'the commitments left out, in French')

    def test_the_free_time_of_a_day_goes_first_to_the_task_due_first(self):
        """Ported from start.tests.ps1. C-2026-002, due Wed 4 with 0.5 d, gets 0.5 d of Mon 2; C-2026-001,
        due Fri 13 with 1 d, the rest of Mon 2 and its 0.8 d left after. Both started: everything fits."""
        workspace = start_workspace(self, [
            dict(title='Brief the branch managers', owner='the PO', due_date='2026-03-13', estimated_effort=1, started_on='2026-02-27', started_sign='the PO said so'),
            dict(title='Book the committee room', owner='the PO', due_date='2026-03-04', estimated_effort=0.5, started_on='2026-02-27', started_sign='the PO said so')])
        set_calendar(workspace, [])

        po(workspace, 'morning', '-Now', NOW)

        start = start_block(workspace)
        self.assertEqual('0.70 0.70 0.10', day_values(start, ('02', '03', '04'), 'work'), 'work planned')
        self.assertNotRegex(start, '(?i)class="over"', 'a day does not fit')

    def test_when_a_day_does_not_fit_the_page_proposes_one_way_out(self):
        """Ported from start.tests.ps1: start a task earlier, then drop or hand over a task marked
        optional, then ask to move a due date."""
        # Asked to move: the deck fits when it is due Tue 10, with Fri 6 and Mon 9 free.
        workspace = start_workspace(self, [STEERING_DECK])
        set_calendar(workspace, STEERING_WEEK, ['2026-03-05'])
        po(workspace, 'morning', '-Now', NOW)

        self.assertRegex(start_block(workspace), '(?is)<div class="suggest">\\s*<p><b>Suggestion:</b> ask the sponsor to move Steering committee deck <span class="id">C-2026-001</span> '
                                                 'to Tue 10: then Wed 4 fits\\.</p>\\s*<span class="btns"><button class="ask btn" type="button" data-ask="Draft a request to the sponsor '
                                                 'to move C-2026-001 to Tue 10">(?:(?!</button>).)*<span class="lbl">Ask to move</span></button></span>\\s*</div>', 'asked to move a due date')

        # Started early enough: the scoring grid, due Wed 11 with 2 d, starts on Fri 6, its latest
        # start, and does not fit on Tue 10 with Mon 9 taken all day; begun today, it fits.
        workspace = start_workspace(self, [dict(title='Scoring grid', owner='the PO', due_date='2026-03-11', estimated_effort=2)])
        set_calendar(workspace, ['2026-03-09 10:00 12:00', '2026-03-09 14:00 18:00'])
        run = po(workspace, 'morning', '-Now', NOW)

        start = start_block(workspace)
        self.assertGreater(float(day_value(start, '2026-03-10', 'over') or 0), 0, 'the scoring grid fits')
        self.assertRegex(start, '(?i)<p><b>Suggestion:</b> start Scoring grid <span class="id">C-2026-001</span> today rather than Fri 6: then Tue 10 fits\\.</p>\\s*'
                                '<span class="btns"><button class="ask btn" type="button" data-ask="Help me start C-2026-001 today: Scoring grid">', 'started earlier')
        self.assertRegex(run.stdout, '(?im)^Suggestion: start Scoring grid \\[C-2026-001\\] today rather than Fri 6: then Tue 10 fits\\.$', 'what morning prints')

        # Dropped: a deck of 0.6 d, started, gets 0.17 d before Wed 4 after the optional survey, due
        # earlier, and 0.67 d without it.
        workspace = start_workspace(self, [
            dict(STEERING_DECK, estimated_effort=0.6, started_on='2026-02-27', started_sign='a draft in the shared folder'),
            dict(title='Branch survey', owner='the PO', owed_to='the branch network', due_date='2026-03-04', estimated_effort=0.5, optional=True)])
        set_calendar(workspace, STEERING_WEEK, ['2026-03-05'])
        po(workspace, 'morning', '-Now', NOW)

        self.assertTrue(read_json(workspace / 'register' / 'commitments' / '2026' / 'C-2026-002.json')['optional'], 'the commitment marked optional')
        self.assertRegex(start_block(workspace), '(?i)<p><b>Suggestion:</b> drop or hand over Branch survey <span class="id">C-2026-002</span>, which is optional: then Wed 4 fits\\.</p>\\s*'
                                                 '<span class="btns"><button class="ask btn" type="button" data-ask="Draft the hand-over of C-2026-002: Branch survey">',
                         'an optional task dropped')

    def test_morning_keeps_the_free_time_of_each_day_it_is_run_and_the_usable_share_is_learned_from_the_real_efforts_of_the_pos_done_tasks(self):
        """Ported from start.tests.ps1: once they span ten working days of it.
        C-2026-001, started Mon 16 Feb and done Fri 20 Feb in 2 d; C-2026-002, started Mon 23 Feb and
        done Fri 27 Feb in 3 d: 5 d of work over the 10 d free of those two weeks, a share of 50%.
        C-2026-003, open, due Fri 13 with 1 d, gives the view something to plan."""
        workspace = start_workspace(self, [
            dict(title='February steering pack', owner='the PO', estimated_effort=2, started_on='2026-02-16', started_sign='a draft in the shared folder'),
            dict(title='Intake review', owner='the PO', estimated_effort=3, started_on='2026-02-23', started_sign='a mail of the PO about it'),
            dict(title='Brief the branch managers', owner='the PO', due_date='2026-03-13', estimated_effort=1)])
        for record, effort, done in (('C-2026-001', 2, '2026-02-20'), ('C-2026-002', 3, '2026-02-27')):
            set_proposal(workspace, {'operations': [update_operation(record, status='done', real_effort=effort)]})
            run = po(workspace, 'apply', '-Today', done)
            self.assertEqual(0, run.returncode, f'exit code when {record} is done, with output: {run.stdout}')
        kept = {f'2026-02-{date}': 1 for date in ('16', '17', '18', '19', '20', '23', '24', '25', '26')}
        write_json(workspace / 'state' / 'free-time.json', kept)
        set_calendar(workspace, STEERING_WEEK, ['2026-03-05'])

        po(workspace, 'morning', '-Now', NOW)

        # Fri 27 Feb is not kept: C-2026-002 spans a day of unknown free time, and the share stays.
        self.assertRegex(start_block(workspace), '(?i)70% of the time meetings leave, the share to start with\\.', 'the share with nine days kept')
        self.assertEqual(0.63, read_json(workspace / 'state' / 'free-time.json')['2026-03-02'], 'the free time of today kept, before the share')

        kept['2026-02-27'] = 1
        write_json(workspace / 'state' / 'free-time.json', kept)
        po(workspace, 'morning', '-Now', NOW)

        start = start_block(workspace)
        self.assertRegex(start, '(?i)50% of the time meetings leave, learned from your past tasks\\.', 'the share learned')
        self.assertEqual('0.50', day_value(start, '2026-03-06', 'free'), 'a day free of meetings, at the share learned')

    def test_the_margin_and_the_lead_are_settings(self):
        """Ported from start.tests.ps1."""
        workspace = start_workspace(self, [
            dict(title='Review the target journey', owner='the PO', due_date='2026-03-05', estimated_effort=2),
            dict(title='Brief the branch managers', owner='the PO', due_date='2026-03-09', estimated_effort=1)], start_soon={'margin': 0, 'lead': 3})

        po(workspace, 'morning', '-Now', NOW)

        # With no margin: Thu 5 - 2 = Tue 3, and Mon 9 - 1 = Fri 6, within a lead running to Thu 5.
        start = start_block(workspace)
        self.assertRegex(start_row(start, 'C-2026-001'), '(?i)<b>Tue 3</b>', 'a latest start without a margin')
        self.assertFalse(start_row(start, 'C-2026-002'), 'a latest start beyond the lead is listed')

        saved = read_json(workspace / 'settings.json')
        saved['start_soon']['lead'] = 0
        write_json(workspace / 'settings.json', saved)
        po(workspace, 'morning', '-Now', NOW)

        # No collect has read the notes, and the calendar is off: the block says both.
        self.assertEqual('Start soon none \u00B7 Source limits Workload: not read: calendar', text(start_block(workspace)),
                         'a block with nothing to start within a lead of no day')


if __name__ == '__main__':
    unittest.main()
