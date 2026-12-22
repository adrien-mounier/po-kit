"""The migration's move of the AI Act mark (#117): each subject's AI Act mark and reason become its mark
and reason; when any subject holds one, the settings name the mark "AI Act high-risk" and the kit's
former guidance on judging it is added to the end of the PO's context file. A workspace that never held
one gets neither."""
import sys
import unittest

from helpers import commit_all, edit_json, git, read_json, subject_record, succeeded
from test_migration import fixture_workspace, updated

sys.dont_write_bytecode = True

CONTEXT = '# My context\n\nI am the PO of the AI team of Example Bank. The sponsor decides the portfolio.\n'


class MarkMoveTests(unittest.TestCase):
    def test_updating_a_workspace_whose_subjects_hold_ai_act_marks_moves_them_names_the_mark_ai_act_high_risk_adds_the_guidance_to_the_context_file_and_says_so(self):
        workspace = fixture_workspace(self)

        run = updated(workspace)

        self.assertEqual(0, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertIn('  2 subjects\' AI Act marks are now the mark "AI Act high-risk"; the kit\'s former guidance on judging it is at the end of workspace-context.md.',
                      run.stdout, 'the summary')
        memo, kiosks = subject_record(workspace, 'credit-memo-assistant'), subject_record(workspace, 'branch-kiosks-pilot')
        self.assertEqual((True, 'It drafts the creditworthiness assessment of a natural person, which Annex III lists.'), (memo['mark'], memo['mark_reason']))
        self.assertEqual((False, 'The kiosks answer questions and decide nothing about a person.'), (kiosks['mark'], kiosks['mark_reason']))
        self.assertEqual([], [name for subject in (memo, kiosks) for name in subject if name.startswith('ai_act')], 'AI Act fields left')
        self.assertEqual(['ai_act_reason'], [entry['field'] for entry in memo['history'] if entry['field'].startswith(('ai_act', 'mark'))],
                         'the history, as it was written')
        self.assertEqual('AI Act high-risk', read_json(workspace / 'settings.json')['mark'], 'the mark the settings name')
        context = (workspace / 'workspace-context.md').read_bytes().decode('utf-8')
        self.assertTrue(context.startswith(CONTEXT + '\n## The mark: AI Act high-risk\n\n'), f'the context file: {context}')
        for said in ('Annex III', 'creditworthiness or the credit score of natural persons', 'safety component', 'never legal advice', "compliance function's to confirm"):
            self.assertIn(said, context, 'the guidance in the context file')
        self.assertIn('workspace-context.md', git(workspace, 'show', '--name-only', '--format=', 'HEAD').split(), 'files of the migration commit')
        succeeded(self, workspace, 'check', '-Today', '2026-03-05')

        succeeded(self, workspace, 'view', 'ranking', '-Now', '2026-03-05T09:00:00+01:00')
        ranking = (workspace / 'views' / 'ranking.md').read_text(encoding='utf-8')
        self.assertRegex(ranking, r'\| Risk \| AI Act high-risk \| Work changes \|', 'the ranked portfolio')
        self.assertRegex(ranking, r'Credit memo assistant \[credit-memo-assistant\].*\*\*\u26a0 Yes\*\*', 'the subject marked yes')

    def test_updating_a_workspace_that_never_held_an_ai_act_mark_names_no_mark_and_leaves_the_context_file_as_it_was(self):
        workspace = fixture_workspace(self)
        for name in ('credit-memo-assistant', 'branch-kiosks-pilot'):
            edit_json(workspace / 'register' / 'subjects' / f'{name}.json', lambda subject: [subject.pop(field) for field in ('ai_act_high_risk', 'ai_act_reason')])
        commit_all(workspace, 'A workspace without AI Act marks')

        run = updated(workspace)

        self.assertEqual(0, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertNotIn('mark', run.stdout, 'the summary')
        self.assertNotIn('mark', read_json(workspace / 'settings.json'), 'the settings')
        self.assertEqual(CONTEXT, (workspace / 'workspace-context.md').read_bytes().decode('utf-8'), 'the context file')
        self.assertNotIn('mark', subject_record(workspace, 'credit-memo-assistant'), 'the subject')
        succeeded(self, workspace, 'check', '-Today', '2026-03-05')


if __name__ == '__main__':
    unittest.main()
