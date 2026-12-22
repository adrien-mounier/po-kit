"""The migration's move of the data needed, which the intake no longer asks: each subject's answer becomes
a line of its notes, the organisation's own intake card template loses its line, and a pending question
on the data needed is dropped."""
import sys
import unittest

from helpers import commit_all, read_json, read_view, succeeded, write_file
from test_migration import fixture_workspace, updated

sys.dont_write_bytecode = True

SUBJECTS = 'register/subjects'


class DataNeededMoveTests(unittest.TestCase):
    def test_updating_the_fixture_keeps_the_data_needed_as_a_note_drops_its_pending_question_moves_the_template_and_says_so(self):
        workspace = fixture_workspace(self)

        run = updated(workspace)

        self.assertEqual(0, run.returncode, f'exit code of the update, with output: {run.stdout}')
        subject = lambda name: read_json(workspace / SUBJECTS / f'{name}.json')
        memo = subject('credit-memo-assistant')
        self.assertEqual('Data needed, before the update: The credit memos of the last three years, with the decision taken on each.', memo['notes'],
                         'the notes of the credit memo assistant')
        for name in ('credit-memo-assistant', 'branch-kiosks-pilot', 'mobile-onboarding'):
            self.assertNotIn('data_needed', subject(name), f'the data needed of {name}')
        self.assertFalse(subject('branch-kiosks-pilot')['notes'], 'the notes of a subject that gave no data needed')
        self.assertEqual(['The credit memos of the last three years.', 'The credit memos of the last three years, with the decision taken on each.'],
                         [[entry['previous'], entry['new']] for entry in memo['history'] if entry['field'] == 'data_needed'][0],
                         'the history, as it was written')
        questions = [question['question'] for question in read_json(workspace / 'state' / 'questions.json')['questions']]
        self.assertNotIn('What data does the branch kiosks pilot need?', questions, 'the open questions')
        self.assertIn('Branch kiosks pilot: Which people or keywords should be followed?', questions, 'the other open questions')
        template = (workspace / 'templates' / 'intake-en.md').read_text(encoding='utf-8')
        self.assertNotIn('Data needed', template, "the organisation's intake card template")
        self.assertIn('| Requested by | {requested_by} |\n| Expected gain | {expected_gain} |', template.replace('\r\n', '\n'),
                      "the organisation's intake card template")
        self.assertIn('intake review', read_json(workspace / 'settings.json')['task_kinds'], 'the kinds of task of the PO')
        for line in ('  The data needed of 1 subject is now a line of its notes: Credit memo assistant [credit-memo-assistant].',
                     '  templates/intake-en.md: its line of the data needed is left out.',
                     '  1 open question on the data needed is dropped: What data does the branch kiosks pilot need? [branch-kiosks-pilot]'):
            self.assertIn(line, run.stdout, 'the summary of the migration')

        succeeded(self, workspace, 'check', '-Today', '2026-03-05')
        succeeded(self, workspace, 'view', 'intake', 'credit-memo-assistant', '-Now', '2026-03-05T10:00:00+01:00')
        card = read_view(workspace, 'intake/credit-memo-assistant.md')
        self.assertIn('| Expected gain | A first draft of each memo within an hour. |', card, "the card of the organisation's template")
        self.assertNotIn('{', card, 'a placeholder left in the card')

    def test_a_template_laid_out_as_the_kits_loses_the_heading_of_the_data_needed_with_its_line(self):
        workspace = fixture_workspace(self)
        write_file(workspace / 'templates' / 'intake-en.md', '# {title} [{id}]\n\n{stamp}\n\nClient banks: {banks}\n\n## Problem\n\n{problem}\n\n'
                   '## Who asks\n\n{requested_by}\n\n## Data needed\n\n{data_needed}\n\n## Expected gain\n\n{expected_gain}\n\n'
                   '## Work changes\n\n{work_changes}\n\n## Clearance\n\n{clearance}\n')
        commit_all(workspace, 'The template of the organisation, laid out as the kit lays out its own')

        run = updated(workspace)

        self.assertEqual(0, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertIn('## Who asks\n\n{requested_by}\n\n## Expected gain\n\n{expected_gain}\n',
                      (workspace / 'templates' / 'intake-en.md').read_text(encoding='utf-8').replace('\r\n', '\n'), "the organisation's intake card template")


if __name__ == '__main__':
    unittest.main()
