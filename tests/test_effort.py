"""Effort and learning: a commitment of the PO carries its estimated effort, its kind of task, when it
was started and its real effort, and the register tool learns, per kind of task, how far the real
effort strays from the estimate. The learning concerns the PO's own tasks only. Ported from
effort.tests.ps1."""
import html
import re
import unittest

from helpers import (applied, assert_refused, new_workspace, po, read_json, record_operation, set_proposal, subject_operation,
                     update_operation)
from test_subject import set_settings

STEERING_PACK = dict(estimated_effort=2, task_kind='steering pack', estimate_reason='a steering pack takes two days')
SEEN = '2026-03-02T07:12:00+01:00'


def workspace_with_kinds(test):
    """A workspace whose settings list the kinds of task steering pack and intake review, and whose
    register holds the subject mobile-onboarding."""
    workspace = new_workspace(test)
    set_settings(workspace, task_kinds=['steering pack', 'intake review'])
    set_proposal(workspace, {'operations': [subject_operation()]})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


def commitment(workspace, number):
    return read_json(workspace / 'register' / 'commitments' / '2026' / f'C-2026-{number:03}.json')


def estimate_operation(record, fields=STEERING_PACK):
    """The estimate the agent proposes for a commitment of the PO: an interpreted update."""
    return {**update_operation(record, **fields), 'interpreted': True}


def workspace_with_past_efforts(test):
    """A workspace with the kinds steering pack and intake review, seen on Monday 2 March 2026:
      C-2026-001..003  steering packs the PO did: estimated 2, 1 and 2 days, really 3, 1.5 and 2.5:
                       7 days for 5 estimated, a ratio of 1.4
      C-2026-004       a steering pack done, its real effort unknown: not learned from
      C-2026-005       a steering pack dropped, estimated 1, really 10: not learned from
      C-2026-006       open, a steering pack estimated 2 days, started on 27 Feb on a sign
      C-2026-007       open, an intake review estimated 1 day: no past intake review
      C-2026-008       open, estimated half a day, no kind of task
      C-2026-009       open, no estimate"""
    workspace = workspace_with_kinds(test)

    def owed(**fields):
        return record_operation('commitment', **{'owner': 'the PO', 'task_kind': 'steering pack', **fields})

    set_proposal(workspace, {'operations': [
        owed(title='January steering pack', status='done', estimated_effort=2, real_effort=3),
        owed(title='February steering pack', status='done', estimated_effort=1, real_effort=1.5),
        owed(title='Pilot steering pack', status='done', estimated_effort=2, real_effort=2.5),
        owed(title='Budget steering pack', status='done', estimated_effort=3),
        owed(title='Dropped steering pack', status='dropped', estimated_effort=1, real_effort=10),
        owed(title='March steering pack', estimated_effort=2, due_date='2026-03-13', started_on='2026-02-27', started_sign='ticket ONB-12 moved to in progress'),
        owed(title='Review the kiosk intake', estimated_effort=1, task_kind='intake review', due_date='2026-03-04'),
        owed(title='Answer the branch network', estimated_effort=0.5, task_kind=None, due_date='2026-03-05'),
        owed(title='Book the committee room', task_kind=None, due_date='2026-03-06')]})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


def morning_row(page, record):
    """The line of the day page that names a record, from its opening tag to its closing one."""
    found = re.search(f'(?s)<li class="row[^"]*">(?:(?!</li>).)*&middot; <span class="ref-id">{record}</span>.*?</li>', page)
    return found[0] if found else ''


class EffortTests(unittest.TestCase):
    def test_a_commitment_of_the_po_records_an_estimated_effort_in_days_a_kind_of_task_listed_in_the_settings_the_reason_of_the_estimate_when_it_was_started_with_the_sign_seen_and_its_real_effort_all_optional(self):
        """Ported from effort.tests.ps1."""
        workspace = workspace_with_kinds(self)
        set_proposal(workspace, {'operations': [
            record_operation('commitment', title='Build the steering pack', owner='the PO', estimated_effort=1.5, task_kind='steering pack',
                             estimate_reason='a steering pack takes a day and a half', started_on='2026-03-01',
                             started_sign='ticket ONB-12 moved to in progress', real_effort=2),
            record_operation('commitment', title='Review the intake', owner='the PO')]})

        applied(self, workspace, '-Today', '2026-03-02')

        record = commitment(workspace, 1)
        self.assertEqual(1.5, record['estimated_effort'], 'estimated effort')
        self.assertEqual('steering pack', record['task_kind'], 'kind of task')
        self.assertEqual('a steering pack takes a day and a half', record['estimate_reason'], 'reason of the estimate')
        self.assertEqual('2026-03-01', record['started_on'], 'started on')
        self.assertEqual('ticket ONB-12 moved to in progress', record['started_sign'], 'sign of the start')
        self.assertEqual(2, record['real_effort'], 'real effort')

    def test_the_estimate_of_a_commitment_that_the_same_proposal_creates_is_an_interpreted_update_naming_its_line_apply_plain_records_the_commitment_and_the_estimate_waits_under_its_identifier(self):
        """Ported from effort.tests.ps1."""
        workspace = workspace_with_kinds(self)
        set_proposal(workspace, {'operations': [record_operation('commitment', title='Build the steering pack', owner='the PO', due_date='2026-03-20'),
                                                estimate_operation('line 1')]})

        preview = po(workspace, 'preview')
        self.assertEqual(0, preview.returncode, f'exit code of preview, with output: {preview.stdout}')
        self.assertRegex(preview.stdout, r'(?i)\| 2 \| update +\| commitment \| Build the steering pack .*\| yes +\| record: line 1; .*estimated_effort: \(none\) -> 2',
                         'the estimate in the preview')

        applied(self, workspace, 'plain', '-Today', '2026-03-02')

        self.assertIsNone(commitment(workspace, 1).get('estimated_effort'), 'estimate recorded without the PO')
        pending = read_json(workspace / 'state' / 'proposal.json')['operations']
        self.assertEqual(1, len(pending), 'lines still pending')
        self.assertEqual('C-2026-001', pending[0]['id'], 'record the pending estimate names')

        applied(self, workspace, '-Today', '2026-03-02')
        record = commitment(workspace, 1)
        self.assertEqual(2, record['estimated_effort'], 'estimate recorded once the PO said yes')
        self.assertEqual(1, len([change for change in record['history'] if change['field'] == 'estimated_effort' and change['new'] == 2]),
                         'the history does not hold the estimate')

    def test_a_commitment_and_its_estimate_applied_together_are_one_record_an_update_cannot_name_a_later_line_a_line_that_creates_nothing_or_a_line_the_selection_drops(self):
        """Ported from effort.tests.ps1."""
        workspace = workspace_with_kinds(self)
        set_proposal(workspace, {'operations': [record_operation('commitment', title='Build the steering pack', owner='the PO'), estimate_operation('line 1')]})
        run = po(workspace, 'apply', '2', '-Today', '2026-03-02')
        self.assertEqual(1, run.returncode, f'exit code of apply 2, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)Line 2 updates the record that line 1 creates, and the selection drops line 1', 'reason of the refused selection')

        applied(self, workspace, '-Today', '2026-03-02')
        self.assertEqual(2, commitment(workspace, 1)['estimated_effort'], 'estimate')
        self.assertEqual(1, len(list((workspace / 'register' / 'commitments').rglob('*.json'))), 'commitments recorded')

        set_proposal(workspace, {'operations': [estimate_operation('line 2'), record_operation('commitment', owner='the PO'),
                                                update_operation('C-2026-001', due_date='2026-03-27'), estimate_operation('line 3')]})
        assert_refused(self, workspace,
                       "Line 1: record 'line 2' does not exist in the register nor earlier in this proposal",
                       "Line 4: record 'line 3' does not exist in the register nor earlier in this proposal")

    def test_export_states_the_effort_of_each_open_commitment_of_the_po_the_estimate_adjusted_by_the_ratio_of_real_to_estimated_effort_over_the_done_commitments_of_its_kind_or_unadjusted_and_saying_why(self):
        """Ported from effort.tests.ps1."""
        workspace = workspace_with_past_efforts(self)

        run = po(workspace, 'export', '2026-03-02', '-Today', '2026-03-02')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')

        def line(record):
            """The lines of the export that name the record, the one among the changes left out."""
            return '\n'.join(text for text in run.stdout.split('\n') if f'[{record}]' in text and 'recorded 2026' not in text)

        self.assertRegex(line('C-2026-006'), r'\| effort: est\. 2 d, adjusted x1\.4 from past steering pack: 2\.8 d \| started: 2026-02-27, ticket ONB-12 moved to in progress$', 'a steering pack')
        self.assertRegex(line('C-2026-007'), r'\| effort: est\. 1 d, not adjusted: no past intake review$', 'an intake review')
        self.assertRegex(line('C-2026-008'), r'\| effort: est\. 0\.5 d, not adjusted: no kind of task$', 'a task without a kind')
        self.assertIn('Book the committee room', line('C-2026-009'), 'the commitment without an estimate')
        self.assertNotIn('effort', line('C-2026-009').casefold(), 'a commitment without an estimate states an effort')
        # Only an open commitment has an estimate to adjust.
        self.assertRegex(run.stdout, r'\[C-2026-001\] .*\| estimated effort: 2 d \| real effort: 3 d \| recorded 2026-03-02', 'a done commitment, among the changes')

    def test_the_morning_page_states_under_what_you_owe_the_effort_of_each_line_with_the_ratio_it_was_adjusted_by_in_the_language_of_the_page(self):
        """Ported from effort.tests.ps1."""
        workspace = workspace_with_past_efforts(self)
        page = workspace / 'views' / 'morning.html'

        run = po(workspace, 'morning', '-Now', SEEN)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        english = page.read_text(encoding='utf-8')
        self.assertIn('<span class="t">March steering pack</span> <span class="who">est. 2 d, adjusted x1.4 from past steering pack: 2.8 d</span></span>',
                      morning_row(english, 'C-2026-006'), 'a steering pack')
        self.assertIn('<span class="who">est. 1 d, not adjusted: no past intake review</span>', morning_row(english, 'C-2026-007'), 'an intake review')
        self.assertIn('Book the committee room', morning_row(english, 'C-2026-009'), 'the line without an estimate')
        self.assertNotIn('class="who"', morning_row(english, 'C-2026-009'), 'a line without an estimate states an effort')

        po(workspace, 'morning', 'fr', '-Now', SEEN)
        french = page.read_text(encoding='utf-8')
        self.assertIn('<span class="who">estim. 2 j, ajustée x1,4 d\'après les tâches passées « steering pack » : 2,8 j</span>',
                      html.unescape(morning_row(french, 'C-2026-006')), 'a steering pack, in French')

    def test_an_effort_or_a_start_is_recorded_on_the_commitments_the_po_owns_only_never_on_what_another_person_owes(self):
        """Ported from effort.tests.ps1."""
        workspace = workspace_with_kinds(self)
        set_proposal(workspace, {'operations': [record_operation('commitment', owner='the PO', due_date='2026-03-20'),
                                                record_operation('commitment', owner='the tech lead', estimated_effort=2),
                                                record_operation('commitment', real_effort=1),
                                                record_operation('commitment', owner='the architect', started_on='2026-03-01')]})

        assert_refused(self, workspace,
                       r"Line 2: effort or start recorded on a commitment the PO does not own \(owner: the tech lead\): the register holds the PO's own effort only",
                       r"Line 3: effort or start recorded on a commitment the PO does not own \(owner: none\)",
                       r"Line 4: effort or start recorded on a commitment the PO does not own \(owner: the architect\)")

    def test_a_kind_of_task_not_listed_in_the_settings_or_an_effort_that_is_not_a_number_of_days_above_zero_is_refused(self):
        """Ported from effort.tests.ps1."""
        workspace = workspace_with_kinds(self)
        set_proposal(workspace, {'operations': [record_operation('commitment', owner='the PO', task_kind='ticket refinement'),
                                                record_operation('commitment', owner='the PO', estimated_effort=0),
                                                record_operation('commitment', owner='the PO', real_effort='two days')]})

        assert_refused(self, workspace,
                       "Line 1: field 'task_kind' is 'ticket refinement'; settings.json lists under 'task_kinds': steering pack, intake review",
                       "Line 2: field 'estimated_effort' must be a number of days above zero",
                       "Line 3: field 'real_effort' must be a number of days above zero")


if __name__ == '__main__':
    unittest.main()
