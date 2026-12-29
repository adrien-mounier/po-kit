"""Two fixes of the morning: the times of the page in the PO's time zone, and a question on a subject
without follow-up asked the same day."""
import unittest

from helpers import KIT, read_json, read_page, set_collect_proposal, succeeded, workspace_with_subject, write_json


class MorningFixesTests(unittest.TestCase):
    def test_morning_message_and_collection_times_use_the_po_timezone_across_midnight(self):
        workspace = workspace_with_subject(self)
        settings = read_json(workspace / 'settings.json')
        settings['timezone'] = 'SE Asia Standard Time'
        write_json(workspace / 'settings.json', settings)
        connections = read_json(workspace / 'connections.json')
        connections['mail'] = {'mode': 'folder', 'folder': 'exports/mail'}
        write_json(workspace / 'connections.json', connections)
        set_collect_proposal(workspace, '2026-03-09T23:50:00Z', ['notes', 'mail'])
        succeeded(self, workspace, 'apply', '-Today', '2026-03-10')
        write_json(workspace / 'state' / 'morning.json', {'meetings': [], 'first': [], 'progress': {}, 'messages': [
            {'source': 'mail', 'from': 'the sponsor', 'where': 'pilot', 'sent': '2026-03-09T23:30:00Z', 'text': 'Can you confirm the pilot?'}]})
        succeeded(self, workspace, 'morning', '-Now', '2026-03-10T09:00:00+07:00')
        page = read_page(workspace)
        self.assertRegex(page, '(?i)<b>06:30</b>', 'message on the PO current day')
        self.assertRegex(page, '(?i)Last settled collection: 2026-03-10T06:50:00\\+07:00; covered sources: Inbox notes, Mail\\.', 'collection in PO time')
        self.assertNotRegex(page, '(?i)<b>[^<]*23:30</b>', 'sender clock was displayed')

        settings['timezone'] = 'Romance Standard Time'
        write_json(workspace / 'settings.json', settings)
        set_collect_proposal(workspace, '2026-03-30T07:50:00Z', ['notes', 'mail'])
        succeeded(self, workspace, 'apply', '-Today', '2026-03-30')
        write_json(workspace / 'state' / 'morning.json', {'meetings': [], 'first': [], 'progress': {}, 'messages': [
            {'source': 'mail', 'from': 'the sponsor', 'where': 'pilot', 'sent': '2026-03-30T07:30:00Z', 'text': 'Can you confirm the pilot?'}]})
        succeeded(self, workspace, 'morning', '-Now', '2026-03-30T10:00:00+02:00')
        page = read_page(workspace)
        self.assertRegex(page, '(?i)<b>09:30</b>', 'Example region daylight-saving message hour')
        self.assertRegex(page, '(?i)Last settled collection: 2026-03-30T09:50:00\\+02:00; covered sources: Inbox notes, Mail\\.',
                         'Example region daylight-saving collection hour')

    def test_morning_keeps_a_question_dated_today_on_a_subject_without_follow_up_and_a_later_date_needs_the_pos_agreement(self):
        """The daily review asks it today."""
        routine = (KIT / 'routines' / 'po-kit-create-day-page' / 'SKILL.md').read_text(encoding='utf-8')
        self.assertRegex(routine, '(?i)retain a question dated today about what the PO wants to follow', 'same-day subject attention rule')
        self.assertRegex(routine, "(?i)a later date requires the PO's agreement to that date", 'human postponement authority')
        daily = (KIT / 'routines' / 'po-kit-start-daily' / 'SKILL.md').read_text(encoding='utf-8')
        self.assertRegex(daily, '(?i)ask today what, if anything, the PO wants to follow', 'the daily review asks it today')
        self.assertRegex(daily, '(?i)set a later date only after the PO agrees to that date', 'human postponement authority in the review')


if __name__ == '__main__':
    unittest.main()
