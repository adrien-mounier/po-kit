"""The intake of requests: a request, whatever it is about, becomes a subject under Later, pending, with an intake card."""
import unittest

from helpers import (KIT, assert_refused, commit_all, edit_json, new_workspace, po, read_check_report, read_json, read_view, set_proposal,
                     snapshot, subject_operation, succeeded, write_file, write_json)

MORNING = '2026-03-02T09:15:00+01:00'
CARD = 'views/intake/complaint-triage-assistant.md'


def intake_operation(**fields):
    """A request a colleague of Example Bank sends the PO, taken in as a subject with every intake part;
    fields works as in subject_operation."""
    intake = {'title': 'Complaint triage assistant', 'horizon': 'later', 'clearance': 'pending', 'clients': ['Harbour Bank'],
              'problem': 'Complaints wait three days before anyone reads them.', 'requested_by': 'the head of customer care of Harbour Bank',
              'expected_gain': 'Every complaint routed within one hour.'}
    return subject_operation(**{**intake, **fields})


def workspace_with_clients(test, *clients):
    """A workspace whose settings list these clients, committed."""
    workspace = new_workspace(test)
    edit_json(workspace / 'settings.json', lambda settings: settings.update(clients=list(clients)))
    commit_all(workspace, 'Clients')
    return workspace


def intake_workspace(test, *operations):
    """A workspace whose settings list Harbour Bank, and whose register holds these subjects."""
    workspace = workspace_with_clients(test, 'Harbour Bank')
    set_proposal(workspace, {'operations': list(operations)})
    succeeded(test, workspace, 'apply', '-Today', '2026-03-02')
    return workspace


def read_card(workspace):
    return (workspace / CARD).read_text(encoding='utf-8').replace('\r\n', '\n')


class IntakeTests(unittest.TestCase):
    def test_a_subject_records_whether_the_work_changes_yes_no_or_unknown_with_one_sentence_any_other_answer_is_refused(self):
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation(work_changes='maybe')]})
        assert_refused(self, workspace, r"Line 1: field 'work_changes' is 'maybe'; allowed: yes, no, unknown\.")

        set_proposal(workspace, {'operations': [subject_operation(work_changes='yes', work_changes_reason='The analysts review a draft instead of writing from scratch.')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        subject = read_json(workspace / 'register' / 'subjects' / 'mobile-onboarding.json')
        self.assertEqual('yes', subject['work_changes'], 'work changes')
        self.assertEqual('The analysts review a draft instead of writing from scratch.', subject['work_changes_reason'], 'its sentence')

    def test_a_subject_recorded_before_the_intake_without_its_parts_or_the_work_changes_answer_still_passes_the_check(self):
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation()]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        path = workspace / 'register' / 'subjects' / 'mobile-onboarding.json'
        old = read_json(path)
        for field in ('work_changes', 'work_changes_reason', 'problem', 'requested_by', 'expected_gain'):
            del old[field]
        write_json(path, old)
        commit_all(workspace, 'A subject of an older workspace')

        run = succeeded(self, workspace, 'check', '-Today', '2026-03-02')

        self.assertRegex(run.stdout, r'(?i)Check: 0 error\(s\)', 'summary')

    def test_a_request_taken_in_records_its_intake_parts_the_problem_who_asks_and_the_expected_gain_and_never_the_data_needed(self):
        workspace = workspace_with_clients(self, 'Harbour Bank', 'North Bank')
        set_proposal(workspace, {'operations': [intake_operation(data_needed='Two years of complaint mails, with their category.')]})
        assert_refused(self, workspace, "unknown field 'data_needed'")

        set_proposal(workspace, {'operations': [intake_operation()]})

        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        subject = read_json(workspace / 'register' / 'subjects' / 'complaint-triage-assistant.json')
        self.assertEqual('Complaints wait three days before anyone reads them.', subject['problem'], 'problem')
        self.assertEqual('the head of customer care of Harbour Bank', subject['requested_by'], 'who asks')
        self.assertEqual('Every complaint routed within one hour.', subject['expected_gain'], 'expected gain')
        self.assertNotIn('data_needed', subject, 'the data needed')

    def test_check_warns_of_a_subject_under_later_pending_whose_intake_parts_are_incomplete_and_names_the_parts_missing_never_its_clients(self):
        # A complete card raises no warning: the problem, who asks and the expected gain are the whole intake.
        workspace = intake_workspace(self, intake_operation(clients=None), intake_operation(title='Credit memo drafting', clients=None, expected_gain=None),
                                     # Not an intake: under Now, or under Later with another clearance.
                                     subject_operation(title='Mobile onboarding', clearance='pending'),
                                     subject_operation(title='Paper statements', horizon='later'))

        succeeded(self, workspace, 'check', '-Today', '2026-03-02')

        report = read_check_report(workspace)
        self.assertRegex(report, r'### Subject under Later, pending, with an incomplete intake\r?\n\r?\n'
                                 r'- Credit memo drafting \[credit-memo-drafting\] \(missing: expected gain\)\r?\n', 'the warning')
        self.assertNotRegex(report, '(?i)complaint-triage-assistant|mobile-onboarding|paper-statements', 'a subject warned of wrongly')

    def test_view_intake_writes_the_intake_card_of_a_subject_stamped_as_a_view_its_clients_its_parts_whether_the_work_changes_and_its_clearance(self):
        workspace = intake_workspace(self, intake_operation(work_changes='yes', work_changes_reason='Care agents stop sorting complaints by hand.'))

        run = succeeded(self, workspace, 'view', 'intake', 'complaint-triage-assistant', '-Now', MORNING)

        self.assertRegex(run.stdout, r'(?i)views\\intake\\complaint-triage-assistant\.md', 'output')
        card = read_card(workspace)
        self.assertRegex(card, r'^# Intake card: Complaint triage assistant \[complaint-triage-assistant\]\n\n> Generated: 2026-03-02T09:15:00\+01:00\.\n', 'title and stamp')
        for part in ('\nClients: Harbour Bank\n\n## Problem\n\nComplaints wait three days before anyone reads them.',
                     '## Who asks\n\nthe head of customer care of Harbour Bank\n\n## Expected gain\n\nEvery complaint routed within one hour.',
                     # The settings name no mark: the card has none.
                     '## Does the way people work change?\n\nYes: Care agents stop sorting complaints by hand.\n\n## Clearance\n\nPending\n'):
            self.assertIn(part, card, 'a part of the card')
        self.assertNotIn('Data needed', card, 'the data needed')
        self.assertNotEqual(0xEF, (workspace / CARD).read_bytes()[0], 'the card opens with a byte order mark')
        succeeded(self, workspace, 'verify', CARD)

    def test_a_part_missing_from_the_intake_card_is_shown_as_not_given_never_left_out_and_so_is_the_work_changes_answer_and_no_client_is_all_of_them(self):
        workspace = intake_workspace(self, intake_operation(clients=None, expected_gain=None))

        succeeded(self, workspace, 'view', 'intake', 'complaint-triage-assistant', '-Now', MORNING)

        card = read_card(workspace)
        self.assertIn('\nClients: all\n', card, 'the clients of a subject that names none')
        self.assertIn('## Expected gain\n\nnot given\n', card, 'the expected gain')
        self.assertIn('## Does the way people work change?\n\nnot given\n', card, 'the work changes answer')

    def test_view_intake_in_french_writes_the_fiche_de_demande_from_the_french_template_and_labels_what_the_record_says_is_not_translated(self):
        workspace = intake_workspace(self, intake_operation(expected_gain=None, work_changes='unknown'))

        succeeded(self, workspace, 'view', 'intake', 'complaint-triage-assistant', 'fr', '-Now', MORNING)

        card = read_card(workspace)
        self.assertRegex(card, r'^# Fiche de demande : Complaint triage assistant \[complaint-triage-assistant\]\n', 'the title')
        self.assertIn('\nnon renseigné\n', card, 'a part not given')
        self.assertIn('\nInconnu\n', card, 'the work changes answer')
        self.assertIn('\nEn attente\n', card, 'the clearance')
        self.assertIn('\nComplaints wait three days before anyone reads them.\n', card, 'the problem, as recorded')
        self.assertIn('\n> Génération : 2026-03-02', card, 'the stamp in French')
        self.assertIn('\nClients : Harbour Bank\n', card, 'the clients')
        succeeded(self, workspace, 'verify', CARD)

    def test_view_intake_of_a_subject_the_register_does_not_hold_or_without_a_subject_is_refused_and_writes_nothing(self):
        workspace = intake_workspace(self, intake_operation())
        before = snapshot(workspace)

        for given in (['credit-memo-drafting'], []):
            run = po(workspace, 'view', 'intake', *given, '-Now', MORNING)
            self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
            self.assertRegex(run.stdout, '(?i)view intake <subject>', 'how to call it')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_a_template_of_the_organisation_in_the_workspace_replaces_the_kits_for_that_workspace_the_kits_stays_in_tools(self):
        workspace = intake_workspace(self, intake_operation())
        kit_template = workspace / 'tools' / 'templates' / 'intake-en.md'
        kit_before = kit_template.read_bytes()
        write_file(workspace / 'templates' / 'intake-en.md',
                   '# Request {title} [{id}]\n\n{stamp}\n\nPain: {problem}\nClients: {clients}\nRequester: {requested_by}\n'
                   'Value: {expected_gain}\nNew way of working: {work_changes}\nGo-ahead: {clearance}\n')

        succeeded(self, workspace, 'view', 'intake', 'complaint-triage-assistant', '-Now', MORNING)

        card = read_card(workspace)
        self.assertRegex(card, r'^# Request Complaint triage assistant \[complaint-triage-assistant\]\n', 'the title of the organisation')
        self.assertIn('\nClients: Harbour Bank\nRequester: the head of customer care of Harbour Bank\nValue: Every complaint', card, 'the parts, as the organisation lays them out')
        self.assertIn('\nNew way of working: not given\nGo-ahead: Pending\n', card, 'the work changes answer and the clearance')
        self.assertEqual(kit_before, kit_template.read_bytes(), "the kit's template")

    def test_the_kit_ships_an_intake_card_template_in_every_language_it_has_labels_for_each_written_as_utf_8_without_a_byte_order_mark(self):
        tools = KIT / 'workspace-template' / 'tools'
        for language in (tools / 'labels').glob('*.json'):
            path = tools / 'templates' / f'intake-{language.stem}.md'
            self.assertTrue(path.is_file(), f"no intake card template in '{language.stem}'")
            self.assertNotEqual(0xEF, path.read_bytes()[0], f"the template in '{language.stem}' opens with a byte order mark")

    def test_the_workspace_rules_say_where_a_template_of_the_organisation_goes_that_it_replaces_the_kits_there_only_and_that_every_new_subject_gets_the_work_changes_question(self):
        rules = (KIT / 'workspace-template' / 'AGENTS.md').read_text(encoding='utf-8')

        self.assertRegex(rules, r'(?i)A template of the organisation goes in `templates/intake-<language>\.md` in this workspace', 'where the template of the organisation goes')
        self.assertRegex(rules, "(?i)replaces the kit's for this workspace only", 'what it replaces')
        self.assertRegex(rules, '(?i)`view intake <subject>`', 'how the card is written')
        self.assertRegex(rules, '(?i)For every new subject, a request or not, ask whether the way people work changes', 'the work changes question')

    def test_the_workspace_rules_and_the_routines_take_in_any_request_ask_the_organisations_own_intake_questions_and_never_the_data_needed(self):
        for name in ('workspace-template/AGENTS.md', 'routines/po-kit-collect/SKILL.md', 'routines/po-kit-subject/SKILL.md'):
            text = (KIT / name).read_text(encoding='utf-8')
            self.assertRegex(text, "(?i)the organisation's own intake questions", f'{name}: the questions of the organisation')
            self.assertNotRegex(text, '(?i)data[ _]needed|AI use case', f'{name}: the intake of an AI use case')

    def test_a_refused_request_is_closed_with_its_reason_in_its_history_and_leaves_the_portfolio_view(self):
        workspace = intake_workspace(self, intake_operation())
        set_proposal(workspace, {'operations': [{'op': 'update', 'id': 'complaint-triage-assistant', 'interpreted': False,
                                                 'source': {'where': 'conversation with the PO', 'read_on': '2026-03-09'},
                                                 'fields': {'status': 'closed', 'notes': 'Refused on 2026-03-09: the complaint mails cannot leave Harbour Bank.'}}]})

        succeeded(self, workspace, 'apply', '-Today', '2026-03-09')

        subject = read_json(workspace / 'register' / 'subjects' / 'complaint-triage-assistant.json')
        self.assertEqual('closed', subject['status'], 'status')
        self.assertEqual('Refused on 2026-03-09: the complaint mails cannot leave Harbour Bank.',
                         [change for change in subject['history'] if change['field'] == 'notes'][0]['new'], 'the reason in the history')
        self.assertNotIn('complaint-triage-assistant', read_view(workspace), 'the refused request is still in the portfolio view')

    def test_a_template_that_leaves_out_a_part_of_the_card_is_refused_with_the_parts_it_lacks_and_writes_nothing(self):
        workspace = intake_workspace(self, intake_operation())
        write_file(workspace / 'templates' / 'intake-en.md', '# {title} [{id}]\n\n{stamp}\n\n{problem} {clients} {requested_by} {clearance}\n')
        before = snapshot(workspace)

        run = po(workspace, 'view', 'intake', 'complaint-triage-assistant', '-Now', MORNING)

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?i)templates\\intake-en\.md lacks \{expected_gain\}, \{work_changes\}', 'the parts it lacks')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_when_the_settings_list_no_client_the_card_leaves_out_every_line_that_names_clients_and_a_template_without_them_is_taken(self):
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [intake_operation(clients=None)]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        write_file(workspace / 'templates' / 'intake-en.md',
                   '# {title} [{id}]\n\n{stamp}\n\n| Part | Answer |\n|---|---|\n| Problem | {problem} |\n| Clients | {clients} |\n| Requested by | {requested_by} |\n'
                   '| Expected gain | {expected_gain} |\n| Work changes | {work_changes} |\n| Clearance | {clearance} |\n')

        succeeded(self, workspace, 'view', 'intake', 'complaint-triage-assistant', '-Now', MORNING)

        card = read_card(workspace)
        self.assertIn('| Problem | Complaints wait three days before anyone reads them. |\n| Requested by | the head of customer care of Harbour Bank |\n', card,
                      "the organisation's card, without its line of clients")
        self.assertNotIn('Clients', card, 'the card names clients')

        write_file(workspace / 'templates' / 'intake-en.md', '# {title} [{id}]\n\n{stamp}\n\n{problem} {requested_by} {expected_gain} {work_changes} {clearance}\n')

        succeeded(self, workspace, 'view', 'intake', 'complaint-triage-assistant', '-Now', MORNING)

        self.assertIn('\nComplaints wait three days before anyone reads them. the head of customer care', read_card(workspace), 'the card of a template without clients')

    def test_when_the_settings_name_a_mark_the_card_gives_it_under_that_name_with_its_reason_and_a_template_of_the_organisation_without_it_is_taken(self):
        workspace = workspace_with_clients(self, 'Harbour Bank')
        edit_json(workspace / 'settings.json', lambda settings: settings.update(mark='Uses customer data'))
        commit_all(workspace, 'The mark')
        set_proposal(workspace, {'operations': [intake_operation(mark=True, mark_reason='It reads the complaint mails of customers.'),
                                                intake_operation(title='Credit memo drafting')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        succeeded(self, workspace, 'view', 'intake', 'complaint-triage-assistant', '-Now', MORNING)
        self.assertIn('\n## Uses customer data\n\nYes: It reads the complaint mails of customers.\n\n## Clearance\n', read_card(workspace), 'the mark')
        succeeded(self, workspace, 'view', 'intake', 'credit-memo-drafting', '-Now', MORNING)
        self.assertIn('\n## Uses customer data\n\nnot given\n', read_view(workspace, 'intake/credit-memo-drafting.md').replace('\r\n', '\n'), 'a mark not given')

        # An organisation's card made before the mark keeps working, without it.
        write_file(workspace / 'templates' / 'intake-en.md',
                   '# {title} [{id}]\n\n{stamp}\n\n{problem} {clients} {requested_by} {expected_gain} {work_changes} {clearance}\n')
        succeeded(self, workspace, 'view', 'intake', 'complaint-triage-assistant', '-Now', MORNING)
        self.assertNotIn('customer data', read_card(workspace), "the organisation's card")


if __name__ == '__main__':
    unittest.main()
