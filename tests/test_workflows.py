"""The workflows every routine stands on: the helper's context and append (tools/review.py), and
apply preserve, which applies the lines the PO approved and keeps the rest pending. From the work
machine's test of its workflows, in a workspace of the kit's own, with no parent folder."""
from copy import deepcopy
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

from helpers import KIT, new_workspace, read_page, register, succeeded

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('review', KIT / 'workspace-template/tools/review.py')
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)
NOW = '2026-11-17T09:00:00+07:00'


def operation(kind, title, **fields):
    """A create line of a proposal, interpreted, on the project Mobile onboarding."""
    values = dict(title=title, subject='mobile-onboarding', date_of_fact='2026-11-17',
                  evidence_level='reported', source={'where': 'fixture conversation', 'read_on': '2026-11-17'})
    if kind == 'subject':
        values.pop('subject')
        values.pop('date_of_fact')
        values.update(kind='product', horizon='now', clearance='pending')
    if kind == 'decision':
        values['status'] = 'pending'
    values.update(fields)
    return dict(op='create', type=kind, interpreted=True, fields=values)


def update(record, **fields):
    return dict(op='update', id=record, interpreted=True, source={'where': 'fixture', 'read_on': '2026-11-17'}, fields=fields)


class Workflows(unittest.TestCase):
    def setUp(self):
        self.ws = new_workspace(self)
        self.project = self.ws.parent / 'projects' / 'mobile-onboarding'
        self.project.mkdir(parents=True)
        settings = review.read(self.ws / 'settings.json')
        settings.update(timezone='SE Asia Standard Time', per_source_cap=2,
                        project_folders=[{'folder': str(self.project), 'subject': 'mobile-onboarding'}])
        review.write(self.ws / 'settings.json', settings)
        self.git('commit', '-qam', 'Fixture settings')
        self.proposal(operations=[operation('subject', 'Mobile onboarding', notes='Historical source, current outcome unknown.'),
                                  operation('subject', 'Payments API contribution', horizon='next')])
        self.reg('apply')

    def git(self, *args):
        return review.run('git', '-C', str(self.ws), *args)

    def proposal(self, **value):
        review.write(self.ws / 'state/proposal.json', value)

    def pending(self):
        return review.read(self.ws / 'state/proposal.json')

    def helper(self, *args, success=True):
        """Runs the workspace's helper by its full path, as a routine does: global arguments first."""
        result = subprocess.run([sys.executable, '-B', str(self.ws / 'tools/review.py'), *args],
                                capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.assertEqual(success, result.returncode == 0, result.stdout + result.stderr)
        return json.loads(result.stdout) if success else result.stdout + result.stderr

    def reg(self, *args, success=True, now=NOW):
        result = register(self.ws, *args, '-Now', now)
        self.assertEqual(success, result.returncode == 0, result.stdout)
        return result.stdout

    # --- context ----------------------------------------------------------------------------------

    def test_context_prints_what_the_kit_knows_of_the_subject_of_a_project_folder_and_writes_nothing(self):
        preparation = self.git('rev-parse', 'HEAD')
        self.proposal(operations=[update('mobile-onboarding', next_step='Agree the pilot branches')])
        self.reg('apply')
        state = {
            'daily-review.json': {'status': 'complete', 'register_commit': preparation, 'preparation_cutoff': NOW},
            'questions.json': {'questions': [
                {'about': 'mobile-onboarding', 'question': 'Who signs the pilot off?', 'recommended': 'The sponsor.', 'added': '2026-11-16'},
                {'about': 'payments-api-contribution', 'question': 'Which API first?', 'recommended': 'Accounts.', 'added': '2026-11-16'}]},
            'calendar.json': {'read_at': NOW, 'from': '2026-11-14', 'to': '2026-12-01', 'meetings': [], 'absences': []},
            'last-collect.json': {'collected_at': NOW, 'not_covered': ['mail'], 'sources': {'notes': {'cutoff': NOW, 'items': 1}}},
        }
        for name, value in state.items():
            review.write(self.ws / 'state' / name, value)
        self.proposal(operations=[operation('decision', 'Unapproved option'),
                                  operation('commitment', 'Draft the API list', subject='payments-api-contribution')])
        self.git('add', '-A')
        self.git('commit', '-qm', 'Fixture state')
        proposal = (self.ws / 'state/proposal.json').read_bytes()

        # Started in a folder under the project folder: the project of that folder only.
        context = self.helper('--from', str(self.project / 'documentation'), 'context')

        self.assertEqual(['mobile-onboarding'], context['scope'])
        self.assertEqual(['mobile-onboarding'], [r['id'] for r in context['committed_records']])
        self.assertIn('current outcome unknown', context['committed_records'][0]['notes'])
        self.assertNotIn('history', context['committed_records'][0])
        self.assertEqual([1], [o['line'] for o in context['pending_operations']])
        self.assertEqual(1, context['other_pending_count'])
        self.assertEqual(review.digest(self.ws / 'state/proposal.json'), context['proposal_sha256'])
        self.assertEqual(['Who signs the pilot off?'], [q['question'] for q in context['relevant_questions']])
        self.assertEqual(state['calendar.json'], context['calendar'])
        self.assertEqual(state['last-collect.json'], context['last_applied_collect'])
        self.assertEqual(state['daily-review.json'], context['review'])
        self.assertEqual(['register/subjects/mobile-onboarding.json'], context['changes_since_preparation'])
        self.assertEqual([{'folder': str(self.project.resolve()), 'subject': 'mobile-onboarding'}], context['project_paths'])

        history = self.helper('--from', str(self.project), 'context', '--history')['committed_records'][0]['history']
        self.assertEqual(('next_step', 'Agree the pilot branches'), (history[-1]['field'], history[-1]['new']))

        # Started anywhere else: every active subject. Named: that subject, whatever the folder.
        self.assertEqual(['mobile-onboarding', 'payments-api-contribution'], self.helper('--from', str(self.ws.parent), 'context')['scope'])
        payments = self.helper('--from', str(self.project), '--subject', 'payments-api-contribution', 'context')
        self.assertEqual(([2], 1), ([o['line'] for o in payments['pending_operations']], payments['other_pending_count']))
        self.assertIn('Unknown configured project.', self.helper('--subject', 'invented', 'context', success=False))

        self.assertEqual(proposal, (self.ws / 'state/proposal.json').read_bytes())
        self.assertEqual('', self.git('status', '--porcelain'), 'the helper leaves nothing to commit, its bytecode included')

    def test_a_new_subject_is_in_the_context_of_every_later_session_but_a_project_folder_keeps_to_its_own(self):
        self.proposal(operations=[operation('subject', 'Thin new subject')])
        self.reg('apply')
        helper = review.Review(self.ws)
        context = helper.context(self.ws.parent, [], False)
        self.assertIn('thin-new-subject', context['scope'])
        self.assertTrue(any(q.get('about') == 'thin-new-subject' for q in context['relevant_questions']))
        self.assertEqual(['mobile-onboarding'], helper.scope(self.project, []))

    # --- append -----------------------------------------------------------------------------------

    def test_append_merges_a_draft_after_the_lines_pending_previews_it_and_applies_nothing(self):
        draft = self.ws.parent / 'draft.json'
        review.write(draft, {'operations': [operation('commitment', 'Prepare agenda', owner='the PO')]})
        first = self.helper('append', str(draft), '--expected-proposal-hash', 'absent')
        self.assertEqual([1], first['new_lines'])
        self.proposal(operations=[operation('decision', 'Unrelated pending')])
        old = self.pending()['operations'][0]
        head = self.git('rev-parse', 'HEAD')
        expected = self.helper('context')['proposal_sha256']
        review.write(draft, {'operations': [operation('commitment', 'Prepare agenda', owner='the PO'),
                                            update('line 1', notes='Agenda drafted with the tech lead')]})

        merged = self.helper('append', str(draft), '--expected-proposal-hash', expected)

        self.assertEqual(([2, 3], False), (merged['new_lines'], merged['applied']))
        self.assertIn('Prepare agenda', merged['preview'])
        operations = self.pending()['operations']
        self.assertEqual(old, operations[0])
        self.assertEqual('line 2', operations[2]['id'], "the draft's line 1 is the proposal's line 2")
        self.assertEqual(review.digest(self.ws / 'state/proposal.json'), merged['proposal_sha256'])
        self.assertEqual(head, self.git('rev-parse', 'HEAD'), 'nothing applied')

    def test_append_refuses_a_proposal_changed_since_it_was_read_and_restores_it_byte_for_byte_after_a_draft_that_fails(self):
        self.proposal(operations=[operation('decision', 'Unrelated pending')])
        raw = (self.ws / 'state/proposal.json').read_bytes()
        draft = self.ws.parent / 'draft.json'
        review.write(draft, {'operations': [operation('commitment', 'Prepare agenda', owner='the PO')]})
        self.assertIn('Pending proposal changed', self.helper('append', str(draft), '--expected-proposal-hash', 'stale', success=False))
        self.assertEqual(raw, (self.ws / 'state/proposal.json').read_bytes())

        review.write(draft, {'operations': [operation('commitment', 'Invalid', subject='missing')]})
        self.assertIn("project 'missing' exists neither in the register",
                      self.helper('append', str(draft), '--expected-proposal-hash', review.digest(self.ws / 'state/proposal.json'), success=False))
        self.assertEqual(raw, (self.ws / 'state/proposal.json').read_bytes())

        review.write(draft, {'operations': [update('line 1', notes='A line not yet in the draft')]})
        self.assertIn('must name an earlier draft create',
                      self.helper('append', str(draft), '--expected-proposal-hash', review.digest(self.ws / 'state/proposal.json'), success=False))
        self.assertEqual(raw, (self.ws / 'state/proposal.json').read_bytes())

    # --- apply preserve ---------------------------------------------------------------------------

    def test_apply_preserve_applies_the_chosen_lines_and_keeps_the_others_pending_with_their_references_right(self):
        self.proposal(operations=[operation('decision', 'Pending first'), operation('commitment', 'Prepare context', owner='the PO'),
                                  operation('decision', 'Pending last'), update('line 2', notes='Pending estimate discussion')])
        self.reg('apply', 'preserve', '2')
        pending = self.pending()['operations']
        self.assertEqual(['Pending first', 'Pending last'], [o.get('fields', {}).get('title') for o in pending[:2]])
        # The update of the commitment line 2 created now names the record it received.
        self.assertEqual('C-2026-001', pending[2]['id'])
        self.assertTrue(pending[0]['interpreted'])
        self.assertEqual('Prepare context', review.read(self.ws / 'register/commitments/2026/C-2026-001.json')['title'])
        self.reg('preview')
        self.reg('apply', 'preserve', '1')
        self.assertEqual('Pending first', review.read(self.ws / 'register/decisions/2026/D-2026-001.json')['title'])
        self.assertEqual(2, len(self.pending()['operations']))

    def test_apply_preserve_applies_a_line_whose_source_is_a_note_already_filed_in_the_inbox(self):
        # As the capture kept the PO's notes before the wiki.
        notes = 'inbox/done/2026-11/supplier-onboarding-meeting.md'
        (self.ws / notes).parent.mkdir(parents=True)
        (self.ws / notes).write_text('I will prepare the pilot brief by 22 December 2026.\n', encoding='utf-8')
        self.proposal(operations=[operation('decision', 'Held'),
                                  operation('commitment', 'Prepare the pilot brief', owner='the PO', source={'where': notes, 'read_on': '2026-11-17'})])
        self.reg('apply', 'preserve', '2')
        self.assertEqual(notes, review.read(self.ws / 'register/commitments/2026/C-2026-001.json')['source']['where'])
        self.assertEqual('', self.git('status', '--porcelain', '--', 'inbox'), 'the note is committed with the record')

    def test_apply_preserve_refuses_a_line_that_needs_or_overlaps_a_line_left_pending_and_a_choice_of_no_line_writing_nothing(self):
        self.proposal(operations=[operation('commitment', 'Held create'), update('line 1', notes='New notes')])
        before = self.git('rev-parse', 'HEAD:register')
        raw = (self.ws / 'state/proposal.json').read_bytes()
        self.assertIn('Line 2 needs unapplied line 1', self.reg('apply', 'preserve', '2', success=False))
        self.reg('apply', 'preserve', '99', success=False)
        self.assertIn('requires explicit line numbers', self.reg('apply', 'preserve', success=False))
        self.reg('apply', 'preserve', 'plain', success=False)
        self.assertEqual(before, self.git('rev-parse', 'HEAD:register'))
        self.assertEqual(raw, (self.ws / 'state/proposal.json').read_bytes())
        held = update('mobile-onboarding', notes='Held')
        self.proposal(operations=[held, deepcopy(held) | {'fields': {'next_step': 'Agree the pilot'}}])
        self.assertIn('Line 2 overlaps pending work on mobile-onboarding', self.reg('apply', 'preserve', '2', success=False))

    def test_apply_preserve_settles_no_collect_and_no_scope_unless_told_to_settle_the_whole_of_it(self):
        connections = review.read(self.ws / 'connections.json')
        connections['mail'] = {'mode': 'folder', 'folder': 'exports/mail'}
        review.write(self.ws / 'connections.json', connections)
        self.proposal(operations=[update('mobile-onboarding', watch_list={'people': ['the tech lead']})])
        self.reg('apply')
        scope = json.loads(self.reg('readiness', 'refresh'))['scopes'][0]
        self.assertEqual('2026-11-10T09:00:00+07:00', scope['query_from'])
        review.write(self.ws / 'state/mail-matches.json',
                     [dict(id='m-1', when='2026-11-12T10:00:00+07:00', where='exports/mail/received/one.txt', scope=scope['id'])])
        receipt = json.loads(self.reg('select', 'mail', 'state/mail-matches.json', scope['id']))['scope_read']
        (self.ws / 'inbox/workshop.md').write_text('Notes of the workshop.\n', encoding='utf-8')
        self.proposal(collected_at=NOW, sources_read=[dict(source='notes', cutoff=NOW, items=1)], scope_reads=[receipt],
                      sources_not_covered=['tracker', 'chat'], notes_processed=['workshop.md'], unclassified=[],
                      operations=[operation('decision', 'Held'), operation('commitment', 'New', owner='the PO')])
        self.assertFalse((self.ws / 'state/last-collect.json').exists(), 'no collect settled yet')

        self.reg('apply', 'preserve', '2')

        pending = self.pending()
        self.assertEqual(NOW, pending['collected_at'])
        self.assertEqual([receipt], pending['scope_reads'])
        self.assertEqual(['Held'], [o['fields']['title'] for o in pending['operations']])
        self.assertFalse((self.ws / 'state/last-collect.json').exists(), 'the collect is not settled')
        self.assertTrue((self.ws / 'inbox/workshop.md').exists(), 'the note stays in the inbox, unfiled')
        self.assertEqual('2026-11-10T09:00:00+07:00', json.loads(self.reg('readiness', 'refresh'))['scopes'][0]['query_from'],
                         'the scope is read again from where it was')

        self.reg('apply', 'preserve', 'settle', '1')

        self.assertFalse((self.ws / 'state/proposal.json').exists())
        self.assertEqual(NOW, review.read(self.ws / 'state/last-collect.json')['collected_at'])
        self.assertFalse((self.ws / 'inbox/workshop.md').exists())
        self.assertEqual(receipt['cutoff'], json.loads(self.reg('readiness', 'refresh'))['scopes'][0]['query_from'])

    # --- begin, prepared, finish: the daily review's preparation ----------------------------------

    def coverage(self, cutoff=NOW):
        """One entry per source of the connections: the notes covered up to the cutoff, the others unmapped."""
        return [dict(source=s, status='covered' if s == 'notes' else 'unmapped', detail='Fixture only; no external coverage',
                     **({'from': cutoff, 'through': cutoff} if s == 'notes' else {}))
                for s in review.read(self.ws / 'connections.json')]

    def prepare(self, helper):
        helper.begin(self.ws.parent, [], NOW, False)
        path = self.ws.parent / 'coverage.json'
        review.write(path, self.coverage())
        return helper.prepared(path)

    def test_a_review_resumes_its_unfinished_preparation_and_the_next_one_sees_what_changed_between_reviews_with_no_cursor_moved(self):
        helper = review.Review(self.ws)
        self.prepare(helper)
        first = review.read(helper.state)
        cursors = (self.ws / 'state/last-collect.json').read_bytes() if (self.ws / 'state/last-collect.json').exists() else None
        helper.finish('partial', '2026-11-17T09:10:00+07:00', ['linked pending context'])
        resumed = helper.begin(self.ws.parent, [], '2026-11-17T09:15:00+07:00', False)
        self.assertTrue(resumed['resumed'])
        self.assertEqual(NOW, resumed['preparation_cutoff'], 'a resumed preparation keeps its exact cutoff')
        helper.finish('complete', '2026-11-17T09:30:00+07:00', [])
        self.assertEqual('complete', review.read(helper.state)['status'])
        self.assertEqual(cursors, (self.ws / 'state/last-collect.json').read_bytes() if (self.ws / 'state/last-collect.json').exists() else None,
                         'closing a review moves no cursor of a source')

        self.proposal(operations=[operation('commitment', 'Collected between reviews')])
        self.reg('apply')
        new = helper.begin(self.ws.parent, [], '2026-11-18T09:00:00+07:00', True)

        self.assertEqual(NOW, new['previous_preparation_cutoff'], 'the interval starts at the last preparation, not at its closing')
        self.assertIn('C-2026-001.json', self.git('diff', '--name-only', first['register_commit'], new['register_commit'], '--', 'register'))
        context = helper.context(self.ws.parent, [], False)
        self.assertTrue(any('C-2026-001.json' in p for p in context['changes_since_previous_preparation']))
        archived = [json.loads(line) for line in (self.ws / 'state/daily-review-history.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual([(first['id'], 'complete')], [(a['id'], a['status']) for a in archived], 'the previous preparation is archived')

    def test_a_command_of_the_dailys_helper_given_to_the_launcher_is_sent_to_the_helper(self):
        for command in ('begin', 'prepare', 'dialogue', 'finish', 'calendar-window'):
            done = subprocess.run([sys.executable, '-B', str(self.ws / 'tools/po.py'), command], capture_output=True)
            said = (done.stdout + done.stderr).decode('utf-8')
            self.assertEqual(1, done.returncode, said)
            self.assertIn(f"'{command}' is a command of the daily's helper: run it with {(self.ws / 'tools/review.py').as_posix()}", said)

    def test_coverage_holds_every_source_once_within_the_preparation_and_a_review_without_it_is_not_closed_complete(self):
        helper = review.Review(self.ws)
        helper.begin(self.ws.parent, [], NOW, False)
        with self.assertRaisesRegex(ValueError, 'Record source coverage before completing'):
            helper.finish('complete', NOW, [])
        path = self.ws.parent / 'coverage.json'
        for coverage, refusal in (([], 'every configured source exactly once'),
                                  (self.coverage()[1:], 'every configured source exactly once'),
                                  (self.coverage() + self.coverage()[:1], 'every configured source exactly once'),
                                  ([c | {'status': 'read'} for c in self.coverage()], 'factual detail: the status is covered, partial, unavailable, unmapped, off or pending'),
                                  ([c | {'detail': ''} for c in self.coverage()], 'status and factual detail'),
                                  ([c | {'detail': 'The Inbox/ held no note.'} for c in self.coverage()], 'does not know the folder of the notes'),
                                  ([{k: v for k, v in c.items() if k != 'from'} for c in self.coverage()], 'notes is covered: give the from and the through'),
                                  (self.coverage('2026-11-17T09:30:00+07:00'), 'beyond preparation')):
            review.write(path, coverage)
            with self.assertRaisesRegex(ValueError, refusal):
                helper.prepared(path)
        self.assertEqual('preparing', review.read(helper.state)['status'])
        # Interrupted, it is no more complete than before.
        helper.finish('partial', NOW, [])
        with self.assertRaisesRegex(ValueError, 'Record source coverage before completing'):
            helper.finish('complete', NOW, [])
        for statuses in (['covered', 'pending', 'unavailable', 'unmapped', 'partial'], ['partial', 'unavailable', 'off', 'pending', 'covered']):
            review.write(path, [c | {'status': s, 'from': NOW, 'through': NOW} for c, s in zip(self.coverage(), statuses)])
            self.assertEqual(statuses, [c['status'] for c in helper.prepared(path)['coverage']])
        self.assertEqual('prepared', review.read(helper.state)['status'])

    def test_a_source_whose_read_was_skipped_is_never_recorded_as_covered(self):
        connections = review.read(self.ws / 'connections.json')
        connections['mail'] = {'mode': 'connector', 'connector': 'fixture'}
        review.write(self.ws / 'connections.json', connections)
        self.proposal(operations=[update('mobile-onboarding', watch_list={'people': ['the tech lead']})])
        self.reg('apply')
        helper = review.Review(self.ws)
        helper.begin(self.ws.parent, [], NOW, False)
        path = self.ws.parent / 'coverage.json'
        covered = [c | ({'status': 'covered', 'from': NOW, 'through': NOW} if c['source'] == 'mail' else {}) for c in self.coverage()]
        review.write(path, covered)
        # The connection never proved its search of a person: the plan skips the scope, select refuses it.
        with self.assertRaisesRegex(ValueError, 'mail has a scope that was skipped'):
            helper.prepared(path)
        review.write(path, [c | ({'status': 'unavailable', 'detail': 'The search of a person is not proven.'} if c['source'] == 'mail' else {}) for c in self.coverage()])
        self.assertEqual('unavailable', helper.prepared(path)['coverage'][1]['status'])
        connections['mail'] = {'mode': 'folder', 'folder': 'exports/mail'}
        review.write(self.ws / 'connections.json', connections)
        review.write(path, covered)
        # A folder needs no proof: its scope is ready, and what stops covered now is the collect never applied.
        with self.assertRaisesRegex(ValueError, 'mail was not collected today'):
            helper.prepared(path)

    def test_mail_chat_or_the_tracker_is_recorded_as_read_once_collected_since_the_previous_review_and_through_that_collects_cutoff(self):
        connections = review.read(self.ws / 'connections.json')
        for source in ('mail', 'tracker', 'chat'):
            connections[source] = {'mode': 'folder', 'folder': f'exports/{source}'}
        review.write(self.ws / 'connections.json', connections)
        # Mail and chat are read scope by scope, for the person watched; the tracker, which no watch list names, as a whole.
        self.proposal(operations=[update('mobile-onboarding', watch_list={'people': ['the tech lead']})])
        self.reg('apply')
        yesterday, morning, afternoon = '2026-11-16T17:00:00+07:00', '2026-11-17T07:30:00+07:00', '2026-11-17T16:00:00+07:00'
        self.reg('readiness', 'refresh', now=yesterday)
        scopes = {s['source']: k for k, s in review.read(self.ws / 'state/source-readiness.json')['scopes'].items()}

        def collect(at, **reads):
            self.proposal(collected_at=at, operations=[], **reads)
            self.reg('apply', now=at)

        def scope_read(source, at):
            review.write(self.ws / 'state/matches.json', [])
            return json.loads(self.reg('select', source, 'state/matches.json', scopes[source], now=at))['scope_read']

        # Chat collected the day before; mail collected by this morning's morning routine; the tracker never.
        collect(yesterday, scope_reads=[scope_read('chat', yesterday)])
        collect(morning, scope_reads=[scope_read('mail', morning)])
        helper = review.Review(self.ws)
        helper.begin(self.ws.parent, [], NOW, False)
        path = self.ws.parent / 'coverage.json'

        def record(**entries):
            """Each source given as (status, through)."""
            review.write(path, [c | ({'status': entries[c['source']][0], 'from': '2026-11-10T09:00:00+07:00', 'through': entries[c['source']][1]}
                                     if c['source'] in entries else {}) for c in self.coverage()])
            return helper.prepared(path)

        # The first review: a collect of the same day counts, one of an earlier day or none does not.
        for entries, source in (({'mail': ('covered', morning), 'tracker': ('covered', NOW)}, 'tracker'),
                                ({'mail': ('covered', morning), 'chat': ('partial', yesterday)}, 'chat')):
            with self.assertRaisesRegex(ValueError, f'{source} was not collected today: run the collect for {source} now, '
                                                    'as the next of selectbatch says: .*Only when that cannot be done, record it pending or unavailable with the reason'):
                record(**entries)
        # Its coverage carries the morning's actual cutoff, never the review's.
        with self.assertRaisesRegex(ValueError, 'mail was collected up to 2026-11-17T07:30.*: record its coverage through that cutoff'):
            record(mail=('covered', NOW))
        self.assertEqual('preparing', review.read(helper.state)['status'])
        self.assertEqual('covered', record(mail=('covered', morning), tracker=('pending', NOW))['coverage'][1]['status'])
        helper.finish('complete', '2026-11-17T09:30:00+07:00', [])

        # The next review: what was collected since the previous one counts, what came before it does not.
        collect(afternoon, sources_read=[dict(source='tracker', cutoff=afternoon, items=0)])
        helper.begin(self.ws.parent, [], '2026-11-18T09:00:00+07:00', True)
        with self.assertRaisesRegex(ValueError, 'mail was not collected since the previous review: run the collect for mail now'):
            record(mail=('covered', morning), tracker=('covered', afternoon))
        self.assertEqual(['pending', 'covered'], [c['status'] for c in record(mail=('pending', morning), tracker=('covered', afternoon))['coverage'][1:3]])

    # --- calendar-window --------------------------------------------------------------------------

    def test_the_calendar_window_is_the_working_day_before_today_and_the_next_ten_in_the_pos_time_zone(self):
        # 18:30 UTC on Sunday 15 November is 01:30 on Monday 16 November in Bangkok.
        window = self.helper('calendar-window', '--at', '2026-11-15T18:30:00+00:00')
        self.assertEqual(('2026-11-16T01:30:00+07:00', '2026-11-13', '2026-11-30'), (window['read_at'], window['from'], window['to']))
        self.assertEqual(('2026-11-13T00:00:00+07:00', '2026-12-01T00:00:00+07:00'), (window['query_start'], window['query_end_exclusive']))

    def test_an_empty_time_zone_keeps_the_offset_of_the_moment_given_or_of_the_machines_clock(self):
        settings = review.read(self.ws / 'settings.json')
        settings['timezone'] = ''
        review.write(self.ws / 'settings.json', settings)
        window = self.helper('calendar-window', '--at', '2026-11-15T18:30:00+00:00')
        self.assertEqual(('2026-11-15T18:30:00+00:00', '2026-11-13', '2026-11-27'), (window['read_at'], window['from'], window['to']))
        machine = datetime.now().astimezone().utcoffset()
        self.assertEqual(machine, datetime.fromisoformat(self.helper('calendar-window')['read_at']).utcoffset())

    def test_apply_preserve_through_the_launcher_is_a_save_that_writes_the_day_page_again_at_once(self):
        # A capture outside a review: the save is verified, then the page is written, and nothing
        # of the launcher, nor the capture's draft still on disk, goes into the register's history.
        self.proposal(operations=[operation('decision', 'Held')])
        draft = self.ws / 'state/capture-draft.json'
        review.write(draft, {'operations': [operation('commitment', 'Authorised', owner='the PO')]})
        self.helper('append', str(draft), '--expected-proposal-hash', self.helper('context')['proposal_sha256'])
        self.assertFalse((self.ws / 'views/morning.html').exists())
        run = succeeded(self, self.ws, 'apply', 'preserve', '2', '-Now', NOW)
        output = run.stdout
        self.assertIn('Applied and committed', output)
        receipt = review.read(self.ws / 'state/morning-update.json')
        self.assertEqual(('apply', 'saved'), (receipt['operation'], receipt['phase']))
        self.assertIn('Authorised', read_page(self.ws))
        self.assertEqual('', self.git('ls-files', 'state/operation.lock', 'state/morning-update.json', 'state/capture-draft.json'))
        self.assertEqual(['Held'], [o['fields']['title'] for o in self.pending()['operations']])


if __name__ == '__main__':
    unittest.main(verbosity=2)
