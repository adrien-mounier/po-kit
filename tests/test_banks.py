"""The client banks a subject concerns: listed in the settings, named by the subject, shown by the views
and used to keep to one bank's subjects. Ported from banks.tests.ps1."""
import subprocess
import unittest

from helpers import (applied, assert_refused, new_workspace, po, read_json, set_proposal, snapshot, subject_operation,
                     update_operation, workspace_with_subject, write_json)
from test_view import read_view

BANKS = ['Harbour Bank', 'North Bank', 'Alpine Bank']


def set_banks(workspace, banks):
    """Lists the client banks in the settings, as the PO would."""
    settings = read_json(workspace / 'settings.json')
    settings['banks'] = banks
    write_json(workspace / 'settings.json', settings)


def workspace_with_banks(test):
    """A workspace of Example Bank whose settings list three client banks, and whose subjects concern
    Harbour Bank, North Bank, everyone, and Harbour Bank with Alpine Bank."""
    workspace = new_workspace(test)
    set_banks(workspace, BANKS)
    set_proposal(workspace, {'operations': [
        subject_operation(banks=['Harbour Bank']),
        subject_operation(title='Branch kiosks pilot', banks=['North Bank']),
        subject_operation(title='Card dispute handling'),
        subject_operation(title='Loan calculator', horizon='later', banks=['Alpine Bank', 'Harbour Bank'])]})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


class BanksTests(unittest.TestCase):
    def test_a_subject_names_the_client_banks_it_concerns_among_those_the_settings_list(self):
        """Ported from banks.tests.ps1."""
        workspace = new_workspace(self)
        set_banks(workspace, BANKS)
        set_proposal(workspace, {'operations': [subject_operation(banks=['Harbour Bank', 'North Bank'])]})

        run = po(workspace, 'apply', '-Today', '2026-03-02')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual(['Harbour Bank', 'North Bank'], read_json(workspace / 'register' / 'subjects' / 'mobile-onboarding.json')['banks'], 'banks recorded')

    def test_a_workspace_from_before_the_client_banks_keeps_working_settings_that_list_none_a_subject_recorded_without_them_a_subject_proposed_without_them(self):
        """Ported from banks.tests.ps1."""
        workspace = workspace_with_subject(self)
        # As tranche 1 left them: no list of banks in the settings, no field on the subject.
        for path in (workspace / 'settings.json', workspace / 'register' / 'subjects' / 'mobile-onboarding.json'):
            old = read_json(path)
            del old['banks']
            write_json(path, old)
        subprocess.run(['git', '-C', str(workspace), 'commit', '-q', '-am', 'A workspace of tranche 1'], check=True)
        set_proposal(workspace, {'operations': [subject_operation(title='Card dispute handling'), update_operation('mobile-onboarding', horizon='next')]})

        run = po(workspace, 'apply', '-Today', '2026-03-10')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?i)Check: 0 error\(s\)', 'check after apply')
        self.assertEqual([], read_json(workspace / 'register' / 'subjects' / 'card-dispute-handling.json')['banks'],
                         'banks recorded for a subject proposed without them')
        self.assertRegex(read_view(workspace), r'(?i)\| Card dispute handling \[card-dispute-handling\] +\| Product \|', 'the subject without banks in the portfolio view')

    def test_the_portfolio_view_shows_the_banks_of_a_subject_beside_its_title_and_nothing_beside_a_subject_that_concerns_everyone(self):
        """Ported from banks.tests.ps1."""
        workspace = new_workspace(self)
        set_banks(workspace, BANKS)
        set_proposal(workspace, {'operations': [subject_operation(banks=['North Bank', 'Harbour Bank']), subject_operation(title='Card dispute handling')]})

        run = po(workspace, 'apply', '-Today', '2026-03-02')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_view(workspace)
        self.assertRegex(view, r'(?i)\| Mobile onboarding \[mobile-onboarding\] \(North Bank, Harbour Bank\) +\| Product \|', 'the subject with banks')
        self.assertRegex(view, r'(?i)\| Card dispute handling \[card-dispute-handling\] +\| Product \|', 'the subject without banks')

    def test_view_for_one_bank_lists_that_banks_subjects_and_those_that_name_no_bank_and_its_stamp_says_which_bank_it_was_filtered_on(self):
        """Ported from banks.tests.ps1."""
        workspace = workspace_with_banks(self)

        run = po(workspace, 'view', 'bank', 'Harbour', 'Bank', '-Now', '2026-03-02T09:15:00+01:00')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_view(workspace)
        self.assertRegex(view, r'(?i)\[mobile-onboarding\] \(Harbour Bank\)', 'the subject of the bank')
        self.assertRegex(view, r'(?i)\[card-dispute-handling\] +\|', 'the subject that names no bank')
        self.assertRegex(view, r'(?i)\[loan-calculator\] \(Alpine Bank, Harbour Bank\)', 'the subject of the bank and another')
        self.assertNotRegex(view, '(?i)branch-kiosks-pilot', 'the subject of another bank is in the view')
        self.assertRegex(view, r'(?i)\n> Filtered on the client bank Harbour Bank: its subjects and those that name no bank\.\r?\n\r?\n## Now', 'stamp')
        self.assertRegex(run.stdout, r'(?i)views\\portfolio\.md', 'output')

    def test_view_for_one_bank_in_another_language_with_the_name_given_whole_a_bank_that_the_settings_do_not_list_is_refused_and_nothing_is_written(self):
        """Ported from banks.tests.ps1."""
        workspace = workspace_with_banks(self)

        run = po(workspace, 'view', 'fr', 'bank', 'North Bank', '-Now', '2026-03-02T09:15:00+01:00')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_view(workspace)
        self.assertRegex(view, '(?i)^# Vue portefeuille', 'title of the view')
        self.assertRegex(view, r'(?i)\[branch-kiosks-pilot\] \(North Bank\)', 'the subject of the bank')
        self.assertNotRegex(view, '(?i)mobile-onboarding|loan-calculator', 'a subject of another bank is in the view')
        self.assertRegex(view, r'(?i)\n> Filtr.e sur la banque cliente North Bank : ses sujets et ceux qui ne nomment aucune banque\.\r?\n', 'stamp')

        before = snapshot(workspace)
        for bank in ('South Bank', 'harbour bank', ''):
            run = po(workspace, 'view', 'bank', bank, '-Now', '2026-03-02T09:15:00+01:00')

            self.assertEqual(1, run.returncode, f"exit code for '{bank}', with output: {run.stdout}")
            self.assertRegex(run.stdout, r"(?i)settings\.json lists these client banks under 'banks': Harbour Bank, North Bank, Alpine Bank", f"output for '{bank}'")
            self.assertEqual(before, snapshot(workspace), f"files of the workspace for '{bank}'")

    def test_export_gives_the_banks_of_each_subject_and_says_all_of_a_subject_that_names_none(self):
        """Ported from banks.tests.ps1."""
        workspace = workspace_with_banks(self)

        run = po(workspace, 'export', '2026-03-01', '-Now', '2026-03-02T09:15:00+01:00')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?im)^- Loan calculator \[loan-calculator\] \| subject \| fact \| horizon: later \| clearance: none \| banks: Alpine Bank, Harbour Bank$', 'a subject of two banks')
        self.assertRegex(run.stdout, r'(?im)^- Card dispute handling \[card-dispute-handling\] \| subject \| fact \| horizon: now \| clearance: none \| banks: all$', 'a subject that names no bank')

    def test_a_client_bank_that_the_settings_do_not_list_is_refused_at_preview_and_at_apply_on_a_new_subject_and_on_an_update(self):
        """Ported from banks.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_banks(workspace, ['Harbour Bank', 'North Bank'])
        subprocess.run(['git', '-C', str(workspace), 'commit', '-q', '-am', 'The PO lists the client banks'], check=True)
        set_proposal(workspace, {'operations': [subject_operation(title='Card dispute handling', banks=['Harbour Bank', 'Alpine Bank']),
                                                update_operation('mobile-onboarding', banks=['harbour bank'])]})

        assert_refused(self, workspace, "(?i)Line 1: field 'banks' is 'Alpine Bank'; settings.json lists under 'banks': Harbour Bank, North Bank",
                       "(?i)Line 2: field 'banks' is 'harbour bank'; settings.json lists under 'banks': Harbour Bank, North Bank")


if __name__ == '__main__':
    unittest.main()
