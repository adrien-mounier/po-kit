"""The migration's move of the client banks: the settings' list, each subject's and the placeholder of
the organisation's own intake card template become clients, and a portfolio view stored filtered on
a client bank still verifies."""
import sys
import unittest

from helpers import commit_all, git, read_json, read_view, succeeded, write_json
from test_migration import fixture_workspace, updated

sys.dont_write_bytecode = True

SUBJECTS = 'register/subjects'


class ClientsMoveTests(unittest.TestCase):
    def test_updating_the_fixture_moves_its_client_banks_to_clients_names_them_in_the_summary_and_its_stored_filtered_view_still_verifies(self):
        workspace = fixture_workspace(self)
        before = list(read_json(workspace / 'settings.json'))

        run = updated(workspace)

        self.assertEqual(0, run.returncode, f'exit code of the update, with output: {run.stdout}')
        settings = read_json(workspace / 'settings.json')
        self.assertEqual(['Harbour Bank', 'North Bank', 'Alpine Bank'], settings['clients'], 'clients of the settings')
        # The move of the AI Act marks names the mark too (test_migration_mark).
        self.assertEqual([name if name != 'banks' else 'clients' for name in before], [name for name in settings if name != 'mark'],
                         'the settings, clients where banks stood')
        subject = lambda name: read_json(workspace / SUBJECTS / f'{name}.json')
        self.assertEqual(['Harbour Bank', 'North Bank'], subject('credit-memo-assistant')['clients'], 'clients of the credit memo assistant')
        self.assertEqual(['North Bank', 'Alpine Bank'], subject('branch-kiosks-pilot')['clients'], 'clients of the branch kiosks pilot')
        self.assertEqual([], subject('mobile-onboarding')['clients'], 'clients of a subject that named no bank')
        for name in ('credit-memo-assistant', 'branch-kiosks-pilot', 'mobile-onboarding'):
            self.assertNotIn('banks', subject(name), f'the banks of {name}')
        self.assertEqual([['Harbour Bank'], ['Harbour Bank', 'North Bank']],
                         [[entry['previous'], entry['new']] for entry in subject('credit-memo-assistant')['history'] if entry['field'] == 'banks'][0],
                         'the history, as it was written')
        template = (workspace / 'templates' / 'intake-en.md').read_text(encoding='utf-8')
        self.assertIn('| Client banks | {clients} |', template, "the organisation's intake card template")
        self.assertNotIn('{banks}', template, "the organisation's intake card template")
        for line in ('  3 client banks are now clients: Harbour Bank, North Bank, Alpine Bank.',
                     '  The client banks of 2 subjects are now their clients.',
                     '  templates/intake-en.md: its placeholder {banks} is now {clients}.'):
            self.assertIn(line, run.stdout, 'the summary of the migration')

        succeeded(self, workspace, 'check', '-Today', '2026-03-05')
        succeeded(self, workspace, 'verify', 'views/sent/portfolio-harbour-bank.md', '--historical')
        succeeded(self, workspace, 'view', 'intake', 'credit-memo-assistant', '-Now', '2026-03-05T10:00:00+01:00')
        self.assertIn('| Client banks | Harbour Bank, North Bank |', read_view(workspace, 'intake/credit-memo-assistant.md'), 'the intake card')
        succeeded(self, workspace, 'view', 'client', 'Alpine Bank', '-Now', '2026-03-05T10:00:00+01:00')
        view = read_view(workspace)
        self.assertIn('[branch-kiosks-pilot] (North Bank, Alpine Bank)', view, 'the subject of Alpine Bank')
        self.assertIn('[mobile-onboarding]', view, 'the subject that names no client')
        self.assertNotIn('credit-memo-assistant', view, 'the subject of other clients')

    def test_a_workspace_that_listed_no_client_bank_moves_to_an_empty_list_of_clients_and_its_summary_never_names_clients(self):
        workspace = fixture_workspace(self)
        for path in [workspace / 'settings.json'] + sorted((workspace / SUBJECTS).glob('*.json')):
            record = read_json(path)
            record['banks'] = []
            write_json(path, record)
        git(workspace, 'rm', '-q', 'templates/intake-en.md')
        commit_all(workspace, 'No client bank')

        run = updated(workspace)

        self.assertEqual(0, run.returncode, f'exit code of the update, with output: {run.stdout}')
        self.assertEqual([], read_json(workspace / 'settings.json')['clients'], 'clients of the settings')
        self.assertEqual([], read_json(workspace / SUBJECTS / 'credit-memo-assistant.json')['clients'], 'clients of a subject')
        self.assertNotRegex(run.stdout, '(?i)client', 'the output of the update')
        succeeded(self, workspace, 'check', '-Today', '2026-03-05')


if __name__ == '__main__':
    unittest.main()
