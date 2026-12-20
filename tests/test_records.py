"""Commitments, decisions and risks are recorded against a subject. Ported from records.tests.ps1."""
import subprocess
import unittest

from helpers import (applied, assert_refused, new_workspace, po, read_json, record_operation, set_proposal, snapshot,
                     subject_operation, update_operation, workspace_with_subject, write_json)
from test_view import committed, unsaved

COMMON = ['id', 'type', 'title', 'status', 'date_recorded', 'date_updated', 'evidence_level', 'source', 'objectives',
          'notes', 'supersedes', 'superseded_by', 'history', 'subject', 'date_of_fact']


def record_files(workspace):
    """The record files of the register, as paths from the workspace, in their order."""
    return sorted(path.relative_to(workspace).as_posix() for path in (workspace / 'register').rglob('*.json'))


def record(workspace, path):
    return read_json(workspace / 'register' / path)


class RecordsTests(unittest.TestCase):
    def test_apply_writes_a_commitment_as_one_record_filed_under_its_year_whose_identifier_is_the_year_and_a_number_and_equals_the_file_name(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [record_operation('commitment')]})

        run = po(workspace, 'apply', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        files = list((workspace / 'register' / 'commitments').rglob('*.json'))
        self.assertEqual([workspace / 'register' / 'commitments' / '2026' / 'C-2026-001.json'], files, 'commitments written')
        written = read_json(files[0])
        self.assertEqual('C-2026-001', written['id'], 'identifier')
        self.assertEqual('commitment', written['type'], 'type')
        self.assertEqual('mobile-onboarding', written['subject'], 'subject')
        self.assertIn('register/commitments/2026/C-2026-001.json', committed(workspace), 'the last commit')

    def test_a_commitment_carries_the_common_fields_its_subject_the_date_of_the_fact_its_owner_whom_it_is_owed_to_its_due_date_the_pos_effort_fields_and_whether_it_is_optional(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [record_operation(
            'commitment', title='Send the onboarding figures', owner='the tech lead', owed_to='the sponsor', due_date='2026-03-20',
            notes='Asked for in the steering committee.')]})

        applied(self, workspace, '-Today', '2026-03-03')

        written = record(workspace, 'commitments/2026/C-2026-001.json')
        expected = COMMON + ['owner', 'owed_to', 'due_date', 'estimated_effort', 'task_kind', 'estimate_reason', 'started_on',
                             'started_sign', 'real_effort', 'optional']
        self.assertEqual(sorted(expected), sorted(written), 'fields of the record')
        self.assertEqual('Send the onboarding figures', written['title'], 'title')
        self.assertEqual('open', written['status'], 'status')
        self.assertEqual('2026-03-03', written['date_recorded'], 'date recorded')
        self.assertEqual('2026-03-02', written['date_of_fact'], 'date of the fact')
        self.assertEqual('fact', written['evidence_level'], 'evidence level')
        self.assertEqual({'where': 'inbox/steering-notes.md', 'read_on': '2026-03-03'}, written['source'], 'source')
        self.assertEqual('the tech lead', written['owner'], 'owner')
        self.assertEqual('the sponsor', written['owed_to'], 'owed to')
        self.assertEqual('2026-03-20', written['due_date'], 'due date')
        self.assertEqual('Asked for in the steering committee.', written['notes'], 'notes')

    def test_a_commitment_without_an_owner_or_without_a_due_date_is_recorded_all_the_same(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [record_operation('commitment', due_date='2026-03-20'),
                                                record_operation('commitment', owner='the tech lead'),
                                                record_operation('commitment')]})

        applied(self, workspace, '-Today', '2026-03-03')

        written = [record(workspace, f'commitments/2026/{name}.json') for name in ('C-2026-001', 'C-2026-002', 'C-2026-003')]
        self.assertEqual([(None, '2026-03-20'), ('the tech lead', None), (None, None)],
                         [(one.get('owner'), one.get('due_date')) for one in written], 'owner and due date of each commitment')

    def test_a_decision_is_filed_under_its_year_and_a_risk_in_the_risks_folder_each_with_its_own_fields_and_numbering(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [
            record_operation('decision', status='taken', decided_by='the retail steering committee'),
            record_operation('decision', status='pending', needed_from='the sponsor', needed_by='2026-03-27'),
            record_operation('risk', severity='urgent', owner='the PO'),
            record_operation('commitment')]})

        applied(self, workspace, '-Today', '2026-03-03')

        self.assertEqual(['register/commitments/2026/C-2026-001.json', 'register/decisions/2026/D-2026-001.json',
                          'register/decisions/2026/D-2026-002.json', 'register/risks/R-2026-001.json',
                          'register/subjects/mobile-onboarding.json'], record_files(workspace), 'record files')
        taken = record(workspace, 'decisions/2026/D-2026-001.json')
        self.assertEqual(sorted(COMMON + ['decided_by', 'needed_from', 'needed_by']), sorted(taken), 'fields of a decision')
        self.assertEqual(('D-2026-001', 'decision', 'taken', 'the retail steering committee'),
                         (taken['id'], taken['type'], taken['status'], taken['decided_by']), 'the decision taken')
        pending = record(workspace, 'decisions/2026/D-2026-002.json')
        self.assertEqual(('pending', 'the sponsor', '2026-03-27'), (pending['status'], pending['needed_from'], pending['needed_by']),
                         'the decision awaited')

        risk = record(workspace, 'risks/R-2026-001.json')
        self.assertEqual(sorted(COMMON + ['severity', 'owner']), sorted(risk), 'fields of a risk')
        self.assertEqual(('R-2026-001', 'risk', 'open', 'urgent', 'the PO', 'mobile-onboarding', '2026-03-02'),
                         (risk['id'], risk['type'], risk['status'], risk['severity'], risk['owner'], risk['subject'], risk['date_of_fact']),
                         'the risk')

    def test_each_type_accepts_its_own_statuses_only_a_decision_must_give_its_status_and_a_risk_its_severity(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [
            *(record_operation('commitment', status=status) for status in ('open', 'done', 'dropped')),
            # A taken decision names its author: the check makes it an error otherwise.
            *(record_operation('decision', status=status, decided_by='the sponsor') for status in ('taken', 'pending')),
            *(record_operation('risk', status=status) for status in ('open', 'closed')),
            *(record_operation('risk', severity=severity) for severity in ('urgent', 'watch'))]})
        run = po(workspace, 'preview')
        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')

        set_proposal(workspace, {'operations': [
            record_operation('commitment', status='closed'), record_operation('decision', status='open'),
            record_operation('decision', status=None), record_operation('risk', status='done'),
            record_operation('risk', severity='high'), record_operation('risk', severity=None)]})
        assert_refused(self, workspace,
                       "Line 1: field 'status' is 'closed'; allowed: open, done, dropped, superseded",
                       "Line 2: field 'status' is 'open'; allowed: taken, pending, superseded",
                       "Line 3: missing required field 'status'",
                       "Line 4: field 'status' is 'done'; allowed: open, closed, superseded",
                       "Line 5: field 'severity' is 'high'; allowed: urgent, watch",
                       "Line 6: missing required field 'severity'")

    def test_an_owner_is_one_person_an_owner_that_names_two_people_as_alternatives_is_refused_in_a_created_record_or_in_an_update(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [record_operation('commitment', owner='the head of cards and payments'),
                                                record_operation('risk', owner='the tech lead')]})
        run = po(workspace, 'preview')
        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')

        set_proposal(workspace, {'operations': [
            record_operation('commitment', owner='the tech lead or the architect'),
            record_operation('risk', owner="le tech lead ou l'architecte"),
            update_operation('mobile-onboarding', next_step='Write the security file'),
            update_operation('line 1', owner='The architect OR the tech lead')]})
        assert_refused(self, workspace,
                       "Line 1: field 'owner' is 'the tech lead or the architect': an owner is one person the source names; "
                       "when it names none, leave the owner out and keep an open question",
                       "Line 2: field 'owner' is 'le tech lead ou l'architecte': an owner is one person",
                       "Line 4: field 'owner' is 'The architect OR the tech lead': an owner is one person")

    def test_a_blank_text_is_refused_where_only_listed_values_are_allowed_in_a_created_record_or_in_an_update(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [
            record_operation('commitment', status=''), record_operation('risk', status=' '),
            update_operation('mobile-onboarding', status=''), update_operation('mobile-onboarding', clearance=''),
            # A text that any value fits may be emptied: a next step that no longer holds.
            update_operation('mobile-onboarding', next_step='', horizon='next')]})

        assert_refused(self, workspace,
                       "Line 1: field 'status' is ''; allowed: open, done, dropped, superseded",
                       "Line 2: field 'status' is ' '; allowed: open, closed, superseded",
                       "Line 3: field 'status' is ''; allowed: active, closed",
                       "Line 4: field 'clearance' is ''; allowed: cleared, pending, out of frame, none")

    def test_a_subject_and_a_commitment_whose_texts_hold_a_ticket_reference_in_square_brackets_are_previewed_and_applied_as_they_are_written(self):
        """Ported from records.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [
            subject_operation(title='Card dispute form [REQ#4521]'),
            record_operation('commitment', title='Review the wording [REQ#4522] of the form', subject='line 1', notes='Asked again in [REQ#4530].',
                             source={'where': 'mail from the tech lead, "[EXT] Card dispute form"', 'read_on': '2026-03-03'})]})

        preview = po(workspace, 'preview')

        self.assertEqual(0, preview.returncode, f'exit code of preview, with output: {preview.stdout}')
        self.assertRegex(preview.stdout, r'(?i)\| Card dispute form \[REQ#4521\] +\|', 'title of the subject in the preview')
        self.assertRegex(preview.stdout, r'(?i)\| Review the wording \[REQ#4522\] of the form +\|', 'title of the commitment in the preview')

        applied(self, workspace, '-Today', '2026-03-03')

        self.assertEqual('Card dispute form [REQ#4521]', record(workspace, 'subjects/card-dispute-form-req-4521.json')['title'],
                         'title of the subject recorded')
        commitment = record(workspace, 'commitments/2026/C-2026-001.json')
        self.assertEqual('Review the wording [REQ#4522] of the form', commitment['title'], 'title of the commitment recorded')
        self.assertEqual('Asked again in [REQ#4530].', commitment['notes'], 'notes of the commitment recorded')
        self.assertEqual('mail from the tech lead, "[EXT] Card dispute form"', commitment['source']['where'], 'source of the commitment recorded')

    def test_a_record_that_does_not_state_its_evidence_level_its_source_when_the_source_was_read_or_the_date_of_the_fact_is_refused(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [
            record_operation('commitment', evidence_level=None), record_operation('decision', evidence_level='certain'),
            record_operation('risk', source=None), record_operation('commitment', source={'where': 'inbox/steering-notes.md'}),
            record_operation('decision', source={'read_on': '2026-03-03'}), record_operation('risk', date_of_fact=None),
            record_operation('commitment', date_of_fact='last Monday')]})

        assert_refused(self, workspace,
                       "Line 1: missing required field 'evidence_level'",
                       "Line 2: field 'evidence_level' is 'certain'; allowed: fact, reported, hypothesis",
                       "Line 3: missing required field 'source'",
                       "Line 4: missing required field 'source.read_on'",
                       "Line 5: missing required field 'source.where'",
                       "Line 6: missing required field 'date_of_fact'",
                       r"Line 7: field 'date_of_fact' must be an ISO date \(yyyy-mm-dd\), not 'last Monday'")

    def test_a_record_whose_subject_is_neither_in_the_register_nor_created_earlier_in_the_proposal_makes_the_whole_proposal_refused(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [
            record_operation('commitment'), record_operation('commitment', subject='branch-network'),
            record_operation('decision', subject='line 5'), record_operation('risk', subject='line 1'),
            subject_operation(title='Branch network'), record_operation('risk', subject='line 6'),
            record_operation('commitment', subject='Mobile-Onboarding'), record_operation('commitment', subject='..\\..\\settings'),
            record_operation('decision', subject=None), record_operation('risk', subject=5),
            subject_operation(subject='branch-network')]})

        assert_refused(self, workspace,
                       "Line 2: subject 'branch-network' exists neither in the register nor earlier in this proposal",
                       "Line 3: subject 'line 5' exists neither in the register nor earlier in this proposal",
                       "Line 4: subject 'line 1' exists neither in the register nor earlier in this proposal",
                       "Line 6: subject 'line 6' exists neither in the register nor earlier in this proposal",
                       "Line 7: subject 'Mobile-Onboarding' exists neither in the register nor earlier in this proposal",
                       r"Line 8: subject '\.\.\\\.\.\\settings' exists neither in the register nor earlier in this proposal",
                       "Line 9: missing required field 'subject'",
                       "Line 10: field 'subject' must be text, not '5'",
                       "Line 11: unknown field 'subject'")

    def test_a_record_named_after_an_earlier_line_is_attached_to_the_subject_that_line_creates_whatever_identifier_it_receives(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [
            subject_operation(), subject_operation(title='Branch appointment booking'),
            record_operation('commitment', subject='line 1'), record_operation('decision', subject='line 2'),
            record_operation('risk', subject='mobile-onboarding')]})

        applied(self, workspace, '-Today', '2026-03-03')

        self.assertTrue((workspace / 'register' / 'subjects' / 'mobile-onboarding-2.json').exists(),
                        'the second subject of the same title was not recorded')
        self.assertEqual('mobile-onboarding-2', record(workspace, 'commitments/2026/C-2026-001.json')['subject'], 'subject of the commitment')
        self.assertEqual('branch-appointment-booking', record(workspace, 'decisions/2026/D-2026-001.json')['subject'], 'subject of the decision')
        self.assertEqual('mobile-onboarding', record(workspace, 'risks/R-2026-001.json')['subject'], 'subject of the risk')

    def test_an_objective_is_accepted_only_when_its_number_exists_in_the_workspace_settings(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [record_operation('commitment', objectives=[1])]})
        assert_refused(self, workspace, "Line 1: field 'objectives' is '1'; settings.json lists under 'objectives.number': nothing")

        settings = read_json(workspace / 'settings.json')
        settings['objectives'] = [{'number': 1, 'title': 'Halve the time to open an account'},
                                  {'number': 3, 'title': 'Bring the branch network on board'}]
        write_json(workspace / 'settings.json', settings)
        set_proposal(workspace, {'operations': [
            record_operation('commitment', objectives=[1, 3]), record_operation('decision', objectives=[2]),
            record_operation('risk', objectives=[3, 4]), subject_operation(objectives=[5]), record_operation('risk', objectives=['1'])]})
        assert_refused(self, workspace,
                       "Line 2: field 'objectives' is '2'; settings.json lists under 'objectives.number': 1, 3",
                       "Line 3: field 'objectives' is '4'; settings.json lists under 'objectives.number': 1, 3",
                       "Line 4: field 'objectives' is '5'; settings.json lists under 'objectives.number': 1, 3",
                       "Line 5: field 'objectives' must be a whole number, not '1'")

        set_proposal(workspace, {'operations': [record_operation('commitment', objectives=[1, 3]), record_operation('risk', objectives=[3])]})
        applied(self, workspace, '-Today', '2026-03-03')

        self.assertEqual([1, 3], record(workspace, 'commitments/2026/C-2026-001.json')['objectives'], 'objectives of the commitment')
        # The single objective of the risk is still a list of one number.
        self.assertEqual([3], record(workspace, 'risks/R-2026-001.json')['objectives'], 'objectives of the risk')

    def test_every_operation_must_say_whether_it_is_interpreted_or_a_plain_fact(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        operations = [subject_operation(title='Branch network'), record_operation('commitment'), record_operation('decision'),
                      record_operation('risk')]
        del operations[0]['interpreted']
        operations[1]['interpreted'] = 'yes'
        operations[2]['interpreted'] = True
        set_proposal(workspace, {'operations': operations})

        assert_refused(self, workspace,
                       'Line 1: the operation must state "interpreted": true when it is interpreted, false when it is a plain fact',
                       'Line 2: the operation must state "interpreted": true when it is interpreted, false when it is a plain fact')

    def test_preview_shows_on_each_line_the_type_the_title_the_subject_the_evidence_level_and_whether_the_operation_is_interpreted(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        operations = [subject_operation(title='Branch network'),
                      record_operation('commitment', title='Send the list of pilot branches', subject='line 1', evidence_level='reported', owner='the tech lead'),
                      record_operation('decision', title='Postpone the pilot', evidence_level='hypothesis'),
                      record_operation('risk', title='The pilot branches are not staffed')]
        operations[1]['interpreted'] = True
        set_proposal(workspace, {'operations': operations})
        before = snapshot(workspace)

        run = po(workspace, 'preview')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?i)\|\s*#\s*\|\s*Operation\s*\|\s*Type\s*\|\s*Title\s*\|\s*Subject\s*\|\s*Evidence\s*\|\s*Interpreted\s*\|\s*Details\s*\|', 'header')
        self.assertRegex(run.stdout, r'(?i)\|\s*1\s*\|\s*create\s*\|\s*subject\s*\|\s*Branch network\s*\|\s*\|\s*fact\s*\|\s*no\s*\|.*kind: product', 'line 1')
        self.assertRegex(run.stdout, r'(?i)\|\s*2\s*\|\s*create\s*\|\s*commitment\s*\|\s*Send the list of pilot branches\s*\|\s*line 1\s*\|\s*reported\s*\|\s*yes\s*\|.*owner: the tech lead', 'line 2')
        self.assertRegex(run.stdout, r'(?i)\|\s*3\s*\|\s*create\s*\|\s*decision\s*\|\s*Postpone the pilot\s*\|\s*mobile-onboarding\s*\|\s*hypothesis\s*\|\s*no\s*\|.*status: pending', 'line 3')
        self.assertRegex(run.stdout, r'(?i)\|\s*4\s*\|\s*create\s*\|\s*risk\s*\|\s*The pilot branches are not staffed\s*\|\s*mobile-onboarding\s*\|\s*fact\s*\|\s*no\s*\|.*severity: watch', 'line 4')
        self.assertNotRegex(run.stdout, '(?i)evidence_level:|subject:', 'the details repeat what the columns show')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_with_one_invalid_operation_among_several_valid_ones_nothing_is_written_and_the_reason_names_its_line(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [
            record_operation('commitment'), subject_operation(title='Branch network'),
            record_operation('decision', needed_by='end of March'), record_operation('risk', subject='line 2')]})

        assert_refused(self, workspace, r"Line 3: field 'needed_by' must be an ISO date \(yyyy-mm-dd\), not 'end of March'")

        self.assertEqual(['register/subjects/mobile-onboarding.json'], record_files(workspace), 'records of the register')
        self.assertEqual([], unsaved(workspace, 'register'), 'changes to the register')

    def test_numbers_run_per_type_and_per_year_recorded_and_a_number_already_taken_is_never_given_again(self):
        """Ported from records.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [record_operation('commitment'), record_operation('commitment'),
                                                record_operation('commitment'), record_operation('risk')]})
        applied(self, workspace, '-Today', '2026-12-30')
        set_proposal(workspace, {'operations': [record_operation('commitment'), record_operation('risk'), record_operation('decision')]})
        applied(self, workspace, '-Today', '2027-01-04')
        # A register whose first commitments of 2026 are gone: their numbers stay taken.
        for args in (['rm', '-q', 'register/commitments/2026/C-2026-001.json', 'register/commitments/2026/C-2026-002.json'],
                     ['commit', '-q', '-m', 'Two commitments lost']):
            subprocess.run(['git', '-C', str(workspace), *args], check=True)
        set_proposal(workspace, {'operations': [record_operation('commitment', title='Recorded late'), record_operation('commitment')]})

        applied(self, workspace, '-Today', '2026-12-31')

        self.assertEqual(['register/commitments/2026/C-2026-003.json', 'register/commitments/2026/C-2026-004.json',
                          'register/commitments/2026/C-2026-005.json', 'register/commitments/2027/C-2027-001.json',
                          'register/decisions/2027/D-2027-001.json', 'register/risks/R-2026-001.json', 'register/risks/R-2027-001.json',
                          'register/subjects/mobile-onboarding.json'], record_files(workspace), 'record files')
        self.assertEqual('Recorded late', record(workspace, 'commitments/2026/C-2026-004.json')['title'], 'title of the commitment recorded late')
        self.assertEqual('C-2027-001', record(workspace, 'commitments/2027/C-2027-001.json')['id'], 'identifier of the first commitment of 2027')


if __name__ == '__main__':
    unittest.main()
