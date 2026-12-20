"""The check: what is broken in the register and what has gone stale, in the check report. Ported from
check.tests.ps1."""
from datetime import datetime
import os
import subprocess
import unittest

from helpers import (add_inbox_note, applied, assert_refused, new_workspace, po, read_json, record_operation, set_collect_proposal,
                     set_proposal, snapshot, subject_operation, update_operation, workspace_with_subject, write_file, write_json)
from test_view import committed, register_state, unsaved

MISSING_GATE = r'subject under Now with a missing gate \(architecture review\) and a clearance other than out of frame'
STALE_SUBJECT = '### Subject under Now not updated for more than 7 day(s)'
SOURCE_NOT_READ = '### Source not read for more than 3 day(s)'


def checked_workspace(test, *more):
    """A workspace of Example Bank in order, recorded on 2 March 2026 by a collect that read the notes,
    the only source that is not off: the subject mobile-onboarding under Now and, attached to it, the
    commitment C-2026-001, the decision D-2026-001 and the risk R-2026-001. more adds operations to
    that first proposal: a record attached to mobile-onboarding is attached to the line that creates it."""
    workspace = new_workspace(test)
    for operation in more:
        if operation['fields'].get('subject') == 'mobile-onboarding':
            operation['fields']['subject'] = 'line 1'
    set_proposal(workspace, {
        'collected_at': '2026-03-02T08:30:00+01:00',
        'sources_read': [{'source': 'notes', 'cutoff': '2026-03-02T08:30:00+01:00', 'items': 1}],
        'operations': [
            subject_operation(),
            record_operation('commitment', title='Present the onboarding pilot to the retail steering committee', subject='line 1', owner='the tech lead', due_date='2026-03-20'),
            record_operation('decision', title='Open the pilot to ten branches', subject='line 1', status='taken', decided_by='the sponsor'),
            record_operation('risk', title='The pilot branches are not staffed', subject='line 1'),
            *more]})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


def read_check_report(workspace):
    return (workspace / 'views' / 'check-report.md').read_text(encoding='utf-8')


def listed(report, heading):
    """What a check report lists under a heading, given with its hashes: one line per item, without its
    dash. Nothing when the heading is absent or lists nothing."""
    under, found = False, []
    for line in report.splitlines():
        if line.startswith('#'):
            under = line == heading
        elif under and line.startswith('- '):
            found.append(line[2:])
    return '\n'.join(found)


def headings(report):
    """The headings of a check report, in their order."""
    return '\n'.join(line for line in report.splitlines() if line.startswith('#'))


def save_outside_edit(workspace):
    """Commits what a test changed in the register by hand. It is the only way to a broken register: the
    register tool refuses to write one, and refuses to run on changes left uncommitted."""
    subprocess.run(['git', '-C', str(workspace), 'add', '-A', 'register'], check=True)
    subprocess.run(['git', '-C', str(workspace), 'commit', '-q', '-m', 'Change the register outside the register tool'], check=True)


def edit_json(path, change):
    """Changes a JSON file by hand: change receives its content, and changes it in place."""
    content = read_json(path)
    change(content)
    write_json(path, content)


def edit_record(workspace, file, change):
    """Changes a record by hand, as edit_json does, and commits it."""
    edit_json(workspace / 'register' / file, change)
    save_outside_edit(workspace)


def check(workspace, today='2026-03-03'):
    """Runs the check on a day, and gives what it printed, with its exit code, and the check report it wrote."""
    run = po(workspace, 'check', '-Today', today)
    return run, read_check_report(workspace)


def add_dated_note(workspace, name, date):
    """Drops a note in the inbox, as the PO did on that day."""
    add_inbox_note(workspace, name)
    moment = datetime.fromisoformat(f'{date}T18:00:00').timestamp()
    os.utime(workspace / 'inbox' / name, (moment, moment))


def workspace_with_cleared_subject(test):
    """A workspace whose settings name one gate, and whose register holds the subject mobile-onboarding
    under Now, cleared by the sponsor, and the pending decision D-2026-001."""
    workspace = new_workspace(test)
    edit_json(workspace / 'settings.json', lambda settings: settings.update(gates=['architecture review']))
    set_proposal(workspace, {'operations': [
        subject_operation(clearance='cleared', cleared_by='the sponsor', cleared_on='2026-02-20'),
        record_operation('decision', title='Choose the pilot branches', subject='line 1', needed_from='the sponsor')]})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


class CheckTests(unittest.TestCase):
    def test_check_on_a_register_in_order_writes_the_check_report_under_its_stamp_with_no_error_and_no_warning_and_succeeds(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self)

        run = po(workspace, 'check', '-Now', '2026-03-03T09:15:00+01:00')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        expected = ['# Check report', '', '> Generated: 2026-03-03T09:15:00+01:00.', f'> Register state: {register_state(workspace)}.',
                    '> Last collect: 2026-03-02T08:30:00+01:00.', '> Sources not covered by the last collect: mail, tracker, chat.', '',
                    '## Errors', '', 'No error.', '', '## Warnings', '', 'No warning.', '']
        self.assertEqual('\n'.join(expected), read_check_report(workspace).replace('\r\n', '\n'), 'check report')
        self.assertRegex(run.stdout, r'(?im)^Check: 0 error\(s\), 0 warning\(s\)\. Check report: views\\check-report\.md$', 'output')
        self.assertNotEqual(0xEF, (workspace / 'views' / 'check-report.md').read_bytes()[0], 'the check report opens with a byte order mark')

    def test_a_record_that_cannot_be_read_is_an_error_naming_its_file_and_the_check_ends_with_a_failure_code(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self)
        write_file(workspace / 'register' / 'risks' / 'R-2026-001.json', '{ "id": "R-2026-001", "title": ')
        write_file(workspace / 'register' / 'decisions' / '2026' / 'D-2026-001.json', '"a text, not a record"')
        save_outside_edit(workspace)

        run, report = check(workspace)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('# Check report\n## Errors\n### Unreadable record\n## Warnings', headings(report), 'headings of the check report')
        self.assertEqual('`register/decisions/2026/D-2026-001.json`\n`register/risks/R-2026-001.json`', listed(report, '### Unreadable record'), 'unreadable records')
        self.assertNotRegex(report, '(?i)No error', 'the check report says there is no error')
        self.assertRegex(run.stdout, r'(?im)^Check: 2 error\(s\), 0 warning\(s\)\.', 'output')

    def test_an_unknown_field_a_value_outside_the_allowed_ones_and_a_missing_required_field_are_errors_naming_the_record(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self)
        edit_record(workspace, 'subjects/mobile-onboarding.json', lambda record: record.update(colour='blue'))
        edit_record(workspace, 'commitments/2026/C-2026-001.json', lambda record: record.update(status='late', due_date='end of March'))
        edit_record(workspace, 'decisions/2026/D-2026-001.json', lambda record: (record.update(type='commitment'), record.pop('date_updated')))
        edit_record(workspace, 'risks/R-2026-001.json', lambda record: (record.update(title=''), record['source'].pop('read_on')))

        run, report = check(workspace)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        commitment = 'Present the onboarding pilot to the retail steering committee [C-2026-001]'
        self.assertEqual('\n'.join([f"{commitment} (field 'status' is 'late'; allowed: open, done, dropped, superseded)",
                                    f"{commitment} (field 'due_date' must be an ISO date (yyyy-mm-dd), not 'end of March')",
                                    "Open the pilot to ten branches [D-2026-001] (field 'type' is 'commitment'; allowed: decision)",
                                    "Mobile onboarding [mobile-onboarding] (unknown field 'colour')"]),
                         listed(report, '### Unknown field or value'), 'unknown fields and values')
        self.assertEqual('\n'.join(["Open the pilot to ten branches [D-2026-001] ('date_updated')", "[R-2026-001] ('title')", "[R-2026-001] ('source.read_on')"]),
                         listed(report, '### Missing required field'), 'missing required fields')
        self.assertEqual('# Check report\n## Errors\n### Unknown field or value\n### Missing required field\n## Warnings', headings(report), 'headings of the check report')

    def test_an_identifier_that_differs_from_the_file_name_and_a_reference_to_a_record_the_register_does_not_hold_are_errors(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self)
        edit_record(workspace, 'commitments/2026/C-2026-001.json', lambda record: record.update(id='C-2026-007', subject='branch-kiosks-pilot'))
        edit_record(workspace, 'decisions/2026/D-2026-001.json', lambda record: record.update(supersedes='D-2025-004', superseded_by='D-2026-009'))
        # A subject is the only record another one is attached to.
        edit_record(workspace, 'risks/R-2026-001.json', lambda record: record.update(subject='D-2026-001'))

        run, report = check(workspace)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        commitment = 'Present the onboarding pilot to the retail steering committee [C-2026-001]'
        self.assertEqual("`register/commitments/2026/C-2026-001.json` (id 'C-2026-007')", listed(report, '### Identifier differing from the file name'),
                         'identifiers differing from the file name')
        self.assertEqual('\n'.join([f"{commitment} (subject 'branch-kiosks-pilot')",
                                    "Open the pilot to ten branches [D-2026-001] (supersedes 'D-2025-004')",
                                    "Open the pilot to ten branches [D-2026-001] (superseded_by 'D-2026-009')",
                                    "The pilot branches are not staffed [R-2026-001] (subject 'D-2026-001')"]),
                         listed(report, '### Reference to a missing record'), 'references to a missing record')

    def test_a_cleared_subject_without_a_name_and_a_date_a_subject_under_now_with_a_missing_gate_that_is_not_out_of_frame_and_a_taken_decision_without_its_author_are_errors(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self, subject_operation(title='Card dispute handling'), subject_operation(title='Branch kiosks pilot'),
                                      subject_operation(title='Paper statements', horizon='next'))
        edit_json(workspace / 'settings.json', lambda settings: settings.update(gates=['architecture review', 'security review']))
        missing = [{'name': 'security review', 'state': 'done'}, {'name': 'architecture review', 'state': 'missing'}]
        edit_record(workspace, 'subjects/card-dispute-handling.json', lambda record: record.update(clearance='cleared', cleared_by='the sponsor'))
        edit_record(workspace, 'subjects/mobile-onboarding.json', lambda record: record.update(clearance='pending', gates=missing))
        # Out of frame is what a subject with a missing gate must say, and the rule is about Now only.
        edit_record(workspace, 'subjects/branch-kiosks-pilot.json', lambda record: record.update(clearance='out of frame', gates=missing))
        edit_record(workspace, 'subjects/paper-statements.json', lambda record: record.update(clearance='pending', gates=missing))
        edit_record(workspace, 'decisions/2026/D-2026-001.json', lambda record: record.update(decided_by=None))

        run, report = check(workspace)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('Card dispute handling [card-dispute-handling]', listed(report, '### Cleared subject without a name and a date'),
                         'cleared subjects without a name and a date')
        self.assertEqual('Mobile onboarding [mobile-onboarding] (architecture review)',
                         listed(report, '### Subject under Now with a missing gate and a clearance other than out of frame'), 'subjects with a missing gate')
        self.assertEqual('Open the pilot to ten branches [D-2026-001]', listed(report, '### Taken decision without its author'), 'taken decisions without their author')
        self.assertRegex(run.stdout, r'(?im)^Check: 3 error\(s\), 0 warning\(s\)\.', 'output')

    def test_an_open_commitment_without_owner_or_without_due_date_is_a_warning_under_its_rule_and_the_check_succeeds_with_warnings_only(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self, record_operation('commitment', title='Send the pilot figures to the sponsor', due_date='2026-03-10'),
                                      record_operation('commitment', title='Book the committee room', owner='the PO'),
                                      record_operation('commitment', title='Draft the target journey'))

        run, report = check(workspace)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('# Check report\n## Errors\n## Warnings\n### Open commitment without owner\n### Open commitment without due date', headings(report),
                         'headings of the check report')
        self.assertEqual('Send the pilot figures to the sponsor [C-2026-002] (due: 2026-03-10)\nDraft the target journey [C-2026-004]',
                         listed(report, '### Open commitment without owner'), 'commitments without owner')
        self.assertEqual('Book the committee room [C-2026-003] (owner: the PO)\nDraft the target journey [C-2026-004]',
                         listed(report, '### Open commitment without due date'), 'commitments without due date')
        self.assertRegex(report, r'(?i)No error\.', 'the check report says there is an error')
        self.assertNotRegex(report, '(?i)No warning', 'the check report says there is no warning')
        self.assertRegex(run.stdout, r'(?im)^Check: 0 error\(s\), 4 warning\(s\)\.', 'output')

    def test_a_commitment_past_its_due_date_is_listed_as_overdue_with_its_owner_and_its_due_date_from_the_day_after(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self, record_operation('commitment', title='Send the pilot figures to the sponsor', due_date='2026-03-10'))

        run, report = check(workspace, '2026-03-20')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('Send the pilot figures to the sponsor [C-2026-002] (due: 2026-03-10)', listed(report, '### Overdue commitment'),
                         'overdue commitments on the day the commitment of the tech lead is due')

        run, report = check(workspace, '2026-03-21')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('Present the onboarding pilot to the retail steering committee [C-2026-001] (owner: the tech lead, due: 2026-03-20)\n'
                         'Send the pilot figures to the sponsor [C-2026-002] (due: 2026-03-10)', listed(report, '### Overdue commitment'), 'overdue commitments the day after')

    def test_a_pending_decision_is_a_warning_once_the_date_it_is_needed_by_has_passed_with_the_person_it_is_awaited_from(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self, record_operation('decision', title='Choose the pilot branches', needed_from='the sponsor', needed_by='2026-03-10'),
                                      record_operation('decision', title='Choose the pilot dates', needed_from='the sponsor'))
        rule = '### Pending decision past its date'

        run, report = check(workspace, '2026-03-10')

        self.assertEqual('', listed(report, rule), 'decisions past their date on the day the decision is needed by')

        run, report = check(workspace, '2026-03-11')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('Choose the pilot branches [D-2026-002] (needed from: the sponsor, needed by: 2026-03-10)', listed(report, rule), 'decisions past their date the day after')

    def test_a_subject_under_now_that_was_not_updated_within_the_stale_delay_is_a_warning_until_it_is_updated(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self, subject_operation(title='Paper statements', horizon='next'))

        run, report = check(workspace, '2026-03-09')

        self.assertEqual('', listed(report, STALE_SUBJECT), 'stale subjects seven days after the last update')

        run, report = check(workspace, '2026-03-10')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('Mobile onboarding [mobile-onboarding] (last updated: 2026-03-02)', listed(report, STALE_SUBJECT), 'stale subjects eight days after the last update')

        set_proposal(workspace, {'operations': [update_operation('mobile-onboarding', next_step='Present the target journey to the committee')]})
        applied(self, workspace, '-Today', '2026-03-10')

        run, report = check(workspace, '2026-03-10')

        self.assertEqual('', listed(report, STALE_SUBJECT), 'stale subjects once the subject is updated')

    def test_a_commitment_a_decision_or_a_risk_recorded_or_updated_for_a_subject_counts_as_an_update_of_that_subject_which_is_not_stale_on_that_day(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self, subject_operation(title='Paper statements'))
        paper = 'Paper statements [paper-statements] (last updated: 2026-03-02)'

        run, report = check(workspace, '2026-03-10')

        self.assertEqual(f'Mobile onboarding [mobile-onboarding] (last updated: 2026-03-02)\n{paper}', listed(report, STALE_SUBJECT), 'stale subjects before anything is recorded')

        set_proposal(workspace, {'operations': [record_operation('risk', title='The committee room is not booked')]})
        applied(self, workspace, '-Today', '2026-03-10')

        run, report = check(workspace, '2026-03-10')

        # The other subject, for which nothing was recorded, is still stale.
        self.assertEqual(paper, listed(report, STALE_SUBJECT), 'stale subjects on the day a risk is recorded for one of them')

        run, report = check(workspace, '2026-03-18')

        self.assertEqual(f'Mobile onboarding [mobile-onboarding] (last updated: 2026-03-10)\n{paper}', listed(report, STALE_SUBJECT), 'stale subjects eight days after the risk was recorded')

        set_proposal(workspace, {'operations': [update_operation('C-2026-001', due_date='2026-04-10')]})
        applied(self, workspace, '-Today', '2026-03-18')

        run, report = check(workspace, '2026-03-18')

        self.assertEqual(paper, listed(report, STALE_SUBJECT), 'stale subjects on the day a commitment of one of them is updated')

    def test_records_that_are_done_dropped_closed_or_superseded_raise_no_staleness_warning(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self, record_operation('commitment', title='Send the pilot figures to the sponsor', due_date='2026-03-10'),
                                      record_operation('commitment', title='Book the committee room'),
                                      record_operation('commitment', title='Draft the target journey', due_date='2026-03-10'),
                                      record_operation('decision', title='Choose the pilot branches', needed_from='the sponsor', needed_by='2026-03-10'))
        run, report = check(workspace, '2026-04-30')
        self.assertEqual('# Check report\n## Errors\n## Warnings\n### Open commitment without owner\n### Open commitment without due date\n### Overdue commitment\n'
                         f'### Pending decision past its date\n{STALE_SUBJECT}\n{SOURCE_NOT_READ}', headings(report), 'headings while the records are in play')

        set_proposal(workspace, {'operations': [
            update_operation('C-2026-001', status='done'),
            update_operation('C-2026-002', status='done'),
            update_operation('C-2026-003', status='dropped'),
            record_operation('commitment', title='Draft the target journey with the tech lead', owner='the tech lead', due_date='2026-12-31', supersedes='C-2026-004'),
            record_operation('decision', title='The pilot runs in ten branches', status='taken', decided_by='the sponsor', supersedes='D-2026-002'),
            update_operation('mobile-onboarding', status='closed')]})
        applied(self, workspace, '-Today', '2026-04-30')

        run, report = check(workspace, '2026-05-30')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual(f'# Check report\n## Errors\n## Warnings\n{SOURCE_NOT_READ}', headings(report), 'headings once the records are done, dropped, closed or superseded')

    def test_a_commitment_and_a_decision_still_open_on_a_closed_subject_keep_their_warnings_as_the_export_keeps_listing_them_someone_still_owes_something(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self, record_operation('commitment', title='Book the committee room'),
                                      record_operation('decision', title='Choose the pilot branches', needed_from='the sponsor', needed_by='2026-03-10'))
        set_proposal(workspace, {'operations': [update_operation('mobile-onboarding', status='closed')]})
        applied(self, workspace, '-Today', '2026-03-03')

        run, report = check(workspace, '2026-03-21')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('Present the onboarding pilot to the retail steering committee [C-2026-001] (owner: the tech lead, due: 2026-03-20)',
                         listed(report, '### Overdue commitment'), 'overdue commitments')
        self.assertEqual('Book the committee room [C-2026-002]', listed(report, '### Open commitment without due date'), 'commitments without due date')
        self.assertEqual('Choose the pilot branches [D-2026-002] (needed from: the sponsor, needed by: 2026-03-10)', listed(report, '### Pending decision past its date'),
                         'decisions past their date')
        # The closed subject itself has stopped going stale.
        self.assertNotRegex(report, '(?i)Subject under Now', 'the closed subject is listed as stale')

    def test_a_source_that_is_not_off_and_was_never_read_is_a_warning_and_a_source_set_to_off_raises_none(self):
        """Ported from check.tests.ps1."""
        # The connections of a new workspace read the notes from the inbox and set mail and tracker to off.
        workspace = workspace_with_subject(self)

        run, report = check(workspace)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('notes (never read)', listed(report, SOURCE_NOT_READ), 'sources not read')

    def test_a_source_is_a_warning_when_the_last_collect_that_read_it_is_older_than_the_source_delay_unless_the_source_is_set_to_off(self):
        """Ported from check.tests.ps1."""
        workspace = workspace_with_subject(self)
        connections = workspace / 'connections.json'
        edit_json(connections, lambda content: content.update(mail={'mode': 'folder', 'folder': 'mail-export'}))
        set_collect_proposal(workspace, '2026-03-02T08:30:00+01:00', ['notes', 'mail'])
        applied(self, workspace, '-Today', '2026-03-02')
        set_collect_proposal(workspace, '2026-03-04T08:30:00+01:00', ['mail'], ['notes'])
        applied(self, workspace, '-Today', '2026-03-04')

        run, report = check(workspace, '2026-03-05')

        self.assertEqual('', listed(report, SOURCE_NOT_READ), 'sources not read three days after the notes were read')

        run, report = check(workspace, '2026-03-06')

        self.assertEqual('notes (last read: 2026-03-02T08:30:00+01:00)', listed(report, SOURCE_NOT_READ), 'sources not read four days after the notes were read')

        run, report = check(workspace, '2026-03-08')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('notes (last read: 2026-03-02T08:30:00+01:00)\nmail (last read: 2026-03-04T08:30:00+01:00)', listed(report, SOURCE_NOT_READ),
                         'sources not read four days after the mail was read')

        edit_json(connections, lambda content: content.update(mail={'mode': 'off'}))

        run, report = check(workspace, '2026-03-08')

        self.assertEqual('notes (last read: 2026-03-02T08:30:00+01:00)', listed(report, SOURCE_NOT_READ), 'sources not read once the mail is set to off')

    def test_a_note_left_in_the_inbox_for_longer_than_the_inbox_delay_is_a_warning_and_a_note_already_filed_is_not(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self)
        add_dated_note(workspace, 'steering committee.md', '2026-03-01')
        add_dated_note(workspace, 'call with the tech lead.md', '2026-03-02')
        add_dated_note(workspace, 'done/2026-02/kick-off.md', '2026-02-10')
        rule = '### Inbox note older than 2 day(s)'

        run, report = check(workspace, '2026-03-03')

        self.assertEqual('', listed(report, rule), 'old notes two days after the first note')

        run, report = check(workspace, '2026-03-04')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('steering committee.md (dated 2026-03-01)', listed(report, rule), 'old notes three days after the first note')

        run, report = check(workspace, '2026-03-05')

        self.assertEqual('call with the tech lead.md (dated 2026-03-02)\nsteering committee.md (dated 2026-03-01)', listed(report, rule), 'old notes three days after the second note')

    def test_an_unclassified_item_collected_more_than_a_week_ago_is_a_warning_until_the_po_takes_it_off_the_list(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self)
        for day in ('03', '05'):
            set_proposal(workspace, {'collected_at': f'2026-03-{day}T08:30:00+01:00',
                                     'unclassified': [{'source': f'mail from the tech lead, 2026-03-{day}', 'text': f'Who owns the branch kiosks pilot? (asked on the {day})'}]})
            applied(self, workspace, '-Today', f'2026-03-{day}')
        unclassified = workspace / 'state' / 'unclassified.md'
        with open(unclassified, 'ab') as file:
            file.write(b'- to sort with the sponsor, no date\n')
        rule = '### Unclassified items older than 7 day(s)'
        first, second = (f'2026-03-{day} | mail from the tech lead, 2026-03-{day} | Who owns the branch kiosks pilot? (asked on the {day})' for day in ('03', '05'))

        run, report = check(workspace, '2026-03-10')

        self.assertEqual('', listed(report, rule), 'old unclassified items seven days after the first one')

        run, report = check(workspace, '2026-03-11')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual(first, listed(report, rule), 'old unclassified items eight days after the first one')

        run, report = check(workspace, '2026-03-13')

        self.assertEqual(f'{first}\n{second}', listed(report, rule), 'old unclassified items eight days after the second one')

        lines = unclassified.read_bytes().decode('utf-8').splitlines(keepends=True)
        write_file(unclassified, ''.join(line for line in lines if 'asked on the 03' not in line))

        run, report = check(workspace, '2026-03-13')

        self.assertEqual(second, listed(report, rule), 'old unclassified items once the PO sorted the first one')

    def test_the_three_delays_are_read_from_the_settings_changing_one_changes_the_verdict(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self)
        add_dated_note(workspace, 'steering committee.md', '2026-03-03')
        settings = workspace / 'settings.json'

        def delay(name, days):
            edit_json(settings, lambda content: content['delays_in_days'].update({name: days}))

        # On 5 March the subject was updated and the notes were read three days ago, and the note is two days old.
        run, report = check(workspace, '2026-03-05')

        self.assertEqual('# Check report\n## Errors\n## Warnings', headings(report), 'headings with the default delays')

        delay('subject', 2)
        run, report = check(workspace, '2026-03-05')

        self.assertEqual('# Check report\n## Errors\n## Warnings\n### Subject under Now not updated for more than 2 day(s)', headings(report),
                         'headings with a shorter delay for subjects')

        delay('inbox_note', 1)
        run, report = check(workspace, '2026-03-05')

        self.assertEqual('steering committee.md (dated 2026-03-03)', listed(report, '### Inbox note older than 1 day(s)'), 'old notes with a shorter delay for inbox notes')

        delay('source', 2)
        run, report = check(workspace, '2026-03-05')

        self.assertEqual('notes (last read: 2026-03-02T08:30:00+01:00)', listed(report, '### Source not read for more than 2 day(s)'),
                         'sources not read with a shorter delay for sources')

        delay('subject', 30)
        run, report = check(workspace, '2026-03-05')

        self.assertEqual('# Check report\n## Errors\n## Warnings\n### Inbox note older than 1 day(s)\n### Source not read for more than 2 day(s)', headings(report),
                         'headings with a longer delay for subjects')

    def test_with_errors_and_warnings_the_check_report_lists_the_errors_first_then_the_warnings_each_under_its_rule_and_the_check_fails(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self, record_operation('commitment', title='Draft the target journey'))
        edit_record(workspace, 'decisions/2026/D-2026-001.json', lambda record: record.update(decided_by=None))
        edit_record(workspace, 'commitments/2026/C-2026-001.json', lambda record: record.update(status='late'))

        run, report = check(workspace, '2026-03-21')

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('# Check report\n## Errors\n### Unknown field or value\n### Taken decision without its author\n'
                         '## Warnings\n### Open commitment without owner\n### Open commitment without due date\n'
                         f'{STALE_SUBJECT}\n{SOURCE_NOT_READ}', headings(report), 'headings of the check report')
        # A record that is not valid is an error, and raises no warning on top: the commitment whose
        # status is unknown is not listed as overdue.
        self.assertNotRegex(report, '(?i)No error|No warning|Overdue', 'the check report says too much')
        self.assertRegex(run.stdout, r'(?im)^Check: 2 error\(s\), 4 warning\(s\)\.', 'output')

    def test_the_check_report_is_written_in_the_default_language_of_the_settings_and_what_the_records_say_stays_as_it_is(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self, record_operation('commitment', title='Send the pilot figures to the sponsor', owner='the PO', due_date='2026-03-10'))
        edit_json(workspace / 'settings.json', lambda settings: settings['languages'].update(default='fr'))
        edit_record(workspace, 'decisions/2026/D-2026-001.json', lambda record: record.update(decided_by=None))

        run, report = check(workspace, '2026-03-11')

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(report, r'(?i)^# Rapport de contrôle\r?\n\r?\n> Génération : 2026-03-11T', 'title and stamp')
        self.assertEqual('Open the pilot to ten branches [D-2026-001]', listed(report, '### Décision prise sans son auteur'), 'taken decisions without their author')
        self.assertEqual('Send the pilot figures to the sponsor [C-2026-002] (responsable : the PO, échéance : 2026-03-10)', listed(report, '### Engagement en retard'),
                         'overdue commitments')
        self.assertEqual('notes (dernière lecture : 2026-03-02T08:30:00+01:00)', listed(report, '### Source non lue depuis plus de 3 jour(s)'), 'sources not read')
        self.assertEqual('# Rapport de contrôle\n## Erreurs\n### Décision prise sans son auteur\n## Avertissements\n### Engagement en retard\n'
                         '### Sujet sous Maintenant sans mise à jour depuis plus de 7 jour(s)\n### Source non lue depuis plus de 3 jour(s)', headings(report),
                         'headings of the check report')

    def test_check_refuses_to_run_when_a_record_was_changed_outside_the_register_tool_and_writes_nothing(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self)
        record = workspace / 'register' / 'subjects' / 'mobile-onboarding.json'
        write_file(record, record.read_text(encoding='utf-8').replace('"now"', '"later"'))
        write_file(workspace / 'register' / 'risks' / 'R-2026-002.json', '{}')
        before = snapshot(workspace)

        run = po(workspace, 'check', '-Today', '2026-03-03')

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)The register differs from its last commit', 'output')
        self.assertRegex(run.stdout, r'(?im)^- modified: register/subjects/mobile-onboarding\.json$', 'record modified')
        self.assertRegex(run.stdout, r'(?im)^- added: register/risks/R-2026-002\.json$', 'record added')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_apply_runs_the_check_on_the_register_it_leaves_and_prints_its_summary_a_warning_does_not_undo_the_apply_and_the_check_report_goes_in_its_commit(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self)
        set_proposal(workspace, {'operations': [record_operation('commitment', title='Draft the target journey')]})

        run = po(workspace, 'apply', '-Now', '2026-03-03T09:15:00+01:00')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?im)^Check: 0 error\(s\), 2 warning\(s\)\. Check report: views\\check-report\.md$', 'output')
        self.assertTrue((workspace / 'register' / 'commitments' / '2026' / 'C-2026-002.json').is_file(), 'the commitment was not recorded')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending')
        report = read_check_report(workspace)
        self.assertEqual('Draft the target journey [C-2026-002]', listed(report, '### Open commitment without owner'), 'commitments without owner')
        self.assertEqual('Draft the target journey [C-2026-002]', listed(report, '### Open commitment without due date'), 'commitments without due date')
        self.assertRegex(report, rf'(?i)^# Check report\r?\n\r?\n> Generated: 2026-03-03T09:15:00\+01:00\.\r?\n> Register state: {register_state(workspace)}\.\r?\n',
                         'stamp of the check report')
        files = committed(workspace)
        self.assertIn('register/commitments/2026/C-2026-002.json', files, 'the last commit lacks the record')
        self.assertIn('views/check-report.md', files, 'the last commit lacks the check report')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_apply_on_a_register_that_already_holds_an_error_applies_the_proposal_and_its_summary_counts_the_error(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self)
        edit_record(workspace, 'decisions/2026/D-2026-001.json', lambda record: record.update(decided_by=None))
        set_proposal(workspace, {'operations': [record_operation('risk', title='The committee room is not booked')]})

        run = po(workspace, 'apply', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?im)^Check: 1 error\(s\), 0 warning\(s\)\.', 'output')
        self.assertTrue((workspace / 'register' / 'risks' / 'R-2026-002.json').is_file(), 'the risk was not recorded')
        self.assertEqual('Open the pilot to ten branches [D-2026-001]', listed(read_check_report(workspace), '### Taken decision without its author'),
                         'taken decisions without their author')

    def test_a_proposal_that_would_leave_a_subject_under_now_with_a_missing_gate_still_marked_cleared_is_refused_before_any_write_with_the_rule_named(self):
        """Ported from check.tests.ps1."""
        workspace = workspace_with_cleared_subject(self)
        missing = [{'name': 'architecture review', 'state': 'missing'}]
        set_proposal(workspace, {'operations': [
            update_operation('mobile-onboarding', gates=missing),
            subject_operation(title='Branch kiosks pilot', clearance='pending', gates=missing),
            # Under Next, or out of frame, a missing gate breaks no rule.
            subject_operation(title='Paper statements', horizon='next', gates=missing),
            subject_operation(title='Card dispute handling', clearance='out of frame', gates=missing)]})

        assert_refused(self, workspace, f"(?i)Line 1: {MISSING_GATE}: its clearance is 'cleared'", f"(?i)Line 2: {MISSING_GATE}: its clearance is 'pending'")

        set_proposal(workspace, {'operations': [update_operation('mobile-onboarding', gates=missing, clearance='out of frame')]})
        run = po(workspace, 'apply', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code of the update that also sets the subject out of frame, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?im)^Check: 0 error\(s\)', 'summary of the check')

    def test_a_proposal_that_would_leave_a_taken_decision_without_its_author_or_a_cleared_subject_without_a_name_and_a_date_is_refused_before_any_write(self):
        """Ported from check.tests.ps1."""
        workspace = workspace_with_cleared_subject(self)
        set_proposal(workspace, {'operations': [
            record_operation('decision', title='Open the pilot to ten branches', status='taken'),
            update_operation('D-2026-001', status='taken'),
            subject_operation(title='Branch kiosks pilot', clearance='cleared', cleared_by='the sponsor'),
            update_operation('mobile-onboarding', cleared_on=None)]})

        assert_refused(self, workspace,
                       "(?i)Line 1: taken decision without its author: a taken decision gives 'decided_by'",
                       '(?i)Line 2: taken decision without its author',
                       "(?i)Line 3: cleared subject without a name and a date: a cleared subject gives 'cleared_by' and 'cleared_on'",
                       '(?i)Line 4: cleared subject without a name and a date')

        set_proposal(workspace, {'operations': [update_operation('D-2026-001', status='taken', decided_by='the sponsor')]})
        run = po(workspace, 'apply', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code of the update that names the author, with output: {run.stdout}')

    def test_what_the_lines_of_a_proposal_leave_together_is_what_counts_and_a_selection_that_would_break_a_rule_on_its_own_is_refused(self):
        """Ported from check.tests.ps1."""
        workspace = workspace_with_cleared_subject(self)
        set_proposal(workspace, {'operations': [
            update_operation('mobile-onboarding', gates=[{'name': 'architecture review', 'state': 'missing'}]),
            update_operation('mobile-onboarding', clearance='out of frame')]})
        before = snapshot(workspace)

        preview = po(workspace, 'preview')

        self.assertEqual(0, preview.returncode, f'exit code of preview, with output: {preview.stdout}')

        run = po(workspace, 'apply', '1')

        self.assertEqual(1, run.returncode, f'exit code of the selection, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?im)^Selection refused\. Nothing was written\.$', 'output of the selection')
        self.assertRegex(run.stdout, f"(?im)^- Line 1: {MISSING_GATE}: its clearance is 'cleared'\\.$", 'reason of the selection')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace after the selection')

        applied(self, workspace, '-Today', '2026-03-03')

        self.assertEqual('out of frame', read_json(workspace / 'register' / 'subjects' / 'mobile-onboarding.json')['clearance'], 'clearance recorded')

    def test_a_register_whose_records_were_corrected_superseded_and_closed_by_the_register_tool_is_in_order(self):
        """Ported from check.tests.ps1."""
        workspace = checked_workspace(self)
        set_proposal(workspace, {'operations': [
            update_operation('C-2026-001', owner='the PO'),
            update_operation('mobile-onboarding', links=['https://example.com/pilot'], next_date_confirmed=True),
            record_operation('decision', title='Open the pilot to twenty branches', status='taken', decided_by='the sponsor', supersedes='D-2026-001'),
            update_operation('R-2026-001', status='closed')]})
        applied(self, workspace, '-Today', '2026-03-03')

        run, report = check(workspace)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(report, r'(?i)## Errors\r?\n\r?\nNo error\.', 'errors')


if __name__ == '__main__':
    unittest.main()
