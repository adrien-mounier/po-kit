"""Scores and the ranked portfolio: value, feasibility and risk from 1 to 5, each with its reason, the
AI Act mark with its reason, and the view that ranks the subjects by value times feasibility. Ported
from ranking.tests.ps1."""
import unittest

from helpers import (KIT, applied, assert_refused, new_workspace, po, read_json, set_proposal, subject_operation, update_operation,
                     write_json)
from test_check import read_check_report
from test_intake import commit_all, workspace_with_banks
from test_view import rows

MORNING = '2026-03-02T09:15:00+01:00'
HIGH_RISK = '**\u26a0 High-risk**'


def scored_operation(title, value, feasibility, **fields):
    """A subject of Example Bank with a value and a feasibility score, each with its reason. A score
    given as None is left out; fields works as in subject_operation."""
    scored = {'title': title}
    if value is not None:
        scored.update(value_score=value, value_reason='It saves the analysts hours each week.')
    if feasibility is not None:
        scored.update(feasibility_score=feasibility, feasibility_reason='The data is at hand.')
    return subject_operation(**{**scored, **fields})


def ranked_workspace(test, *operations):
    """A workspace whose settings list the client banks of Example Bank, and whose register holds these
    subjects, recorded on 2 March 2026."""
    workspace = workspace_with_banks(test, 'Harbour Bank', 'North Bank')
    set_proposal(workspace, {'operations': list(operations)})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


def read_ranking(workspace):
    return (workspace / 'views' / 'ranking.md').read_text(encoding='utf-8').replace('\r\n', '\n')


class RankingTests(unittest.TestCase):
    def test_a_subject_records_a_value_a_feasibility_and_a_risk_score_from_1_to_5_and_the_ai_act_mark_each_with_its_reason(self):
        """Ported from ranking.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [scored_operation('Credit memo drafting', 4, 3, risk_score=2, risk_reason='A person reviews every draft.',
                                                                 ai_act_high_risk=False, ai_act_reason='It drafts a memo; it does not assess creditworthiness.')]})

        applied(self, workspace, '-Today', '2026-03-02')

        subject = read_json(workspace / 'register' / 'subjects' / 'credit-memo-drafting.json')
        self.assertEqual(4, subject['value_score'], 'value score')
        self.assertEqual(3, subject['feasibility_score'], 'feasibility score')
        self.assertEqual(2, subject['risk_score'], 'risk score')
        self.assertEqual('A person reviews every draft.', subject['risk_reason'], 'its reason')
        self.assertIs(False, subject['ai_act_high_risk'], 'the AI Act mark')
        self.assertEqual('It drafts a memo; it does not assess creditworthiness.', subject['ai_act_reason'], 'its reason')

    def test_a_score_outside_1_to_5_or_that_is_not_a_whole_number_is_refused_with_its_reason_and_nothing_is_written(self):
        """Ported from ranking.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [scored_operation('Credit memo drafting', 0, 6), scored_operation('Complaint triage assistant', 2.5, '3'),
                                                subject_operation(title='Payment dispute triage', ai_act_high_risk='yes', ai_act_reason='It sorts disputes.')]})

        assert_refused(self, workspace,
                       "Line 1: field 'value_score' is '0'; allowed: 1, 2, 3, 4, 5",
                       "Line 1: field 'feasibility_score' is '6'; allowed: 1, 2, 3, 4, 5",
                       r"Line 2: field 'value_score' must be a whole number, not '2\.5'",
                       "Line 2: field 'feasibility_score' must be a whole number, not '3'",
                       "Line 3: field 'ai_act_high_risk' must be true or false, not 'yes'")

    def test_a_score_or_the_ai_act_mark_without_its_reason_is_refused_as_a_subject_created_or_as_a_proposal_leaves_it_and_is_an_error_of_the_check(self):
        """Ported from ranking.tests.ps1."""
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [scored_operation('Credit memo drafting', 4, 3)]})
        applied(self, workspace, '-Today', '2026-03-02')
        set_proposal(workspace, {'operations': [subject_operation(title='Complaint triage assistant', value_score=4, risk_score=3, risk_reason=' '),
                                                subject_operation(title='Payment dispute triage', ai_act_high_risk=True),
                                                update_operation('credit-memo-drafting', value_reason='')]})

        assert_refused(self, workspace,
                       "Line 1: score without its reason: 'value_score' needs 'value_reason', 'risk_score' needs 'risk_reason'",
                       "Line 2: score without its reason: 'ai_act_high_risk' needs 'ai_act_reason'",
                       "Line 3: score without its reason: 'value_score' needs 'value_reason'")

        path = workspace / 'register' / 'subjects' / 'credit-memo-drafting.json'
        record = read_json(path)
        record['feasibility_reason'] = None
        write_json(path, record)
        commit_all(workspace, 'A reason lost outside the register tool')
        run = po(workspace, 'check', '-Today', '2026-03-02')

        self.assertEqual(1, run.returncode, f'exit code of the check, with output: {run.stdout}')
        self.assertRegex(read_check_report(workspace), r"### Score without its reason\r?\n\r?\n- Credit memo drafting \[credit-memo-drafting\] "
                                                       r"\('feasibility_score' needs 'feasibility_reason'\)", 'the check report')

    def test_view_ranking_orders_the_subjects_by_value_times_feasibility_highest_first_ties_by_value_then_title_with_risk_and_whether_the_work_changes_in_their_own_columns_under_a_stamp(self):
        """Ported from ranking.tests.ps1."""
        workspace = ranked_workspace(self, scored_operation('Paper statements', 2, 5, risk_score=1, risk_reason='Nothing sensitive.'),
                                     scored_operation('Credit memo drafting', 5, 2, work_changes='yes', work_changes_reason='Analysts review a draft.'),
                                     scored_operation('Complaint triage assistant', 4, 4, banks=['Harbour Bank'], risk_score=3, risk_reason='Customer data.'),
                                     scored_operation('Branch kiosks pilot', 5, 2, work_changes='no', work_changes_reason='A screen is added.'),
                                     scored_operation('Card dispute handling', 4, None),
                                     subject_operation(title='Mobile onboarding', work_changes='unknown'))

        run = po(workspace, 'view', 'ranking', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?i)views\\ranking\.md', 'output')
        view = read_ranking(workspace)
        self.assertRegex(view, r'^# Ranked portfolio\n\n> Generated: 2026-03-02T09:15:00\+01:00\.\n', 'title and stamp')
        self.assertRegex(view, r'\| Rank \| Subject +\| Value x feasibility \| Value \| Feasibility \| Risk \| AI Act \| Work changes \|', 'header of the ranked table')
        self.assertEqual('\n'.join([
            '1 | Complaint triage assistant [complaint-triage-assistant] (Harbour Bank) | 16 | 4 | 4 | 3 | - | -',
            '2 | Branch kiosks pilot [branch-kiosks-pilot] | 10 | 5 | 2 | - | - | No',
            '3 | Credit memo drafting [credit-memo-drafting] | 10 | 5 | 2 | - | - | Yes',
            '4 | Paper statements [paper-statements] | 10 | 2 | 5 | 1 | - | -']), rows(view, 'Ranked'), 'the subjects ranked')
        self.assertEqual('\n'.join([
            'Card dispute handling [card-dispute-handling] | 4 | - | - | - | -',
            'Mobile onboarding [mobile-onboarding] | - | - | - | - | Unknown']), rows(view, 'Not scored'), 'the subjects not scored, after')
        self.assertNotEqual(0xEF, (workspace / 'views' / 'ranking.md').read_bytes()[0], 'the view opens with a byte order mark')
        verify = po(workspace, 'verify', 'views/ranking.md')
        self.assertEqual(0, verify.returncode, f'verify of the view, with output: {verify.stdout}')

    def test_a_subject_marked_high_risk_under_the_ai_act_is_shown_marked_in_a_word_and_an_icon_whatever_its_score_at_the_top_of_the_ranking_and_among_those_not_scored(self):
        """Ported from ranking.tests.ps1."""
        workspace = ranked_workspace(
            self, scored_operation('Instant credit scoring', 5, 5, ai_act_high_risk=True, ai_act_reason='It scores the creditworthiness of retail customers.'),
            scored_operation('Credit memo drafting', 3, 3, ai_act_high_risk=False, ai_act_reason='It drafts a memo for an analyst.'),
            subject_operation(title='Loan applicant screening', ai_act_high_risk=True, ai_act_reason='It screens loan applicants.'))

        run = po(workspace, 'view', 'ranking', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_ranking(workspace)
        ranked = rows(view, 'Ranked').split('\n')
        self.assertEqual(f'1 | Instant credit scoring [instant-credit-scoring] | 25 | 5 | 5 | - | {HIGH_RISK} | -', ranked[0], 'the high-risk subject ranked first, marked')
        self.assertEqual('2 | Credit memo drafting [credit-memo-drafting] | 9 | 3 | 3 | - | No | -', ranked[1], 'the subject not high-risk')
        self.assertEqual(f'Loan applicant screening [loan-applicant-screening] | - | - | - | {HIGH_RISK} | -', rows(view, 'Not scored'),
                         'the high-risk subject not scored, marked')

    def test_view_ranking_keeps_to_the_subjects_of_one_client_bank_and_those_that_name_none_says_so_in_its_stamp_and_writes_its_labels_in_french(self):
        """Ported from ranking.tests.ps1."""
        workspace = ranked_workspace(
            self, scored_operation('Complaint triage assistant', 4, 4, banks=['Harbour Bank'], work_changes='yes', work_changes_reason='Agents stop sorting by hand.'),
            scored_operation('Payment dispute triage', 5, 5, banks=['North Bank']),
            scored_operation('Instant credit scoring', 3, 2, ai_act_high_risk=True, ai_act_reason='It scores the creditworthiness of retail customers.'))

        run = po(workspace, 'view', 'ranking', 'fr', 'bank', 'Harbour', 'Bank', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        view = read_ranking(workspace)
        self.assertRegex(view, '^# Portefeuille classé\n', 'the title in French')
        self.assertIn('\n> Filtrée sur la banque cliente Harbour Bank', view, 'the stamp names the bank')
        self.assertEqual('\n'.join([
            '1 | Complaint triage assistant [complaint-triage-assistant] (Harbour Bank) | 16 | 4 | 4 | - | - | Oui',
            '2 | Instant credit scoring [instant-credit-scoring] | 6 | 3 | 2 | - | **\u26a0 Haut risque** | -']), rows(view, 'Classés'),
            'the subjects of Harbour Bank and those of every bank')
        self.assertNotIn('payment-dispute-triage', view, 'the subject of North Bank is shown')
        self.assertIn('## Non notés\n\nAucun sujet.', view, 'none left unscored')

    def test_export_gives_the_scores_of_each_subject_and_its_ai_act_mark_each_with_its_reason_so_that_the_weekly_synthesis_and_the_steering_pack_can_cite_them(self):
        """Ported from ranking.tests.ps1."""
        workspace = ranked_workspace(
            self, scored_operation('Instant credit scoring', 5, 4, horizon='later', risk_score=4, risk_reason='A refused loan hurts a customer.',
                                   ai_act_high_risk=True, ai_act_reason='It scores the creditworthiness of retail customers.'),
            subject_operation(title='Mobile onboarding', ai_act_high_risk=False, ai_act_reason='No AI decides anything.'),
            subject_operation(title='Paper statements'))

        run = po(workspace, 'export', '2026-03-02', '-Now', MORNING)

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        lines = run.stdout.split('\n')
        self.assertIn('- Instant credit scoring [instant-credit-scoring] | subject | fact | horizon: later | clearance: none | banks: all | '
                      'value: 5, It saves the analysts hours each week. | feasibility: 4, The data is at hand. | risk: 4, A refused loan hurts a customer. | '
                      'AI Act high-risk: yes, It scores the creditworthiness of retail customers.', lines, 'the scored subject')
        self.assertIn('- Mobile onboarding [mobile-onboarding] | subject | fact | horizon: now | clearance: none | banks: all | AI Act high-risk: no, No AI decides anything.',
                      lines, 'the subject not high-risk')
        self.assertIn('- Paper statements [paper-statements] | subject | fact | horizon: now | clearance: none | banks: all', lines, 'the subject without scores')

    def test_the_collect_and_subject_routines_propose_scores_on_a_line_of_their_own_interpreted_each_with_its_reason_and_the_ai_act_mark_as_a_mark_to_check_from_the_areas_of_annex_iii_never_as_legal_advice(self):
        """Ported from ranking.tests.ps1."""
        for routine in ('collect', 'subject'):
            text = (KIT / 'routines' / routine / 'SKILL.md').read_text(encoding='utf-8')
            for said in ('`"interpreted": true`', '`value_reason`', '`feasibility_reason`', '`risk_reason`', '`ai_act_reason`', 'Annex III',
                         'creditworthiness or the credit score of natural persons', 'safety component', 'never legal advice', 'drop them', '`view ranking`'):
                self.assertIn(said, text, f'the {routine} routine does not say {said}')
        rules = (KIT / 'workspace-template' / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertRegex(rules, r'(?i)`view ranking` writes the ranked portfolio, `views/ranking\.md`', 'the workspace rules name the ranked portfolio')


if __name__ == '__main__':
    unittest.main()
