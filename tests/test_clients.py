"""The clients a subject concerns: listed by name in the settings when the PO wants to tell them apart,
named by the project, shown by the views and used to keep to one client's projects. A PO who lists
none never sees the word."""
import re
import unittest

from helpers import (assert_refused, commit_all, new_workspace, po, read_check_report, read_json, read_page, read_view, set_proposal, snapshot,
                     subject_operation, succeeded, text, update_operation, workspace_with_subject, write_json)
from test_backlog import change, create, set_changes
from test_meetings import MORNING, TODAYS_MEETINGS, set_calendar

CLIENTS = ['Harbour Bank', 'North Bank', 'Alpine Bank']


def set_clients(workspace, clients):
    """Lists the clients in the settings, as the PO would."""
    settings = read_json(workspace / 'settings.json')
    settings['clients'] = clients
    write_json(workspace / 'settings.json', settings)


def workspace_with_clients(test):
    """A workspace of Example Bank whose settings list three clients, and whose projects concern
    Harbour Bank, North Bank, all of them, and Harbour Bank with Alpine Bank."""
    workspace = new_workspace(test)
    set_clients(workspace, CLIENTS)
    set_proposal(workspace, {'operations': [
        subject_operation(clients=['Harbour Bank']),
        subject_operation(title='Branch kiosks pilot', clients=['North Bank']),
        subject_operation(title='Card dispute handling'),
        subject_operation(title='Loan calculator', horizon='later', clients=['Alpine Bank', 'Harbour Bank'])]})
    succeeded(test, workspace, 'apply', '-Today', '2026-03-02')
    return workspace


def visible(page):
    """A page as its reader sees it: its text, without its scripts and its styles."""
    return text(re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', page))


class ClientsTests(unittest.TestCase):
    def test_a_subject_names_the_clients_it_concerns_among_those_the_settings_list(self):
        workspace = new_workspace(self)
        set_clients(workspace, CLIENTS)
        set_proposal(workspace, {'operations': [subject_operation(clients=['Harbour Bank', 'North Bank'])]})

        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        self.assertEqual(['Harbour Bank', 'North Bank'], read_json(workspace / 'register' / 'subjects' / 'mobile-onboarding.json')['clients'], 'clients recorded')

    def test_settings_with_no_list_of_clients_and_a_subject_recorded_without_them_keep_working_and_a_subject_proposed_without_them_concerns_them_all(self):
        workspace = workspace_with_subject(self)
        # No list of clients in the settings, no field on the project, as an older workspace holds them.
        for path in (workspace / 'settings.json', workspace / 'register' / 'subjects' / 'mobile-onboarding.json'):
            old = read_json(path)
            del old['clients']
            write_json(path, old)
        commit_all(workspace, 'A workspace without clients')
        set_proposal(workspace, {'operations': [subject_operation(title='Card dispute handling'), update_operation('mobile-onboarding', horizon='next')]})

        run = succeeded(self, workspace, 'apply', '-Today', '2026-03-10')

        self.assertRegex(run.stdout, r'(?i)Check: 0 error\(s\)', 'check after apply')
        self.assertEqual([], read_json(workspace / 'register' / 'subjects' / 'card-dispute-handling.json')['clients'],
                         'clients recorded for a subject proposed without them')
        self.assertRegex(read_view(workspace), r'(?i)\| Card dispute handling \[card-dispute-handling\] +\| Product \|', 'the project without clients in the portfolio view')

    def test_the_portfolio_view_shows_the_clients_of_a_subject_beside_its_title_and_nothing_beside_a_subject_that_concerns_them_all(self):
        workspace = new_workspace(self)
        set_clients(workspace, CLIENTS)
        set_proposal(workspace, {'operations': [subject_operation(clients=['North Bank', 'Harbour Bank']), subject_operation(title='Card dispute handling')]})

        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        view = read_view(workspace)
        self.assertRegex(view, r'(?i)\| Mobile onboarding \[mobile-onboarding\] \(North Bank, Harbour Bank\) +\| Product \|', 'the project with clients')
        self.assertRegex(view, r'(?i)\| Card dispute handling \[card-dispute-handling\] +\| Product \|', 'the project without clients')

    def test_view_for_one_client_lists_its_subjects_and_those_that_name_no_client_and_its_stamp_names_the_client(self):
        workspace = workspace_with_clients(self)

        run = succeeded(self, workspace, 'view', 'client', 'Harbour', 'Bank', '-Now', '2026-03-02T09:15:00+01:00')

        view = read_view(workspace)
        self.assertRegex(view, r'(?i)\[mobile-onboarding\] \(Harbour Bank\)', 'the project of the client')
        self.assertRegex(view, r'(?i)\[card-dispute-handling\] +\|', 'the project that names no client')
        self.assertRegex(view, r'(?i)\[loan-calculator\] \(Harbour Bank\) ', 'the project of the client and another')
        self.assertNotRegex(view, '(?i)branch-kiosks-pilot', 'the project of another client is in the view')
        self.assertRegex(view, r'\n> Filtered on the client Harbour Bank: its projects and those that name no client\.\r?\n\r?\n## Now', 'stamp')
        self.assertRegex(run.stdout, r"Portfolio view written in 'en' for the client Harbour Bank: views\\portfolio\.md", 'output')

    def test_a_view_for_one_client_names_no_other_wherever_its_name_stands_and_the_view_of_all_names_them_all(self):
        workspace = new_workspace(self)
        # One client is named as another begins; one has an accent, which an identifier leaves out.
        others = 'Alpine Bank', 'Harbour', 'Cr\u00e9dit Nord'
        set_clients(workspace, ['Harbour Bank', *others])
        settings = read_json(workspace / 'settings.json')
        settings.update(gates=['Alpine Bank review'], mark='Uses data of Alpine Bank')
        write_json(workspace / 'settings.json', settings)
        for_all = {'work_changes': 'no', 'work_changes_reason': 'x', 'value_score': 3, 'value_reason': 'x', 'feasibility_score': 3, 'feasibility_reason': 'x'}
        set_proposal(workspace, {'operations': [
            subject_operation(title='Loan calculator', clients=['Alpine Bank', 'Harbour Bank'], next_step='Harbour Bank and Harbour show it to ALPINE  bank',
                              clearance='cleared', cleared_by='the security lead of Alpine Bank', cleared_on='2026-02-20',
                              gates=[{'name': 'Alpine Bank review', 'state': 'done'}]),
            subject_operation(title='Cr\u00e9dit Nord pilot', horizon='next', mark=True, mark_reason='x', **for_all)]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')

        for kind, file in ((), 'portfolio.md'), (('ranking',), 'ranking.md'), (('governance',), 'governance.md'):
            for language, another in (('en', 'another client'), ('fr', 'un autre client')):
                with self.subTest(view=file, language=language):
                    succeeded(self, workspace, 'view', *kind, language, '-Now', '2026-03-02T09:15:00+01:00')
                    view = read_view(workspace, file)
                    self.assertIn('Loan calculator [loan-calculator] (Alpine Bank, Harbour Bank)', view)
                    self.assertIn('Cr\u00e9dit Nord pilot [credit-nord-pilot]', view)
                    self.assertNotIn(another, view)

                    succeeded(self, workspace, 'view', *kind, language, 'client', 'Harbour Bank', '-Now', '2026-03-02T09:15:00+01:00')
                    view = read_view(workspace, file)
                    self.assertIn('Loan calculator [loan-calculator] (Harbour Bank)', view)
                    self.assertNotRegex(view, r'(?i)alpine|cr[\u00e9e]dit.nord|harbour(?! bank)')
                    self.assertIn(f'{another} pilot', view)
        succeeded(self, workspace, 'view', 'client', 'Harbour Bank', '-Now', '2026-03-02T09:15:00+01:00')
        self.assertIn('Harbour Bank and another client show it to another client', read_view(workspace))
        succeeded(self, workspace, 'view', 'client', 'Cr\u00e9dit Nord', '-Now', '2026-03-02T09:15:00+01:00')
        self.assertIn('Cr\u00e9dit Nord pilot [credit-nord-pilot]', read_view(workspace), 'its own name stays, with its accents or without them')

    def test_a_view_for_one_client_hides_the_name_of_another_however_its_letters_are_written(self):
        workspace = new_workspace(self)
        set_clients(workspace, ['Harbour Bank', 'Credit Nord', '\u00c9pargne Sud', 'C\u0153ur Assurance', 'Stra\u00dfe Bank', 'Port'])
        set_proposal(workspace, {'operations': [
            subject_operation(title='Portal', next_step='D\u00e9j\u00e0 vu: Cr\u00e9dit Nord re\u00e7oit la d\u00e9mo, e\u0301te\u0301. Import, report'),
            subject_operation(title='Pilot of C\u0153ur Assurance', next_step='COEUR ASSURANCE signs, STRASSE BANK too'),
            subject_operation(title='Visit of Stra\u00dfe Bank', next_step='E\u0301pargne Sud signs, then EPARGNE SUD'),
            # The identifier is cut at 60 characters, within the name of the client.
            subject_operation(title='A shared calendar of the releases and of the visits with Credit Nord'),
            subject_operation(title='A shared calendar of the releases and of all visits to Harbour Bank')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        self.assertIn('[a-shared-calendar-of-the-releases-and-of-the-visits-with-cre]', read_view(workspace))

        for kind, file in ((), 'portfolio.md'), (('ranking',), 'ranking.md'), (('governance',), 'governance.md'):
            with self.subTest(view=file):
                succeeded(self, workspace, 'view', *kind, 'client', 'Harbour Bank', '-Now', '2026-03-02T09:15:00+01:00')
                view = read_view(workspace, file)
                self.assertNotRegex(view, '(?i)nord|with-cre|pargne|c(\u0153|oe)ur|assurance|stra(\u00df|ss|-)e|\\bport\\b')
                self.assertIn('Pilot of another client [pilot-of-another client]', view)
                self.assertIn('Portal [portal]', view)
                self.assertIn('all visits to Harbour Bank [a-shared-calendar-of-the-releases-and-of-all-visits-to-harbo]', view, 'its own name')
        succeeded(self, workspace, 'view', 'client', 'Harbour Bank', '-Now', '2026-03-02T09:15:00+01:00')
        self.assertIn('D\u00e9j\u00e0 vu: another client re\u00e7oit la d\u00e9mo, e\u0301te\u0301. Import, report', read_view(workspace), 'the words around keep their accents')
        succeeded(self, workspace, 'view', 'client', 'C\u0153ur Assurance', '-Now', '2026-03-02T09:15:00+01:00')
        self.assertIn('Pilot of C\u0153ur Assurance [pilot-of-coeur-assurance]', read_view(workspace), 'its own name stays')

    def test_view_for_one_client_in_another_language_with_the_name_given_whole_an_unlisted_client_is_refused_and_bank_is_no_longer_taken(self):
        workspace = workspace_with_clients(self)

        succeeded(self, workspace, 'view', 'fr', 'client', 'North Bank', '-Now', '2026-03-02T09:15:00+01:00')

        view = read_view(workspace)
        self.assertRegex(view, '(?i)^# Vue portefeuille', 'title of the view')
        self.assertRegex(view, r'(?i)\[branch-kiosks-pilot\] \(North Bank\)', 'the project of the client')
        self.assertNotRegex(view, '(?i)mobile-onboarding|loan-calculator', 'a subject of another client is in the view')
        self.assertRegex(view, r'\n> Filtrée sur le client North Bank : ses projets et ceux qui ne nomment aucun client\.\r?\n', 'stamp')

        before = snapshot(workspace)
        for client in ('South Bank', 'harbour bank', ''):
            run = po(workspace, 'view', 'client', client, '-Now', '2026-03-02T09:15:00+01:00')

            self.assertEqual(1, run.returncode, f"exit code for '{client}', with output: {run.stdout}")
            self.assertRegex(run.stdout, r"settings\.json lists these clients under 'clients': Harbour Bank, North Bank, Alpine Bank\. "
                                         r"A client the PO names that is not listed, the PO adds there first\.", f"output for '{client}'")
            self.assertEqual(before, snapshot(workspace), f"files of the workspace for '{client}'")
        for command in (('view', 'bank', 'Harbour Bank'), ('view', 'ranking', 'bank', 'Harbour Bank'), ('view', 'governance', 'bank', 'Harbour Bank')):
            run = po(workspace, *command, '-Now', '2026-03-02T09:15:00+01:00')

            self.assertEqual(1, run.returncode, f'exit code of {command}, with output: {run.stdout}')
            self.assertIn('Nothing was written.', run.stdout, f'output of {command}')
            self.assertEqual(before, snapshot(workspace), f'files of the workspace after {command}')

    def test_export_gives_the_clients_of_each_subject_and_says_all_of_a_subject_that_names_none(self):
        workspace = workspace_with_clients(self)

        run = succeeded(self, workspace, 'export', '2026-03-01', '-Now', '2026-03-02T09:15:00+01:00')

        self.assertRegex(run.stdout, r'(?im)^- Loan calculator \[loan-calculator\] \| subject \| fact \| horizon: later \| clearance: none \| clients: Alpine Bank, Harbour Bank$', 'a subject of two clients')
        self.assertRegex(run.stdout, r'(?im)^- Card dispute handling \[card-dispute-handling\] \| subject \| fact \| horizon: now \| clearance: none \| clients: all$', 'a subject that names no client')

    def test_an_unlisted_client_is_refused_at_preview_and_at_apply_on_a_new_subject_and_on_an_update_and_the_refusal_says_the_po_adds_it_to_the_settings(self):
        workspace = workspace_with_subject(self)
        set_clients(workspace, ['Harbour Bank', 'North Bank'])
        commit_all(workspace, 'The PO lists the clients')
        set_proposal(workspace, {'operations': [subject_operation(title='Card dispute handling', clients=['Harbour Bank', 'Alpine Bank']),
                                                update_operation('mobile-onboarding', clients=['harbour bank'])]})

        assert_refused(self, workspace, "Line 1: field 'clients' is 'Alpine Bank'; settings.json lists under 'clients': Harbour Bank, North Bank\\. "
                                        "The PO adds one that is not listed there first\\.",
                       "Line 2: field 'clients' is 'harbour bank'; settings.json lists under 'clients': Harbour Bank, North Bank\\. ")

    def test_a_workspace_that_lists_no_client_shows_the_word_nowhere_in_its_pages_its_intake_card_its_check_its_export_its_brief_or_its_day_page(self):
        workspace = new_workspace(self)
        set_proposal(workspace, {'operations': [
            subject_operation(clearance='cleared', cleared_by='the sponsor', cleared_on='2026-02-20', watch_list={'keywords': ['credit memo']}),
            subject_operation(title='Complaint triage assistant', horizon='later', clearance='pending', evidence_level='reported',
                              problem='Complaints wait three days before anyone reads them.', requested_by='the head of customer care',
                              expected_gain='Every complaint routed within one hour.')]})
        succeeded(self, workspace, 'apply', '-Today', '2026-03-02')
        set_calendar(workspace, TODAYS_MEETINGS)

        said = {'export': succeeded(self, workspace, 'export', '2026-03-01', '-Now', MORNING).stdout,
                'brief': succeeded(self, workspace, 'brief', '-Now', MORNING).stdout}
        for command in (('view', 'ranking'), ('view', 'governance'), ('view', 'intake', 'complaint-triage-assistant'), ('morning',)):
            said[' '.join(command)] = succeeded(self, workspace, *command, '-Now', MORNING).stdout

        pages = {'portfolio view': read_view(workspace), 'ranked portfolio': read_view(workspace, 'ranking.md'),
                 'governance checklist': read_view(workspace, 'governance.md'), 'intake card': read_view(workspace, 'intake/complaint-triage-assistant.md'),
                 'check report': read_check_report(workspace), 'day page': visible(read_page(workspace)), **said}
        for name, page in pages.items():
            self.assertNotRegex(page, '(?i)client', f'the {name}')
        self.assertIn('Credit memo pilot check-in', pages['brief'], 'the brief names the meeting')
        self.assertNotIn('incomplete intake', pages['check report'], 'a request whose card is whole is flagged')

    def test_backlog_check_names_another_client_in_a_ticket_for_one_and_leaves_the_change_valid(self):
        workspace = workspace_with_clients(self)
        ticket = lambda id, subject, **fields: create(**{'id': id, 'subject': subject, 'state': 'proposed', 'after': {'title': 'Resume later'}, **fields})
        set_changes(self, workspace,
                    # Named in a text, over two lines; in the name of the note it comes from; and by its own client alone.
                    ticket('1', 'mobile-onboarding', after={'title': 'Resume later', 'description': 'It took three weeks at north\nbank, not at Harbour Bank.'}),
                    ticket('2', 'mobile-onboarding', source={'where': 'raw/2026-02-02-alpine-bank-pilot.md', 'read_on': '2026-03-02'}),
                    ticket('3', 'loan-calculator', reason='Harbour Bank and Alpine Bank asked for it.'),
                    # A subject that concerns every client, a change that names no subject, and one that is over.
                    ticket('4', 'card-dispute-handling', reason='North Bank asked for it.'),
                    change(id='5', state='proposed', after='Scan screen of North Bank'),
                    ticket('6', 'mobile-onboarding', reason='North Bank asked for it.', state='refused'))

        printed = succeeded(self, workspace, 'backlog', 'check').stdout

        self.assertIn('Change proposal: 6 change(s), valid.', printed)
        self.assertEqual([('1', 'Harbour Bank', 'North Bank'), ('2', 'Harbour Bank', 'Alpine Bank')],
                         re.findall(r'(?m)^Change (\d) is for (.+?) and names another client, (.+?):', printed))

    def test_backlog_check_of_a_client_whose_name_holds_another_and_of_a_po_who_lists_none(self):
        workspace = workspace_with_clients(self)
        set_clients(workspace, ['Harbour Bank', 'Harbour', 'North Bank'])
        set_changes(self, workspace, create(subject='mobile-onboarding', state='proposed', after={'title': 'Resume later'}, reason='Harbour Bank asked for it.'))
        self.assertNotIn('another client', succeeded(self, workspace, 'backlog', 'check').stdout)

        set_clients(workspace, [])
        set_changes(self, workspace, create(subject='mobile-onboarding', state='proposed', after={'title': 'Resume later'}, reason='North Bank asked for it.'))
        self.assertNotRegex(succeeded(self, workspace, 'backlog', 'check').stdout, '(?i)client')


if __name__ == '__main__':
    unittest.main()
