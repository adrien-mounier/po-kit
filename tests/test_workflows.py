"""The workflows every routine stands on: the helper's context and append (tools/review.py), and
apply preserve, which applies the lines the PO approved and keeps the rest pending. From the work
machine's test of its workflows, in a workspace of the kit's own, with no parent folder."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

from helpers import KIT_ROOT, new_workspace

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('review', KIT_ROOT / 'workspace-template/tools/review.py')
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)
NOW = '2026-11-17T09:00:00+07:00'


def operation(kind, title, **fields):
    """A create line of a proposal, interpreted, on the subject Mobile onboarding."""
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
        result = subprocess.run(['uv.exe', 'run', '--no-project', 'python', str(self.ws / 'tools/review.py'), *args],
                                capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.assertEqual(success, result.returncode == 0, result.stdout + result.stderr)
        return json.loads(result.stdout) if success else result.stdout + result.stderr

    def reg(self, *args, success=True, now=NOW):
        result = subprocess.run(['powershell.exe', '-NoProfile', '-File', str(self.ws / 'tools/register.ps1'), *args, '-Now', now],
                                capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.assertEqual(success, result.returncode == 0, result.stdout + result.stderr)
        return result.stdout + result.stderr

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

        # Started in a folder under the project folder: the subject of that folder only.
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
        self.assertIn('Unknown configured subject.', self.helper('--subject', 'invented', 'context', success=False))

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
        self.assertIn("subject 'missing' exists neither in the register",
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
        # The capture keeps the PO's notes as a note already processed and cites it as the source.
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

    def test_apply_preserve_through_the_launcher_is_a_save_that_writes_the_day_page_again_at_once(self):
        # A capture outside a review: the save is verified, then the page is written, and nothing
        # of the launcher, nor the capture's draft still on disk, goes into the register's history.
        self.proposal(operations=[operation('decision', 'Held')])
        draft = self.ws / 'state/capture-draft.json'
        review.write(draft, {'operations': [operation('commitment', 'Authorised', owner='the PO')]})
        self.helper('append', str(draft), '--expected-proposal-hash', self.helper('context')['proposal_sha256'])
        self.assertFalse((self.ws / 'views/morning.html').exists())
        output = review.run('powershell.exe', '-NoProfile', '-File', str(self.ws / 'tools/po.ps1'), 'apply', 'preserve', '2', '-Now', NOW)
        self.assertIn('Applied and committed', output)
        receipt = review.read(self.ws / 'state/morning-update.json')
        self.assertEqual(('apply', 'saved'), (receipt['operation'], receipt['phase']))
        self.assertIn('Authorised', (self.ws / 'views/morning.html').read_text(encoding='utf-8'))
        self.assertEqual('', self.git('ls-files', 'state/operation.lock', 'state/morning-update.json', 'state/capture-draft.json'))
        self.assertEqual(['Held'], [o['fields']['title'] for o in self.pending()['operations']])


if __name__ == '__main__':
    unittest.main(verbosity=2)
