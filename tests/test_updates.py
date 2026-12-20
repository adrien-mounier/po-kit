"""A correction keeps its history, and a new record supersedes an old one. Ported from updates.tests.ps1."""
import json
import re
import subprocess
import unittest

from helpers import (applied, assert_refused, new_workspace, po, read_json, record_operation, set_proposal, snapshot,
                     subject_operation, update_operation)
from test_records import record, record_files
from test_view import committed


def workspace_with_records(test):
    """A workspace whose register holds, recorded on 2026-03-03, the subject mobile-onboarding and, attached
    to it, the commitment C-2026-001, the decision D-2026-001 and the risk R-2026-001."""
    workspace = new_workspace(test)
    set_proposal(workspace, {'operations': [
        subject_operation(),
        record_operation('commitment', title='Present the onboarding pilot to the retail steering committee', subject='line 1', due_date='2026-03-20'),
        record_operation('decision', title='Open the pilot to ten branches', subject='line 1', status='taken', decided_by='the sponsor'),
        record_operation('risk', title='The pilot branches are not staffed', subject='line 1')]})
    applied(test, workspace, '-Today', '2026-03-03')
    return workspace


def committed_records(workspace):
    """The record files the last commit of the workspace holds, in their order."""
    return sorted(file for file in committed(workspace) if file.startswith('register/'))


def entry(history, field):
    """The one entry of a history that changes this field."""
    entries = [one for one in history if one['field'] == field]
    if len(entries) != 1:
        raise AssertionError(f'entries for {field} in the history: {entries}')
    return entries[0]


def preview_line(test, output, number):
    """The line of a preview's table for the operation of that number."""
    lines = [line for line in output.splitlines() if re.match(rf'\|\s*{number}\s*\|', line)]
    test.assertEqual(1, len(lines), f'lines of the preview for operation {number}, in: {output}')
    return lines[0]


ALL_RECORDS = ['register/commitments/2026/C-2026-001.json', 'register/commitments/2026/C-2026-002.json',
               'register/decisions/2026/D-2026-001.json', 'register/risks/R-2026-001.json', 'register/subjects/mobile-onboarding.json']


class UpdatesTests(unittest.TestCase):
    def test_an_update_changes_the_named_fields_of_one_record_adds_a_history_entry_for_each_and_moves_the_date_updated(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        set_proposal(workspace, {'operations': [update_operation('C-2026-001', due_date='2026-04-10', owner='the tech lead')]})

        applied(self, workspace, '-Today', '2026-03-10')

        commitment = record(workspace, 'commitments/2026/C-2026-001.json')
        self.assertEqual('2026-04-10', commitment['due_date'], 'due date')
        self.assertEqual('the tech lead', commitment['owner'], 'owner')
        self.assertEqual('2026-03-10', commitment['date_updated'], 'date updated')
        self.assertEqual(('C-2026-001', 'commitment', '2026-03-03', 'open'),
                         (commitment['id'], commitment['type'], commitment['date_recorded'], commitment['status']), 'what the update does not name')
        self.assertEqual('Present the onboarding pilot to the retail steering committee', commitment['title'], 'title')

        self.assertEqual(2, len(commitment['history']), 'history entries')
        source = {'where': 'inbox/call-with-the-tech-lead.md', 'read_on': '2026-03-10'}
        self.assertEqual({'date': '2026-03-10', 'previous': '2026-03-20', 'new': '2026-04-10', 'source': source},
                         {name: entry(commitment['history'], 'due_date')[name] for name in ('date', 'previous', 'new', 'source')},
                         'date, previous and new value, and source of the change of due date')
        owner = entry(commitment['history'], 'owner')
        self.assertEqual(('2026-03-10', None, 'the tech lead', 'inbox/call-with-the-tech-lead.md'),
                         (owner['date'], owner.get('previous'), owner['new'], owner['source']['where']), f'history of the owner: {owner}')

        decision = record(workspace, 'decisions/2026/D-2026-001.json')
        self.assertEqual(('2026-03-03', []), (decision['date_updated'], decision['history']), 'a record the update does not name was changed')
        # The commit also holds the portfolio view, regenerated at every apply.
        self.assertEqual(['register/commitments/2026/C-2026-001.json'], committed_records(workspace), 'records of the last commit')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending')

    def test_an_update_naming_a_missing_record_an_unknown_field_or_a_value_outside_the_allowed_ones_makes_the_whole_proposal_refused(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        no_record = update_operation('C-2026-001', owner='the tech lead')
        del no_record['id']
        set_proposal(workspace, {'operations': [
            update_operation('C-2026-001', owner='the tech lead'), update_operation('C-2026-002', owner='the tech lead'),
            update_operation('C-2025-001', owner='the tech lead'), update_operation('c-2026-001', owner='the tech lead'),
            update_operation('..\\..\\settings', owner='the tech lead'), no_record,
            update_operation('mobile-onboarding', colour='blue'), update_operation('mobile-onboarding', due_date='2026-04-10'),
            update_operation('C-2026-001', status='closed'), update_operation('R-2026-001', severity='high'),
            update_operation('D-2026-001', needed_by='end of March'), update_operation('D-2026-001', title=None),
            update_operation('R-2026-001', source={'where': 'inbox/steering-notes.md'})]})

        assert_refused(self, workspace,
                       "Line 2: record 'C-2026-002' does not exist in the register",
                       "Line 3: record 'C-2025-001' does not exist in the register",
                       "Line 4: record 'c-2026-001' does not exist in the register",
                       r"Line 5: record '\.\.\\\.\.\\settings' does not exist in the register",
                       "Line 6: record '' does not exist in the register",
                       "Line 7: unknown field 'colour'",
                       "Line 8: unknown field 'due_date'",
                       "Line 9: field 'status' is 'closed'; allowed: open, done, dropped, superseded",
                       "Line 10: field 'severity' is 'high'; allowed: urgent, watch",
                       r"Line 11: field 'needed_by' must be an ISO date \(yyyy-mm-dd\), not 'end of March'",
                       "Line 12: missing required field 'title'",
                       "Line 13: missing required field 'source.read_on'")

    def test_an_update_cannot_change_the_identifier_the_type_or_the_history_of_a_record_nor_its_other_fields_set_by_the_register_tool(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        set_proposal(workspace, {'operations': [
            update_operation('C-2026-001', id='C-2026-009'), update_operation('C-2026-001', type='decision'),
            update_operation('C-2026-001', history=[]),
            update_operation('mobile-onboarding', id='mobile-onboarding-v2', date_recorded='2020-01-01', date_updated='2020-01-01',
                             superseded_by='C-2026-001')]})

        assert_refused(self, workspace,
                       "Line 1: field 'id' is set by the register tool",
                       "Line 2: field 'type' is set by the register tool",
                       "Line 3: field 'history' is set by the register tool",
                       "Line 4: field 'id' is set by the register tool",
                       "Line 4: field 'date_recorded' is set by the register tool",
                       "Line 4: field 'date_updated' is set by the register tool",
                       "Line 4: field 'superseded_by' is set by the register tool")

    def test_an_update_that_does_not_state_its_source_changes_nothing_or_attaches_a_record_to_a_missing_subject_is_refused(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        no_source = update_operation('C-2026-001', owner='the tech lead')
        del no_source['source']
        half_source = update_operation('C-2026-001', owner='the tech lead')
        half_source['source'] = {'where': 'inbox/call-with-the-tech-lead.md'}
        no_fields = update_operation('C-2026-001')
        del no_fields['fields']
        set_proposal(workspace, {'operations': [
            no_source, half_source, no_fields, update_operation('C-2026-001'),
            update_operation('C-2026-001', due_date='2026-03-20', status='open', owner=None, objectives=[]),
            update_operation('R-2026-001', subject='branch-network'), update_operation('R-2026-001', subject='C-2026-001')]})

        assert_refused(self, workspace,
                       "Line 1: missing required field 'source'",
                       "Line 2: missing required field 'source.read_on'",
                       "Line 3: the operation gives no fields",
                       "Line 4: the update changes nothing",
                       "Line 5: the update changes nothing",
                       "Line 6: subject 'branch-network' does not exist in the register",
                       "Line 7: subject 'C-2026-001' does not exist in the register")

    def test_a_later_correction_adds_to_the_history_and_a_field_given_with_the_value_the_record_already_holds_adds_no_entry(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        set_proposal(workspace, {'operations': [update_operation('mobile-onboarding', horizon='next', kind='product',
                                                                 watch_list={'people': ['the tech lead']})]})
        applied(self, workspace, '-Today', '2026-03-10')
        set_proposal(workspace, {'operations': [update_operation('mobile-onboarding', horizon='later', watch_list={'people': ['the tech lead']})]})

        applied(self, workspace, '-Today', '2026-03-12')

        subject = record(workspace, 'subjects/mobile-onboarding.json')
        self.assertEqual(('later', 'product', '2026-03-12'), (subject['horizon'], subject['kind'], subject['date_updated']),
                         'horizon, kind and date updated')
        self.assertIsInstance(subject['watch_list']['keywords'], list, 'the keywords watched are no longer a list')
        self.assertEqual(['the tech lead'], subject['watch_list']['people'], 'people watched')

        history = subject['history']
        self.assertEqual(['2026-03-10 horizon', '2026-03-10 watch_list', '2026-03-12 horizon'],
                         sorted(f"{one['date']} {one['field']}" for one in history), 'history entries')
        self.assertEqual(('2026-03-12', 'next', 'later'), (history[2]['date'], history[2]['previous'], history[2]['new']),
                         'date, previous and new value of the later correction, the last of the history')
        watch_list = entry(history, 'watch_list')
        self.assertEqual([], watch_list['previous']['people'], 'people watched before the correction')
        self.assertEqual(['the tech lead'], watch_list['new']['people'], 'people watched after the correction')

    def test_a_correction_leaves_every_field_it_does_not_name_as_it_was_accents_and_lists_of_one_item_included(self):
        """Ported from updates.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, 'create-subject.proposal.json')
        applied(self, workspace, '-Today', '2026-03-02')
        path = workspace / 'register' / 'subjects' / 'refonte-de-l-entree-en-relation.json'
        before = read_json(path)
        set_proposal(workspace, {'operations': [update_operation('refonte-de-l-entree-en-relation', horizon='later')]})

        applied(self, workspace, '-Today', '2026-03-10')

        written = path.read_bytes()
        self.assertFalse(written.startswith(b'\xef\xbb\xbf'), 'the record starts with a byte order mark')
        after = json.loads(written.decode('utf-8'))
        self.assertEqual(('later', '2026-03-10', 1), (after['horizon'], after['date_updated'], len(after['history'])),
                         'horizon, date updated and history entries')
        self.assertEqual(list(before), list(after), 'fields of the record, in order')
        for field in before:
            if field not in ('horizon', 'date_updated', 'history'):
                self.assertEqual(json.dumps(before[field], ensure_ascii=False), json.dumps(after[field], ensure_ascii=False), field)

    def test_a_created_record_that_names_the_record_it_supersedes_marks_it_superseded_and_links_the_two_and_both_are_kept(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        set_proposal(workspace, {'operations': [record_operation(
            'commitment', title='Present the onboarding pilot to the retail steering committee of April', due_date='2026-04-17',
            supersedes='C-2026-001', source={'where': 'inbox/steering-notes-of-march.md', 'read_on': '2026-03-10'})]})

        run = applied(self, workspace, '-Today', '2026-03-10')

        self.assertEqual(ALL_RECORDS, record_files(workspace), 'record files')
        old = record(workspace, 'commitments/2026/C-2026-001.json')
        new = record(workspace, 'commitments/2026/C-2026-002.json')
        self.assertEqual(('superseded', 'C-2026-002'), (old['status'], old['superseded_by']), 'status of the old record and the record it points to')
        self.assertEqual(('open', 'C-2026-001'), (new['status'], new['supersedes']), 'status of the new record and the record it points to')
        self.assertEqual((None, None), (new.get('superseded_by'), old.get('supersedes')), 'a link was recorded the wrong way round')
        self.assertEqual(('2026-03-10', '2026-03-03'), (old['date_updated'], old['date_recorded']), 'date updated and date recorded of the old record')
        self.assertEqual(('Present the onboarding pilot to the retail steering committee', '2026-03-20'), (old['title'], old['due_date']),
                         'what the old record said')

        self.assertEqual(2, len(old['history']), 'history entries of the old record')
        status = entry(old['history'], 'status')
        self.assertEqual(('2026-03-10', 'open', 'superseded', {'where': 'inbox/steering-notes-of-march.md', 'read_on': '2026-03-10'}),
                         (status['date'], status['previous'], status['new'], status['source']), 'history of the status, and the source of the change')
        link = entry(old['history'], 'superseded_by')
        self.assertEqual((None, 'C-2026-002'), (link.get('previous'), link['new']), f'history of the link: {link}')
        self.assertEqual([], new['history'], 'history entries of the new record')

        self.assertEqual(['register/commitments/2026/C-2026-001.json', 'register/commitments/2026/C-2026-002.json'],
                         committed_records(workspace), 'records of the last commit')
        self.assertRegex(run.stdout, '(?im)^- create commitment C-2026-002, which supersedes C-2026-001$', 'output')

    def test_a_decision_can_supersede_a_commitment_after_a_correction_of_that_commitment_in_the_same_proposal(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        set_proposal(workspace, {'operations': [
            update_operation('C-2026-001', owner='the PO'),
            record_operation('decision', title='Suspend the presentation of the pilot', status='taken', decided_by='the sponsor', supersedes='C-2026-001')]})

        applied(self, workspace, '-Today', '2026-03-10')

        commitment = record(workspace, 'commitments/2026/C-2026-001.json')
        decision = record(workspace, 'decisions/2026/D-2026-002.json')
        self.assertEqual(('superseded', 'D-2026-002', 'the PO'), (commitment['status'], commitment['superseded_by'], commitment['owner']), 'the commitment')
        self.assertEqual(('taken', 'C-2026-001'), (decision['status'], decision['supersedes']), 'the decision')
        self.assertEqual(['owner', 'status', 'superseded_by'], [one['field'] for one in commitment['history']], 'history of the commitment')

    def test_naming_a_missing_record_an_already_superseded_record_or_a_subject_as_the_record_to_supersede_makes_the_whole_proposal_refused(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        set_proposal(workspace, {'operations': [record_operation('commitment', supersedes='C-2026-001')]})
        applied(self, workspace, '-Today', '2026-03-10')
        set_proposal(workspace, {'operations': [
            record_operation('commitment', supersedes='C-2026-009'), record_operation('decision', supersedes='C-2026-001'),
            record_operation('risk', supersedes='mobile-onboarding'), record_operation('decision', supersedes='R-2026-001'),
            record_operation('risk', supersedes='R-2026-001'), record_operation('commitment', supersedes='line 4'),
            subject_operation(title='Branch network', supersedes='D-2026-001'), record_operation('commitment', supersedes=5)]})

        assert_refused(self, workspace,
                       "Line 1: record 'C-2026-009' to supersede does not exist in the register",
                       "Line 2: record 'C-2026-001' is already superseded by 'C-2026-002'",
                       "Line 3: 'mobile-onboarding' is a subject: a subject is closed, not superseded",
                       "Line 5: record 'R-2026-001' is already superseded by line 4",
                       "Line 6: record 'line 4' to supersede does not exist in the register",
                       "Line 7: a subject supersedes no record",
                       "Line 8: field 'supersedes' must be text, not '5'")

    def test_only_the_register_tool_marks_a_record_as_superseded_a_proposal_cannot_give_that_status_update_a_superseded_record_or_change_what_a_record_supersedes(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        set_proposal(workspace, {'operations': [record_operation('commitment', supersedes='C-2026-001')]})
        applied(self, workspace, '-Today', '2026-03-10')
        set_proposal(workspace, {'operations': [
            record_operation('commitment', status='superseded'), record_operation('decision', status='superseded'),
            record_operation('risk', status='superseded'), update_operation('C-2026-002', status='superseded'),
            update_operation('C-2026-001', status='open'), update_operation('C-2026-001', owner='the tech lead'),
            update_operation('D-2026-001', supersedes='R-2026-001'), update_operation('C-2026-002', supersedes=None, owner='the tech lead'),
            record_operation('decision', supersedes='R-2026-001'), update_operation('R-2026-001', severity='urgent'),
            subject_operation(status='superseded')]})

        assert_refused(self, workspace,
                       "Line 1: the status 'superseded' is set by the register tool",
                       "Line 2: the status 'superseded' is set by the register tool",
                       "Line 3: the status 'superseded' is set by the register tool",
                       "Line 4: the status 'superseded' is set by the register tool",
                       "Line 5: record 'C-2026-001' is superseded by 'C-2026-002': it is no longer updated",
                       "Line 6: record 'C-2026-001' is superseded by 'C-2026-002': it is no longer updated",
                       "Line 7: field 'supersedes' is given when a record is created: an update cannot change it",
                       "Line 8: field 'supersedes' is given when a record is created: an update cannot change it",
                       "Line 10: record 'R-2026-001' is superseded by line 9: it is no longer updated",
                       "Line 11: field 'status' is 'superseded'; allowed: active, closed")

    def test_a_subject_is_closed_by_an_update_its_record_and_the_records_attached_to_it_remain(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        before = record_files(workspace)
        set_proposal(workspace, {'operations': [update_operation('mobile-onboarding', status='closed')]})

        applied(self, workspace, '-Today', '2026-03-10')

        subject = record(workspace, 'subjects/mobile-onboarding.json')
        self.assertEqual(('closed', '2026-03-10', 'Mobile onboarding', 'now'),
                         (subject['status'], subject['date_updated'], subject['title'], subject['horizon']), 'the subject')
        first = subject['history'][0]
        self.assertEqual(('status', 'active', 'closed'), (first['field'], first['previous'], first['new']), 'history of the subject')
        self.assertEqual(before, record_files(workspace), 'record files')
        for attached in ('commitments/2026/C-2026-001', 'decisions/2026/D-2026-001', 'risks/R-2026-001'):
            kept = record(workspace, f'{attached}.json')
            self.assertEqual(('mobile-onboarding', '2026-03-03', []), (kept['subject'], kept['date_updated'], kept['history']),
                             f'subject, date updated and history of {attached}')

    def test_a_selection_applies_the_corrections_and_the_superseding_it_keeps_and_leaves_the_record_of_each_dropped_line_as_it_was(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        set_proposal(workspace, {'operations': [
            update_operation('C-2026-001', owner='the PO'), update_operation('R-2026-001', severity='urgent'),
            record_operation('decision', title='Open the pilot to twenty branches', status='taken', decided_by='the sponsor', supersedes='D-2026-001'),
            record_operation('commitment', title='Present the onboarding pilot to the retail steering committee of April', supersedes='C-2026-001'),
            update_operation('mobile-onboarding', horizon='next')]})
        untouched = ('risks/R-2026-001.json', 'decisions/2026/D-2026-001.json')
        before = [(workspace / 'register' / file).read_bytes() for file in untouched]

        run = applied(self, workspace, '1', '4', '5', '-Today', '2026-03-10')

        self.assertEqual(ALL_RECORDS, record_files(workspace), 'record files')
        commitment = record(workspace, 'commitments/2026/C-2026-001.json')
        self.assertEqual(('the PO', 'superseded', 'C-2026-002'), (commitment['owner'], commitment['status'], commitment['superseded_by']),
                         'the commitment, corrected then superseded')
        self.assertEqual(['owner', 'status', 'superseded_by'], [one['field'] for one in commitment['history']], 'history of the commitment')
        self.assertEqual('C-2026-001', record(workspace, 'commitments/2026/C-2026-002.json')['supersedes'], 'record that the new commitment supersedes')
        self.assertEqual('next', record(workspace, 'subjects/mobile-onboarding.json')['horizon'], 'horizon of the subject')
        self.assertEqual(before, [(workspace / 'register' / file).read_bytes() for file in untouched], 'records of the dropped lines')

        self.assertEqual(['register/commitments/2026/C-2026-001.json', 'register/commitments/2026/C-2026-002.json',
                          'register/subjects/mobile-onboarding.json'], committed_records(workspace), 'records of the last commit')
        self.assertRegex(run.stdout, r'(?i)Dropped: line 2, 3\.', 'output')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending')

    def test_corrections_of_one_record_kept_by_a_selection_are_applied_in_the_order_of_the_proposal_and_a_dropped_one_leaves_no_trace_in_the_history(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        set_proposal(workspace, {'operations': [update_operation('C-2026-001', due_date=day) for day in ('2026-04-10', '2026-04-24', '2026-05-04')]})

        applied(self, workspace, '3,1', '-Today', '2026-03-10')

        commitment = record(workspace, 'commitments/2026/C-2026-001.json')
        self.assertEqual('2026-05-04', commitment['due_date'], 'due date')
        self.assertEqual(['2026-03-20 -> 2026-04-10', '2026-04-10 -> 2026-05-04'],
                         [f"{one['previous']} -> {one['new']}" for one in commitment['history']], 'history of the due date')

    def test_preview_shows_for_an_update_each_field_that_changes_with_its_current_and_proposed_values_and_for_a_superseding_record_the_record_that_will_be_superseded(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        update = update_operation('C-2026-001', due_date='2026-04-10', owner='the tech lead', status='open')
        update['interpreted'] = True
        set_proposal(workspace, {'operations': [
            update,
            record_operation('decision', title='Suspend the presentation of the pilot', status='taken', decided_by='the sponsor', supersedes='C-2026-001'),
            update_operation('mobile-onboarding', status='closed', watch_list={'people': ['the tech lead', 'the sponsor']})]})
        before = snapshot(workspace)

        run = po(workspace, 'preview')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        first = preview_line(self, run.stdout, 1)
        self.assertRegex(first, r'(?i)^\|\s*1\s*\|\s*update\s*\|\s*commitment\s*\|\s*Present the onboarding pilot to the retail steering committee\s*\|\s*mobile-onboarding\s*\|\s*fact\s*\|\s*yes\s*\|\s*record: C-2026-001; ', 'line 1')
        self.assertRegex(first, r'(?i); due_date: 2026-03-20 -> 2026-04-10[;|\s]', 'current and proposed due date')
        self.assertRegex(first, r'(?i); owner: \(none\) -> the tech lead[;|\s]', 'current and proposed owner')
        self.assertRegex(first, r'(?i); source of the change: \([^)]*where: inbox/call-with-the-tech-lead\.md[;)]', 'source of the change')
        self.assertRegex(first, r'(?i); source of the change: \([^)]*read_on: 2026-03-10[;)]', 'date the source of the change was read')
        self.assertNotRegex(first, '(?i)status', 'line 1 shows a field that does not change')
        second = preview_line(self, run.stdout, 2)
        self.assertRegex(second, r'(?i)^\|\s*2\s*\|\s*create\s*\|\s*decision\s*\|\s*Suspend the presentation of the pilot\s*\|\s*mobile-onboarding\s*\|\s*fact\s*\|\s*no\s*\|\s*supersedes: C-2026-001 \(commitment: Present the onboarding pilot to the retail steering committee\); ', 'line 2')
        self.assertEqual(1, len(re.findall('supersedes', second)), 'times line 2 says what it supersedes')
        third = preview_line(self, run.stdout, 3)
        self.assertRegex(third, r'(?i)^\|\s*3\s*\|\s*update\s*\|\s*subject\s*\|\s*Mobile onboarding\s*\|\s*\|\s*fact\s*\|\s*no\s*\|\s*record: mobile-onboarding; ', 'line 3')
        self.assertRegex(third, r'(?i); status: active -> closed[;|\s]', 'current and proposed status')
        self.assertRegex(third, r'(?i); watch_list: \(none\) -> \(people: the tech lead, the sponsor\)[;|\s]', 'current and proposed watch list')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_no_command_deletes_a_record_after_corrections_a_superseding_and_a_closing_every_record_ever_recorded_is_still_in_the_register(self):
        """Ported from updates.tests.ps1."""
        workspace = workspace_with_records(self)
        recorded = record_files(workspace)
        set_proposal(workspace, {'operations': [{'op': 'delete', 'id': 'C-2026-001', 'interpreted': False}]})
        assert_refused(self, workspace, "Line 1: unknown operation 'delete'; allowed: create, update")

        for operations in ([update_operation('C-2026-001', status='dropped'), update_operation('R-2026-001', status='closed')],
                           [record_operation('decision', supersedes='D-2026-001'), record_operation('commitment', supersedes='C-2026-001')],
                           [update_operation('mobile-onboarding', status='closed')]):
            set_proposal(workspace, {'operations': operations})
            preview = po(workspace, 'preview')
            self.assertEqual(0, preview.returncode, f'exit code of preview, with output: {preview.stdout}')
            applied(self, workspace, '-Today', '2026-03-10')

        files = record_files(workspace)
        for file in recorded:
            self.assertIn(file, files, 'a record no longer in the register')
        self.assertEqual(6, len(files), f'record files: {files}')
        deleted = subprocess.run(['git', '-C', str(workspace), 'log', '--diff-filter=D', '--name-only', '--format=', '--', 'register'],
                                 capture_output=True, encoding='utf-8', check=True).stdout
        self.assertEqual('', deleted.strip(), 'record files deleted by a commit')


if __name__ == '__main__':
    unittest.main()
