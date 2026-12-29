"""The governance checklist, every subject with the state of each gate of the organisation, and the
objectives evidence, the records that show each objective of the PO."""
import re
import unittest

from helpers import KIT, commit_all, edit_json, new_workspace, read_view, record_operation, set_proposal, subject_operation, succeeded

MORNING = '2026-03-02T09:15:00+01:00'


def governance_workspace(test, *operations):
    """A workspace whose settings list the gates, the objectives and the client banks of Example Bank,
    and whose register holds these records, recorded on 2 March 2026."""
    workspace = new_workspace(test)
    edit_json(workspace / 'settings.json', lambda settings: settings.update(
        gates=['architecture review', 'security review'],
        objectives=[{'number': 1, 'title': 'Halve the time to open an account'}, {'number': 2, 'title': 'Serve every client bank from one platform'}],
        clients=['Harbour Bank', 'North Bank']))
    commit_all(workspace, 'Gates, objectives and clients')
    set_proposal(workspace, {'operations': list(operations)})
    succeeded(test, workspace, 'apply', '-Today', '2026-03-02')
    return workspace


def read_view_lf(workspace, name):
    """A view of the workspace, its line ends as line feeds."""
    return read_view(workspace, name).replace('\r\n', '\n')


def under_heading(view, heading):
    """The lines under a heading of the view, up to the next heading of the same or a higher level,
    blank lines left out, joined by line ends. Table rows come with their cells joined by ' | ', header
    rows left out."""
    level = len(heading.split(' ')[0])
    under, found = False, []
    for line in view.split('\n'):
        if line == heading:
            under = True
            continue
        hashes = re.match(r'^(#+) ', line)
        if under and hashes and len(hashes[1]) <= level:
            under = False
        if under and line.strip():
            found.append(line)
    table = [line for line in found if line.startswith('|')]
    if table:
        return '\n'.join(' | '.join(cell.strip() for cell in line.strip('|').split('|')) for line in table[2:])
    return '\n'.join(found)


def gates(architecture=None, security=None):
    """The gates of a subject: the state of each review, the reviews given None left out."""
    return [{'name': name, 'state': state} for name, state in (('architecture review', architecture), ('security review', security)) if state]


class GovernanceTests(unittest.TestCase):
    def test_view_governance_shows_every_active_subject_with_its_clearance_and_the_state_of_each_gate_the_settings_list_lists_apart_those_missing_a_gate_or_whose_clearance_is_missing_gate_and_those_of_now_and_next_to_confirm(self):
        workspace = governance_workspace(
            self, subject_operation(title='Mobile onboarding', clearance='missing gate', gates=gates('done', 'missing')),
            subject_operation(title='Credit memo drafting', horizon='next', clearance='cleared', cleared_by='the sponsor', cleared_on='2026-02-20', gates=gates('done', 'planned')),
            subject_operation(title='Complaint triage assistant', horizon='later', clearance='pending', gates=gates('missing')),
            subject_operation(title='Paper statements', horizon='later', gates=gates('not required', 'unknown')),
            subject_operation(title='Payments API contribution', kind='contribution', horizon='next', clearance='pending', gates=gates('unknown')),
            subject_operation(title='Branch kiosks pilot', clearance='cleared', cleared_by='the sponsor', cleared_on='2026-02-20', gates=gates('done')))

        run = succeeded(self, workspace, 'view', 'governance', '-Now', MORNING)

        self.assertRegex(run.stdout, r'(?i)views\\governance\.md', 'output')
        view = read_view_lf(workspace, 'governance.md')
        self.assertRegex(view, r'^# Governance checklist\n\n> Generated: 2026-03-02T09:15:00\+01:00\.\n', 'title and stamp')
        self.assertRegex(view, r'\| Subject +\| Clearance +\| architecture review \| security review \|', 'one column per gate of the settings')
        self.assertEqual('\n'.join([
            'Branch kiosks pilot [branch-kiosks-pilot] | Cleared by the sponsor on 2026-02-20 | Done | -',
            'Complaint triage assistant [complaint-triage-assistant] | Pending | **Missing** | -',
            'Credit memo drafting [credit-memo-drafting] | Cleared by the sponsor on 2026-02-20 | Done | Planned',
            'Mobile onboarding [mobile-onboarding] | **Missing gate** | Done | **Missing**',
            'Paper statements [paper-statements] | None | Not required | Unknown',
            'Payments API contribution [payments-api-contribution] | Pending | Unknown | -']), under_heading(view, '## Gates'), 'every subject by title, each gate in its column')
        self.assertEqual('\n'.join([
            '### Missing',
            '- Complaint triage assistant [complaint-triage-assistant]: missing: architecture review',
            '- Mobile onboarding [mobile-onboarding]: missing gate; missing: security review',
            '### To confirm',
            '- Branch kiosks pilot [branch-kiosks-pilot] (Now): not stated: security review',
            '- Payments API contribution [payments-api-contribution] (Next): clearance pending; unknown: architecture review; not stated: security review']),
            under_heading(view, '## Needs attention'), 'missing a gate or whose clearance is missing gate, then Now and Next to confirm; Later never to confirm')
        self.assertNotEqual(0xEF, (workspace / 'views' / 'governance.md').read_bytes()[0], 'the view opens with a byte order mark')
        succeeded(self, workspace, 'verify', 'views/governance.md')
        succeeded(self, workspace, 'view', 'governance', 'fr', '-Now', MORNING)
        view = read_view_lf(workspace, 'governance.md')
        self.assertIn('Mobile onboarding [mobile-onboarding] | **Validation manquante** | Fait | **Manquant**', under_heading(view, '## Validations'), 'in French')
        self.assertIn('- Mobile onboarding [mobile-onboarding]: validation manquante; manque : security review', view, 'in French')

    def test_view_governance_keeps_to_one_client_and_writes_in_french_and_says_so_when_nothing_needs_attention_or_the_settings_list_no_gate(self):
        workspace = governance_workspace(
            self, subject_operation(title='Mobile onboarding', clients=['Harbour Bank'], gates=gates('done', 'done')),
            subject_operation(title='Payment dispute triage', clients=['North Bank'], clearance='missing gate', gates=gates('missing')))

        succeeded(self, workspace, 'view', 'governance', 'fr', 'client', 'Harbour', 'Bank', '-Now', MORNING)

        view = read_view_lf(workspace, 'governance.md')
        self.assertIn('> Filtrée sur le client Harbour Bank', view, 'the stamp names the client')
        self.assertEqual('Mobile onboarding [mobile-onboarding] (Harbour Bank) | Aucun | Fait | Fait', under_heading(view, '## Validations'), 'the project of Harbour Bank, in French')
        self.assertNotIn('payment-dispute-triage', view, 'the project of North Bank is shown')
        self.assertRegex(view, '(?i)## À traiter\n\nRien à traiter\\.', 'nothing needs attention')

        edit_json(workspace / 'settings.json', lambda settings: settings.update(gates=[]))
        commit_all(workspace, 'No gate')
        succeeded(self, workspace, 'view', 'governance', '-Now', MORNING)
        self.assertIn('settings.json lists no gate under "gates"', read_view_lf(workspace, 'governance.md'), 'says the settings list no gate')

    def test_view_objectives_shows_for_each_objective_the_active_subjects_taken_decisions_benefits_commitments_and_open_risks_that_name_it_or_whose_subject_names_it_and_leaves_out_what_is_superseded_dropped_or_closed(self):
        workspace = governance_workspace(self, subject_operation(title='Mobile onboarding', objectives=[1]), subject_operation(title='Paper statements', horizon='later'))
        source = {'where': 'inbox/pilot review.md', 'read_on': '2026-03-02'}
        set_proposal(workspace, {'operations': [
            record_operation('decision', title='Drop the paper form', status='taken', decided_by='the sponsor'),
            record_operation('decision', title='Choose the pilot branches', status='pending'),
            record_operation('commitment', title='Send the pilot figures', owner='the PO', due_date='2026-03-20'),
            record_operation('commitment', title='Brief the branch staff', owner='the PO', status='done'),
            record_operation('commitment', title='Print new leaflets', owner='the PO', status='dropped'),
            record_operation('risk', title='Branch staff not trained in time'),
            record_operation('risk', title='Scanner shortage', status='closed'),
            record_operation('commitment', title='Share the platform roadmap', subject='paper-statements', owner='the PO', objectives=[2]),
            {'op': 'create', 'type': 'benefit', 'interpreted': False, 'fields': {
                'title': 'Halve the time to open an account', 'subject': 'mobile-onboarding', 'metric': 'Minutes to open an account', 'unit': 'minutes',
                'baseline': 40, 'target': 20, 'current_value': 18, 'measured_on': '2026-02-27', 'status': 'achieved', 'owner': 'the head of retail operations',
                'evidence_level': 'fact', 'source': source}},
            {'op': 'create', 'type': 'benefit', 'interpreted': False, 'fields': {
                'title': 'Fewer abandoned applications', 'subject': 'mobile-onboarding', 'metric': 'Abandoned applications', 'unit': '%',
                'baseline': 30, 'owner': 'the head of retail operations', 'evidence_level': 'fact', 'source': source}}]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        run = succeeded(self, workspace, 'view', 'objectives', '-Now', MORNING)

        self.assertRegex(run.stdout, r'(?i)views\\objectives\.md', 'output')
        view = read_view_lf(workspace, 'objectives.md')
        self.assertRegex(view, r'^# Objectives evidence\n\n> Generated: 2026-03-02T09:15:00\+01:00\.\n', 'title and stamp')
        self.assertEqual('\n'.join([
            '### Subjects', '- Mobile onboarding [mobile-onboarding]',
            '### Decisions taken', '- Drop the paper form [D-2026-001], 2026-03-02',
            '### Benefits achieved', '- Halve the time to open an account [B-2026-001]: 18 minutes on 2026-02-27 (baseline 40 minutes, target 20 minutes)',
            '### Benefits open', '- Fewer abandoned applications [B-2026-002]: not measured yet (baseline 30 %)',
            '### Commitments done', '- Brief the branch staff [C-2026-002]',
            '### Commitments open', '- Send the pilot figures [C-2026-001], due 2026-03-20',
            '### Open risks', '- Branch staff not trained in time [R-2026-001]']),
            under_heading(view, '## 1. Halve the time to open an account'), 'the evidence of objective 1, its records and those of its subject')
        for left in ('Choose the pilot branches', 'Print new leaflets', 'Scanner shortage'):
            self.assertNotIn(left.casefold(), view.casefold(), f'{left} is shown')
        self.assertEqual('### Commitments open\n- Share the platform roadmap [C-2026-004]', under_heading(view, '## 2. Serve every client bank from one platform'),
                         'a record that names the objective itself')
        self.assertNotRegex(view, '(?i)the head of retail operations|the sponsor', 'the view names a person')
        succeeded(self, workspace, 'verify', 'views/objectives.md')

    def test_view_objectives_says_when_an_objective_has_no_evidence_yet_and_when_the_settings_list_no_objective_and_writes_in_french(self):
        workspace = governance_workspace(self, subject_operation(title='Mobile onboarding'))

        succeeded(self, workspace, 'view', 'objectives', 'fr', '-Now', MORNING)

        self.assertIn("## 1. Halve the time to open an account\n\nAucune preuve enregistrée pour l'instant.", read_view_lf(workspace, 'objectives.md'), 'no evidence, in French')

        edit_json(workspace / 'settings.json', lambda settings: settings.update(objectives=[]))
        commit_all(workspace, 'No objective')
        succeeded(self, workspace, 'view', 'objectives', '-Now', MORNING)
        self.assertIn('settings.json lists no objective under "objectives"', read_view_lf(workspace, 'objectives.md'), 'says the settings list no objective')

    def test_the_workspace_rules_and_the_routine_that_answers_on_a_project_name_both_views(self):
        rules = (KIT / 'workspace-template' / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertRegex(rules, r'(?i)`view governance` writes the governance checklist, `views/governance\.md`', 'the workspace rules name the governance checklist')
        self.assertRegex(rules, r'(?i)`view objectives` writes the objectives evidence, `views/objectives\.md`', 'the workspace rules name the objectives evidence')
        routine = (KIT / 'routines' / 'po-kit-ask-about-project' / 'SKILL.md').read_text(encoding='utf-8')
        for said in ('`view governance`', '`view objectives`'):
            self.assertIn(said, routine, f'the routine does not say {said}')

    def test_view_governance_escapes_a_pipe_in_a_gate_name_and_keeps_a_title_with_a_line_break_on_one_line_and_says_none_under_a_tier_with_nothing_in_it(self):
        workspace = new_workspace(self)
        edit_json(workspace / 'settings.json', lambda settings: settings.update(gates=['data | privacy']))
        commit_all(workspace, 'A gate with a pipe')
        set_proposal(workspace, {'operations': [subject_operation(title='Mobile\nonboarding', clearance='missing gate', gates=[{'name': 'data | privacy', 'state': 'missing'}])]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        succeeded(self, workspace, 'view', 'governance', '-Now', MORNING)

        view = read_view_lf(workspace, 'governance.md')
        header = [line for line in view.split('\n') if line.startswith('| Subject')][0]
        row = [line for line in view.split('\n') if line.startswith('| Mobile')][0]
        # A cell boundary is a pipe that no backslash escapes.
        self.assertEqual(header.replace('\\|', '').count('|'), row.replace('\\|', '').count('|'), f'as many columns in the header as in a row: {header} / {row}')
        self.assertEqual('\n'.join(['### Missing', '- Mobile onboarding [mobile-onboarding]: missing gate; missing: data | privacy', '### To confirm', 'None.']),
                         under_heading(view, '## Needs attention'), 'the title on one line, and None to confirm')


if __name__ == '__main__':
    unittest.main()
