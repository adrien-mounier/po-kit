"""The first and the last hour of the PO's day, kept free of planned work: in a new workspace, in the
hours the PO gives, on the day page, in the workload, and never in a workspace that has none."""
from html import unescape
import json
import os
import re
import unittest

from helpers import (IDENTITY, KIT, edit_json, git, install, new_workspace, po, read_json, read_page, record_operation, set_proposal, subject_operation,
                     succeeded, temporary_folder, write_json)

DAY, NOW = '2026-03-02', '2026-03-02T08:30:00+01:00'


def day_of(workspace):
    """The kind, the start and the end of each block of the day page."""
    return re.findall(r'<li class="stop k-(\w+)[^"]*" data-block="[^"]+" data-start="([0-9:]+)" data-end="([0-9:]+)"', read_page(workspace))


def free_of(workspace, day):
    """The usable free time of a day of the workload, in days."""
    return re.search(f'data-day="{day}" data-free="([0-9.]+)"', read_page(workspace)).group(1)


def set_calendar(workspace, *meetings):
    edit_json(workspace / 'connections.json', lambda connections: connections.update(calendar={'mode': 'folder', 'folder': 'exports/calendar'}))
    write_json(workspace / 'state' / 'calendar.json', {'read_at': NOW, 'from': DAY, 'to': '2026-03-13', 'absences': [], 'meetings': [
        {'start': f'{DAY}T{start}:00+01:00', 'end': f'{DAY}T{end}:00+01:00', 'title': title, 'attendees': ['the tech lead'], 'status': 'accepted'}
        for start, end, title in meetings]})


class KeptHoursTests(unittest.TestCase):
    def setUp(self):
        self.workspace = new_workspace(self)

    def settings(self):
        return read_json(self.workspace / 'settings.json')

    def margins(self):
        return [f"{period['from']}-{period['to']}" for period in self.settings().get('protected_hours', [])]

    def give(self, *said):
        return succeeded(self, self.workspace, 'installquestions', 'answered', 'working_hours', *said, '-Today', DAY).stdout

    def morning(self, *language):
        succeeded(self, self.workspace, 'morning', *language, '-Now', NOW)

    def made_before(self, **settings):
        """The workspace as an earlier version made it: no hour is kept free, but for what these settings say."""
        def change(saved):
            saved.pop('protected_hours', None)
            saved.update(settings)
        edit_json(self.workspace / 'settings.json', change)

    def record_a_commitment(self):
        """A commitment with an estimate and a date, so that the page shows the workload."""
        set_proposal(self.workspace, {'operations': [subject_operation(), record_operation(
            'commitment', subject='line 1', owner='the PO', due_date='2026-03-12', estimated_effort=1)]})
        succeeded(self, self.workspace, 'apply', '-Today', DAY)

    def preview(self, *blocks):
        plan = self.workspace / 'state' / 'plan.working.json'
        write_json(plan, {'date': DAY, 'start': '09:00', 'end': '18:00', 'blocks': [
            *blocks, {'id': 'lunch', 'kind': 'break', 'start': '12:00', 'end': '13:00', 'title': 'Lunch'},
            {'id': 'spare', 'kind': 'buffer', 'start': '16:30', 'end': '17:00', 'title': 'Spare'}]})
        return po(self.workspace, 'dayplan', 'preview', plan, '-Now', NOW)

    def test_the_day_page_of_a_new_workspace_shows_the_first_and_the_last_hour_as_reserved_in_english_and_in_french(self):
        for language, words in (('en', 'Reserved time'), ('fr', 'Créneau réservé')):
            with self.subTest(language=language):
                self.morning(language)
                self.assertEqual([('buffer', '09:00', '10:00'), ('gap', '10:00', '17:00'), ('buffer', '17:00', '18:00')], day_of(self.workspace))
                self.assertEqual(2, len(re.findall(f'<h2 class="d-title"[^>]*>{words}</h2>', read_page(self.workspace))))

    def test_a_plan_takes_no_work_in_these_hours_and_keeps_a_real_meeting_there(self):
        def task(start, end):
            return {'id': 'list', 'kind': 'task', 'start': start, 'end': end, 'title': 'Write the list', 'success': 'It is written.'}
        for start, end in (('09:00', '10:00'), ('09:30', '10:30')):
            refused = self.preview(task(start, end))
            self.assertNotEqual(0, refused.returncode, refused.stdout)
            self.assertIn('needs an explicit PO exception', refused.stdout)

        set_calendar(self.workspace, ('09:15', '09:30', 'Stand-up'))
        stand_up = {'id': 'stand-up', 'kind': 'meeting', 'start': '09:15', 'end': '09:30', 'title': 'Stand-up', 'calendar_key': f'{DAY}T09:15:00+01:00|Stand-up'}
        self.morning()
        intro = lambda: re.search(r'(?s)<p class="lede">.*?</p>', read_page(self.workspace))[0]
        self.assertNotIn('overlaps protected time', intro(), 'before any plan')
        shown = self.preview(stand_up, task('10:00', '12:00'))
        self.assertEqual(0, shown.returncode, shown.stdout)
        given = json.loads(shown.stdout)
        succeeded(self, self.workspace, 'dayplan', 'agree', self.workspace / 'state' / 'plan.working.json', '--candidate', given['candidate_hash'],
                  '--expected-plan', given['expected_plan'], '--source', 'The PO, 2 March 2026', '-Now', NOW)
        self.morning()
        self.assertEqual([('buffer', '09:00', '09:15'), ('meeting', '09:15', '09:30'), ('buffer', '09:30', '10:00')], day_of(self.workspace)[:3])
        self.assertNotIn('overlaps protected time', intro(), 'a meeting of the agreed plan')

        set_calendar(self.workspace, ('09:15', '09:30', 'Stand-up'), ('09:30', '10:30', 'Incident'))
        self.morning()
        self.assertIn(('meeting', '09:30', '10:30'), day_of(self.workspace))
        self.assertNotIn('overlaps protected time', intro(), 'a meeting that came since the plan')
        self.assertIn('Overlaps Incident at 09:30', read_page(self.workspace), 'the block it takes the time of is told')
        # Work that stands in a kept hour nobody agreed to give, as when the hours changed since.
        self.give('10:00-18:00')
        git(self.workspace, 'commit', '-qam', 'Other hours')
        self.morning()
        self.assertIn('overlaps protected time', intro())

    def test_the_workload_leaves_these_hours_out_says_so_and_a_meeting_in_them_takes_nothing_more(self):
        self.record_a_commitment()
        set_calendar(self.workspace, ('09:00', '10:00', 'Stand-up'), ('10:00', '12:00', 'Workshop'))
        for language, said in (('fr', 'Le temps réservé en début et en fin de journée n’y est pas compté.'),
                               ('en', 'The reserved time at the start and the end of the day is left out.')):
            self.morning(language)
            self.assertIn(said, unescape(read_page(self.workspace)))
        # Nine hours of which seven count: 7/9 of a day, 70% of it usable. Today a workshop takes two of the seven: 5/9.
        self.assertEqual(('0.39', '0.54'), (free_of(self.workspace, DAY), free_of(self.workspace, '2026-03-03')))

        self.give('margin', '0')
        self.morning()
        # Six hours of nine, then the whole day.
        self.assertEqual(('0.47', '0.70'), (free_of(self.workspace, DAY), free_of(self.workspace, '2026-03-03')))
        self.assertNotIn('The reserved time', read_page(self.workspace))

    def test_the_hours_the_po_gives_fill_the_three_settings_the_first_and_the_last_hour_taken_from_inside_them(self):
        said = self.give('08:30-12:30', '13:30-17:30')

        saved = self.settings()
        self.assertEqual([{'from': '08:30', 'to': '12:30'}, {'from': '13:30', 'to': '17:30'}], saved['working_hours'])
        self.assertEqual({'from': '08:30', 'to': '17:30'}, saved['day_display'])
        self.assertEqual([{'from': '08:30', 'to': '09:30', 'purpose': 'arrival'}, {'from': '16:30', 'to': '17:30', 'purpose': 'overflow'}], saved['protected_hours'])
        self.assertRegex(said, r'08:30 to 09:30 and 16:30 to 17:30 are kept free of planned work.*margin 30.*margin 0')
        self.assertEqual('answered', read_json(self.workspace / 'state' / 'install-questions.json')['questions']['working_hours']['state'])
        self.morning()
        self.assertEqual([('buffer', '08:30', '09:30'), ('gap', '09:30', '12:30'), ('break', '12:30', '13:30'), ('gap', '13:30', '16:30'), ('buffer', '16:30', '17:30')],
                         day_of(self.workspace))

    def test_the_po_asks_for_shorter_ones_or_none_and_other_hours_later_keep_that_choice(self):
        self.give('9:00-18:00', 'margin', '30')
        self.assertEqual(['09:00-09:30', '17:30-18:00'], self.margins())
        self.give('10:00-19:00')
        self.assertEqual(['10:00-10:30', '18:30-19:00'], self.margins())
        self.give('margin', '0')
        self.give('09:00-18:00')
        self.assertEqual([], self.margins())

    def test_hours_written_by_hand_then_answered_have_their_first_and_last_hour_moved_with_them(self):
        edit_json(self.workspace / 'settings.json', lambda saved: saved.update(working_hours=[{'from': '10:00', 'to': '12:00'}, {'from': '14:00', 'to': '18:00'}]))
        self.give()
        self.assertEqual(['10:00-11:00', '17:00-18:00'], self.margins())

    def test_a_day_too_short_for_two_margins_keeps_none_and_says_so(self):
        self.assertIn('too short', self.give('09:00-12:00'))
        self.assertEqual([], self.margins())
        self.give('09:00-13:00', 'margin', '60')
        self.assertEqual(['09:00-10:00', '12:00-13:00'], self.margins())
        # A short period before the break holds a short margin, which never runs over the break.
        self.give('09:00-09:30', '10:30-18:00')
        self.assertEqual(['09:00-09:30', '17:00-18:00'], self.margins())

    def test_a_plan_needs_a_buffer_and_a_break_only_when_the_working_day_is_longer_than_six_hours(self):
        plan = self.workspace / 'state' / 'plan.working.json'
        work = {'id': 'work', 'kind': 'task', 'start': '14:00', 'end': '15:00', 'title': 'Prepare the pilot', 'success': 'It is ready.'}
        spare, pause = ({'id': kind, 'kind': kind, 'start': start, 'end': end, 'title': kind} for kind, start, end in (('buffer', '15:00', '15:15'), ('break', '15:15', '15:30')))
        for hours, blocks, refused in ((['13:00-18:00'], [work, spare], ''), (['12:00-18:00'], [work, spare], ''), (['13:00-18:00'], [work], 'buffer'),
                                       (['11:30-18:00'], [work, spare], 'break'), (['09:00-12:00', '13:30-18:00'], [work, spare], 'break'),
                                       (['09:00-12:00', '13:30-18:00'], [work, spare, pause], '')):
            with self.subTest(hours=hours, blocks=[block['id'] for block in blocks]):
                self.give(*hours)
                write_json(plan, {'date': DAY, 'start': '09:00', 'end': '18:00', 'blocks': blocks})
                run = po(self.workspace, 'dayplan', 'preview', plan, '-Now', NOW)
                self.assertEqual(bool(refused), run.returncode != 0, run.stdout)
                self.assertIn(f'of kind {refused}' if refused else 'candidate_hash', run.stdout)
        # Hours written by hand in another way stop no plan that has both.
        write_json(plan, {'date': DAY, 'start': '09:00', 'end': '18:00', 'blocks': [work, spare, pause]})
        for odd in ([{'from': '9:00', 'to': '24:00'}], [{'from': '09:00'}], ['09:00-18:00']):
            with self.subTest(odd=odd):
                edit_json(self.workspace / 'settings.json', lambda saved: saved.update(working_hours=odd, protected_hours=[]))
                run = po(self.workspace, 'dayplan', 'preview', plan, '-Now', NOW)
                self.assertEqual(0, run.returncode, run.stdout)

    def test_hours_that_cannot_be_read_are_refused_and_nothing_is_recorded(self):
        files = [self.workspace / 'settings.json', self.workspace / 'state' / 'install-questions.json']
        before = [file.read_bytes() for file in files]
        for said in (['9 to 6'], ['18:00-09:00'], ['09:00-13:00', '12:00-18:00'], ['09:00-25:00'], ['09:00-18:00', 'margin'], ['margin', 'one hour'],
                     ['13:00-18:00', '09:00-12:00']):
            with self.subTest(said=said):
                run = po(self.workspace, 'installquestions', 'answered', 'working_hours', *said)
                self.assertNotEqual(0, run.returncode)
                self.assertIn('Nothing was recorded', run.stdout)
        self.assertEqual(before, [file.read_bytes() for file in files])

    def test_until_the_po_gives_their_hours_the_agent_says_which_are_kept_free(self):
        asked = lambda: succeeded(self, self.workspace, 'installquestions').stdout
        self.assertIn('the working hours 09:00 to 18:00, with 09:00 to 10:00 and 17:00 to 18:00 kept free of planned work,', asked())
        self.made_before()
        self.assertIn('the working hours 09:00 to 18:00, so that', asked())

    def test_an_update_leaves_the_hours_of_a_workspace_as_they_are_and_new_hours_there_keep_none_free(self):
        self.made_before()
        git(self.workspace, 'commit', '-qam', 'A workspace of the kit before')
        before = (self.workspace / 'settings.json').read_bytes()
        update = install(KIT, '-Workspace', self.workspace, '-SkillsFolder', temporary_folder(self) / 'skills', env=dict(os.environ, **IDENTITY))
        self.assertEqual(0, update.returncode, update.stdout)
        self.assertEqual(before, (self.workspace / 'settings.json').read_bytes())
        self.morning()
        self.assertEqual([('gap', '09:00', '18:00')], day_of(self.workspace))

        self.give()
        self.assertEqual(before, (self.workspace / 'settings.json').read_bytes(), 'an answer that changes no hour')
        self.give('08:00-17:00')
        self.assertEqual(([], {'from': '08:00', 'to': '17:00'}), (self.margins(), self.settings()['day_display']))

    def test_margins_a_po_already_had_around_their_hours_stay_around_them_and_take_nothing_from_the_free_time(self):
        self.made_before(working_hours=[{'from': '10:00', 'to': '12:00'}, {'from': '13:00', 'to': '18:00'}], day_display={'from': '09:00', 'to': '19:00'},
                         protected_hours=[{'from': '09:00', 'to': '10:00', 'purpose': 'arrival'}, {'from': '18:00', 'to': '19:00', 'purpose': 'overflow'}])
        before = (self.workspace / 'settings.json').read_bytes()
        self.give()
        self.assertEqual(before, (self.workspace / 'settings.json').read_bytes())
        self.record_a_commitment()
        set_calendar(self.workspace)
        self.morning()
        self.assertEqual('0.70', free_of(self.workspace, DAY))
        self.give('09:30-12:00', '13:00-17:30')
        self.assertEqual((['08:30-09:30', '17:30-18:30'], {'from': '08:30', 'to': '18:30'}), (self.margins(), self.settings()['day_display']))


if __name__ == '__main__':
    unittest.main()
