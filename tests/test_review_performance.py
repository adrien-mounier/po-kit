"""The daily review's preparation: one command, prepare, inside a time budget, and the exact question
that waits for the PO. From the work machine's test of its review's speed, in a workspace of the
kit's own; its tracker checks stay on the work machine (spec #46), so preparation reads no source
itself and leaves the tracker's scopes, as the mail's and the chat's, to the agent's connections."""
import json
from pathlib import Path
import unittest

from test_workflows import Workflows, operation, review, NOW, update


class ReviewPreparation(unittest.TestCase):
    # The workspace of the workflow tests, without running their cases a second time.
    setUp = Workflows.setUp
    git = Workflows.git
    proposal = Workflows.proposal
    reg = Workflows.reg
    helper = Workflows.helper
    coverage = Workflows.coverage
    prepare = Workflows.prepare

    def test_prepare_returns_a_short_receipt_of_its_cutoffs_time_left_changes_and_files_and_changes_no_pending_line_or_cursor(self):
        self.proposal(operations=[operation('decision', 'Unrelated pending')])
        proposal = (self.ws / 'state/proposal.json').read_bytes()
        cursors = review.digest(self.ws / 'state/last-collect.json')

        receipt = self.helper('prepare', '--at', NOW, '--budget-seconds', '300')

        self.assertEqual((NOW, None, False), (receipt['cutoff'], receipt['previous_cutoff'], receipt['resumed']))
        self.assertEqual(('Tuesday 2026-11-17', 'Wednesday 2026-11-18', 10), (receipt['today'], receipt['next_days'][0], len(receipt['next_days'])))
        self.assertEqual(['mobile-onboarding', 'payments-api-contribution'], receipt['record_ids'])
        self.assertTrue(0 < receipt['remaining_budget_seconds'] <= 300)
        self.assertEqual((False, False), (receipt['external_reads_performed'], receipt['collection_settled']))
        self.assertNotIn('committed_records', receipt, 'the records are in the context file, not the receipt')
        self.assertLess(len(json.dumps(receipt)), 4000)
        # The helper gives the workspace's full path; a temporary folder may come as a short name (RUNNER~1).
        folder = self.ws.resolve() / 'state/daily-review' / receipt['review_id']
        self.assertEqual({k: str(folder / f) for k, f in (('context', 'context.json'), ('source_plan', 'source-plan.json'),
                                                         ('calendar_window', 'calendar-window.json'), ('requests', 'requests.json'))},
                         receipt['artifacts'])
        context = review.read(folder / 'context.json')
        self.assertEqual(['mobile-onboarding', 'payments-api-contribution'], [r['id'] for r in context['committed_records']])
        self.assertEqual('2026-12-01', review.read(folder / 'calendar-window.json')['to'])
        self.assertEqual(proposal, (self.ws / 'state/proposal.json').read_bytes())
        self.assertEqual(cursors, review.digest(self.ws / 'state/last-collect.json'))

        # A later, suitable call resumes the same preparation and its cutoff.
        resumed = self.helper('prepare', '--at', '2026-11-17T10:00:00+07:00')
        self.assertEqual((receipt['review_id'], NOW, True), (resumed['review_id'], resumed['cutoff'], resumed['resumed']))

        # Asked for a new one after a change, it starts at the last cutoff and names the record changed.
        self.proposal(operations=[update('mobile-onboarding', next_step='Agree the pilot branches')])
        self.reg('apply')
        new = self.helper('prepare', '--new', '--at', '2026-11-18T09:00:00+07:00')
        self.assertEqual((NOW, False), (new['previous_cutoff'], new['resumed']))
        self.assertNotEqual(receipt['review_id'], new['review_id'])
        self.assertEqual(['register/subjects/mobile-onboarding.json'], new['changes_since_previous_preparation'])
        self.assertEqual('', self.git('ls-files', 'state/daily-review'), 'the preparation files stay out of the register history')
        self.assertEqual('', self.git('status', '--porcelain', '--', 'state/daily-review'))

    def test_prepare_leaves_the_trackers_scopes_to_the_agents_connection_beside_the_mails(self):
        connections = review.read(self.ws / 'connections.json')
        connections['tracker'] = {'mode': 'connector', 'connector': 'fixture'}
        connections['mail'] = {'mode': 'folder', 'folder': 'exports/mail'}
        review.write(self.ws / 'connections.json', connections)
        self.proposal(operations=[update('mobile-onboarding', watch_list={'people': ['the tech lead'], 'tracker_projects': ['ONB']})])
        self.reg('apply')

        receipt = self.helper('prepare', '--at', NOW)

        requests = review.read(Path(receipt['artifacts']['requests']))
        self.assertEqual([('mail', 'people', 'the tech lead', 'ready'), ('tracker', 'tracker_projects', 'ONB', 'skipped')],
                         sorted((r['source'], r['field'], r['value'], r['status']) for r in requests))
        self.assertTrue(all(r['query_through'] == NOW and r['metadata_path'].endswith(r['id'] + '-matches.json') for r in requests))
        self.assertEqual({'ready': 1, 'skipped': 1}, receipt['source_tasks'])
        self.assertTrue(all(r['search_days']['to'] > NOW[:10] for r in requests), 'the end of a search by days is left out: today is before it')
        self.assertEqual(['tracker'], [r['source'] for r in requests if 'Not proven yet' in r.get('reason', '')])
        self.assertFalse(receipt['external_reads_performed'], 'preparation reads no source itself, the tracker included')

    def test_prepare_refuses_an_output_outside_its_folder_and_a_resume_from_another_scope(self):
        self.assertIn('state/daily-review', self.helper('prepare', '--at', NOW, '--output', str(self.ws / 'register'), success=False))
        self.assertIn('1 to 3600 seconds', self.helper('prepare', '--at', NOW, '--budget-seconds', '0', success=False))
        self.assertFalse((self.ws / 'state/daily-review.json').exists(), 'nothing begun')
        self.helper('prepare', '--at', NOW)
        self.assertIn('different scope', self.helper('--from', str(self.project), 'prepare', '--at', NOW, success=False))
        self.assertEqual(['mobile-onboarding', 'payments-api-contribution'], review.read(self.ws / 'state/daily-review.json')['scope'])

    def test_the_question_that_waits_is_kept_until_the_po_answers_or_leaves_it_even_across_an_interruption(self):
        self.prepare(review.Review(self.ws))
        waiting = self.helper('dialogue', 'waiting', '--question', 'Did the meeting result in an action?', '--question-id', 'interactive-1')
        self.assertEqual(('waiting', 'Did the meeting result in an action?'), (waiting['phase'], waiting['question']))
        self.assertIn('Retain the pending question', self.helper('dialogue', 'discussing', success=False), 'silence is no answer')
        self.assertIn('Retain the pending question', self.helper('dialogue', 'discussing', '--resolution', '   ', success=False))
        self.assertIn('Resolve the pending question before replacing it',
                      self.helper('dialogue', 'waiting', '--question', 'Another question', '--question-id', 'interactive-2', success=False))
        self.assertIn('answer or explicitly defer', self.helper('finish', 'complete', '--at', NOW, success=False))

        # Interrupted: closed partial, the question kept, and kept again by the next preparation.
        self.assertEqual('partial', self.helper('finish', 'partial', '--at', NOW)['status'])
        self.assertEqual('interactive-1', review.read(self.ws / 'state/daily-review.json')['dialogue']['question_id'])
        self.helper('prepare', '--new', '--at', '2026-11-17T10:00:00+07:00')
        self.assertEqual('Did the meeting result in an action?', review.read(self.ws / 'state/daily-review.json')['dialogue']['question'])
        self.assertIn('answer or explicitly defer', self.helper('finish', 'complete', '--at', '2026-11-17T10:00:00+07:00', success=False))

        coverage = self.ws.parent / 'coverage-after-restart.json'
        review.write(coverage, self.coverage('2026-11-17T10:00:00+07:00'))
        self.helper('prepared', str(coverage))
        self.helper('dialogue', 'discussing', '--resolution', 'The PO leaves this outcome pending.')
        closed = self.helper('finish', 'complete', '--at', '2026-11-17T10:00:00+07:00', '--ref', 'C-2026-001')
        self.assertEqual(('complete', '2026-11-17T10:00:00+07:00', ['C-2026-001']), (closed['status'], closed['completed_at'], closed['outcome_refs']))


del Workflows  # unittest would otherwise run the workflow cases a second time from this file

if __name__ == '__main__':
    unittest.main()
