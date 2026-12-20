"""The lighter validation mode: the plain facts of a proposal are applied at once, and the lines that
wait for the PO stay pending until the PO applies or drops them. Ported from plain.tests.ps1."""
import re
import subprocess
import unittest

from helpers import (add_inbox_note, applied, new_workspace, po, read_json, record_operation, set_proposal, snapshot,
                     subject_operation, update_operation, workspace_with_subject)
from test_subject import set_settings
from test_view import committed, unsaved


def interpreted_operation(kind, **fields):
    """One valid operation creating a record that holds a reading of its source."""
    operation = subject_operation(**fields) if kind == 'subject' else record_operation(kind, **fields)
    return dict(operation, interpreted=True)


def records_written(workspace):
    """The identifiers of the records of the register, in order, on one line."""
    return ' '.join(sorted((path.stem for path in (workspace / 'register').rglob('*.json')), key=str.lower))


def pending_operations(workspace):
    return read_json(workspace / 'state' / 'proposal.json')['operations']


def record(workspace, *path):
    return read_json(workspace.joinpath('register', *path))


def git(workspace, *args):
    return subprocess.run(['git', '-C', str(workspace), *args], capture_output=True, encoding='utf-8', check=True).stdout


class PlainTests(unittest.TestCase):
    def test_apply_plain_records_the_plain_facts_and_keeps_the_interpreted_lines_pending_where_preview_shows_them_numbered_from_1(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [
            interpreted_operation('decision', title='Choose the branches of the pilot', needed_from='the sponsor'),
            record_operation('commitment', title='Send the security file of the pilot', owner='the architect'),
            interpreted_operation('risk', title='The pilot branches may not be staffed', evidence_level='hypothesis')]})

        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('C-2026-001 mobile-onboarding', records_written(workspace), 'records of the register')
        self.assertEqual('the architect', record(workspace, 'commitments', '2026', 'C-2026-001.json')['owner'], 'owner of the commitment recorded')
        self.assertRegex(run.stdout, '(?im)^- create commitment C-2026-001$', 'what was recorded')
        self.assertRegex(run.stdout, r'(?im)^Waiting for the PO: 2 line\(s\), still pending\.', 'what waits')
        self.assertEqual(['Choose the branches of the pilot', 'The pilot branches may not be staffed'],
                         [line['fields']['title'] for line in pending_operations(workspace)], 'lines still pending')
        self.assertEqual(['?? state/proposal.json'], unsaved(workspace), 'changes left out of the commit')

        preview = po(workspace, 'preview')

        self.assertEqual(0, preview.returncode, f'exit code of preview, with output: {preview.stdout}')
        self.assertRegex(preview.stdout, r'(?i)Pending proposal: 2 operation\(s\)', 'output of preview')
        self.assertRegex(preview.stdout, r'(?im)^\| 1 +\| create +\| decision +\| Choose the branches of the pilot ', 'first line that waits')
        self.assertRegex(preview.stdout, r'(?im)^\| 2 +\| create +\| risk +\| The pilot branches may not be staffed ', 'second line that waits')

    def test_a_plain_fact_attached_to_the_subject_that_an_interpreted_line_creates_waits_with_it_and_is_recorded_under_that_subject_once_the_po_accepts(self):
        """Ported from plain.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [
            subject_operation(),
            interpreted_operation('subject', title='Branch appointment booking'),
            record_operation('commitment', title='Send the onboarding figures', subject='line 1'),
            record_operation('commitment', title='List the branches that take appointments', subject='line 2'),
            interpreted_operation('risk', title='The onboarding pilot may slip', subject='line 1')]})

        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('C-2026-001 mobile-onboarding', records_written(workspace), 'records of the register')
        self.assertEqual('Send the onboarding figures', record(workspace, 'commitments', '2026', 'C-2026-001.json')['title'], 'commitment recorded')
        self.assertRegex(run.stdout, r'(?im)^Waiting for the PO: 3 line\(s\), still pending\.', 'what waits')
        # A line that waits names its subject as the proposal left pending can find it: by the new number
        # of the line that creates it, or by the identifier it received when its line was applied.
        pending = pending_operations(workspace)
        self.assertEqual(['Branch appointment booking', 'List the branches that take appointments', 'The onboarding pilot may slip'],
                         [line['fields']['title'] for line in pending], 'lines still pending')
        self.assertEqual('line 1', pending[1]['fields']['subject'], 'subject of the commitment that waits')
        self.assertEqual('mobile-onboarding', pending[2]['fields']['subject'], 'subject of the risk that waits')

        run = po(workspace, 'apply', '-Today', '2026-03-04')

        self.assertEqual(0, run.returncode, f'exit code of the later apply, with output: {run.stdout}')
        self.assertEqual('branch-appointment-booking', record(workspace, 'commitments', '2026', 'C-2026-002.json')['subject'],
                         'subject of the commitment recorded later')
        self.assertEqual('mobile-onboarding', record(workspace, 'risks', 'R-2026-001.json')['subject'], 'subject of the risk recorded later')

    def test_a_line_that_waits_is_recorded_later_with_every_value_it_held_a_list_of_one_item_a_group_of_fields_an_apostrophe(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_settings(workspace, gates=['architecture review'], objectives=[{'number': 1, 'title': 'Halve the time to open an account'}])
        gates = dict(update_operation('mobile-onboarding', gates=[{'name': 'architecture review', 'state': 'planned'}],
                                      next_step="Await the sponsor's answer"), interpreted=True)
        set_proposal(workspace, {'operations': [
            record_operation('commitment'), gates, interpreted_operation('commitment', title='Book the committee room', objectives=[1])]})

        plain = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')
        run = po(workspace, 'apply', '-Today', '2026-03-04')

        self.assertEqual(0, plain.returncode, f'exit code of apply plain, with output: {plain.stdout}')
        self.assertEqual(0, run.returncode, f'exit code of the later apply, with output: {run.stdout}')
        subject = record(workspace, 'subjects', 'mobile-onboarding.json')
        self.assertEqual(['architecture review: planned'], [f"{gate['name']}: {gate['state']}" for gate in subject['gates']], 'gates of the subject')
        self.assertEqual("Await the sponsor's answer", subject['next_step'], 'next step of the subject')
        self.assertEqual('inbox/call-with-the-tech-lead.md', subject['history'][-1]['source']['where'], 'source of the change')
        self.assertEqual([1], record(workspace, 'commitments', '2026', 'C-2026-002.json')['objectives'], 'objectives of the commitment, a list')

    def test_a_plain_update_waits_with_the_interpreted_update_of_the_same_record_so_that_what_is_recorded_without_asking_never_breaks_a_rule_of_the_check(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_records(self)
        set_proposal(workspace, {'operations': [
            update_operation('D-2026-001', status='taken'),
            dict(update_operation('D-2026-001', decided_by='the sponsor'), interpreted=True),
            update_operation('C-2026-001', due_date='2026-04-10')]})

        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('pending', record(workspace, 'decisions', '2026', 'D-2026-001.json')['status'], 'status of the decision')
        self.assertEqual('2026-04-10', record(workspace, 'commitments', '2026', 'C-2026-001.json')['due_date'], 'due date of the commitment')
        self.assertRegex(run.stdout, r'(?im)^Waiting for the PO: 2 line\(s\), still pending\.', 'what waits')
        self.assertRegex(run.stdout, r'(?i)Check: 0 error\(s\)', 'check')

        run = po(workspace, 'apply', '-Today', '2026-03-04')

        self.assertEqual(0, run.returncode, f'exit code of the later apply, with output: {run.stdout}')
        self.assertEqual('taken', record(workspace, 'decisions', '2026', 'D-2026-001.json')['status'], 'status of the decision once the PO accepts')

    def test_the_pos_own_change_to_a_subject_is_recorded_and_the_scores_proposed_for_it_wait_though_both_update_the_same_subject_when_the_change_holds_on_its_own(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_subject(self)
        scores = dict(update_operation('mobile-onboarding', value_score=4, value_reason='It halves the time to open an account.',
                                       feasibility_score=3, feasibility_reason='The data is at hand.'), interpreted=True)
        set_proposal(workspace, {'operations': [update_operation('mobile-onboarding', horizon='next'), scores]})

        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        subject = record(workspace, 'subjects', 'mobile-onboarding.json')
        self.assertEqual('next', subject['horizon'], "horizon of the subject, the PO's change")
        self.assertIsNone(subject.get('value_score'), "the scores are recorded without the PO's yes")
        self.assertRegex(run.stdout, r'(?im)^Waiting for the PO: 1 line\(s\), still pending\.', 'what waits')
        pending = pending_operations(workspace)
        self.assertEqual(('update', 'mobile-onboarding', 4), (pending[0]['op'], pending[0]['id'], pending[0]['fields']['value_score']),
                         'the scores still pending')

        run = po(workspace, 'apply', '-Today', '2026-03-04')

        self.assertEqual(0, run.returncode, f'exit code of the later apply, with output: {run.stdout}')
        subject = record(workspace, 'subjects', 'mobile-onboarding.json')
        self.assertEqual((4, 'next'), (subject['value_score'], subject['horizon']), 'the scores once the PO accepts')

    def test_a_plain_fact_that_updates_or_supersedes_a_record_waits_when_a_line_that_waits_does_so_too_whatever_their_order(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_records(self)
        set_proposal(workspace, {'operations': [
            update_operation('C-2026-001', due_date='2026-04-10'),
            interpreted_operation('subject', title='Branch appointment booking'),
            record_operation('decision', title='Hand the figures over to the branch network', subject='line 2', supersedes='C-2026-001'),
            record_operation('risk', title='The figures may come late')]})

        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('C-2026-001 D-2026-001 mobile-onboarding R-2026-001', records_written(workspace), 'records of the register')
        commitment = record(workspace, 'commitments', '2026', 'C-2026-001.json')
        self.assertEqual(('2026-03-20', 'open'), (commitment['due_date'], commitment['status']), 'due date and status of the commitment')
        self.assertRegex(run.stdout, r'(?im)^Waiting for the PO: 3 line\(s\), still pending\.', 'what waits')

        run = po(workspace, 'apply', '-Today', '2026-03-04')

        self.assertEqual(0, run.returncode, f'exit code of the later apply, with output: {run.stdout}')
        commitment = record(workspace, 'commitments', '2026', 'C-2026-001.json')
        self.assertEqual(('2026-04-10', 'superseded', 'D-2026-002'), (commitment['due_date'], commitment['status'], commitment['superseded_by']),
                         'the commitment once the PO accepts')
        self.assertEqual('branch-appointment-booking', record(workspace, 'decisions', '2026', 'D-2026-002.json')['subject'],
                         'subject of the decision recorded later')

    def test_the_collect_is_settled_once_when_the_plain_facts_are_applied_applying_the_lines_that_wait_later_files_no_note_and_moves_no_cutoff(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_collected_proposal(workspace, [record_operation('commitment', title='Send the security file of the pilot'),
                                           interpreted_operation('decision', title='Choose the branches of the pilot')])

        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertTrue((workspace / 'inbox' / 'done' / '2026-03' / 'pilot preparation.md').exists(), 'the note is not filed')
        self.assertFalse((workspace / 'inbox' / 'pilot preparation.md').exists(), 'the note is still in the inbox')
        self.assertRegex(run.stdout, '(?i)settle the collect', 'the collect settled, as apply says it')
        self.assertRegex(run.stdout, '(?i)file note', 'the note filed, as apply says it')
        self.assertEqual('2026-03-03T08:30:00+01:00', read_json(workspace / 'state' / 'last-collect.json')['sources']['notes']['cutoff'],
                         'cutoff of the notes')
        self.assertEqual(['operations'], list(read_json(workspace / 'state' / 'proposal.json')), 'what the proposal left pending holds')
        last = committed(workspace)
        for path in ('register/commitments/2026/C-2026-001.json', 'inbox/done/2026-03/pilot preparation.md', 'state/last-collect.json',
                     'state/unclassified.md'):
            self.assertIn(path, last, 'the last commit lacks a file')
        settled = snapshot(workspace / 'inbox')
        state = [(workspace / 'state' / name).read_bytes() for name in ('last-collect.json', 'unclassified.md')]

        run = po(workspace, 'apply', '-Today', '2026-04-02')

        self.assertEqual(0, run.returncode, f'exit code of the later apply, with output: {run.stdout}')
        self.assertEqual('C-2026-001 D-2026-001 mobile-onboarding', records_written(workspace), 'records of the register')
        self.assertNotRegex(run.stdout, '(?i)settle the collect|file note', 'the later apply settled a collect again')
        self.assertEqual(settled, snapshot(workspace / 'inbox'), 'files of the inbox after the later apply')
        self.assertEqual(state, [(workspace / 'state' / name).read_bytes() for name in ('last-collect.json', 'unclassified.md')],
                         'collect state and unclassified list after the later apply')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_a_morning_collect_over_lines_that_still_wait_carries_them_first_unchanged_apply_plain_records_its_plain_facts_and_leaves_the_old_and_the_new_waiting_lines_pending(self):
        """Ported from plain.tests.ps1."""
        def estimate(line, days):
            return {'op': 'update', 'id': line, 'interpreted': True, 'source': {'where': 'inbox/steering-notes.md', 'read_on': '2026-03-02'},
                    'fields': {'estimated_effort': days}}

        # Monday: the PO's commitment is recorded, and its estimate waits for the PO.
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [
            record_operation('commitment', title='Draft the pilot timeline', owner='the PO', due_date='2026-03-20'), estimate('line 1', 2)]})
        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-02')
        self.assertEqual(0, run.returncode, f"exit code of Monday's apply plain, with output: {run.stdout}")
        waiting = pending_operations(workspace)

        # Tuesday's morning collect writes the line that waits first, as it was, then its own lines.
        set_collected_proposal(workspace, [*waiting, record_operation('commitment', title='Book the committee room', owner='the PO',
                                                                      due_date='2026-03-13'), estimate('line 2', 0.5)])
        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f"exit code of Tuesday's apply plain, with output: {run.stdout}")
        self.assertEqual('C-2026-001 C-2026-002 mobile-onboarding', records_written(workspace), 'records of the register')
        self.assertTrue((workspace / 'inbox' / 'done' / '2026-03' / 'pilot preparation.md').exists(), 'the note of the morning collect is not filed')
        self.assertEqual([('C-2026-001', 2), ('C-2026-002', 0.5)],
                         [(line['id'], line['fields']['estimated_effort']) for line in pending_operations(workspace)],
                         'lines still pending: the one carried over, then the new one')

    def test_when_no_line_is_a_plain_fact_apply_plain_settles_the_collect_records_nothing_and_leaves_every_line_pending_asked_again_it_writes_nothing(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_collected_proposal(workspace, [interpreted_operation('decision', title='Choose the branches of the pilot'),
                                           interpreted_operation('risk', title='The pilot branches may not be staffed')])

        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('mobile-onboarding', records_written(workspace), 'records of the register')
        self.assertTrue((workspace / 'inbox' / 'done' / '2026-03' / 'pilot preparation.md').exists(), 'the note is not filed')
        self.assertRegex(run.stdout, r'(?im)^Waiting for the PO: 2 line\(s\), still pending\.', 'what waits')
        before = snapshot(workspace)
        head = git(workspace, 'rev-parse', 'HEAD')

        # Through the launcher, a save that succeeds writes the day page again: -DeferMorning leaves it to the next morning.
        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03', '-DeferMorning')

        self.assertEqual(0, run.returncode, f'exit code when asked again, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?im)^No plain fact to record: the 2 line\(s\) of the proposal wait for the PO\.', 'output when asked again')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace when asked again')
        self.assertEqual(head, git(workspace, 'rev-parse', 'HEAD'), 'last commit when asked again')

    def test_when_every_line_is_a_plain_fact_apply_plain_applies_the_proposal_whole_and_no_proposal_stays_pending(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_collected_proposal(workspace, [record_operation('commitment', title='Send the security file of the pilot')])

        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('C-2026-001 mobile-onboarding', records_written(workspace), 'records of the register')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending')
        self.assertNotRegex(run.stdout, '(?i)Waiting for the PO', 'a line is said to wait')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_the_lines_that_wait_are_applied_later_as_any_proposal_is_whole_or_the_lines_the_po_keeps(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_waiting_lines(self)

        run = po(workspace, 'apply', '-Today', '2026-03-04')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('C-2026-001 D-2026-001 mobile-onboarding R-2026-001', records_written(workspace), 'records of the register')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

        workspace = workspace_with_waiting_lines(self)

        run = po(workspace, 'apply', '2', '-Today', '2026-03-04')

        self.assertEqual(0, run.returncode, f'exit code of the selection, with output: {run.stdout}')
        self.assertEqual('C-2026-001 mobile-onboarding R-2026-001', records_written(workspace), 'records of the register after the selection')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending after the selection')

    def test_apply_none_drops_every_line_that_waits_nothing_more_is_recorded_or_committed_and_no_proposal_stays_pending(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_waiting_lines(self)
        head = git(workspace, 'rev-parse', 'HEAD')

        run = po(workspace, 'apply', 'none', '-Today', '2026-03-04')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?im)^Dropped: line 1, 2\.', 'output')
        self.assertEqual('C-2026-001 mobile-onboarding', records_written(workspace), 'records of the register')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending')
        self.assertEqual(head, git(workspace, 'rev-parse', 'HEAD'), 'last commit')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

        preview = po(workspace, 'preview')

        self.assertEqual(1, preview.returncode, f'exit code of preview, with output: {preview.stdout}')
        self.assertRegex(preview.stdout, r'(?i)No proposal is pending\.', 'output of preview')

    def test_apply_none_on_the_proposal_of_a_collect_drops_every_line_and_settles_the_collect_the_notes_are_filed_and_nothing_is_recorded(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_collected_proposal(workspace, [record_operation('commitment', title='Send the security file of the pilot'),
                                           interpreted_operation('decision', title='Choose the branches of the pilot')])

        run = po(workspace, 'apply', 'none', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?im)^Dropped: line 1, 2\.', 'output')
        self.assertEqual('mobile-onboarding', records_written(workspace), 'records of the register')
        self.assertTrue((workspace / 'inbox' / 'done' / '2026-03' / 'pilot preparation.md').exists(), 'the note is not filed')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'the proposal is still pending')
        self.assertEqual([], unsaved(workspace), 'changes left out of the commit')

    def test_none_and_plain_stand_alone_with_the_number_of_a_line_the_selection_is_refused_whole(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_waiting_lines(self)
        before = snapshot(workspace)

        for word in ('none', 'plain'):
            with self.subTest(word=word):
                run = po(workspace, 'apply', word, '2')

                self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
                self.assertRegex(run.stdout, r'(?i)Selection refused\. Nothing was written\.', 'output')
                self.assertRegex(run.stdout, re.escape(f"- '{word}' is not a line of the proposal, which has lines 1 to 2."), 'reason')
                self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_after_the_plain_facts_apply_plain_shows_the_lines_that_wait_as_preview_does_numbered_from_1(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_collected_proposal(workspace, [record_operation('commitment', title='Send the security file of the pilot'),
                                           interpreted_operation('decision', title='Choose the branches of the pilot')])

        run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        parts = re.split(r'(?im)^Waiting for the PO: 1 line\(s\), still pending\..*$', run.stdout, maxsplit=1)
        self.assertEqual(2, len(parts), f'what waits, with output: {run.stdout}')
        after = parts[1]
        self.assertRegex(after, r'(?i)Pending proposal: 1 operation\(s\)', 'under what waits')
        self.assertRegex(after, r'(?im)^\| 1 +\| create +\| decision +\| Choose the branches of the pilot +\| mobile-onboarding +\| fact +\| yes ',
                         'the line that waits')
        self.assertNotRegex(after, '(?i)Send the security file of the pilot', 'the line recorded is shown as waiting')
        self.assertNotRegex(after, '(?i)Collect of', 'the collect is shown as still to settle')

    def test_preview_states_the_validation_mode_of_the_settings_and_a_mode_other_than_all_or_interpreted_is_refused_by_every_command(self):
        """Ported from plain.tests.ps1."""
        workspace = workspace_with_waiting_lines(self)

        run = po(workspace, 'preview')

        self.assertRegex(run.stdout, r'(?im)^Validation mode: interpreted\.', 'output of preview in the default mode')

        set_settings(workspace, validation_mode='all')
        run = po(workspace, 'preview')

        self.assertEqual(0, run.returncode, f'exit code of preview, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?im)^Validation mode: all\.', 'output of preview in the stricter mode')

        for mode in ('none', 'Interpreted', '', None):
            set_settings(workspace, validation_mode=mode)
            before = snapshot(workspace)
            for command in ('preview', 'apply', 'check', 'view', 'export', 'verify'):
                with self.subTest(mode=mode, command=command):
                    run = po(workspace, command)

                    self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
                    self.assertIn(f"The validation mode must be 'all' or 'interpreted', not '{mode or ''}'. Nothing was done.", run.stdout, 'output')
                    self.assertEqual(before, snapshot(workspace), 'files of the workspace')


def workspace_with_records(test):
    """A workspace whose register holds the subject mobile-onboarding, the open commitment C-2026-001
    and the pending decision D-2026-001."""
    workspace = workspace_with_subject(test)
    set_proposal(workspace, {'operations': [record_operation('commitment', due_date='2026-03-20'), record_operation('decision')]})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


def set_collected_proposal(workspace, operations):
    """Leaves the proposal of a collect at Example Bank on the morning of 3 March 2026, which read one
    note of the inbox and holds one unclassified item, with these operations."""
    add_inbox_note(workspace, 'pilot preparation.md')
    set_proposal(workspace, {
        'collected_at': '2026-03-03T08:30:00+01:00',
        'sources_read': [{'source': 'notes', 'cutoff': '2026-03-03T08:30:00+01:00', 'items': 1}],
        'sources_not_covered': ['mail', 'tracker'],
        'notes_processed': ['pilot preparation.md'],
        'unclassified': [{'source': 'inbox/pilot preparation.md', 'text': 'The branch network asks who owns the queue screens.'}],
        'operations': operations})


def workspace_with_waiting_lines(test):
    """A workspace where the plain fact of a proposal was recorded on 3 March 2026, and where its two
    interpreted lines wait for the PO: a decision and a risk."""
    workspace = workspace_with_subject(test)
    set_proposal(workspace, {'operations': [
        interpreted_operation('decision', title='Choose the branches of the pilot', needed_from='the sponsor'),
        record_operation('commitment', title='Send the security file of the pilot', owner='the architect'),
        interpreted_operation('risk', title='The pilot branches may not be staffed', evidence_level='hypothesis')]})
    run = po(workspace, 'apply', 'plain', '-Today', '2026-03-03')
    test.assertEqual(0, run.returncode, f'exit code when recording the plain fact, with output: {run.stdout}')
    return workspace


if __name__ == '__main__':
    unittest.main()
