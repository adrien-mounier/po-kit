"""Scores and the ranked portfolio: value, feasibility and risk from 1 to 5, each with its reason, the
mark with its reason, and the view that ranks the subjects by value times feasibility."""
import unittest

from helpers import (KIT, assert_refused, commit_all, edit_json, new_workspace, po, read_check_report, read_json, rows, set_proposal,
                     subject_operation, succeeded, update_operation, write_json)
from test_intake import workspace_with_clients

MORNING = '2026-03-02T09:15:00+01:00'
MARKED = '**\u26a0 Yes**'


def scored_operation(title, value, feasibility, **fields):
    """A subject of Example Bank with a value and a feasibility score, each with its reason. A score
    given as None is left out; fields works as in subject_operation."""
    scored = {'title': title}
    if value is not None:
        scored.update(value_score=value, value_reason='It saves the analysts hours each week.')
    if feasibility is not None:
        scored.update(feasibility_score=feasibility, feasibility_reason='The data is at hand.')
    return subject_operation(**{**scored, **fields})


def marked_workspace(test, mark='AI Act high-risk'):
    """A workspace whose settings name the mark, committed."""
    workspace = new_workspace(test)
    edit_json(workspace / 'settings.json', lambda settings: settings.update(mark=mark))
    commit_all(workspace, 'The mark')
    return workspace


def ranked_workspace(test, *operations, mark=None):
    """A workspace whose settings list the clients of Example Bank, and name the mark when one is
    given, and whose register holds these subjects, recorded on 2 March 2026."""
    workspace = workspace_with_clients(test, 'Harbour Bank', 'North Bank')
    if mark:
        edit_json(workspace / 'settings.json', lambda settings: settings.update(mark=mark))
        commit_all(workspace, 'The mark')
    set_proposal(workspace, {'operations': list(operations)})
    succeeded(test, workspace, 'apply', '-Today', '2026-03-02')
    return workspace


def read_ranking(workspace):
    return (workspace / 'views' / 'ranking.md').read_text(encoding='utf-8').replace('\r\n', '\n')


class RankingTests(unittest.TestCase):
    def test_a_subject_records_a_value_a_feasibility_and_a_risk_score_from_1_to_5_and_the_mark_each_with_its_reason(self):
        workspace = marked_workspace(self)
        set_proposal(workspace, {'operations': [scored_operation('Credit memo drafting', 4, 3, risk_score=2, risk_reason='A person reviews every draft.',
                                                                 mark=False, mark_reason='It drafts a memo; it does not assess creditworthiness.')]})

        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        subject = read_json(workspace / 'register' / 'subjects' / 'credit-memo-drafting.json')
        self.assertEqual(4, subject['value_score'], 'value score')
        self.assertEqual(3, subject['feasibility_score'], 'feasibility score')
        self.assertEqual(2, subject['risk_score'], 'risk score')
        self.assertEqual('A person reviews every draft.', subject['risk_reason'], 'its reason')
        self.assertIs(False, subject['mark'], 'the mark')
        self.assertEqual('It drafts a memo; it does not assess creditworthiness.', subject['mark_reason'], 'its reason')

    def test_a_score_outside_1_to_5_or_that_is_not_a_whole_number_is_refused_with_its_reason_and_nothing_is_written(self):
        workspace = marked_workspace(self)
        set_proposal(workspace, {'operations': [scored_operation('Credit memo drafting', 0, 6), scored_operation('Complaint triage assistant', 2.5, '3'),
                                                subject_operation(title='Payment dispute triage', mark='yes', mark_reason='It sorts disputes.')]})

        assert_refused(self, workspace,
                       "Line 1: field 'value_score' is '0'; allowed: 1, 2, 3, 4, 5",
                       "Line 1: field 'feasibility_score' is '6'; allowed: 1, 2, 3, 4, 5",
                       r"Line 2: field 'value_score' must be a whole number, not '2\.5'",
                       "Line 2: field 'feasibility_score' must be a whole number, not '3'",
                       "Line 3: field 'mark' must be true or false, not 'yes'")

    def test_a_mark_where_the_settings_name_none_is_refused_as_a_subject_created_or_updated_and_is_an_error_of_the_check(self):
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [scored_operation('Credit memo drafting', 4, 3)]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        set_proposal(workspace, {'operations': [subject_operation(title='Payment dispute triage', mark=True, mark_reason='It sorts disputes.'),
                                                update_operation('credit-memo-drafting', mark=False, mark_reason='It drafts a memo.')]})

        assert_refused(self, workspace,
                       "Line 1: field 'mark' answers the mark, and settings.json names none under 'mark'",
                       "Line 2: field 'mark' answers the mark, and settings.json names none under 'mark'")

        # A mark recorded while the settings named one, which they no longer name.
        edit_json(workspace / 'settings.json', lambda settings: settings.update(mark='AI Act high-risk'))
        set_proposal(workspace, {'operations': [update_operation('credit-memo-drafting', mark=False, mark_reason='It drafts a memo.')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        edit_json(workspace / 'settings.json', lambda settings: settings.update(mark=''))
        run = po(workspace, 'check', '-Today', '2026-03-02')

        self.assertEqual(1, run.returncode, f'exit code of the check, with output: {run.stdout}')
        self.assertRegex(read_check_report(workspace), r"- Credit memo drafting \[credit-memo-drafting\] \(field 'mark' answers the mark, and settings\.json names none under 'mark'\)",
                         'the check report')

    def test_a_score_or_the_mark_without_its_reason_is_refused_as_a_subject_created_or_as_a_proposal_leaves_it_and_is_an_error_of_the_check(self):
        workspace = marked_workspace(self)
        set_proposal(workspace, {'operations': [scored_operation('Credit memo drafting', 4, 3)]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        set_proposal(workspace, {'operations': [subject_operation(title='Complaint triage assistant', value_score=4, risk_score=3, risk_reason=' '),
                                                subject_operation(title='Payment dispute triage', mark=True),
                                                update_operation('credit-memo-drafting', value_reason='')]})

        assert_refused(self, workspace,
                       "Line 1: score without its reason: 'value_score' needs 'value_reason', 'risk_score' needs 'risk_reason'",
                       "Line 2: score without its reason: 'mark' needs 'mark_reason'",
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
        workspace = ranked_workspace(self, scored_operation('Paper statements', 2, 5, risk_score=1, risk_reason='Nothing sensitive.'),
                                     scored_operation('Credit memo drafting', 5, 2, work_changes='yes', work_changes_reason='Analysts review a draft.'),
                                     scored_operation('Complaint triage assistant', 4, 4, clients=['Harbour Bank'], risk_score=3, risk_reason='Customer data.'),
                                     scored_operation('Branch kiosks pilot', 5, 2, work_changes='no', work_changes_reason='A screen is added.'),
                                     scored_operation('Card dispute handling', 4, None),
                                     subject_operation(title='Mobile onboarding', work_changes='unknown'))

        run = succeeded(self, workspace, 'view', 'ranking', '-Now', MORNING)

        self.assertRegex(run.stdout, r'(?i)views\\ranking\.md', 'output')
        view = read_ranking(workspace)
        self.assertRegex(view, r'^# Ranked portfolio\n\n> Generated: 2026-03-02T09:15:00\+01:00\.\n', 'title and stamp')
        self.assertRegex(view, r'\| Rank \| Subject +\| Value x feasibility \| Value \| Feasibility \| Risk \| Work changes \|', 'header of the ranked table, with no mark named')
        self.assertIn('Risk and whether the work changes stand beside the score, never in it.', view, 'the note')
        self.assertNotIn('mark', view.lower(), 'a mark in the view, with none named')
        self.assertEqual('\n'.join([
            '1 | Complaint triage assistant [complaint-triage-assistant] (Harbour Bank) | 16 | 4 | 4 | 3 | -',
            '2 | Branch kiosks pilot [branch-kiosks-pilot] | 10 | 5 | 2 | - | No',
            '3 | Credit memo drafting [credit-memo-drafting] | 10 | 5 | 2 | - | Yes',
            '4 | Paper statements [paper-statements] | 10 | 2 | 5 | 1 | -']), rows(view, 'Ranked'), 'the subjects ranked')
        self.assertEqual('\n'.join([
            'Card dispute handling [card-dispute-handling] | 4 | - | - | -',
            'Mobile onboarding [mobile-onboarding] | - | - | - | Unknown']), rows(view, 'Not scored'), 'the subjects not scored, after')
        self.assertNotEqual(0xEF, (workspace / 'views' / 'ranking.md').read_bytes()[0], 'the view opens with a byte order mark')
        succeeded(self, workspace, 'verify', 'views/ranking.md')

    def test_with_a_named_mark_its_column_stands_under_that_name_and_a_subject_marked_yes_is_shown_so_in_a_word_and_an_icon_whatever_its_score_at_the_top_of_the_ranking_and_among_those_not_scored(self):
        workspace = ranked_workspace(
            self, scored_operation('Instant credit scoring', 5, 5, mark=True, mark_reason='It scores the creditworthiness of retail customers.'),
            scored_operation('Credit memo drafting', 3, 3, mark=False, mark_reason='It drafts a memo for an analyst.'),
            subject_operation(title='Loan applicant screening', mark=True, mark_reason='It screens loan applicants.'), mark='AI Act high-risk')

        succeeded(self, workspace, 'view', 'ranking', '-Now', MORNING)

        view = read_ranking(workspace)
        self.assertRegex(view, r'\| Rank \| Subject +\| Value x feasibility \| Value \| Feasibility \| Risk \| AI Act high-risk \| Work changes \|', 'header of the ranked table')
        self.assertIn('Risk, AI Act high-risk and whether the work changes stand beside the score, never in it.', view, 'the note')
        ranked = rows(view, 'Ranked').split('\n')
        self.assertEqual(f'1 | Instant credit scoring [instant-credit-scoring] | 25 | 5 | 5 | - | {MARKED} | -', ranked[0], 'the subject marked yes ranked first, marked')
        self.assertEqual('2 | Credit memo drafting [credit-memo-drafting] | 9 | 3 | 3 | - | No | -', ranked[1], 'the subject marked no')
        self.assertEqual(f'Loan applicant screening [loan-applicant-screening] | - | - | - | {MARKED} | -', rows(view, 'Not scored'),
                         'the subject marked yes not scored, marked')

    def test_view_ranking_keeps_to_the_subjects_of_one_client_and_those_that_name_none_says_so_in_its_stamp_and_writes_its_labels_in_french(self):
        workspace = ranked_workspace(
            self, scored_operation('Complaint triage assistant', 4, 4, clients=['Harbour Bank'], work_changes='yes', work_changes_reason='Agents stop sorting by hand.'),
            scored_operation('Payment dispute triage', 5, 5, clients=['North Bank']),
            scored_operation('Instant credit scoring', 3, 2, mark=True, mark_reason='It scores the creditworthiness of retail customers.'), mark='AI Act high-risk')

        succeeded(self, workspace, 'view', 'ranking', 'fr', 'client', 'Harbour', 'Bank', '-Now', MORNING)

        view = read_ranking(workspace)
        self.assertRegex(view, '^# Portefeuille classé\n', 'the title in French')
        self.assertRegex(view, r'\| Risque \| AI Act high-risk \| ', 'the mark named as written, on a French page')
        self.assertIn('\n> Filtrée sur le client Harbour Bank', view, 'the stamp names the client')
        self.assertEqual('\n'.join([
            '1 | Complaint triage assistant [complaint-triage-assistant] (Harbour Bank) | 16 | 4 | 4 | - | - | Oui',
            '2 | Instant credit scoring [instant-credit-scoring] | 6 | 3 | 2 | - | **\u26a0 Oui** | -']), rows(view, 'Classés'),
            'the subjects of Harbour Bank and those of every client')
        self.assertNotIn('payment-dispute-triage', view, 'the subject of North Bank is shown')
        self.assertIn('## Non notés\n\nAucun sujet.', view, 'none left unscored')

    def test_export_gives_the_scores_of_each_subject_and_its_mark_under_the_name_the_settings_give_it_each_with_its_reason_so_that_the_weekly_synthesis_and_the_steering_pack_can_cite_them(self):
        workspace = ranked_workspace(
            self, scored_operation('Instant credit scoring', 5, 4, horizon='later', risk_score=4, risk_reason='A refused loan hurts a customer.',
                                   mark=True, mark_reason='It reads the income of retail customers.'),
            subject_operation(title='Mobile onboarding', mark=False, mark_reason='It reads identity documents only.'),
            subject_operation(title='Paper statements'), mark='Uses customer income data')

        run = succeeded(self, workspace, 'export', '2026-03-02', '-Now', MORNING)

        lines = run.stdout.split('\n')
        self.assertIn('- Instant credit scoring [instant-credit-scoring] | subject | fact | horizon: later | clearance: none | clients: all | '
                      'value: 5, It saves the analysts hours each week. | feasibility: 4, The data is at hand. | risk: 4, A refused loan hurts a customer. | '
                      'Uses customer income data: yes, It reads the income of retail customers.', lines, 'the scored subject')
        self.assertIn('- Mobile onboarding [mobile-onboarding] | subject | fact | horizon: now | clearance: none | clients: all | Uses customer income data: no, It reads identity documents only.',
                      lines, 'the subject marked no')
        self.assertIn('- Paper statements [paper-statements] | subject | fact | horizon: now | clearance: none | clients: all', lines, 'the subject without scores')

    def test_the_collect_and_subject_routines_propose_scores_on_a_line_of_their_own_interpreted_each_with_its_reason_and_the_mark_only_when_the_settings_name_one_with_no_ai_act_guidance(self):
        for routine in ('po-kit-collect', 'po-kit-subject'):
            text = (KIT / 'routines' / routine / 'SKILL.md').read_text(encoding='utf-8')
            for said in ('`"interpreted": true`', '`value_reason`', '`feasibility_reason`', '`risk_reason`', '`mark_reason`', 'only when `settings.json` names one under `mark`',
                         'never legal advice', 'drop them', '`view ranking`'):
                self.assertIn(said, text, f'the {routine} routine does not say {said}')
            for gone in ('AI Act', 'Annex III', 'creditworthiness', 'compliance function', 'ai_act'):
                self.assertNotIn(gone, text, f'the {routine} routine still says {gone}')
        rules = (KIT / 'workspace-template' / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertRegex(rules, r'(?i)`view ranking` writes the ranked portfolio, `views/ranking\.md`', 'the workspace rules name the ranked portfolio')


if __name__ == '__main__':
    unittest.main()
