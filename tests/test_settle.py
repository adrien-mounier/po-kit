"""Applying a proposal settles the collect it comes from: the lines the PO keeps, the notes filed, how
far each source was read, and the unclassified items. Ported from settle.tests.ps1."""
import os
import re
import subprocess
import sys
import unittest

from helpers import (FIXTURES, add_inbox_note, applied, assert_refused, new_workspace, po, read_json, record_operation, set_proposal,
                     snapshot, subject_operation, update_operation, workspace_with_subject, write_file)
from test_plain import records_written
from test_view import committed, unsaved

ACCENTS = read_json(FIXTURES / 'collect.proposal.json')


def collect_proposal(**parts):
    """A valid proposal of a collect at Example Bank on the morning of 2 March 2026: notes and mail were
    read, the tracker was not covered, and nothing else came out of it. parts replaces or adds parts of
    the proposal."""
    return {'collected_at': '2026-03-02T08:30:00+01:00',
            'sources_read': [{'source': 'notes', 'cutoff': '2026-03-02T08:30:00+01:00', 'items': 2},
                             {'source': 'mail', 'cutoff': '2026-03-02T08:12:00+01:00', 'items': 14}],
            'sources_not_covered': ['tracker'], **parts}


def git(workspace, *args):
    return subprocess.run(['git', '-C', str(workspace), *args], capture_output=True, encoding='utf-8', check=True).stdout


def collect_state(workspace):
    return read_json(workspace / 'state' / 'last-collect.json')


def filed(workspace, note, month='2026-03'):
    return workspace / 'inbox' / 'done' / month / note


class SettleTests(unittest.TestCase):
    def test_apply_with_a_selection_applies_those_lines_only_drops_the_others_and_no_proposal_stays_pending(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(), subject_operation(title='Branch appointment booking'),
                                                subject_operation(title='Card dispute handling')]})

        run = po(workspace, 'apply', '1', '3')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('card-dispute-handling mobile-onboarding', records_written(workspace), 'records written')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending')
        self.assertRegex(run.stdout, r'(?i)Dropped: line 2\b', 'output')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_a_selection_naming_something_that_is_not_a_line_of_the_proposal_is_refused_whole(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(), subject_operation(title='Branch appointment booking')]})
        before = snapshot(workspace)

        for wrong in ('3', '0', 'two'):
            with self.subTest(wrong=wrong):
                run = po(workspace, 'apply', '1', wrong)

                self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
                self.assertRegex(run.stdout, r'(?i)Selection refused\. Nothing was written\.', 'output')
                self.assertIn(f"- '{wrong}' is not a line of the proposal, which has lines 1 to 2.", run.stdout, 'reason')
                self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_the_lines_kept_are_applied_in_the_order_of_the_proposal_however_the_selection_is_written(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(kind='service' if line == 11 else 'product') for line in range(1, 12)]})

        run = po(workspace, 'apply', '11,2')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        subjects = workspace / 'register' / 'subjects'
        self.assertEqual('product', read_json(subjects / 'mobile-onboarding.json')['kind'], 'kind of the first subject recorded')
        self.assertEqual('service', read_json(subjects / 'mobile-onboarding-2.json')['kind'], 'kind of the second subject recorded')

    def test_a_selection_that_keeps_a_record_and_drops_the_line_creating_its_subject_is_refused_whole_with_the_reason(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        add_inbox_note(workspace, 'steering committee.md')
        set_proposal(workspace, collect_proposal(notes_processed=['steering committee.md'], operations=[
            subject_operation(), subject_operation(title='Branch appointment booking'), record_operation('commitment', subject='line 1'),
            record_operation('risk', subject='line 2'), record_operation('decision', subject='line 1')]))
        before = snapshot(workspace)

        run = po(workspace, 'apply', '2', '3', '4', '5', '-Today', '2026-03-02')

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?i)Selection refused\. Nothing was written\.', 'output')
        for line in (3, 5):
            self.assertIn(f'- Line {line} is attached to the subject that line 1 creates, and the selection drops line 1.', run.stdout,
                          f'reason for line {line}')
        self.assertEqual(2, sum(line.startswith('- ') for line in run.stdout.splitlines()), f'number of reasons, with output: {run.stdout}')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_a_record_kept_with_the_line_creating_its_subject_is_attached_to_that_subject_whichever_lines_are_dropped(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(), record_operation('commitment', subject='line 1'),
                                                subject_operation(title='Branch appointment booking'), record_operation('risk', subject='line 3')]})

        run = po(workspace, 'apply', '3', '4', '-Today', '2026-03-02')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('branch-appointment-booking R-2026-001', records_written(workspace), 'records written')
        self.assertEqual('branch-appointment-booking', read_json(workspace / 'register' / 'risks' / 'R-2026-001.json')['subject'], 'subject of the risk')
        self.assertRegex(run.stdout, r'(?i)Dropped: line 1, 2\.', 'output')

    def test_apply_files_the_notes_listed_as_processed_in_the_done_folder_of_the_current_month_content_unchanged(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        add_inbox_note(workspace, 'steering committee.md')
        add_inbox_note(workspace, 'call with the sponsor.txt', 'The sponsor asks for a date.\r\n\r\nNo date is confirmed.\n')
        add_inbox_note(workspace, 'not read yet.md')
        notes = ['steering committee.md', 'call with the sponsor.txt']
        contents = [(workspace / 'inbox' / note).read_bytes() for note in notes]
        # A note listed twice is filed once.
        set_proposal(workspace, {'collected_at': '2026-02-28T18:00:00+01:00', 'operations': [subject_operation()],
                                 'notes_processed': [*notes, 'Steering Committee.md']})

        run = po(workspace, 'apply', '-Today', '2026-03-02')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        for note, content in zip(notes, contents):
            self.assertTrue(filed(workspace, note).exists(), f'{note} is not in the done folder of March 2026')
            self.assertEqual(content, filed(workspace, note).read_bytes(), f'content of {note}')
            self.assertFalse((workspace / 'inbox' / note).exists(), f'{note} is still in the inbox')
        self.assertTrue((workspace / 'inbox' / 'not read yet.md').exists(), 'a note the proposal does not list left the inbox')

    def test_a_note_with_the_name_of_a_note_already_filed_this_month_is_filed_beside_it_no_note_is_ever_replaced(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        add_inbox_note(workspace, 'notes.md', 'Monday: the sponsor asks for a date.')
        set_proposal(workspace, collect_proposal(notes_processed=['notes.md']))
        applied(self, workspace, '-Today', '2026-03-02')
        add_inbox_note(workspace, 'notes.md', 'Tuesday: no date is confirmed.')
        set_proposal(workspace, collect_proposal(collected_at='2026-03-03T08:30:00+01:00', notes_processed=['notes.md']))

        run = po(workspace, 'apply', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('Monday: the sponsor asks for a date.', filed(workspace, 'notes.md').read_text(encoding='utf-8'), 'note filed on Monday')
        self.assertEqual('Tuesday: no date is confirmed.', filed(workspace, 'notes-2.md').read_text(encoding='utf-8'), 'note filed on Tuesday')
        self.assertRegex(run.stdout, r'(?i)file note notes\.md as notes-2\.md', 'output')
        self.assertFalse((workspace / 'inbox' / 'notes.md').exists(), 'the note is still in the inbox')

    @unittest.skipUnless(sys.platform == 'win32', 'only Windows keeps a file that another program holds open from being moved')
    def test_when_a_note_cannot_be_filed_apply_writes_nothing_and_every_note_stays_in_the_inbox(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        add_inbox_note(workspace, 'a first note.md')
        add_inbox_note(workspace, 'b note open elsewhere.md')
        set_proposal(workspace, collect_proposal(notes_processed=['a first note.md', 'b note open elsewhere.md'], operations=[subject_operation()]))
        before = snapshot(workspace)

        # Another program holds the second note open: Python opens a file on Windows without letting it be moved.
        with open(workspace / 'inbox' / 'b note open elsewhere.md', 'rb'):
            run = po(workspace, 'apply', '-Today', '2026-03-02')

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn("The note 'b note open elsewhere.md' could not be filed, so nothing was written", run.stdout, 'output')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_when_the_commit_cannot_be_made_apply_puts_the_workspace_back_as_it_was_applied_again_once_the_cause_is_gone_it_works_and_no_note_is_lost(self):
        """Ported from settle.tests.ps1."""
        workspace = workspace_with_subject(self)
        add_inbox_note(workspace, 'steering committee.md')
        # The PO sorted the unclassified list by hand since the last apply.
        write_file(workspace / 'state' / 'unclassified.md', 'Sorted on Monday.\r\n')
        set_proposal(workspace, collect_proposal(
            notes_processed=['steering committee.md'],
            unclassified=[{'source': 'inbox/steering committee.md', 'text': 'Mentions a possible merger of two branches.'}],
            operations=[update_operation('mobile-onboarding', horizon='next'), record_operation('commitment', owner='the tech lead')]))
        hook = workspace / '.git' / 'hooks' / 'pre-commit'
        write_file(hook, "#!/bin/sh\necho 'This hook refuses every commit.'\nexit 1\n")
        # Elsewhere than on Windows, git runs a hook only if it may be run.
        os.chmod(hook, 0o755)
        before = snapshot(workspace)
        changed = git(workspace, 'status', '--porcelain', '--untracked-files=all')
        head = git(workspace, 'rev-parse', 'HEAD')

        run = po(workspace, 'apply', '-Today', '2026-03-10')

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn('This hook refuses every commit.', run.stdout, 'why the commit failed')
        self.assertRegex(run.stdout, '(?i)Nothing was applied: .* the proposal is still pending', 'what the PO is told')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')
        self.assertEqual(changed, git(workspace, 'status', '--porcelain', '--untracked-files=all'), 'what differs from the last commit')
        self.assertEqual(head, git(workspace, 'rev-parse', 'HEAD'), 'last commit')

        hook.unlink()
        run = po(workspace, 'apply', '-Today', '2026-03-10')

        self.assertEqual(0, run.returncode, f'exit code once the cause is gone, with output: {run.stdout}')
        self.assertEqual('next', read_json(workspace / 'register' / 'subjects' / 'mobile-onboarding.json')['horizon'], 'horizon of the subject')
        self.assertTrue((workspace / 'register' / 'commitments' / '2026' / 'C-2026-001.json').exists(), 'the commitment was not recorded')
        self.assertTrue(filed(workspace, 'steering committee.md').exists(), 'the note is not filed')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_a_note_listed_as_processed_that_is_not_in_the_inbox_makes_the_proposal_refused_before_any_write(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        add_inbox_note(workspace, 'steering committee.md')
        absent = ['call with the sponsor.txt', '..\\settings.json', 'done']
        set_proposal(workspace, {'collected_at': '2026-03-02T08:30:00+01:00', 'operations': [subject_operation()],
                                 'notes_processed': ['steering committee.md', *absent]})

        assert_refused(self, workspace, *(re.escape(f"the note '{note}' is not in the inbox") for note in absent))

    def test_after_apply_the_collect_state_holds_the_time_of_the_collect_how_far_each_source_was_read_with_its_item_count_and_the_sources_not_covered(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, collect_proposal(operations=[subject_operation()]))

        applied(self, workspace, '-Today', '2026-03-02')

        state = collect_state(workspace)
        self.assertEqual('2026-03-02T08:30:00+01:00', state['collected_at'], 'time of the collect')
        self.assertEqual(['notes', 'mail'], list(state['sources']), 'sources read')
        notes, mail = state['sources']['notes'], state['sources']['mail']
        self.assertEqual(('2026-03-02T08:30:00+01:00', 2), (notes['cutoff'], notes['items']), 'cutoff and items read from the notes')
        self.assertEqual(('2026-03-02T08:12:00+01:00', 14), (mail['cutoff'], mail['items']), 'cutoff and items read from the mail')
        self.assertEqual('2026-03-02T08:30:00+01:00', mail['collected_at'], 'time of the collect that read the mail')
        self.assertEqual(['tracker'], state['not_covered'], 'sources not covered, a list')

    def test_a_source_the_next_proposal_did_not_read_keeps_its_previous_cutoff_in_the_collect_state(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, collect_proposal(operations=[subject_operation()]))
        applied(self, workspace, '-Today', '2026-03-02')
        set_proposal(workspace, collect_proposal(collected_at='2026-03-03T08:45:00+01:00',
                                                 sources_read=[{'source': 'notes', 'cutoff': '2026-03-03T08:45:00+01:00', 'items': 1}],
                                                 sources_not_covered=['mail', 'tracker'], operations=[subject_operation()]))

        applied(self, workspace, '-Today', '2026-03-03')

        state = collect_state(workspace)
        notes, mail = state['sources']['notes'], state['sources']['mail']
        self.assertEqual('2026-03-03T08:45:00+01:00', state['collected_at'], 'time of the collect')
        self.assertEqual(('2026-03-03T08:45:00+01:00', 1), (notes['cutoff'], notes['items']), 'cutoff and items read from the notes')
        self.assertEqual(('2026-03-02T08:12:00+01:00', 14), (mail['cutoff'], mail['items']), 'cutoff and items read from the mail')
        self.assertEqual('2026-03-02T08:30:00+01:00', mail['collected_at'], 'time of the collect that read the mail')
        self.assertEqual(['mail', 'tracker'], state['not_covered'], 'sources not covered')

    def test_a_time_of_the_collect_or_a_cutoff_that_does_not_carry_its_utc_offset_is_refused(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, collect_proposal(collected_at='2026-03-02T08:30:00', operations=[subject_operation()], sources_read=[
            {'source': 'notes', 'cutoff': '2026-03-02', 'items': 2},
            {'source': 'mail', 'cutoff': '2026-02-30T08:12:00+01:00', 'items': 14}]))

        kind = 'must be a date and time with its UTC offset (as 2026-03-02T08:30:00+01:00)'
        assert_refused(self, workspace, *(re.escape(reason) for reason in (
            f"field 'collected_at' {kind}, not '2026-03-02T08:30:00'",
            f"field 'sources_read.cutoff' {kind}, not '2026-03-02'",
            f"field 'sources_read.cutoff' {kind}, not '2026-02-30T08:12:00+01:00'")))

    def test_a_source_that_the_connections_do_not_declare_is_refused_whether_read_or_not_covered(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, collect_proposal(sources_read=[{'source': 'email', 'cutoff': '2026-03-02T08:12:00+01:00', 'items': 14}],
                                                 sources_not_covered=['tracker', 'wiki']))

        assert_refused(self, workspace, *(re.escape(f"source '{source}' is not declared in connections.json, which declares: notes, mail, tracker, chat")
                                          for source in ('email', 'wiki')))

    def test_the_collect_state_keeps_each_utc_offset_and_native_timestamp_precision(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, collect_proposal(collected_at='2026-03-02T07:30:00Z', operations=[subject_operation()],
                                                 sources_read=[{'source': 'mail', 'cutoff': '2026-03-01T23:12:00.1234567-05:00', 'items': 14}]))

        applied(self, workspace, '-Today', '2026-03-02')

        state = collect_state(workspace)
        self.assertEqual('2026-03-02T07:30:00+00:00', state['collected_at'], 'time of the collect')
        self.assertEqual('2026-03-01T23:12:00.1234567-05:00', state['sources']['mail']['cutoff'], 'cutoff of the mail')
        self.assertEqual('2026-03-02T07:30:00+00:00', state['sources']['mail']['collected_at'], 'time of the collect that read the mail')

    def test_the_unclassified_items_of_a_proposal_are_added_to_the_unclassified_list_each_with_its_source_and_the_date_it_was_collected_earlier_items_stay(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, collect_proposal(unclassified=[
            {'source': 'mail from the tech lead, 2026-02-27', 'text': 'Asks who owns the branch kiosk pilot.'},
            {'source': 'tracker ticket KSK-12', 'text': 'The kiosk vendor contract\r\n  is up for renewal in June.'}]))
        first = po(workspace, 'apply', '-Today', '2026-03-02')
        set_proposal(workspace, collect_proposal(collected_at='2026-03-03T23:30:00-05:00', unclassified=[
            {'source': 'mail from the sponsor, 2026-03-03', 'text': 'Mentions a possible merger of two branches.'}]))

        run = po(workspace, 'apply', '-Today', '2026-03-04')

        self.assertEqual(0, first.returncode, f'exit code of the first apply, with output: {first.stdout}')
        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        items = [line for line in (workspace / 'state' / 'unclassified.md').read_text(encoding='utf-8').splitlines() if line]
        self.assertEqual(['- 2026-03-02 | mail from the tech lead, 2026-02-27 | Asks who owns the branch kiosk pilot.',
                          '- 2026-03-02 | tracker ticket KSK-12 | The kiosk vendor contract is up for renewal in June.',
                          '- 2026-03-03 | mail from the sponsor, 2026-03-03 | Mentions a possible merger of two branches.'], items,
                         'items of the unclassified list')

    def test_an_unclassified_list_the_po_edited_by_hand_keeps_its_content_as_it_is_and_the_new_items_start_on_their_own_line(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        edited = 'Sorted on Monday.\r\n- 2026-02-27 | call with the sponsor | Asks about the kiosks.'
        write_file(workspace / 'state' / 'unclassified.md', edited)
        set_proposal(workspace, collect_proposal(unclassified=[
            {'source': 'mail from the tech lead, 2026-02-27', 'text': 'Asks who owns the branch kiosk pilot.'}]))

        applied(self, workspace, '-Today', '2026-03-02')

        # The new item ends with the system's line end, as every line the kit writes.
        expected = f'{edited}{os.linesep}- 2026-03-02 | mail from the tech lead, 2026-02-27 | Asks who owns the branch kiosk pilot.{os.linesep}'
        self.assertEqual(expected, (workspace / 'state' / 'unclassified.md').read_bytes().decode('utf-8'), 'unclassified list')

    def test_a_proposal_with_no_operation_but_with_notes_cutoffs_or_unclassified_items_is_valid_and_is_settled_the_same_way(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        add_inbox_note(workspace, 'steering committee.md')
        set_proposal(workspace, collect_proposal(notes_processed=['steering committee.md'], unclassified=[
            {'source': 'inbox note steering committee.md', 'text': 'Mentions a possible merger of two branches.'}]))

        preview = po(workspace, 'preview')
        run = po(workspace, 'apply', '-Today', '2026-03-02')

        self.assertEqual(0, preview.returncode, f'exit code of preview, with output: {preview.stdout}')
        self.assertEqual(0, run.returncode, f'exit code of apply, with output: {run.stdout}')
        self.assertTrue(filed(workspace, 'steering committee.md').exists(), 'the note is not filed')
        self.assertEqual(14, collect_state(workspace)['sources']['mail']['items'], 'items read from the mail')
        self.assertIn('a possible merger of two branches', (workspace / 'state' / 'unclassified.md').read_text(encoding='utf-8'), 'unclassified list')
        self.assertEqual([], list((workspace / 'register').rglob('*.json')), 'records written')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_a_proposal_with_no_operation_and_no_collect_to_settle_is_refused_and_so_is_a_selection_of_lines_it_does_not_have(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        for empty in ({'operations': []}, {'collected_at': ' '}):
            with self.subTest(proposal=empty):
                set_proposal(workspace, empty)
                assert_refused(self, workspace, re.escape('The proposal holds no operation and settles no collect'))

        set_proposal(workspace, collect_proposal())
        before = snapshot(workspace)
        run = po(workspace, 'apply', '1')
        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn("- '1' is not a line of the proposal, which has no line.", run.stdout, 'reason')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_the_records_the_filed_notes_the_collect_state_and_the_unclassified_list_of_one_apply_are_committed_together(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        add_inbox_note(workspace, 'steering committee.md')
        git(workspace, 'add', '-A', 'inbox')
        git(workspace, 'commit', '-q', '-m', 'A note saved before it was read')
        add_inbox_note(workspace, 'call with the sponsor.txt')
        set_proposal(workspace, collect_proposal(
            notes_processed=['steering committee.md', 'call with the sponsor.txt'],
            unclassified=[{'source': 'inbox note call with the sponsor.txt', 'text': 'Mentions a possible merger of two branches.'}],
            operations=[subject_operation()]))
        head = git(workspace, 'rev-parse', 'HEAD')

        applied(self, workspace, '-Today', '2026-03-02')

        self.assertEqual(head, git(workspace, 'rev-parse', 'HEAD~1'), 'the commit before the last one')
        last = committed(workspace)
        for path in ('register/subjects/mobile-onboarding.json', 'inbox/done/2026-03/steering committee.md',
                     'inbox/done/2026-03/call with the sponsor.txt', 'state/last-collect.json', 'state/unclassified.md'):
            self.assertIn(path, last, 'the last commit lacks a file')
        self.assertNotIn('state/proposal.json', last, 'the proposal was committed')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_preview_shows_under_the_operations_table_the_notes_that_will_be_filed_the_sources_read_with_their_counts_the_sources_not_covered_and_the_unclassified_items(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        add_inbox_note(workspace, 'steering committee.md')
        set_proposal(workspace, collect_proposal(
            notes_processed=['steering committee.md'], operations=[subject_operation()],
            unclassified=[{'source': 'mail from the tech lead, 2026-02-27', 'text': 'Asks who owns\r\nthe branch kiosk pilot.'}]))
        before = snapshot(workspace)

        run = po(workspace, 'preview')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        parts = re.split(r'(?m)^\| 1 .*$', run.stdout, maxsplit=1)
        self.assertEqual(2, len(parts), f'line 1 of the table, with output: {run.stdout}')
        under = parts[1]
        self.assertRegex(under, r'(?i)Collect of 2026-03-02T08:30:00\+01:00', 'under the table')
        self.assertRegex(under, r'(?i)Notes to file:\s*\n- steering committee\.md', 'under the table')
        self.assertRegex(under, r'(?i)Sources read:\s*\n- notes: 2 item\(s\), up to 2026-03-02T08:30:00\+01:00\s*\n'
                                r'- mail: 14 item\(s\), up to 2026-03-02T08:12:00\+01:00', 'under the table')
        self.assertRegex(under, r'(?i)Sources not covered:\s*\n- tracker', 'under the table')
        self.assertRegex(under, r'(?i)Unclassified items:\s*\n- mail from the tech lead, 2026-02-27 \| Asks who owns the branch kiosk pilot\.',
                         'under the table')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_a_source_whose_cap_was_reached_is_shown_as_such_by_preview_and_by_apply_and_the_collect_state_says_so_until_a_collect_reads_the_source_to_its_end(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, collect_proposal(sources_read=[
            {'source': 'notes', 'cutoff': '2026-03-02T08:30:00+01:00', 'items': 2},
            {'source': 'mail', 'cutoff': '2026-03-01T17:40:00+01:00', 'items': 50, 'cap_reached': True}]))

        preview = po(workspace, 'preview')
        run = po(workspace, 'apply', '-Today', '2026-03-02')

        said = re.escape(', cap reached: the rest waits for the next collect')
        self.assertRegex(preview.stdout, r'(?i)- notes: 2 item\(s\), up to 2026-03-02T08:30:00\+01:00\s*\n'
                                         r'- mail: 50 item\(s\), up to 2026-03-01T17:40:00\+01:00' + said, 'sources read, as preview shows them')
        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?i)- read notes up to 2026-03-02T08:30:00\+01:00: 2 item\(s\)\s*\n'
                                     r'- read mail up to 2026-03-01T17:40:00\+01:00: 50 item\(s\)' + said, 'sources read, as apply says them')
        sources = collect_state(workspace)['sources']
        self.assertIs(True, sources['mail']['cap_reached'], 'cap reached for the mail')
        self.assertIs(False, sources['notes']['cap_reached'], 'cap reached for the notes')

        set_proposal(workspace, collect_proposal(collected_at='2026-03-03T08:30:00+01:00',
                                                 sources_read=[{'source': 'mail', 'cutoff': '2026-03-03T08:30:00+01:00', 'items': 7}]))
        run = po(workspace, 'apply', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code of the next apply, with output: {run.stdout}')
        self.assertIs(False, collect_state(workspace)['sources']['mail']['cap_reached'], 'cap reached for the mail, once read to its end')

    def test_a_cap_reached_that_is_not_stated_as_true_or_false_is_refused(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, collect_proposal(sources_read=[
            {'source': 'mail', 'cutoff': '2026-03-01T17:40:00+01:00', 'items': 50, 'cap_reached': 'yes'}]))

        assert_refused(self, workspace, re.escape("field 'sources_read.cap_reached' must be true or false, not 'yes'"))

    def test_a_collect_that_filed_no_note_read_no_source_and_held_nothing_unclassified_is_previewed_as_such_and_settled(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'collected_at': '2026-03-02T08:30:00+01:00'})

        preview = po(workspace, 'preview')
        run = po(workspace, 'apply', '-Today', '2026-03-02')

        self.assertEqual(0, preview.returncode, f'exit code of preview, with output: {preview.stdout}')
        for part in ('Notes to file', 'Sources read', 'Sources not covered', 'Unclassified items'):
            self.assertRegex(preview.stdout, f'(?i){part}: none', 'output of preview')
        self.assertEqual(0, run.returncode, f'exit code of apply, with output: {run.stdout}')
        self.assertEqual('2026-03-02T08:30:00+01:00', collect_state(workspace)['collected_at'], 'time of the collect')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_a_collect_with_accents_is_previewed_and_settled_with_its_accents_intact_in_files_written_as_utf8_without_a_byte_order_mark(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        note = ACCENTS['notes_processed'][0]
        item = ACCENTS['unclassified'][0]
        add_inbox_note(workspace, note)
        set_proposal(workspace, 'collect.proposal.json')

        preview = po(workspace, 'preview')
        run = po(workspace, 'apply', '-Today', '2026-03-02')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn(f'- {note}', preview.stdout, 'note shown by preview')
        self.assertIn(f"- {item['source']} | {item['text']}", preview.stdout, 'unclassified item shown by preview')
        self.assertTrue(filed(workspace, note).exists(), 'the note is not filed')
        for name in ('unclassified.md', 'last-collect.json'):
            written = (workspace / 'state' / name).read_bytes()
            self.assertFalse(written.startswith(b'\xef\xbb\xbf'), f'{name} starts with a byte order mark')
            written.decode('utf-8')
        listed = (workspace / 'state' / 'unclassified.md').read_bytes().decode('utf-8')
        self.assertEqual(f"- 2026-03-02 | {item['source']} | {item['text']}", listed.strip(), 'unclassified list')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_what_a_proposal_says_of_its_collect_is_validated_like_its_operations_one_reason_per_problem(self):
        """Ported from settle.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'sources_read': [{'source': 'mail', 'items': 'many', 'pages': 3}], 'sources_not_covered': 'tracker',
                                 'note_processed': ['steering committee.md'], 'unclassified': [{'text': 'Who owns the branch kiosk pilot?'}],
                                 'operations': [subject_operation(), subject_operation(kind='project')]})

        assert_refused(self, workspace, *(re.escape(reason) for reason in (
            "- unknown field 'sources_read.pages'",
            "- field 'sources_read.items' must be a whole number, not 'many'",
            "- missing required field 'sources_read.cutoff'",
            "- field 'sources_not_covered' must be a list",
            "- unknown field 'note_processed'",
            "- missing required field 'unclassified.source'",
            "- missing required field 'collected_at'",
            "- Line 2: field 'kind' is 'project'")))


if __name__ == '__main__':
    unittest.main()
