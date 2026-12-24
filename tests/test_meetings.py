"""Today's meetings on the day page, and the brief of a meeting: read from the calendar snapshot,
state/calendar.json, that the morning routine writes. A meeting is tied to its exact occurrence; a
watch list only suggests its subjects, and the agent's note names those the PO confirmed."""
import re
import unittest

from morning_fixture import Fixture
from helpers import (KIT, block_order, commit_all, edit_json, first_match, new_workspace, po, read_json, read_page, record_operation, set_proposal,
                     snapshot, subject_operation, succeeded, workspace_with_subject, write_json)

# Monday 2 March 2026.
MORNING = '2026-03-02T07:12:00+01:00'


def stop(page, start):
    """The block of the day of the meeting that starts at a time."""
    return first_match(f'(?is)<li class="stop k-meeting[^"]*" data-block="[^"]+" data-start="{start}".*?</li>', page)


def panel(page, start):
    """The details of the meeting that starts at a time, beside the day."""
    found = re.search(f'(?i)<li class="stop k-meeting[^"]*" data-block="([^"]+)" data-start="{start}"', page)
    return first_match(f'(?is)<article class="detail" id="detail-{re.escape(found[1])}".*?</article>', page) if found else ''


def set_calendar(workspace, meetings, absences=(), read_at='2026-03-02T07:05:00+01:00'):
    """Declares the calendar as read from a folder, and leaves the snapshot the morning routine writes from it."""
    connections = read_json(workspace / 'connections.json')
    connections['calendar'] = {'mode': 'folder', 'folder': 'exports\\calendar'}
    write_json(workspace / 'connections.json', connections)
    write_json(workspace / 'state' / 'calendar.json', {'read_at': read_at, 'from': '2026-03-02', 'to': '2026-03-13',
                                                       'meetings': list(meetings), 'absences': list(absences)})


def meeting(start, end, title, attendees, status='accepted'):
    return {'start': f'{start}:00+01:00', 'end': f'{end}:00+01:00', 'title': title, 'attendees': list(attendees), 'status': status}


TODAYS_MEETINGS = [
    meeting('2026-03-02T14:00', '2026-03-02T14:45', 'Credit memo pilot check-in', ['the credit risk lead of Harbour Bank', 'the data lead']),
    meeting('2026-03-02T09:30', '2026-03-02T09:45', 'Stand-up: onboarding', ['the tech lead']),
    meeting('2026-03-02T11:00', '2026-03-02T12:00', 'Vendor demo', ['the vendor'], 'tentative'),
    meeting('2026-03-03T10:00', '2026-03-03T11:00', 'KYC review', ['the data lead'])]


def meetings_workspace(test):
    """A workspace of Example Bank seen on Monday 2 March 2026:
      mobile-onboarding      every client; watches the tech lead and "onboarding"
      credit-memo-drafting   Harbour Bank; watches the credit risk lead and "credit memo"
      kyc-document-reader    North Bank; watches the data lead and "KYC"
      C-2026-001  credit memo: the PO owes the credit risk lead the pilot timeline, due Wed 4 Mar
      C-2026-002  KYC: the data lead owes the PO the test dataset, due Fri 27 Feb
      C-2026-003  credit memo: done
      C-2026-004  onboarding: the PO owes the tech lead the test scope, due today
      D-2026-001  credit memo: pending, awaited from the sponsor by Fri 6 Mar
      D-2026-002  KYC: pending
    The calendar holds three meetings today, out of order, and one tomorrow; no hour is kept free."""
    workspace = new_workspace(test)
    settings = read_json(workspace / 'settings.json')
    settings.update(clients=['Harbour Bank', 'North Bank'], protected_hours=[])
    write_json(workspace / 'settings.json', settings)
    c = lambda **fields: record_operation('commitment', **fields)
    set_proposal(workspace, {'operations': [
        subject_operation(watch_list={'people': ['the tech lead'], 'keywords': ['onboarding']}),
        subject_operation(title='Credit memo drafting', clients=['Harbour Bank'], watch_list={'people': ['the credit risk lead'], 'keywords': ['credit memo']}),
        subject_operation(title='KYC document reader', clients=['North Bank'], watch_list={'people': ['the data lead'], 'keywords': ['KYC']}),
        c(title='Send the pilot timeline', subject='line 2', owner='the PO', owed_to='the credit risk lead', due_date='2026-03-04'),
        c(title='Share the test dataset', subject='line 3', owner='the data lead', owed_to='the PO', due_date='2026-02-27'),
        c(title='Book the pilot room', subject='line 2', owner='the PO', status='done'),
        c(title='Confirm the test scope', subject='line 1', owner='the PO', owed_to='the tech lead', due_date='2026-03-02'),
        record_operation('decision', title='Choose the pilot scope', subject='line 2', needed_from='the sponsor', needed_by='2026-03-06'),
        record_operation('decision', title='Choose the hosting', subject='line 3', needed_from='the architect')]})
    succeeded(test, workspace, 'apply', '-Today', '2026-03-02')
    set_calendar(workspace, TODAYS_MEETINGS)
    return workspace


def set_notes(workspace, *notes):
    """The agent's notes on the meetings, in state/morning.json."""
    write_json(workspace / 'state' / 'morning.json', {'meetings': list(notes)})


class MeetingsTests(unittest.TestCase):
    def brief(self, workspace, *args):
        return po(workspace, 'brief', *args, '-Now', MORNING)

    def test_the_template_declares_the_calendar_off_and_the_settings_hold_the_working_hours_of_the_po_09_00_to_18_00(self):
        template = KIT / 'workspace-template'

        self.assertEqual('off', read_json(template / 'connections.json')['calendar']['mode'], 'calendar mode')
        self.assertEqual([{'from': '09:00', 'to': '18:00'}], read_json(template / 'settings.json')['working_hours'], 'working hours')

    def test_with_the_calendar_off_the_day_holds_no_meeting_and_its_sources_say_the_calendar_was_not_read_and_the_bar_says_it_is_off(self):
        workspace = workspace_with_subject(self)

        run = succeeded(self, workspace, 'morning', '-Now', MORNING)

        page = read_page(workspace)
        self.assertEqual('first owe owed decisions messages backlog start sort', block_order(page), 'blocks of the page, in order')
        self.assertNotRegex(page, '(?i)class="stop k-meeting', 'a meeting on the day')
        self.assertRegex(page, '(?is)<section class="queue-limits" id="source-limits-meetings"><h3>Today&#x27;s meetings</h3><p><span class="warn"><svg class="i" aria-hidden="true">'
                               '<use href="#i-warn"/></svg> not read: calendar</span></p></section>', 'the meetings not read')
        self.assertRegex(page, '(?i)<span class="src">Off: mail, tracker, chat, calendar</span>', 'the bar')
        self.assertRegex(run.stdout, "(?im)^Today's meetings not read: calendar$", 'what morning prints')

    def test_the_meetings_of_today_are_blocks_of_the_day_by_start_time_each_with_its_duration_and_morning_counts_them_with_the_time_they_take(self):
        workspace = meetings_workspace(self)

        run = succeeded(self, workspace, 'morning', '-Now', MORNING)

        page = read_page(workspace)
        self.assertEqual('09:30 11:00 14:00', ' '.join(re.findall('<li class="stop k-meeting[^"]*" data-block="[^"]+" data-start="([0-9:]+)"', page)), 'meetings of today, in order')
        self.assertRegex(stop(page, '09:30'), '(?i)Stand-up: onboarding</span><span class="b-meta">.*<span class="b-dur">15 min</span>', 'a meeting of a quarter of an hour')
        self.assertNotRegex(page, '(?i)KYC review', 'a meeting of another day is listed')
        self.assertRegex(panel(page, '14:00'), '(?i)data-ask="Brief me for the 14:00 Credit memo pilot check-in[^"]*"><svg class="i" aria-hidden="true" viewBox="0 0 24 24">'
                                               '[^\\n]*?</svg><span class="lbl">Brief me</span></button>', 'the button of a meeting')
        self.assertRegex(run.stdout, "(?im)^Today's meetings 3 meeting\\(s\\), 2 h booked\\. Open a line for its brief\\.$", 'what morning prints')
        self.assertRegex(page, '(?i)<span class="src"><svg class="i" aria-hidden="true"><use href="#i-check"/></svg>Calendar read at 07:05</span>', 'the bar')

    def test_the_units_of_the_time_booked_are_words_of_the_labels_as_every_other_word_the_register_tool_prints(self):
        workspace = meetings_workspace(self)
        path = workspace / 'tools' / 'labels' / 'en.json'
        labels = read_json(path)
        labels['morning']['meetings'].update(minutes='{0} minutes', hours='{0} hours', hours_minutes='{0} hours {1}')
        write_json(path, labels)
        commit_all(workspace, 'Labels with long units')

        run = succeeded(self, workspace, 'morning', '-Now', MORNING)

        self.assertRegex(run.stdout, "(?im)^Today's meetings 3 meeting\\(s\\), 2 hours booked\\. Open a line for its brief\\.$", 'the time booked')

    def test_the_free_time_of_the_day_is_the_time_no_meeting_takes_tentative_ones_included_and_the_gap_between_two_working_windows_is_lunch(self):
        workspace = meetings_workspace(self)
        gaps = lambda page: ', '.join(f'{kind} {start}-{end}' for kind, start, end in
                                      re.findall('<li class="stop k-(gap|break)[^"]*" data-block="[^"]+" data-start="([0-9:]+)" data-end="([0-9:]+)"', page))

        succeeded(self, workspace, 'morning', '-Now', MORNING)

        self.assertEqual('gap 09:00-09:30, gap 09:45-11:00, gap 12:00-14:00, gap 14:45-18:00', gaps(read_page(workspace)), 'free time within 09:00 to 18:00')

        settings = read_json(workspace / 'settings.json')
        settings['working_hours'] = [{'from': '10:00', 'to': '12:00'}, {'from': '14:00', 'to': '18:00'}]
        write_json(workspace / 'settings.json', settings)
        succeeded(self, workspace, 'morning', '-Now', MORNING)

        self.assertEqual('gap 09:00-09:30, gap 09:45-11:00, break 12:00-14:00, gap 14:45-18:00', gaps(read_page(workspace)),
                         'free time within 10:00 to 12:00 and 14:00 to 18:00, lunch between them')

    def test_a_day_without_meetings_is_a_day_without_a_meeting_block_and_morning_prints_none(self):
        workspace = meetings_workspace(self)
        set_calendar(workspace, [TODAYS_MEETINGS[3]])

        run = succeeded(self, workspace, 'morning', '-Now', MORNING)

        self.assertNotRegex(read_page(workspace), '(?i)class="stop k-meeting', 'a meeting on the day')
        self.assertRegex(run.stdout, "(?im)^Today's meetings none$", 'what morning prints')

    def test_on_a_day_of_absence_the_page_says_so_in_one_sentence_in_place_of_the_day_in_the_pos_language(self):
        workspace = meetings_workspace(self)
        set_calendar(workspace, TODAYS_MEETINGS, [{'date': '2026-03-02', 'title': 'Leave'}])

        for language, says in (
                ('en', '<li class="nottoday"><h2>Day off</h2><p>Your calendar says you are away today. What is pending is in the second view.</p></li>'),
                ('fr', '<li class="nottoday"><h2>Jour d\u2019absence</h2><p>Votre calendrier indique une absence aujourd\u2019hui. '
                       'Ce qui est en attente est dans la seconde vue.</p></li>')):
            succeeded(self, workspace, 'morning', language, '-Now', MORNING)

            day = first_match('(?is)<ol class="thread[^>]*id="day-thread".*?</ol>', read_page(workspace))
            self.assertIn(says, day, f'the sentence in {language}, in: {day}')
            self.assertNotRegex(day, '(?i)class="stop', f'a block on the day in {language}')

    def test_a_calendar_snapshot_read_on_an_earlier_day_is_not_read_today_for_the_day_and_for_the_bar(self):
        workspace = meetings_workspace(self)
        set_calendar(workspace, TODAYS_MEETINGS, read_at='2026-02-27T07:05:00+01:00')

        run = succeeded(self, workspace, 'morning', '-Now', MORNING)

        page = read_page(workspace)
        self.assertNotRegex(page, '(?i)class="stop k-meeting', 'a meeting of the old snapshot on the day')
        self.assertRegex(run.stdout, "(?im)^Today's meetings not read: calendar$", 'what morning prints')
        self.assertRegex(page, '(?i)<span class="src fail"><svg class="i" aria-hidden="true"><use href="#i-warn"/></svg>Not read: calendar</span>', 'the bar')

    def test_a_watch_list_only_suggests_the_subjects_of_a_meeting_its_brief_imports_their_work_once_the_agents_note_names_them(self):
        """As the PO confirmed."""
        workspace = meetings_workspace(self)

        succeeded(self, workspace, 'morning', '-Now', MORNING)

        stand_up = panel(read_page(workspace), '09:30')
        self.assertRegex(stand_up, '(?i)<dt>With</dt><dd>the tech lead</dd>', 'who attends')
        self.assertRegex(stand_up, '(?i)<dt>Subjects</dt><dd>Subject association unconfirmed</dd>', 'a subject the watch list only suggests')
        self.assertNotRegex(stand_up, '(?i)C-2026-004', 'the work of a subject not confirmed')
        run = self.brief(workspace, '09:30')
        self.assertRegex(run.stdout, '(?im)^Subject association unconfirmed\\. Discovery candidates: Mobile onboarding$', 'what brief says of it')

        set_notes(workspace, {'start': '2026-03-02T09:30:00+01:00', 'title': 'Stand-up: onboarding', 'subject_ids': ['mobile-onboarding'], 'key': 'The test scope is due today.'})
        succeeded(self, workspace, 'morning', '-Now', MORNING)

        page = read_page(workspace)
        stand_up = panel(page, '09:30')
        self.assertRegex(stand_up, '(?i)<dt>Subjects</dt><dd>Mobile onboarding <span class="id">mobile-onboarding</span></dd>', 'the subject the note confirms')
        self.assertRegex(stand_up, '(?i)<li>Confirm the test scope <span class="who">the PO owes the tech lead, <span class="late">due 2026-03-02</span></span> '
                                   '<span class="id">C-2026-004</span></li>|<li>Confirm the test scope <span class="who">the PO owes the tech lead, due 2026-03-02</span> '
                                   '<span class="id">C-2026-004</span></li>', 'its open commitment')
        self.assertNotRegex(stand_up, '(?i)Decisions', 'a brief without decisions lists them')
        self.assertRegex(panel(page, '11:00'), '(?i)<dt>Subjects</dt><dd>Subject association unconfirmed</dd>', 'a meeting no note names')

    def test_a_watch_list_suggests_a_meetings_subject_by_whole_words_only_whatever_the_case(self):
        """The keyword AI names no daily, the tech lead no tech leader."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [subject_operation(title='AI assistant', watch_list={'people': ['the tech lead'], 'keywords': ['AI']})]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        set_calendar(workspace, [
            meeting('2026-03-02T09:30', '2026-03-02T09:45', 'Daily of the branch staff', ['the tech leader']),
            meeting('2026-03-02T11:00', '2026-03-02T12:00', 'ai pilot review', ['the sponsor']),
            meeting('2026-03-02T14:00', '2026-03-02T14:30', 'Sync with the tech lead', ['The Tech Lead, Example Bank'])])

        def candidates(time):
            found = re.search('(?im)^Subject association unconfirmed\\. Discovery candidates: (.*)$', self.brief(workspace, time).stdout)
            return found[1].strip() if found else None

        self.assertEqual('', candidates('09:30'), 'a meeting that holds the keyword and the person only inside other words')
        self.assertEqual('AI assistant', candidates('11:00'), 'the keyword as a word, in other letters')
        self.assertEqual('AI assistant', candidates('14:00'), 'the person among the attendees')

    def test_a_meeting_with_a_client_shows_the_client_its_brief_holds_the_work_of_the_subjects_the_note_names_late_work_in_red(self):
        workspace = meetings_workspace(self)
        set_notes(workspace, {'start': '2026-03-02T14:00:00+01:00', 'title': 'Credit memo pilot check-in', 'subject_ids': ['credit-memo-drafting']})

        run = self.brief(workspace, '14:00')
        self.assertRegex(run.stdout, '(?im)^2026-03-02 14:00-14:45 Credit memo pilot check-in, accepted\\. Clients: Harbour Bank\\.$', 'the client of the meeting')
        succeeded(self, workspace, 'morning', '-Now', MORNING)

        harbour = panel(read_page(workspace), '14:00')
        self.assertRegex(harbour, '(?i)<dt>Subjects</dt><dd>Credit memo drafting <span class="id">credit-memo-drafting</span></dd>', 'the subject the note names')
        self.assertEqual('C-2026-001 D-2026-001', ' '.join(re.findall('<span class="id">([CD]-[0-9-]+)</span>', harbour)), 'records of the brief')
        self.assertRegex(harbour, '(?i)<li>Choose the pilot scope <span class="who">from the sponsor, by 2026-03-06</span> <span class="id">D-2026-001</span>', 'the decision awaited')

        # The note names both subjects: the late commitment of North Bank's subject comes with it.
        set_notes(workspace, {'start': '2026-03-02T14:00:00+01:00', 'title': 'Credit memo pilot check-in', 'subject_ids': ['credit-memo-drafting', 'kyc-document-reader']})
        succeeded(self, workspace, 'morning', '-Now', MORNING)

        self.assertRegex(panel(read_page(workspace), '14:00'), '(?i)<li>Share the test dataset <span class="who">the data lead owes the PO, <span class="late">due 2026-02-27</span>'
                                                               '</span> <span class="id">C-2026-002</span></li>', 'a late commitment of the brief')

    def test_the_agents_notes_give_a_meeting_its_sentence_on_what_matters_and_each_decision_what_it_still_lacks(self):
        workspace = meetings_workspace(self)
        set_notes(workspace,
                  {'start': '2026-03-02T14:00:00+01:00', 'title': 'Credit memo pilot check-in', 'subject_ids': ['credit-memo-drafting'],
                   'key': 'They will ask for the pilot scope [D-2026-001], still undecided.', 'lacks': {'D-2026-001': "The sponsor's position"}},
                  {'start': '2026-03-02T09:30:00+01:00', 'title': 'Another meeting', 'key': 'Not this one.'})

        succeeded(self, workspace, 'morning', '-Now', MORNING)

        page = read_page(workspace)
        self.assertRegex(panel(page, '14:00'), '(?i)<p class="d-key">They will ask for the pilot scope \\[D-2026-001\\], still undecided\\.</p>', 'the sentence on what matters')
        self.assertRegex(panel(page, '14:00'), '(?i)<span class="id">D-2026-001</span> <span class="missing">Still lacks: The sponsor&#x27;s position</span></li>', 'what the decision lacks')
        self.assertNotRegex(panel(page, '09:30'), '(?i)d-key', 'a note goes to the meeting of another title')

    def test_notes_that_cite_a_record_missing_or_superseded_are_left_off_the_page_which_says_why_and_morning_prints_it(self):
        workspace = meetings_workspace(self)
        set_notes(workspace, {'start': '2026-03-02T14:00:00+01:00', 'title': 'Credit memo pilot check-in',
                              'key': 'Ask for the memos [C-2026-099].', 'lacks': {'D-2026-007': 'Everything'}})

        run = succeeded(self, workspace, 'morning', '-Now', MORNING)

        page = read_page(workspace)
        self.assertNotRegex(panel(page, '14:00'), '(?i)d-key|Still lacks', 'a note of the refused notes is shown')
        self.assertRegex(page, '(?i)<p class="refused warn"><svg class="i" aria-hidden="true"><use href="#i-warn"/></svg> The agent&#39;s notes are not shown: '
                               'C-2026-099 is not in the register\\. D-2026-007 is not in the register\\.</p>', 'what the page says')
        self.assertRegex(run.stdout, '(?im)^Not verified: state\\\\morning\\.json\\..*\\n- C-2026-099 is not in the register\\.\\n- D-2026-007 is not in the register\\.$',
                         'what morning prints')

    def test_brief_prints_the_brief_of_a_meeting_of_the_snapshot_for_the_chat(self):
        """Of today by its time, of another day by its date and time, and
        every meeting of a day by its date."""
        workspace = meetings_workspace(self)
        set_notes(workspace, {'start': '2026-03-02T14:00:00+01:00', 'title': 'Credit memo pilot check-in', 'subject_ids': ['credit-memo-drafting'],
                              'key': 'They will ask for the pilot scope.', 'lacks': {'D-2026-001': "The sponsor's position"}})

        run = succeeded(self, workspace, 'brief', '14:00', '-Now', MORNING)

        self.assertEqual('\n'.join([
            'Calendar read at 2026-03-02T07:05:00+01:00.',
            'Calendar occurrence: 2026-03-02T14:00:00+01:00; native ID: unavailable; exact start/title only.',
            '',
            '2026-03-02 14:00-14:45 Credit memo pilot check-in, accepted. Clients: Harbour Bank.',
            'With: the credit risk lead of Harbour Bank, the data lead',
            'What matters: They will ask for the pilot scope.',
            'Subjects: Credit memo drafting [credit-memo-drafting]',
            'Open commitments:',
            '- Send the pilot timeline [C-2026-001]: the PO owes the credit risk lead, due 2026-03-04',
            'Decisions awaited:',
            "- Choose the pilot scope [D-2026-001]: from the sponsor, by 2026-03-06. Still lacks: The sponsor's position"]) + '\n', run.stdout, 'the brief of the 14:00')

        run = succeeded(self, workspace, 'brief', '2026-03-03', '10:00', '-Now', MORNING)
        self.assertRegex(run.stdout, '(?im)^2026-03-03 10:00-11:00 KYC review, accepted\\.$', 'the meeting of another day, its subject not confirmed so its client unknown')
        self.assertRegex(run.stdout, '(?im)^Subject association unconfirmed\\. Discovery candidates: KYC document reader$', 'its subject only suggested')

        run = succeeded(self, workspace, 'brief', '2026-03-03', '-Now', MORNING)
        self.assertRegex(run.stdout, '(?im)^2026-03-03 10:00-11:00 KYC review, accepted\\.', 'with a date and no time, every meeting of that day')

        run = self.brief(workspace)
        self.assertEqual('09:30 11:00 14:00', ' '.join(re.findall('(?m)^2026-03-02 ([0-9:]+)-', run.stdout)), 'without a time, every meeting of today')
        self.assertRegex(run.stdout, '(?im)^Subjects: none of your subjects$', 'a meeting no note names')

    def test_brief_for_a_start_and_an_identifier_prepares_the_brief_of_that_one_occurrence_and_refuses_one_missing_or_that_two_meetings_match(self):
        workspace = meetings_workspace(self)
        twin = lambda identifier: dict(meeting('2026-03-02T16:00', '2026-03-02T16:30', 'Pilot sync', ['the tech lead']), id=identifier)
        set_calendar(workspace, [*TODAYS_MEETINGS, twin('sync-a'), twin('sync-b')])
        set_notes(workspace, {'start': '2026-03-02T16:00:00+01:00', 'title': 'Pilot sync', 'meeting_id': 'sync-b', 'subject_ids': ['mobile-onboarding'],
                              'key': 'Only the second sync.'})
        before = snapshot(workspace)

        run = succeeded(self, workspace, 'brief', '--start', '2026-03-02T16:00:00+01:00', '--meeting-id', 'sync-b', '-Now', MORNING)
        self.assertRegex(run.stdout, '(?im)^Calendar occurrence: 2026-03-02T16:00:00\\+01:00; native ID: sync-b\\.$', 'the occurrence asked')
        self.assertRegex(run.stdout, '(?im)^What matters: Only the second sync\\.$', 'its note')
        self.assertRegex(run.stdout, '(?im)^- Confirm the test scope \\[C-2026-004\\]', 'the work of its subject')
        self.assertNotRegex(run.stdout, '(?i)sync-a', 'the other occurrence of the same start and title')

        run = succeeded(self, workspace, 'brief', '--start', '2026-03-02T16:00:00+01:00', '--meeting-id', 'sync-a', '-Now', MORNING)
        self.assertNotRegex(run.stdout, '(?i)Only the second sync|C-2026-004', 'the note of the other occurrence borrowed')

        for case in (('--start', '2026-03-02T16:00:00+01:00', '--title', 'Pilot sync'),
                     ('--start', '2026-03-02T16:00:00+01:00', '--meeting-id', 'sync-c'),
                     ('--start', '2026-03-02T17:00:00+01:00', '--title', 'Pilot sync')):
            run = self.brief(workspace, *case)
            self.assertEqual(1, run.returncode, f"exit code for {' '.join(case)}, with output: {run.stdout}")
            self.assertRegex(run.stdout, '(?i)The exact calendar occurrence is missing or ambiguous', f"what brief says for {' '.join(case)}")
        run = succeeded(self, workspace, 'brief', '--start', '2026-03-02T14:00:00+01:00', '--title', 'Credit memo pilot check-in', '-Now', MORNING)
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_brief_says_when_no_meeting_starts_at_the_time_asked_or_when_the_calendar_is_not_read_and_writes_nothing(self):
        workspace = meetings_workspace(self)
        before = snapshot(workspace)

        run = self.brief(workspace, '15:00')

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)No meeting of 2026-03-02 starts at 15:00 in the calendar snapshot\\. Its meetings start at 09:30, 11:00, 14:00\\.', 'what brief says')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

        fresh = workspace_with_subject(self)
        run = self.brief(fresh, '14:00')
        self.assertEqual(1, run.returncode, f'exit code without a calendar, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)The calendar is off or was never read', 'what brief says without a calendar')

    def test_morning_and_brief_name_what_is_wrong_in_the_calendar_snapshot_and_nothing_when_all_of_it_is_right(self):
        """What a connection gives otherwise than the snapshot keeps it: a time in another time zone, a day off as whole
        days, a repeating meeting as its series, the PO's own answer."""
        workspace = meetings_workspace(self)
        edit_json(workspace / 'settings.json', lambda settings: settings.update(timezone='Europe/Paris'))
        # The night of Friday 13 March in Tokyo is still that Friday in Paris, though its text says the 14th.
        abroad = {**meeting('2026-03-14T00:30', '2026-03-14T01:00', 'Late call', []), 'start': '2026-03-14T00:30:00+09:00', 'end': '2026-03-14T01:00:00+09:00'}
        point = lambda day: {**meeting(f'{day}T09:00', f'{day}T09:30', 'Team point', []), 'id': 'point'}
        right = [*TODAYS_MEETINGS, abroad, point('2026-03-04'), point('2026-03-11')]
        set_calendar(workspace, right, [{'date': '2026-03-06', 'title': 'Day off'}])

        for command in ('morning', 'brief'):
            self.assertNotIn('Not verified', succeeded(self, workspace, command, '-Now', MORNING).stdout)

        wrong = [{**meeting('2026-03-05T10:00', '2026-03-05T11:00', 'No offset', []), 'start': '2026-03-05T10:00:00'},
                 meeting('2026-03-16T10:00', '2026-03-16T11:00', 'Too late', []), point('2025-09-03'), point('2026-03-04'),
                 meeting('2026-03-05T15:00', '2026-03-05T14:00', 'Backwards', []), meeting('2026-03-05T16:00', '2026-03-05T17:00', 'Refused', [], 'declined')]
        set_calendar(workspace, right + wrong, [{'date': '2026-03-06/2026-03-07', 'title': 'Day off'}, {'date': '2026-03-14', 'title': 'Holiday'}])

        for command in ('morning', 'brief'):
            said = succeeded(self, workspace, command, '-Now', MORNING).stdout
            self.assertEqual(['"No offset", 2026-03-05T10:00:00: its start and its end each need their time and offset, as the calendar gives them',
                              '"Too late", 2026-03-16T10:00:00+01:00: it is outside the days read, 2026-03-02 to 2026-03-13',
                              '"Team point", 2025-09-03T10:00:00+02:00: it is outside the days read, 2026-03-02 to 2026-03-13',
                              '"Team point", 2026-03-04T09:00:00+01:00: it is there twice; each time a repeating meeting takes place has its own start',
                              '"Backwards", 2026-03-05T15:00:00+01:00: it ends before it starts',
                              '"Refused", 2026-03-05T16:00:00+01:00: its status is accepted or tentative; one the PO declined is left out',
                              '"Day off", 2026-03-06/2026-03-07: an absence has one entry per day, its date as 2026-03-02',
                              '"Holiday", 2026-03-14: it is outside the days read, 2026-03-02 to 2026-03-13'],
                             re.findall(r'(?m)^- (".*)$', said.partition('Not verified: state\\calendar.json.')[2]), command)
        self.assertRegex(read_page(workspace), 'Stand-up: onboarding', 'the page shows the rest')

    def test_a_meeting_the_calendar_gives_in_another_time_zone_stands_in_the_plan_at_the_pos_time_and_is_not_new_since(self):
        f = Fixture(self)
        # 11:00 in the PO's time zone, as the plan of the fixture has it.
        f.calendar['meetings'][0].update(start='2026-11-25T04:00:00Z', end='2026-11-25T05:00:00Z')
        # The next day in Auckland, today at 16:45 for the PO, and left out of the plan.
        f.calendar['meetings'].append({'start': '2026-11-25T22:45:00+13:00', 'end': '2026-11-25T23:00:00+13:00', 'title': 'Call', 'status': 'accepted', 'attendees': []})
        f.calendar['meetings'].append({'start': '2026-11-26T01:00:00+13:00', 'end': '2026-11-26T01:30:00+13:00', 'title': 'Late call', 'status': 'accepted', 'attendees': []})
        write_json(f.ws / 'state' / 'calendar.json', f.calendar)

        f.agree()

        printed = f.launch('morning').stdout
        self.assertNotIn('since the plan of', printed)


if __name__ == '__main__':
    unittest.main()
