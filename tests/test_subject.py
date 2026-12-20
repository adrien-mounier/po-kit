"""A proposed subject is previewed, applied and saved. Ported from subject.tests.ps1."""
from datetime import date
import json
import os
import re
import subprocess
import unittest

from helpers import (FIXTURES, add_inbox_note, applied, assert_refused, new_workspace, po, read_json, set_collect_proposal,
                     set_proposal, snapshot, subject_operation, without_identity, workspace_with_subject, write_file, write_json)
from test_view import committed, unsaved

FIXTURE = 'create-subject.proposal.json'
FIXTURE_FIELDS = read_json(FIXTURES / FIXTURE)['operations'][0]['fields']
REFONTE = ('register', 'subjects', 'refonte-de-l-entree-en-relation.json')
NOT_UTF8 = 'The proposal is not valid JSON written as UTF-8'


def git(workspace, *args):
    """Runs git in the workspace, and gives what it printed, its failure included."""
    return subprocess.run(['git', '-C', str(workspace), *args], capture_output=True, encoding='utf-8').stdout


def subject_record(workspace, name='mobile-onboarding'):
    return read_json(workspace / 'register' / 'subjects' / f'{name}.json')


def set_settings(workspace, **fields):
    """Sets fields of the workspace settings, as the PO would."""
    settings = read_json(workspace / 'settings.json')
    settings.update(fields)
    write_json(workspace / 'settings.json', settings)


class SubjectTests(unittest.TestCase):
    def test_preview_prints_a_numbered_table_of_the_operations_and_changes_no_file(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(),
                                                subject_operation(title='Branch appointment booking', kind='contribution', horizon='next')]})
        before = snapshot(workspace)

        run = po(workspace, 'preview')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?i)\|\s*1\s*\|\s*create\s*\|\s*subject\s*\|\s*Mobile onboarding\s*\|.*kind: product', 'line 1')
        self.assertRegex(run.stdout, r'(?i)\|\s*2\s*\|\s*create\s*\|\s*subject\s*\|\s*Branch appointment booking\s*\|.*horizon: next', 'line 2')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_preview_shows_a_single_operation_with_its_accents_intact(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, FIXTURE)

        run = po(workspace, 'preview')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?i)\|\s*1\s*\|\s*create\s*\|\s*subject\s*\|\s*' + re.escape(FIXTURE_FIELDS['title']) + r'\s*\|', 'line 1')

    def test_apply_writes_the_subject_as_one_record_whose_identifier_is_a_slug_of_the_title_and_equals_the_file_name(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, FIXTURE)

        run = po(workspace, 'apply', '-Today', '2026-03-02')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        files = sorted((workspace / 'register').rglob('*.json'))
        self.assertEqual([workspace.joinpath(*REFONTE)], files, 'records written')
        self.assertEqual('refonte-de-l-entree-en-relation', read_json(files[0])['id'], 'identifier')

    def test_the_record_carries_the_common_fields_and_every_subject_field_with_its_dates_set_by_the_register_tool(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, FIXTURE)

        applied(self, workspace, '-Today', '2026-03-02')

        record = read_json(workspace.joinpath(*REFONTE))
        expected = ['id', 'type', 'title', 'status', 'date_recorded', 'date_updated', 'evidence_level', 'source', 'objectives',
                    'notes', 'supersedes', 'superseded_by', 'history',
                    'kind', 'horizon', 'clearance', 'cleared_by', 'cleared_on', 'owning_entity', 'sponsor', 'decider', 'banks', 'gates',
                    'next_step', 'next_date', 'next_date_confirmed', 'watch_list', 'links',
                    'work_changes', 'work_changes_reason', 'problem', 'requested_by', 'data_needed', 'expected_gain',
                    'value_score', 'value_reason', 'feasibility_score', 'feasibility_reason', 'risk_score', 'risk_reason', 'ai_act_high_risk', 'ai_act_reason',
                    'passed_stages', 'current_stage']
        self.assertEqual(sorted(expected), sorted(record), 'fields of the record')

        self.assertEqual('subject', record['type'], 'type')
        self.assertEqual('2026-03-02', record['date_recorded'], 'date recorded')
        self.assertEqual('2026-03-02', record['date_updated'], 'date updated')
        for name in ('title', 'kind', 'horizon', 'clearance', 'cleared_by', 'cleared_on', 'evidence_level', 'notes',
                     'owning_entity', 'sponsor', 'decider', 'next_step', 'next_date', 'next_date_confirmed'):
            self.assertEqual(FIXTURE_FIELDS[name], record[name], name)
        self.assertEqual({'where': 'conversation with the PO', 'read_on': '2026-03-02'}, record['source'], 'source')
        # A list of one item is still a list.
        self.assertEqual(['the tech lead'], record['watch_list']['people'], 'people watched')
        self.assertEqual(FIXTURE_FIELDS['watch_list']['keywords'], record['watch_list']['keywords'], 'keywords watched')
        self.assertEqual(['ONB'], record['watch_list']['tracker_projects'], 'tracker projects watched')
        self.assertEqual(['onboarding squad', 'Harbour Bank onboarding'], record['watch_list']['chat_channels'], 'chat channels and group chats watched')
        self.assertEqual(['https://example.com/onboarding'], record['links'], 'links')

    def test_a_subject_proposed_with_its_required_fields_only_is_recorded_with_the_defaults(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation()]})

        applied(self, workspace, '-Today', '2026-03-02')

        record = subject_record(workspace)
        self.assertEqual('active', record['status'], 'status')
        self.assertEqual('none', record['clearance'], 'clearance')
        self.assertIs(False, record['next_date_confirmed'], 'next date confirmed')
        self.assertIsNone(record.get('next_date'), 'a next date was recorded')
        watched = record['watch_list']
        for name, value in (('objectives', record['objectives']), ('history', record['history']), ('banks', record['banks']),
                            ('gates', record['gates']), ('links', record['links']), ('watch_list.people', watched['people']),
                            ('watch_list.keywords', watched['keywords']), ('watch_list.tracker_projects', watched['tracker_projects']),
                            ('watch_list.chat_channels', watched['chat_channels'])):
            self.assertEqual([], value, f'{name}: a list left out of the proposal is recorded as an empty list')

    def test_a_second_subject_with_the_same_title_gets_a_distinct_identifier(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(), subject_operation(kind='service')]})
        applied(self, workspace)
        set_proposal(workspace, {'operations': [subject_operation()]})

        run = po(workspace, 'apply')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        files = sorted((workspace / 'register' / 'subjects').glob('*.json'), key=lambda file: file.stem)
        self.assertEqual(['mobile-onboarding', 'mobile-onboarding-2', 'mobile-onboarding-3'], [file.stem for file in files], 'record files')
        for file in files:
            self.assertEqual(file.stem, read_json(file)['id'], 'identifier')

    def test_an_identifier_stays_readable_and_usable_as_a_file_name_whatever_the_title(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(title='Mise en œuvre du KYC : phase 2 !'), subject_operation(title='???'),
                                                subject_operation(title='Payments ' * 20)]})

        run = po(workspace, 'apply')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        ids = [file.stem for file in (workspace / 'register' / 'subjects').glob('*.json')]
        self.assertIn('mise-en-oeuvre-du-kyc-phase-2', ids, 'identifiers')
        self.assertIn('subject', ids, 'identifiers')
        long = [name for name in ids if name.startswith('payments-')]
        self.assertEqual(1, len(long), f'identifiers: {ids}')
        self.assertLessEqual(len(long[0]), 60, f'identifiers: {ids}')
        self.assertRegex(long[0], r'^[a-z0-9]+(-[a-z0-9]+)*$', f'identifiers: {ids}')

    def test_when_the_commit_cannot_be_made_apply_fails_says_so_and_leaves_the_proposal_pending(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        hook = workspace / '.git' / 'hooks' / 'pre-commit'
        write_file(hook, '#!/bin/sh\nexit 1\n')
        # Elsewhere than on Windows, git runs a hook only if it may be run.
        os.chmod(hook, 0o755)
        set_proposal(workspace, {'operations': [subject_operation()]})
        head = git(workspace, 'rev-parse', 'HEAD')

        run = po(workspace, 'apply')

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)The last commit of the workspace is the recovery point', 'output')
        self.assertEqual(head, git(workspace, 'rev-parse', 'HEAD'), 'last commit')
        self.assertTrue((workspace / 'state' / 'proposal.json').exists(), 'the proposal is no longer pending')

    def test_on_a_machine_where_git_does_not_know_who_commits_apply_stops_before_it_writes_anything_and_says_what_to_run(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        git(workspace, 'config', '--unset', 'user.name')
        git(workspace, 'config', '--unset', 'user.email')
        add_inbox_note(workspace, 'steering committee.md')
        set_proposal(workspace, {'collected_at': '2026-03-02T08:30:00+01:00', 'notes_processed': ['steering committee.md'],
                                 'operations': [subject_operation()]})
        before = snapshot(workspace)

        run = po(workspace, 'apply', env=without_identity(self))

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)git does not know who commits', 'reason given')
        self.assertRegex(run.stdout, r'(?im)^  git config --global user\.name "Your Name"$', 'the command that gives the name')
        self.assertRegex(run.stdout, r'(?im)^  git config --global user\.email "you@example\.com"$', 'the command that gives the address')
        self.assertNotRegex(run.stdout, r'(?i)fatal|\*\*\*', "the output holds git's own error")
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')
        self.assertEqual('', git(workspace, 'config', 'user.name') + git(workspace, 'config', 'user.email'), 'identity set for the PO in the workspace')

    def test_after_apply_the_last_commit_holds_the_new_record_and_no_proposal_is_pending(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation()]})

        applied(self, workspace)

        self.assertIn('register/subjects/mobile-onboarding.json', committed(workspace), 'the last commit lacks the record')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_the_record_is_written_as_utf_8_without_a_byte_order_mark(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, FIXTURE)

        applied(self, workspace)

        written = workspace.joinpath(*REFONTE).read_bytes()
        self.assertFalse(written.startswith(b'\xef\xbb\xbf'), 'the record starts with a byte order mark')
        self.assertEqual(FIXTURE_FIELDS['title'], json.loads(written.decode('utf-8'))['title'], 'title read back as UTF-8')

    def test_the_date_treated_as_today_can_be_set_for_one_run(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation()]})
        applied(self, workspace, '-Today', '2025-12-31')
        set_proposal(workspace, {'operations': [subject_operation()]})
        machine_date = date.today().isoformat()

        applied(self, workspace)

        record = subject_record(workspace)
        self.assertEqual('2025-12-31', record['date_recorded'], 'date recorded on the run with a set date')
        self.assertEqual('2025-12-31', record['date_updated'], 'date updated on the run with a set date')
        self.assertEqual(machine_date, subject_record(workspace, 'mobile-onboarding-2')['date_recorded'], 'date recorded on the next run')

    def test_a_date_given_as_today_that_is_not_an_iso_date_stops_the_run(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation()]})
        before = snapshot(workspace)

        run = po(workspace, 'apply', '-Today', '31/12/2025')

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, '(?i)yyyy-mm-dd', 'reason')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_a_proposal_with_a_missing_required_field_an_unknown_field_and_a_value_outside_the_allowed_ones_is_refused_whole(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(), subject_operation(horizon=None, colour='blue'),
                                                subject_operation(kind='project')]})

        assert_refused(self, workspace,
                       "Line 2: missing required field 'horizon'",
                       "Line 2: unknown field 'colour'",
                       "Line 3: field 'kind' is 'project'; allowed: product, contribution, service")

    def test_the_allowed_values_come_from_the_record_definition_changing_one_changes_what_is_accepted(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        definition = workspace / 'tools' / 'definitions' / 'subject.json'
        write_file(definition, definition.read_text(encoding='utf-8').replace('"service"', '"study"'))

        set_proposal(workspace, {'operations': [subject_operation(kind='study')]})
        applied(self, workspace)
        self.assertEqual('study', subject_record(workspace)['kind'], 'kind recorded')

        set_proposal(workspace, {'operations': [subject_operation(kind='service')]})
        assert_refused(self, workspace, "Line 1: field 'kind' is 'service'; allowed: product, contribution, study")

    def test_a_gate_is_accepted_when_the_workspace_settings_name_it_in_any_of_the_five_states(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        states = ['unknown', 'not required', 'missing', 'planned', 'done']
        set_settings(workspace, gates=[f'review {state}' for state in states])
        gates = [{'name': f'review {state}', 'state': state} for state in states]
        gates[4]['link'] = 'https://example.com/review-minutes'
        # A subject under Now with a missing gate is out of frame: the check makes it an error otherwise.
        set_proposal(workspace, {'operations': [subject_operation(gates=gates, clearance='out of frame')]})

        applied(self, workspace)

        recorded = subject_record(workspace)['gates']
        self.assertEqual(states, [gate['state'] for gate in recorded], 'gate states recorded')
        self.assertEqual('review missing', recorded[2]['name'], 'gate name recorded')
        self.assertIsNone(recorded[2].get('link'), 'a gate without evidence carries a link')
        self.assertEqual('https://example.com/review-minutes', recorded[4]['link'], 'link to the evidence of a gate')

    def test_a_gate_the_workspace_settings_do_not_name_or_a_gate_state_outside_the_five_is_refused(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_settings(workspace, gates=['architecture review'])
        set_proposal(workspace, {'operations': [subject_operation(gates=[{'name': 'security review', 'state': 'done'},
                                                                         {'name': 'architecture review', 'state': 'skipped'}])]})

        assert_refused(self, workspace,
                       r"Line 1: field 'gates\.name' is 'security review'; settings\.json lists under 'gates': architecture review",
                       "Line 1: field 'gates.state' is 'skipped'; allowed: unknown, not required, missing, planned, done")

    def test_a_field_only_the_register_tool_writes_cannot_be_proposed(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(id='chosen-by-the-routine', date_recorded='2020-01-01')]})

        assert_refused(self, workspace,
                       "Line 1: field 'id' is set by the register tool",
                       "Line 1: field 'date_recorded' is set by the register tool")

    def test_a_value_of_the_wrong_kind_is_refused_dates_are_iso_dates(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(
            next_date='16/03/2026', cleared_on='2026-02-30', next_date_confirmed='yes', owning_entity=42, links='https://example.com/onboarding',
            watch_list={'people': 'the tech lead', 'teams': ['retail']}, source={'where': 'conversation with the PO'})]})

        assert_refused(self, workspace,
                       r"Line 1: field 'next_date' must be an ISO date \(yyyy-mm-dd\), not '16/03/2026'",
                       r"Line 1: field 'cleared_on' must be an ISO date \(yyyy-mm-dd\), not '2026-02-30'",
                       "Line 1: field 'next_date_confirmed' must be true or false, not 'yes'",
                       "Line 1: field 'owning_entity' must be text, not '42'",
                       "Line 1: field 'links' must be a list",
                       "Line 1: field 'watch_list.people' must be a list",
                       "Line 1: unknown field 'watch_list.teams'",
                       "Line 1: missing required field 'source.read_on'")

    def test_a_proposal_the_register_tool_cannot_read_as_operations_is_refused(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)

        write_file(workspace / 'state' / 'proposal.json', '{ "operations": [ { "op": "create" ')
        assert_refused(self, workspace, NOT_UTF8)

        set_proposal(workspace, {'operation': [subject_operation()]})
        assert_refused(self, workspace, "unknown field 'operation'")

        set_proposal(workspace, {'operations': [{**subject_operation(), 'op': 'delete'}, {**subject_operation(), 'type': 'project'},
                                                {'op': 'create', 'type': 'subject', 'interpreted': False}]})
        assert_refused(self, workspace,
                       "Line 1: unknown operation 'delete'; allowed: create",
                       "Line 2: unknown record type 'project'",
                       "Line 3: the operation gives no fields")

    def test_a_proposal_saved_in_another_encoding_than_utf_8_is_refused_instead_of_being_misread(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)
        path = workspace / 'state' / 'proposal.json'
        text = (FIXTURES / FIXTURE).read_text(encoding='utf-8')

        path.write_bytes(text.encode('cp1252'))
        assert_refused(self, workspace, NOT_UTF8)

        # A byte order mark is tolerated on the way in.
        path.write_bytes(b'\xef\xbb\xbf' + text.encode('utf-8'))
        run = po(workspace, 'preview')
        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')

    def test_settings_or_connections_saved_in_another_encoding_than_utf_8_or_that_are_not_json_stop_the_run_with_a_plain_reason_that_names_the_file(self):
        """Ported from subject.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_collect_proposal(workspace, '2026-03-02T08:30:00+01:00', ['notes'])
        for file in ('settings.json', 'connections.json'):
            path = workspace / file
            text = path.read_text(encoding='utf-8')
            # As Windows PowerShell 5.1 saves a text by default: UTF-16, with its byte order mark.
            for how, spoiled in (('saved as UTF-16', b'\xff\xfe' + text.encode('utf-16-le')), ('cut short', text[:20].encode('utf-8'))):
                path.write_bytes(spoiled)
                for command in ('preview', 'apply', 'check', 'export'):
                    run = po(workspace, command, '2026-03-02')

                    self.assertEqual(1, run.returncode, f'exit code of {command} with {file} {how}, with output: {run.stdout}')
                    self.assertRegex(run.stdout, f'(?i)^{re.escape(file)} cannot be read: it must hold JSON, saved as UTF-8\\.',
                                     f'reason given by {command} with {file} {how}')
                    self.assertEqual(1, len(run.stdout.splitlines()), f'lines printed by {command} with {file} {how}: {run.stdout}')
            write_file(path, text)
        run = po(workspace, 'check')
        self.assertEqual(0, run.returncode, f'exit code of check once both files are put right, with output: {run.stdout}')

    def test_with_no_pending_proposal_preview_and_apply_say_so_and_fail(self):
        """Ported from subject.tests.ps1."""
        workspace = new_workspace(self)

        for command in ('preview', 'apply'):
            run = po(workspace, command)
            self.assertEqual(1, run.returncode, f'exit code of {command}, with output: {run.stdout}')
            self.assertRegex(run.stdout, '(?i)No proposal is pending', f'output of {command}')


if __name__ == '__main__':
    unittest.main()
