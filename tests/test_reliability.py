"""The time zone of the PO, the register state of a view, the batch a collect opens in a source, the
path of a filed note, and a Git index the PO left staged. Ported from reliability.tests.ps1."""
import json
import subprocess
import unittest

from helpers import (add_inbox_note, applied, new_workspace, po, read_json, record_operation, set_proposal, snapshot,
                     subject_operation, update_operation, write_file, write_json)


def reliability_workspace(test):
    """A workspace whose register holds one subject, Reliability subject, and one commitment to it, C-2026-001."""
    workspace = new_workspace(test)
    set_proposal(workspace, {'operations': [
        subject_operation(title='Reliability subject', horizon='later', clearance='pending'),
        record_operation('commitment', title='Review the pilot', subject='line 1', owner='the PO', due_date='2026-03-20',
                         source={'where': 'the PO in a test', 'read_on': '2026-03-10'})]})
    applied(test, workspace, '-Today', '2026-03-10')
    return workspace


def archive(workspace, line):
    """A draft view of one line, stamped with the register state the portfolio view carries."""
    stamp = [text for text in (workspace / 'views' / 'portfolio.md').read_text(encoding='utf-8').splitlines() if text.startswith('> ')]
    write_file(workspace / 'views' / 'archive.md', '\n'.join([*stamp, '', line]))


def selected(test, workspace, now):
    """What select picks from state/matches.json for the mail."""
    run = po(workspace, 'select', 'mail', 'state/matches.json', '-Now', now)
    test.assertEqual(0, run.returncode, f'select, with output: {run.stdout}')
    return json.loads(run.stdout)


def set_calendar(workspace, zone, read_at, start, end):
    """The PO's time zone, and a calendar of one meeting read from a folder."""
    settings = read_json(workspace / 'settings.json')
    settings['timezone'] = zone
    write_json(workspace / 'settings.json', settings)
    connections = read_json(workspace / 'connections.json')
    connections['calendar'] = {'mode': 'folder', 'folder': 'exports/calendar'}
    write_json(workspace / 'connections.json', connections)
    write_json(workspace / 'state' / 'calendar.json', {
        'read_at': read_at, 'from': '2026-03-09', 'to': '2026-04-10', 'absences': [],
        'meetings': [{'start': start, 'end': end, 'title': 'Fictional timezone meeting', 'status': 'accepted', 'attendees': []}]})


def mail_from_a_folder(workspace):
    connections = read_json(workspace / 'connections.json')
    connections['mail'] = {'mode': 'folder', 'folder': 'exports\\mail'}
    write_json(workspace / 'connections.json', connections)


def morning_page(test, workspace, now):
    run = po(workspace, 'morning', '-Now', now)
    test.assertEqual(0, run.returncode, f'morning, with output: {run.stdout}')
    return (workspace / 'views' / 'morning.html').read_text(encoding='utf-8')


class ReliabilityTests(unittest.TestCase):
    def test_a_changed_due_date_makes_a_same_id_draft_stale_while_its_historical_references_remain_valid(self):
        workspace = reliability_workspace(self)
        write_json(workspace / 'state' / 'test-data.json', {})
        archive(workspace, 'Due on 20 March [C-2026-001].')
        good = po(workspace, 'verify', 'views/archive.md')
        self.assertEqual(0, good.returncode, f'initial verify, {good.stdout}')

        set_proposal(workspace, {'operations': [update_operation('C-2026-001', due_date='2026-04-10')]})
        applied(self, workspace, '-Today', '2026-03-10')

        stale = po(workspace, 'verify', 'views/archive.md')
        self.assertEqual(1, stale.returncode, 'stale draft is refused')
        self.assertRegex(stale.stdout, '(?i)view is stale')
        history = po(workspace, 'verify', 'views/archive.md', '--historical')
        self.assertEqual(0, history.returncode, f'archive, {history.stdout}')
        self.assertRegex(history.stdout, '(?i)Historical references verified')

    def test_an_archive_is_checked_at_its_old_tree_even_after_a_cited_commitment_is_superseded(self):
        workspace = reliability_workspace(self)
        archive(workspace, 'Original plan [C-2026-001].')
        set_proposal(workspace, {'operations': [record_operation('commitment', title='New plan', subject='reliability-subject', supersedes='C-2026-001')]})
        applied(self, workspace, '-Today', '2026-03-10')

        historical = po(workspace, 'verify', 'views/archive.md', '--historical')
        self.assertEqual(0, historical.returncode, f'historical record, {historical.stdout}')
        current = po(workspace, 'verify', 'views/archive.md')
        self.assertEqual(1, current.returncode, 'old plan is not a current draft')

    def test_51_equal_timestamp_messages_are_all_read_once_none_lost_and_none_read_twice_to_the_fraction_of_a_second(self):
        workspace = new_workspace(self)
        when, now = '2026-03-10T08:00:00.1234567+07:00', '2026-03-10T09:00:00+07:00'
        write_json(workspace / 'state' / 'matches.json', [{'id': f'mail-{n:03}', 'when': when, 'where': f'mail: fictional-{n}'} for n in range(1, 52)])

        first = selected(self, workspace, now)
        self.assertEqual(50, len(first['selected']), 'first batch')
        self.assertIs(True, first['sources_read']['cap_reached'], 'cap')
        set_proposal(workspace, {'operations': [], 'collected_at': now, 'sources_read': [first['sources_read']]})
        applied(self, workspace, '-Now', now)
        self.assertEqual(when, read_json(workspace / 'state' / 'last-collect.json')['sources']['mail']['cutoff'], 'native fractional cutoff')

        second = selected(self, workspace, now)
        self.assertEqual(['mail-051'], [message['id'] for message in second['selected']], 'remaining message')
        set_proposal(workspace, {'operations': [], 'collected_at': now, 'sources_read': [second['sources_read']]})
        applied(self, workspace, '-Now', now)

        self.assertEqual([], selected(self, workspace, now)['selected'], 'no replay')

    def test_selection_compares_actual_instants_across_offsets_and_rejects_repeated_metadata_ids(self):
        workspace = new_workspace(self)
        settings = read_json(workspace / 'settings.json')
        settings['per_source_cap'] = 1
        write_json(workspace / 'settings.json', settings)
        write_json(workspace / 'state' / 'matches.json', [{'id': 'later', 'when': '2026-03-10T10:00:00+01:00'},
                                                          {'id': 'earlier', 'when': '2026-03-10T10:30:00+07:00'}])

        self.assertEqual('earlier', selected(self, workspace, '2026-03-10T19:00:00+07:00')['selected'][0]['id'], 'UTC ordering')

        write_json(workspace / 'state' / 'matches.json', [{'id': 'same', 'when': '2026-03-10T10:00:00Z'}, {'id': 'same', 'when': '2026-03-10T11:00:00Z'}])
        run = po(workspace, 'select', 'mail', 'state/matches.json', '-Now', '2026-03-10T19:00:00+07:00')
        self.assertEqual(1, run.returncode, f'ambiguous IDs refused, with output: {run.stdout}')

    def test_archived_note_sources_and_update_history_point_at_the_real_collision_safe_files(self):
        workspace = new_workspace(self)
        add_inbox_note(workspace, 'note.md', 'Fictional first note.')
        set_proposal(workspace, {'operations': [
            subject_operation(title='Reliability subject', horizon='later'),
            record_operation('commitment', subject='line 1', source={'where': 'inbox/note.md', 'read_on': '2026-03-10'})],
            'collected_at': '2026-03-10T09:00:00+07:00', 'notes_processed': ['note.md']})
        applied(self, workspace, '-Today', '2026-03-10')
        record = workspace / 'register' / 'commitments' / '2026' / 'C-2026-001.json'
        where = read_json(record)['source']['where']
        self.assertEqual('inbox/done/2026-03/note.md', where, 'initial source')
        self.assertTrue((workspace / where).is_file(), 'initial source exists')

        add_inbox_note(workspace, 'note.md', 'Fictional second note.')
        update = update_operation('C-2026-001', title='Corrected commitment')
        update['source']['where'] = 'inbox/note.md'
        set_proposal(workspace, {'operations': [update], 'collected_at': '2026-03-10T10:00:00+07:00', 'notes_processed': ['note.md'],
                                 'unclassified': [{'source': 'inbox/note.md', 'text': 'Fictional unmatched line'}]})
        applied(self, workspace, '-Today', '2026-03-10')

        where = read_json(record)['history'][-1]['source']['where']
        self.assertEqual('inbox/done/2026-03/note-2.md', where, 'history source')
        self.assertTrue((workspace / where).is_file(), 'history source exists')
        self.assertIn('inbox/done/2026-03/note-2.md', (workspace / 'state' / 'unclassified.md').read_text(encoding='utf-8'), 'unclassified provenance')

    def test_apply_refuses_a_foreign_staged_file_without_changing_its_index_or_the_register(self):
        workspace = reliability_workspace(self)
        write_file(workspace / 'user-note.txt', 'Fictional user edit.')
        subprocess.run(['git', '-C', str(workspace), 'add', '--', 'user-note.txt'], check=True)
        record = workspace / 'register' / 'commitments' / '2026' / 'C-2026-001.json'
        before = read_json(record)['due_date']
        set_proposal(workspace, {'operations': [update_operation('C-2026-001', due_date='2026-04-10')]})

        run = po(workspace, 'apply', '-Today', '2026-03-10')

        self.assertEqual(1, run.returncode, f'staged work blocks apply, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)index already holds staged changes')
        staged = subprocess.run(['git', '-C', str(workspace), 'diff', '--cached', '--name-only'], capture_output=True, text=True, check=True).stdout
        self.assertEqual(['user-note.txt'], staged.split(), 'index preserved')
        self.assertEqual(before, read_json(record)['due_date'], 'register unchanged')

    def test_a_calendar_in_utc_and_the_same_calendar_in_the_time_zone_of_the_po_give_the_same_hours_and_free_time(self):
        workspace = new_workspace(self)
        set_calendar(workspace, 'Tokyo Standard Time', '2026-03-10T01:00:00Z', '2026-03-10T03:00:00Z', '2026-03-10T04:00:00Z')
        page = morning_page(self, workspace, '2026-03-10T11:00:00+09:00')
        free = (workspace / 'state' / 'free-time.json').read_bytes()
        self.assertIn('12:00', page, 'hour of the meeting in Tokyo')
        self.assertNotIn('03:00', page, 'the hour of the meeting in UTC is shown')

        set_calendar(workspace, 'Tokyo Standard Time', '2026-03-10T10:00:00+09:00', '2026-03-10T12:00:00+09:00', '2026-03-10T13:00:00+09:00')
        morning_page(self, workspace, '2026-03-10T11:00:00+09:00')
        self.assertEqual(free, (workspace / 'state' / 'free-time.json').read_bytes(), 'free time invariant')

    def test_a_meeting_the_day_before_in_utc_is_on_the_day_of_the_po_in_their_time_zone(self):
        workspace = new_workspace(self)
        set_calendar(workspace, 'Tokyo Standard Time', '2026-03-09T23:00:00Z', '2026-03-09T23:30:00Z', '2026-03-10T00:15:00Z')

        page = morning_page(self, workspace, '2026-03-10T11:00:00+09:00')

        self.assertIn('08:30', page, 'local day and hour')
        self.assertIn('Fictional timezone meeting', page, 'meeting retained')

    def test_the_hour_of_a_message_and_of_the_last_collect_are_shown_in_the_time_zone_of_the_po(self):
        workspace = new_workspace(self)
        set_calendar(workspace, 'Tokyo Standard Time', '2026-03-10T01:00:00Z', '2026-03-10T03:00:00Z', '2026-03-10T04:00:00Z')
        mail_from_a_folder(workspace)
        set_proposal(workspace, {'collected_at': '2026-03-10T00:40:00Z', 'sources_read': [
            {'source': 'notes', 'cutoff': '2026-03-10T00:40:00Z', 'items': 0}, {'source': 'mail', 'cutoff': '2026-03-10T00:40:00Z', 'items': 0}],
            'sources_not_covered': ['tracker'], 'notes_processed': [], 'operations': []})
        applied(self, workspace, '-Today', '2026-03-10')
        write_json(workspace / 'state' / 'morning.json', {'messages': [
            {'source': 'mail', 'from': 'the architect', 'where': 'Hosting options', 'sent': '2026-03-10T01:15:00Z', 'text': 'Which hosting do you prefer?'}]})

        page = morning_page(self, workspace, '2026-03-10T11:00:00+09:00')

        self.assertIn('<b>10:15</b>', page, 'hour of the message in Tokyo')
        self.assertIn('Last settled collection: 2026-03-10T09:40:00+09:00', page, 'hour of the last collect in Tokyo')
        self.assertNotRegex(page, '01:15|00:40', 'an hour in UTC is shown')

    def test_the_cutoff_of_a_source_and_the_time_of_the_last_collect_are_shown_in_the_time_zone_of_the_po_to_the_second(self):
        workspace = new_workspace(self)
        settings = read_json(workspace / 'settings.json')
        settings['timezone'] = 'Tokyo Standard Time'
        write_json(workspace / 'settings.json', settings)
        mail_from_a_folder(workspace)
        set_proposal(workspace, {'collected_at': '2026-03-10T00:40:00.1234567Z', 'sources_read': [
            {'source': 'notes', 'cutoff': '2026-03-10T00:40:00.1234567Z', 'items': 0}, {'source': 'mail', 'cutoff': '2026-03-10T00:35:00.5Z', 'items': 0}],
            'sources_not_covered': ['tracker'], 'notes_processed': [], 'operations': []})
        applied(self, workspace, '-Now', '2026-03-10T09:41:00+09:00')

        stamp = (workspace / 'views' / 'portfolio.md').read_text(encoding='utf-8')
        export = po(workspace, 'export', '2026-03-01', '-Now', '2026-03-10T09:45:00+09:00')

        self.assertRegex(stamp, r'(?i)> Last collect: 2026-03-10T09:40:00\+09:00\.')
        self.assertEqual(0, export.returncode, f'export, {export.stdout}')
        self.assertRegex(export.stdout, r'(?i)- mail \| mode: folder \| covered: yes \| read up to 2026-03-10T09:35:00\+09:00 by the collect of 2026-03-10T09:40:00\+09:00: 0 item\(s\)')
        self.assertNotRegex(stamp + export.stdout, r'T00:4\d|T00:35|:00\.\d', 'a time in UTC or a fraction of a second is shown')

    def test_a_time_zone_with_summer_time_uses_its_summer_offset_and_an_unknown_time_zone_stops_the_run_before_it_writes(self):
        workspace = new_workspace(self)
        set_calendar(workspace, 'GMT Standard Time', '2026-03-30T07:00:00Z', '2026-03-30T10:00:00Z', '2026-03-30T11:00:00Z')
        page = morning_page(self, workspace, '2026-03-30T07:30:00Z')
        self.assertIn('11:00', page, 'hour of the meeting in London summer time')
        self.assertNotIn('10:00', page, 'the hour of the meeting in UTC is shown')

        settings = read_json(workspace / 'settings.json')
        settings['timezone'] = 'A fictional invalid zone'
        write_json(workspace / 'settings.json', settings)
        before = snapshot(workspace)
        run = po(workspace, 'morning', '-Now', '2026-03-30T07:30:00Z')
        self.assertEqual(1, run.returncode, f'invalid zone refused, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)Unknown workspace timezone')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')


if __name__ == '__main__':
    unittest.main()
