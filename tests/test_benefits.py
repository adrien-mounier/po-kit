"""Benefits: the gains a subject promises, and the values a person measured of them. Ported from
benefits.tests.ps1."""
import shutil
import subprocess
import unittest

from helpers import (applied, assert_refused, changed, po, read_json, set_proposal, subject_operation, update_operation,
                     workspace_with_subject, write_file)
from test_check import read_check_report
from test_export import section, set_sponsor_language
from test_view import read_view


def benefit_operation(**fields):
    """One valid operation creating a benefit of Example Bank, attached to the subject subject_operation
    creates; fields works as in subject_operation."""
    benefit = {'title': 'Halve the time to open an account', 'subject': 'mobile-onboarding', 'metric': 'Time a customer takes to open an account',
               'unit': 'minutes', 'baseline': 40, 'target': 20, 'owner': 'the head of retail operations', 'evidence_level': 'fact',
               'source': {'where': 'conversation with the PO', 'read_on': '2026-03-02'}}
    return {'op': 'create', 'type': 'benefit', 'interpreted': False, 'fields': changed(benefit, fields)}


def workspace_with_benefit(test, **fields):
    """A workspace whose register holds the subject mobile-onboarding and its benefit B-2026-001,
    recorded on 3 March 2026."""
    workspace = workspace_with_subject(test)
    set_proposal(workspace, {'operations': [benefit_operation(**fields)]})
    applied(test, workspace, '-Today', '2026-03-03')
    return workspace


def measure_operation(value, on, note, benefit='B-2026-001'):
    """The update of a benefit with a value a person stated in a note, and the date it was measured."""
    return {**update_operation(benefit, current_value=value, measured_on=on), 'source': {'where': f'inbox/{note}', 'read_on': on}}


def benefit_record(workspace, benefit='B-2026-001'):
    return read_json(workspace / 'register' / 'benefits' / '2026' / f'{benefit}.json')


def text(value):
    """A value as PowerShell wrote it in a string: nothing for none."""
    return '' if value is None else str(value)


class BenefitsTests(unittest.TestCase):
    def test_apply_writes_a_benefit_filed_under_its_year_identified_as_b_the_year_and_a_number_with_its_metric_unit_baseline_target_owner_value_and_status(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [benefit_operation(current_value=38, measured_on='2026-03-01', objectives=[])]})

        applied(self, workspace, '-Today', '2026-03-03')

        record = benefit_record(workspace)
        self.assertEqual('B-2026-001', record['id'], 'identifier')
        self.assertEqual('benefit', record['type'], 'type')
        self.assertEqual('mobile-onboarding', record['subject'], 'subject')
        self.assertEqual('Time a customer takes to open an account', record['metric'], 'metric')
        self.assertEqual('minutes', record['unit'], 'unit')
        self.assertEqual(40, record['baseline'], 'baseline')
        self.assertEqual(20, record['target'], 'target')
        self.assertEqual('the head of retail operations', record['owner'], 'owner')
        self.assertEqual(38, record['current_value'], 'current value')
        self.assertEqual('2026-03-01', record['measured_on'], 'measured on')
        self.assertEqual('open', record['status'], 'status')
        expected = ['id', 'type', 'title', 'status', 'date_recorded', 'date_updated', 'evidence_level', 'source', 'objectives',
                    'notes', 'supersedes', 'superseded_by', 'history', 'subject', 'metric', 'unit', 'baseline', 'target', 'owner', 'current_value', 'measured_on']
        self.assertEqual(sorted(expected), sorted(record), 'fields of the record')

    def test_a_subject_holds_several_benefits_each_with_its_own_number(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [benefit_operation(), benefit_operation(
            title='Fewer onboarding files sent back', metric='Onboarding files sent back for an error', unit='files per week', baseline=30, target=5)]})

        applied(self, workspace, '-Today', '2026-03-03')

        for benefit in ('B-2026-001', 'B-2026-002'):
            self.assertEqual('mobile-onboarding', benefit_record(workspace, benefit)['subject'], f'subject of {benefit}')

    def test_a_benefit_whose_subject_does_not_exist_whose_status_is_not_listed_with_a_value_that_is_no_number_or_with_a_value_and_no_date_it_was_measured_is_refused(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_subject(self)
        for fields, reason in (
                (dict(subject='card-dispute-portal'), "Line 1: subject 'card-dispute-portal' exists neither in the register nor earlier in this proposal"),
                (dict(status='delivered'), "Line 1: field 'status' is 'delivered'; allowed: open, achieved, dropped, superseded"),
                (dict(baseline='about forty'), r"Line 1: field 'baseline' must be a number \(as 40 or 4\.5\), not 'about forty'"),
                (dict(current_value=35), "Line 1: measured value without its date: a benefit that gives 'current_value' gives 'measured_on'")):
            set_proposal(workspace, {'operations': [benefit_operation(**fields)]})
            assert_refused(self, workspace, reason)

    def test_each_new_measured_value_is_an_update_with_its_source_and_the_history_keeps_every_value_and_the_date_it_was_measured(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_benefit(self)
        set_proposal(workspace, {'operations': [measure_operation(35, '2026-03-09', 'pilot review.md')]})
        applied(self, workspace, '-Today', '2026-03-10')
        set_proposal(workspace, {'operations': [measure_operation(31, '2026-03-16', 'pilot figures.md')]})
        applied(self, workspace, '-Today', '2026-03-17')

        record = benefit_record(workspace)
        self.assertEqual(31, record['current_value'], 'current value')
        self.assertEqual('2026-03-16', record['measured_on'], 'measured on')
        values = [f"{text(change['previous'])} -> {text(change['new'])} from {change['source']['where']}"
                  for change in record['history'] if change['field'] == 'current_value']
        self.assertEqual(' -> 35 from inbox/pilot review.md | 35 -> 31 from inbox/pilot figures.md', ' | '.join(values), 'values in the history')
        self.assertEqual(['2026-03-09', '2026-03-16'], [change['new'] for change in record['history'] if change['field'] == 'measured_on'],
                         'dates measured in the history')

    def test_an_update_that_gives_a_new_value_without_the_date_it_was_measured_is_refused_even_when_the_benefit_holds_an_earlier_date(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_benefit(self, current_value=38, measured_on='2026-03-01')
        set_proposal(workspace, {'operations': [update_operation('B-2026-001', current_value=33)]})

        assert_refused(self, workspace, "Line 1: a new 'current_value' is given with its 'measured_on', the date it was measured")

    def test_export_lists_the_benefits_of_the_period_with_baseline_target_the_latest_value_and_its_date_and_each_value_recorded_in_the_period_with_its_source(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [
            benefit_operation(current_value=38, measured_on='2026-03-01'),
            benefit_operation(title='Fewer onboarding files sent back', metric='Onboarding files sent back for an error', unit='files per week',
                              baseline=None, target=5, owner=None),
            benefit_operation(title='Paper forms retired', metric='Paper forms printed per month', unit=None, status='achieved')]})
        applied(self, workspace, '-Today', '2026-03-03')
        set_proposal(workspace, {'operations': [measure_operation(35, '2026-03-09', 'pilot review.md')]})
        applied(self, workspace, '-Today', '2026-03-10')
        set_proposal(workspace, {'operations': [measure_operation(31, '2026-03-16', 'pilot figures.md')]})
        applied(self, workspace, '-Today', '2026-03-17')

        run = po(workspace, 'export', '2026-03-10', '-Today', '2026-03-17')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertEqual('\n'.join([
            '- Halve the time to open an account [B-2026-001] | benefit | fact | subject: mobile-onboarding | status: open | metric: Time a customer takes to open an account | baseline: 40 minutes | target: 20 minutes | latest value: 31 minutes, measured 2026-03-16 | measured by: the head of retail operations | values recorded since 2026-03-10: 35 minutes measured 2026-03-09 (inbox/pilot review.md); 31 minutes measured 2026-03-16 (inbox/pilot figures.md)',
            '- Fewer onboarding files sent back [B-2026-002] | benefit | fact | subject: mobile-onboarding | status: open | metric: Onboarding files sent back for an error | baseline: missing | target: 5 files per week | latest value: none measured yet | measured by: missing | values recorded since 2026-03-10: none',
            '- Paper forms retired [B-2026-003] | benefit | fact | subject: mobile-onboarding | status: achieved | metric: Paper forms printed per month | baseline: 40 | target: 20 | latest value: none measured yet | measured by: the head of retail operations | values recorded since 2026-03-10: none',
        ]), section(run.stdout, 'Benefits'), 'the benefits of the period: every open or achieved one, the one achieved before it too')

    def test_export_lists_every_open_or_achieved_benefit_not_a_dropped_one_those_measured_in_the_period_first_by_the_day_they_were_measured_the_latest_first_not_by_the_day_the_value_was_recorded(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [benefit_operation(), benefit_operation(title='Fewer onboarding files sent back'),
                                                benefit_operation(title='Fewer branch visits'), benefit_operation(title='Paper forms retired', status='dropped')]})
        applied(self, workspace, '-Today', '2026-03-03')
        # B-2026-002 is recorded in the period with a value measured before it; B-2026-003 is measured
        # in the period; B-2026-001 is measured earlier in the period, and recorded last.
        set_proposal(workspace, {'operations': [measure_operation(33, '2026-03-05', 'pilot figures.md', 'B-2026-002'),
                                                measure_operation(12, '2026-03-12', 'pilot figures.md', 'B-2026-003')]})
        applied(self, workspace, '-Today', '2026-03-12')
        set_proposal(workspace, {'operations': [measure_operation(31, '2026-03-11', 'pilot figures.md')]})
        applied(self, workspace, '-Today', '2026-03-13')

        run = po(workspace, 'export', '2026-03-10', '-Today', '2026-03-13')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        benefits = [line.split('[')[1].split(']')[0] for line in section(run.stdout, 'Benefits').split('\n')]
        self.assertEqual(['B-2026-003', 'B-2026-001', 'B-2026-002'], benefits, 'the order of the benefits')

    def test_export_writes_a_decimal_value_of_a_benefit_as_the_sponsors_language_writes_numbers_so_that_the_synthesis_quotes_it_as_it_is(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_benefit(self, baseline=4.5, target=2, unit='days', current_value=3.25, measured_on='2026-03-02')
        set_sponsor_language(workspace, 'fr')

        run = po(workspace, 'export', '2026-03-01', '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn('baseline: 4,5 days | target: 2 days | latest value: 3,25 days, measured 2026-03-02', run.stdout, 'the values in French')

    def test_verify_accepts_a_view_that_cites_a_benefit_and_refuses_one_that_cites_a_superseded_or_a_missing_benefit(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_benefit(self)
        set_proposal(workspace, {'operations': [benefit_operation(title='Open an account in a quarter of an hour', target=15, supersedes='B-2026-001')]})
        applied(self, workspace, '-Today', '2026-03-10')
        stamp = '\n'.join(line for line in po(workspace, 'export', '2026-03-10', '-Today', '2026-03-10').stdout.split('\n') if line.startswith('> '))
        view = 'views/weekly/2026-03-10.md'

        write_file(workspace / view, f'# Value\n\n{stamp}\n\nTarget lowered to 15 minutes [B-2026-002].\n')
        run = po(workspace, 'verify', view, '-Today', '2026-03-10')
        self.assertEqual(0, run.returncode, f'exit code on a current benefit, with output: {run.stdout}')

        write_file(workspace / view, f'# Value\n\n{stamp}\n\nHalve the time [B-2026-001], and [B-2026-009].\n')
        run = po(workspace, 'verify', view, '-Today', '2026-03-10')
        self.assertEqual(1, run.returncode, f'exit code on a superseded and a missing benefit, with output: {run.stdout}')
        self.assertIn('- B-2026-001 is superseded by B-2026-002.', run.stdout, 'the superseded benefit')
        self.assertIn('- B-2026-009 is not in the register.', run.stdout, 'the missing benefit')

    def test_the_portfolio_view_gives_each_subject_the_count_of_its_benefits_in_play_open_or_achieved(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [subject_operation(title='Card dispute handling', horizon='next'), benefit_operation(),
                                                benefit_operation(title='Fewer files sent back', status='achieved'),
                                                benefit_operation(title='Fewer branch visits', status='dropped')]})

        applied(self, workspace, '-Today', '2026-03-03')

        view = read_view(workspace)
        self.assertRegex(view, r'\| Mobile onboarding \[mobile-onboarding\], 2 benefit\(s\) +\|', 'the subject with two benefits in play')
        self.assertRegex(view, r'\| Card dispute handling \[card-dispute-handling\] +\|', 'the subject without a benefit')
        po(workspace, 'view', 'fr', '-Today', '2026-03-03')
        self.assertIn('Mobile onboarding [mobile-onboarding], 2 bénéfice(s)', read_view(workspace), 'the count in French')

    def test_a_workspace_made_before_the_kit_shipped_benefits_without_their_folder_is_checked_and_exported_as_any_other(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_subject(self)
        shutil.rmtree(workspace / 'register' / 'benefits')
        # The folder may hold nothing git keeps: then there is nothing to commit.
        subprocess.run(['git', '-C', str(workspace), 'commit', '-q', '-am', 'A workspace of an earlier kit'], capture_output=True)

        for command in (['check'], ['export', '2026-03-01']):
            run = po(workspace, *command, '-Today', '2026-03-03')
            self.assertEqual(0, run.returncode, f'exit code of {command[0]}, with output: {run.stdout}')

    def test_check_warns_about_an_open_benefit_that_has_had_no_value_for_longer_than_the_subject_delay_and_not_about_one_measured_within_it_or_one_no_longer_open(self):
        """Ported from benefits.tests.ps1."""
        workspace = workspace_with_subject(self)
        set_proposal(workspace, {'operations': [benefit_operation(title='Never measured'),
                                                benefit_operation(title='Measured long ago', current_value=38, measured_on='2026-02-20'),
                                                benefit_operation(title='Measured this week', current_value=36, measured_on='2026-03-09'),
                                                benefit_operation(title='Achieved without a value', status='achieved')]})
        applied(self, workspace, '-Today', '2026-03-03')

        po(workspace, 'check', '-Today', '2026-03-10')
        self.assertNotIn('B-2026-001', read_check_report(workspace), 'the benefit recorded 7 days ago is stale within the delay of 7 days')

        run = po(workspace, 'check', '-Today', '2026-03-13')
        self.assertEqual(0, run.returncode, f'exit code: a stale benefit is a warning, with output: {run.stdout}')
        self.assertRegex(read_check_report(workspace),
                         r'### Open benefit without a measured value for more than 7 day\(s\)\r?\n\r?\n'
                         r'- Never measured \[B-2026-001\] \(never measured, recorded 2026-03-03\)\r?\n'
                         r'- Measured long ago \[B-2026-002\] \(last measured: 2026-02-20\)\r?\n(\r?\n|$)', 'the stale benefits, each once')


if __name__ == '__main__':
    unittest.main()
