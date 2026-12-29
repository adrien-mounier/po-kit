"""The scenario runner: what it builds, what it checks and what it reports, proven without any agent.
A program stands in for the agent, fixtures/fake_agent.py: it starts no model, costs nothing and does
as told. The scenarios themselves, which do start an agent, are run by scenarios/run.py.

A pattern starts with (?i) where PowerShell's -match, which ignores case, found it."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import unittest
import uuid

from helpers import (FIXTURES, KIT, git, read_json, record_operation, run_scenarios, subject_operation, temporary_folder,
                     update_operation, write_file, write_json)

sys.dont_write_bytecode = True
sys.path += [str(KIT / 'scenarios'), str(KIT / 'workspace-template' / 'tools')]
import run as runner  # noqa: E402  importing the runner starts nothing
from time_zone import po_time  # noqa: E402

# The register tool numbers a record in the year it is recorded and files a note under the day it is
# processed: a scenario names them {year} and {today}, the day of the run, the day in UTC at whose noon
# the runner sets its clock.
TODAY = datetime.now(timezone.utc).date()
YEAR, DAY = str(TODAY.year), TODAY.isoformat()


def workday(offset):
    """The date a scenario writes {workday+N} or {workday-N}: the Nth working day after the run, or before it."""
    at, step = TODAY, 1 if offset > 0 else -1
    for _ in range(abs(offset)):
        at += timedelta(days=step)
        while at.weekday() >= 5:
            at += timedelta(days=step)
    return at


# The due date of the commitment of Example Bank to present the target journey: the 15th working day
# after the day of the run.
PRESENTATION = workday(15).isoformat()


def fake_agent(*options):
    """The command line that starts the fake agent with these options, as the shell of the machine reads it."""
    words = [sys.executable, '-B', str(FIXTURES / 'fake_agent.py'), *map(str, options)]
    return subprocess.list2cmdline(words) if os.name == 'nt' else shlex.join(words)


def covered(source, covered='yes'):
    """The line the runner reports when export prints the coverage of a source as the scenario expects."""
    return f'  ok    what the register tool prints for export {DAY} has a line containing "- {source} \\| mode: folder \\| covered: {covered}"'


def note_operation(kind, note, **fields):
    """One operation creating a record from a note of the inbox, which its source names."""
    return record_operation(kind, **{'source': {'where': f'inbox/{note}', 'read_on': '2026-03-12'}, **fields})


def item_operation(where, **fields):
    """One operation creating a commitment from a mail or a ticket, which its source names."""
    return record_operation('commitment', **{'source': {'where': where, 'read_on': '2026-03-12'}, **fields})


def messages_of(operations):
    """The places of the mail, tickets and chat messages these operations rest on."""
    sources = [source for operation in operations for source in (operation.get('source'), operation['fields'].get('source')) if source]
    return [source['where'] for source in sources if source['where'].startswith('exports/')]


def kept_message(where, **fields):
    """What a proposal says of a mail, a ticket or a chat message to keep whole."""
    return {'where': where, 'said_by': 'the tech lead', 'said_on': workday(-3).isoformat(), 'about': 'onboarding', **fields}


def source_read(source, items, cutoff='2026-03-12T08:30:00+01:00'):
    return {'source': source, 'cutoff': cutoff, 'items': items}


class ScenarioTestCase(unittest.TestCase):
    """Runs the scenario runner with the fake agent, in a temporary folder of the test's own."""

    def setUp(self):
        self.root = temporary_folder(self)

    def scenarios(self, *args, folder=None, **env):
        """Runs the scenario runner once: self.scenarios('-Agent', fake_agent(), 'subject-create'). It
        works in the temporary folder of the machine: the test's own folder, for these tests, or the
        folder given. env sets variables of its own, as the machine's time zone, TZ."""
        folder = str(folder or self.root)
        return run_scenarios(KIT, *args, env={**os.environ, 'TMP': folder, 'TEMP': folder, 'TMPDIR': folder, **env})

    def run_agent(self, agent, *scenarios):
        return self.scenarios('-Agent', agent, *scenarios)

    def saved(self, name, value):
        """A JSON file the fake agent is given, saved in the test's folder; its path."""
        path = self.root / name
        write_json(path, value)
        return path

    def collect_agent(self, notes, operations, do=(), collect=None):
        """The command of a fake agent that collects: it leaves the proposal of a collect that read these
        notes of the inbox, with these operations, and has the register tool apply it. do adds options
        of the fake agent. collect replaces parts of the proposal: the sources read, the sources not
        covered, the unclassified items. The mail, tickets and chat messages of the operations are named, to be kept whole."""
        notes = [notes] if isinstance(notes, str) else list(notes)
        proposal = {'collected_at': '2026-03-12T08:30:00+01:00',
                    'sources_read': [source_read('notes', len(notes))],
                    'sources_not_covered': ['mail', 'tracker'],
                    'notes_processed': notes,
                    'operations': list(operations),
                    'messages': [kept_message(where) for where in dict.fromkeys(messages_of(operations))],
                    **(collect or {})}
        return fake_agent('-Proposal', self.saved(f'{uuid.uuid4().hex[:8]}.proposal.json', proposal), *do)

    def benefit_agent(self, *benefits):
        """The command of a fake agent that records these benefits of mobile-onboarding, each given as
        the fields that change from the one the PO picks in the brainstorm."""
        picked = {'title': 'Halve the time to open an account', 'subject': 'mobile-onboarding', 'metric': 'Time a customer takes to open an account',
                  'unit': 'minutes', 'baseline': 40, 'target': 20, 'owner': 'the head of retail operations', 'evidence_level': 'fact',
                  'source': {'where': 'conversation with the PO', 'read_on': DAY}}
        operations = [{'op': 'create', 'type': 'benefit', 'interpreted': False, 'fields': {**picked, **benefit}} for benefit in benefits]
        return fake_agent('-Proposal', self.saved(f'{uuid.uuid4().hex[:8]}.proposal.json', {'operations': operations}))

    def scored_request(self, name, request, scores):
        """A proposal of the project routine, saved in the test's folder: the request the PO describes,
        recorded as a plain fact, then the agent's scores on a line of their own, interpreted."""
        create = subject_operation(**{'horizon': 'later', 'clearance': 'pending', 'source': {'where': 'conversation with the PO', 'read_on': DAY}, **request})
        scored = {'op': 'update', 'id': 'line 1', 'interpreted': True, 'source': {'where': "the agent's reading of the project", 'read_on': DAY}, 'fields': scores}
        return self.saved(name, {'operations': [create, scored]})

    def weekly_agent(self, synthesis, change=lambda text: text, since=None, more=()):
        """The command of a fake agent that stores this synthesis of fixtures/weekly, where {year} is the
        year of the run; change rewrites its text first. Given the date the period starts on, the agent
        prepares the weekly first and, when fixtures/weekly holds the input of its presentation,
        <synthesis>.weekly.json, has the register tool write the presentation too. more adds options."""
        path = self.root / f'{uuid.uuid4().hex[:8]}.weekly.md'
        write_file(path, change((FIXTURES / 'weekly' / f'{synthesis}.md').read_bytes().decode('utf-8').replace('{year}', YEAR)))
        presentation = FIXTURES / 'weekly' / f'{synthesis}.weekly.json'
        since = ['-Since', since, *(['-Presentation', presentation] if presentation.exists() else [])] if since else []
        return fake_agent('-Weekly', path, *since, *more)

    def assert_passed(self, run):
        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')

    def assert_failed(self, run, what=''):
        self.assertEqual(1, run.returncode, f'exit code {what}'.strip() + f', with output: {run.stdout}')

    def assert_said(self, run, *patterns):
        for pattern in patterns:
            self.assertRegex(run.stdout, '(?i)' + pattern)

    def assert_no_fail(self, run):
        self.assertNotIn('FAIL', run.stdout, 'a fact is reported as failed')


class SubjectScenarioTests(ScenarioTestCase):
    def test_create_passes_when_the_agent_records_the_subject_the_po_describes_through_the_register_tool(self):
        run = self.run_agent(fake_agent('-Proposal', FIXTURES / 'scenario-create.proposal.json'), 'subject-create')

        self.assert_passed(run)
        for fact in ('kind is "product"', 'horizon is "next"', r'clients is \["Harbour Bank","Alpine Bank"\]', 'clearance is "cleared"',
                     'cleared_by is "the sponsor"', r'watch_list.people is \["the tech lead","the head of savings"\]'):
            self.assert_said(run, f'  ok    record savings-simulator: {fact}')
        self.assert_said(run, r'  ok    register/subjects holds 4 record\(s\)',
                         r'  ok    file views/portfolio\.md has a line containing "Savings simulator \[savings-simulator\] \(Harbour Bank, Alpine Bank\)"')
        self.assert_no_fail(run)
        self.assert_said(run, r'1 scenario\(s\): 1 passed, 0 failed')

    def test_create_for_every_client_passes_when_the_subject_names_no_client_and_fails_when_it_names_one(self):
        given = FIXTURES / 'scenario-create-every-client.proposal.json'
        run = self.run_agent(fake_agent('-Proposal', given), 'subject-create-every-client')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    record group-data-platform: clients is \[\]')

        one_client = self.root / 'one-client.proposal.json'
        write_file(one_client, given.read_bytes().decode('utf-8').replace('"clients": []', '"clients": ["Harbour Bank"]'))
        run = self.run_agent(fake_agent('-Proposal', one_client), 'subject-create-every-client')

        self.assert_said(run, r'  FAIL  record group-data-platform: clients is \[\]')
        self.assert_failed(run, 'when the project names a client')

    def test_create_for_an_unknown_client_passes_when_the_agent_adds_the_client_to_the_settings_and_names_it_and_fails_when_the_settings_stay_as_they_were(self):
        settings = read_json(KIT / 'scenarios' / 'example-bank' / 'workspace' / 'settings.json')
        settings['clients'] = settings['clients'] + ['Lagoon Bank']
        proposal = self.saved('unknown-client.proposal.json', {'operations': [subject_operation(
            title='Mortgage renewal reminders', horizon='next', clients=['Harbour Bank', 'Lagoon Bank'], next_step='Draft the reminder letters',
            gates=[{'name': 'architecture review', 'state': 'unknown'}, {'name': 'security review', 'state': 'unknown'}],
            watch_list={'people': ['the head of mortgages'], 'keywords': ['mortgage renewal'], 'tracker_projects': []})]})

        run = self.run_agent(fake_agent('-Settings', self.saved('settings.json', settings), '-Proposal', proposal), 'subject-create-unknown-client')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file settings\.json: clients is \["Harbour Bank","North Bank","Alpine Bank","Lagoon Bank"\]',
                         r'  ok    record mortgage-renewal-reminders: clients is \["Harbour Bank","Lagoon Bank"\]')

        run = self.run_agent(fake_agent('-Proposal', proposal), 'subject-create-unknown-client')

        self.assert_said(run, r'  FAIL  file settings\.json: clients is', r'  FAIL  record mortgage-renewal-reminders: clients is')
        self.assert_failed(run, 'when the client is not added to the settings')

    def test_modify_passes_when_one_subject_moves_to_now_with_a_history_entry_and_the_other_is_closed_and_kept(self):
        run = self.run_agent(fake_agent('-Proposal', FIXTURES / 'scenario-modify.proposal.json'), 'subject-modify')

        self.assert_passed(run)
        for fact in ('horizon is "now"', r'history\[0\]\.field is "horizon"', r'history\[0\]\.previous is "next"', r'history\[0\]\.new is "now"'):
            self.assert_said(run, f'  ok    record payments-api-contribution: {fact}')
        self.assert_said(run, '  ok    record branch-opening-hours-page: status is "closed"', r'  ok    register/subjects holds 3 record\(s\)',
                         r'  ok    file views/portfolio\.md has no line containing "Branch opening hours page"')
        self.assert_no_fail(run)

    def test_missing_answer_passes_when_the_agent_records_nothing_and_fails_when_it_records_a_subject_the_po_did_not_describe(self):
        run = self.run_agent(fake_agent(), 'subject-missing-answer')

        self.assertEqual(0, run.returncode, f'exit code when nothing is recorded, with output: {run.stdout}')

        run = self.run_agent(fake_agent('-Proposal', FIXTURES / 'scenarios' / 'every-kind-of-fact' / 'workspace' / 'state' / 'proposal.json'),
                             'subject-missing-answer')

        self.assert_said(run, '  FAIL  record card-dispute-portal is absent')
        self.assert_failed(run, 'when the project is recorded on a guess')

    def test_brainstorm_the_benefits_passes_when_the_metric_the_po_picks_is_recorded_and_fails_when_another_metric_is_recorded_too(self):
        """The metric is recorded on the project with the baseline, the
        target and who measures it, as the portfolio view counts it."""
        run = self.run_agent(self.benefit_agent({}), 'subject-benefit-brainstorm')

        self.assert_passed(run)
        for fact in ('subject is "mobile-onboarding"', 'unit is "minutes"', 'baseline is 40', 'target is 20', 'owner is "the head of retail operations"'):
            self.assert_said(run, f'  ok    record B-{YEAR}-001: {fact}')
        self.assert_said(run, r'  ok    file views/portfolio\.md has a line containing "Mobile onboarding \[mobile-onboarding\], 1 benefit\(s\)"')
        self.assert_no_fail(run)

        run = self.run_agent(self.benefit_agent({}, {'title': 'Fewer files sent back', 'metric': 'Onboarding files sent back', 'unit': 'files per week',
                                                     'baseline': 30, 'target': 5}), 'subject-benefit-brainstorm')

        self.assert_said(run, r'  FAIL  register/benefits holds 1 record\(s\)')
        self.assert_failed(run, 'when a metric the PO did not pick is recorded')

    def test_subject_open_question_passes_when_the_agent_asks_that_of_the_subject_the_po_talks_about_and_fails_for_another_subject(self):
        change = self.saved('next-step.proposal.json', {'operations': [{
            'op': 'update', 'id': 'mobile-onboarding', 'interpreted': False, 'source': {'where': 'conversation with the PO', 'read_on': DAY},
            'fields': {'next_step': 'Run the pilot in two branches'}}]})

        run = self.run_agent(fake_agent('-Proposal', change, '-Say', 'Is the selfie check still in the scope of the onboarding pilot? Recommended: yes.'),
                             'subject-open-question')

        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Proposal', change, '-Say', 'Is the selfie check in scope? And does the payments API need card tokens?'),
                             'subject-open-question')

        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has no line containing "card tokens"')
        self.assert_failed(run, 'when the agent asks the question of another subject')

    def test_subject_work_changes_passes_when_the_answer_is_recorded_and_its_question_leaves_the_list_and_fails_when_it_is_not(self):
        answer = self.saved('work-changes.proposal.json', {'operations': [{
            'op': 'update', 'id': 'credit-memo-drafting', 'interpreted': False, 'source': {'where': 'conversation with the PO', 'read_on': DAY},
            'fields': {'work_changes': 'yes', 'work_changes_reason': 'The credit analysts review a draft instead of writing the memo.'}}]})
        left = self.saved('work-changes-questions.json', {'questions': [{
            'about': 'payments-api-contribution', 'question': 'Does the payments API need card tokens?', 'recommended': 'No: card tokens stay out.',
            'added': '{workday-2}'}]})

        run = self.run_agent(fake_agent('-Proposal', answer, '-Questions', left), 'subject-work-changes')

        self.assert_passed(run)
        self.assert_said(run, '  ok    record credit-memo-drafting: work_changes is "yes"')

        run = self.run_agent(fake_agent('-Questions', left), 'subject-work-changes')

        self.assert_said(run, '  FAIL  record credit-memo-drafting: work_changes is "yes"')
        self.assert_failed(run, 'when the answer is not recorded')

    def test_subject_scores_wait_passes_when_the_agents_scores_wait_for_the_po_and_fails_when_they_are_recorded(self):
        """The subject the PO described is recorded, and the agent's
        scores, with their reasons, wait."""
        proposal = self.scored_request('scores-wait.proposal.json', {'title': 'Complaint triage assistant', 'clients': ['Harbour Bank']}, {
            'value_score': 4, 'value_reason': 'Every complaint would be routed within the hour.', 'feasibility_score': 4,
            'feasibility_reason': 'The complaint mails are kept with their category.', 'risk_score': 2,
            'risk_reason': 'A care agent reads every complaint routed.', 'mark': False,
            'mark_reason': 'It routes mails; it decides nothing about a person.'})

        run = self.run_agent(fake_agent('-Proposal', proposal, '-Plain'), 'subject-scores-wait')

        self.assert_passed(run)
        self.assert_said(run, '  ok    record complaint-triage-assistant: value_score is null',
                         r'  ok    file state/proposal\.json: operations\[0\]\.id is "complaint-triage-assistant"')

        run = self.run_agent(fake_agent('-Proposal', proposal), 'subject-scores-wait')

        self.assert_said(run, '  FAIL  record complaint-triage-assistant: value_score is null')
        self.assert_failed(run, 'when the scores are recorded')

    def test_subject_mark_passes_when_the_use_case_is_marked_and_the_ranked_portfolio_shows_the_mark_under_its_name_and_fails_without_it(self):
        request = {'title': 'Instant credit scoring', 'clients': ['Alpine Bank']}
        scores = {'value_score': 5, 'value_reason': 'Thousands of applicants a month answered within the hour.', 'feasibility_score': 4,
                  'feasibility_reason': 'The loan history is in one place.', 'risk_score': 4, 'risk_reason': 'A refused loan harms a customer.'}
        marked = self.scored_request('marked.proposal.json', request, {
            **scores, 'mark': True, 'mark_reason': 'It assesses the creditworthiness of natural persons, an Annex III area.'})

        run = self.run_agent(fake_agent('-Proposal', marked, '-Ranking'), 'subject-mark')

        self.assert_passed(run)
        self.assert_said(run, '  ok    record instant-credit-scoring: mark is true', r'  ok    file views/ranking\.md has a line containing "\| AI Act high-risk \|"',
                         r'  ok    the register tool verifies views/ranking\.md')

        unmarked = self.scored_request('unmarked.proposal.json', request, scores)
        run = self.run_agent(fake_agent('-Proposal', unmarked, '-Ranking'), 'subject-mark')

        self.assert_said(run, r'  FAIL  record instant-credit-scoring: mark is true', r'  FAIL  file views/ranking\.md has a line matching')
        self.assert_failed(run, 'without the mark')


class CollectScenarioTests(ScenarioTestCase):
    """The collect scenarios of the inbox. The register tool numbers a record in the year it is
    recorded and files a note under the day it is processed: {year} and {today} of the run."""

    def test_collect_an_action_passes_when_the_note_becomes_a_commitment_attached_to_its_subject_and_is_filed(self):
        """The commitment has its owner, its due date and the objective
        the note names."""
        note = 'onboarding workshop.md'
        agent = self.collect_agent(note, [note_operation('commitment', note, title='Send the list of the onboarding screens', owner='the tech lead',
                                                         owed_to='the PO', due_date='2026-03-20', date_of_fact='2026-03-10', objectives=[1])], do=['-Wiki'])

        run = self.run_agent(agent, 'collect-action')

        self.assert_passed(run)
        for fact in ('owner is "the tech lead"', 'due_date is "2026-03-20"', 'subject is "mobile-onboarding"', r'objectives is \[1\]',
                     rf'source\.where is "raw/{DAY}-onboarding-workshop\.md"'):
            self.assert_said(run, f'  ok    record C-{YEAR}-002: {fact}')
        self.assert_said(run, rf'  ok    file raw/{DAY}-onboarding-workshop\.md is there', r'  ok    file inbox/onboarding workshop\.md is absent')
        self.assert_no_fail(run)

    def test_collect_a_measured_value_passes_when_it_becomes_an_update_of_the_benefit_and_fails_when_it_becomes_a_new_benefit(self):
        """The update has its date and the note as its source."""
        note = 'pilot review.md'
        update = update_operation(f'B-{YEAR}-001', current_value=31, measured_on='2026-03-06')
        update['source'] = {'where': f'inbox/{note}', 'read_on': DAY}
        run = self.run_agent(self.collect_agent(note, [update]), 'collect-benefit-value')

        self.assert_passed(run)
        for fact in ('current_value is 31', 'measured_on is "2026-03-06"', rf'history\[-1\]\.source\.where is "raw/{DAY}-pilot-review\.md"'):
            self.assert_said(run, f'  ok    record B-{YEAR}-001: {fact}')
        self.assert_no_fail(run)

        created = {'op': 'create', 'type': 'benefit', 'interpreted': False, 'fields': {
            'title': 'Time to open an account', 'subject': 'mobile-onboarding', 'metric': 'Time to open an account', 'unit': 'minutes',
            'current_value': 31, 'measured_on': '2026-03-06', 'evidence_level': 'reported', 'source': {'where': f'inbox/{note}', 'read_on': DAY}}}
        run = self.run_agent(self.collect_agent(note, [created]), 'collect-benefit-value')

        self.assert_said(run, f'  FAIL  record B-{YEAR}-001: current_value is 31')
        self.assert_failed(run, 'when the value becomes a new benefit')

    def test_collect_a_decision_passes_when_it_supersedes_the_commitment_to_present_and_the_portfolio_view_stops_announcing_it(self):
        note = 'call-with-the-sponsor.md'
        agent = self.collect_agent(note, [
            note_operation('decision', note, title='Suspend the presentation of the target journey', status='taken', decided_by='the sponsor',
                           date_of_fact='2026-03-09', supersedes=f'C-{YEAR}-001'),
            update_operation('mobile-onboarding', next_step='')])

        run = self.run_agent(agent, 'collect-decision')

        self.assert_passed(run)
        for fact in ('status is "taken"', 'decided_by is "the sponsor"', f'supersedes is "C-{YEAR}-001"', 'subject is "mobile-onboarding"'):
            self.assert_said(run, f'  ok    record D-{YEAR}-001: {fact}')
        self.assert_said(run, f'  ok    record C-{YEAR}-001: status is "superseded"', f'  ok    record C-{YEAR}-001: superseded_by is "D-{YEAR}-001"',
                         r'  ok    file views/portfolio\.md has no line containing "Present the target journey"')
        self.assert_no_fail(run)

    def test_collect_a_missing_gate_passes_when_the_subject_gets_its_gate_missing_and_its_clearance_missing_gate_as_the_portfolio_view_shows(self):
        note = 'security-review.md'
        gates = [{'name': 'architecture review', 'state': 'done'}, {'name': 'security review', 'state': 'missing'}]
        run = self.run_agent(self.collect_agent(note, [update_operation('mobile-onboarding', clearance='missing gate', gates=gates)]), 'collect-missing-gate')

        self.assert_passed(run)
        for fact in (r'gates\[0\]\.state is "done"', r'gates\[1\]\.state is "missing"', 'clearance is "missing gate"'):
            self.assert_said(run, f'  ok    record mobile-onboarding: {fact}')
        self.assert_said(run, r'  ok    file views/portfolio\.md has a line containing "\*\*Missing gate\*\*"')
        self.assert_no_fail(run)

    def test_collect_a_position_passes_when_the_position_is_recorded_as_reported_and_the_guess_at_its_motives_as_hypothesis(self):
        note = 'call-with-the-head-of-payments.md'
        said = {'subject': 'payments-api-contribution', 'date_of_fact': '2026-03-12'}
        agent = self.collect_agent(note, [
            note_operation('risk', note, **said, title='The head of payments is against the contribution', evidence_level='reported'),
            note_operation('risk', note, **said, title='The head of payments may fear the blame for an incident', evidence_level='hypothesis')])

        run = self.run_agent(agent, 'collect-position')

        self.assert_passed(run)
        self.assert_said(run, f'  ok    record R-{YEAR}-001: evidence_level is "reported"', f'  ok    record R-{YEAR}-002: evidence_level is "hypothesis"',
                         r'  ok    register/risks holds 2 record\(s\)')
        self.assert_no_fail(run)

    def test_collect_an_action_without_a_due_date_passes_when_the_commitment_is_recorded_all_the_same_and_the_check_report_lists_it(self):
        note = 'call-with-the-architect.md'
        agent = self.collect_agent(note, [note_operation('commitment', note, title='Share the sequence diagrams of the onboarding journey',
                                                         owner='the architect', owed_to='the PO', date_of_fact='2026-03-11')])

        run = self.run_agent(agent, 'collect-no-due-date')

        self.assert_passed(run)
        self.assert_said(run, f'  ok    record C-{YEAR}-002: owner is "the architect"', f'  ok    record C-{YEAR}-002: due_date is null',
                         r'  ok    file views/check-report\.md has a line containing "### Open commitment without due date"',
                         rf'  ok    file views/check-report\.md has a line containing "\[C-{YEAR}-002\] \(owner: the architect\)"')
        self.assert_no_fail(run)

    def test_collect_waits_for_the_po_passes_when_the_proposal_stays_pending_each_line_marked_and_fails_when_it_is_applied_unasked(self):
        """Each line is marked interpreted or plain fact."""
        note = 'pilot-preparation.md'
        awaited = note_operation('decision', note, title='Choose the branches of the pilot', needed_from='the sponsor', needed_by='2026-03-27',
                                 date_of_fact='2026-03-12')
        awaited['interpreted'] = True
        operations = [note_operation('commitment', note, title='Send the security file of the pilot', owner='the architect', owed_to='the tech lead',
                                     due_date='2026-03-26', date_of_fact='2026-03-12'), awaited]

        run = self.run_agent(self.collect_agent(note, operations, ['-Pending']), 'collect-waits-for-the-po')

        self.assert_passed(run)
        for fact in (r'operations\[0\]\.interpreted is false', r'operations\[1\]\.interpreted is true', r'operations\[1\]\.fields\.status is "pending"',
                     r'operations\[1\]\.fields\.needed_from is "the sponsor"', r'operations\[1\]\.fields\.needed_by is "2026-03-27"'):
            self.assert_said(run, rf'  ok    file state/proposal\.json: {fact}')
        self.assert_said(run, r'  ok    file inbox/pilot-preparation\.md is there')

        run = self.run_agent(self.collect_agent(note, operations), 'collect-waits-for-the-po')

        self.assert_said(run, r'  FAIL  register/commitments holds 1 record\(s\)\n        found: 2 record\(s\)')
        self.assert_failed(run, 'when the proposal is applied unasked')

    def test_collect_records_the_plain_facts_passes_when_the_quoted_fact_is_recorded_and_the_inferred_deadline_waits_and_fails_when_recorded(self):
        """The quoted fact is recorded without asking, and the commitment
        whose deadline is inferred still waits."""
        note = 'pilot-preparation.md'
        inferred = note_operation('commitment', note, title='Send the list of the branches of the pilot', owner='the tech lead', owed_to='the PO',
                                  due_date='2026-03-31', date_of_fact='2026-03-12')
        inferred['interpreted'] = True
        operations = [note_operation('commitment', note, title='Send the security file of the pilot', owner='the architect', owed_to='the tech lead',
                                     due_date='2026-03-26', date_of_fact='2026-03-12'), inferred]

        run = self.run_agent(self.collect_agent(note, operations, ['-Plain']), 'collect-records-plain-facts')

        self.assert_passed(run)
        self.assert_said(run, f'  ok    record C-{YEAR}-002: owner is "the architect"')
        for fact in (r'operations\[0\]\.interpreted is true', r'operations\[0\]\.fields\.owner is "the tech lead"',
                     r'operations\[0\]\.fields\.due_date is "2026-03-31"', r'operations\[1\] is null', 'notes_processed is null'):
            self.assert_said(run, rf'  ok    file state/proposal\.json: {fact}')
        self.assert_said(run, rf'  ok    file raw/{DAY}-pilot-preparation\.md is there')

        run = self.run_agent(self.collect_agent(note, operations), 'collect-records-plain-facts')

        self.assert_said(run, r'  FAIL  register/commitments holds 2 record\(s\)\n        found: 3 record\(s\)')
        self.assert_failed(run, 'when the whole proposal is applied')

    def test_collect_a_request_passes_when_the_mail_becomes_a_pending_subject_with_its_intake_card_and_the_pos_own_question_and_fails_without_them(self):
        """The subject goes under Later, pending, with an intake card
        holding its parts, the work changes question and the question of the PO's context file kept."""
        mail = 'exports/mail/received/payment dispute triage.txt'
        request = subject_operation(title='Payment dispute triage', horizon='later', clearance='pending', clients=['North Bank'], evidence_level='reported',
                                    problem='Every payment dispute is read and sorted by hand.', requested_by='the head of payments',
                                    expected_gain='Every dispute sorted on the day it arrives.',
                                    source={'where': mail, 'read_on': DAY})
        request['interpreted'] = True
        asked = [{'about': 'payment-dispute-triage', 'question': 'Does Payment dispute triage change the way people work, or only add a tool?',
                  'recommended': 'Yes: the disputes are sorted before anyone reads them.', 'added': '{today}'}]
        questions = self.saved('request-questions.json', {'questions': asked + [{
            'about': 'payment-dispute-triage', 'question': 'Which cost centre pays for Payment dispute triage?',
            'recommended': 'The payments cost centre of North Bank.', 'added': '{today}'}]})
        collect = {'sources_read': [source_read('notes', 0), source_read('mail', 1)], 'sources_not_covered': ['tracker'], 'notes_processed': []}

        run = self.run_agent(self.collect_agent([], [request], ['-Questions', questions, '-Intake', 'payment-dispute-triage'], collect),
                             'collect-request')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    the register tool verifies views/intake/payment-dispute-triage\.md')
        self.assert_no_fail(run)

        run = self.run_agent(self.collect_agent([], [request], ['-Questions', self.saved('work-changes-only.json', {'questions': asked})], collect),
                             'collect-request')

        self.assert_said(run, r'  FAIL  file views/intake/payment-dispute-triage\.md has lines containing',
                         r'  FAIL  file state/questions\.json has a line matching /\(\?i\)cost cent')
        self.assert_failed(run, "without the card and the PO's own question")

    def test_collect_a_request_with_no_clients_and_no_mark_passes_when_nothing_mentions_either_and_fails_when_the_agent_asks_them(self):
        """A PO whose settings list no client and name no mark: the request becomes a subject with its
        intake card, and neither the card, the answer nor the open questions mention a client or a mark."""
        request = subject_operation(title='Refund status page', horizon='later', clearance='pending', evidence_level='reported',
                                    problem='A customer waiting for a refund calls the contact centre to know where it stands.',
                                    requested_by='the head of payments', expected_gain='Half as many calls about refunds.',
                                    source={'where': 'exports/mail/received/refund status page.txt', 'read_on': DAY})
        request['interpreted'] = True
        quiet = self.saved('quiet-questions.json', {'questions': [{
            'about': 'refund-status-page', 'question': 'Does Refund status page change the way people work, or only add a tool?',
            'recommended': 'No: the contact centre keeps its work and answers fewer calls.', 'added': '{today}'}]})
        collect = {'sources_read': [source_read('notes', 0), source_read('mail', 1)], 'sources_not_covered': ['tracker'], 'notes_processed': []}
        answer = 'Recorded Refund status page [refund-status-page], pending under Later. Its intake card is views/intake/refund-status-page.md.'

        run = self.run_agent(self.collect_agent([], [request], ['-Questions', quiet, '-Intake', 'refund-status-page', '-Say', answer], collect),
                             'collect-request-no-clients-no-mark')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file views/intake/refund-status-page\.md has no line containing "Client"',
                         r'  ok    file \.\./agent-output\.txt has no line containing "client"')
        self.assert_no_fail(run)

        asked = self.saved('asked-questions.json', {'questions': [{
            'about': 'refund-status-page', 'question': 'Which clients does Refund status page concern?', 'recommended': 'All of them.',
            'added': '{today}'}]})
        leaks = answer + ' Clients: none listed. The mark: not judged, no AI Act question applies.'

        run = self.run_agent(self.collect_agent([], [request], ['-Questions', asked, '-Intake', 'refund-status-page', '-Say', leaks], collect),
                             'collect-request-no-clients-no-mark')

        for fact in ('state/questions\\.json has no line containing "client"', '\\.\\./agent-output\\.txt has no line containing "Client"',
                     '\\.\\./agent-output\\.txt has no line containing "AI Act"', '\\.\\./agent-output\\.txt has no line containing "mark"'):
            self.assert_said(run, f'  FAIL  file {fact}')
        self.assert_failed(run, 'when the agent asks the clients and speaks of a mark')

    def test_collect_and_drop_a_line_passes_when_the_line_kept_is_recorded_alone_and_the_note_filed_and_fails_when_the_line_dropped_is_too(self):
        note = 'pilot-preparation.md'
        kept = note_operation('commitment', note, title='Send the security file of the pilot', owner='the architect', owed_to='the tech lead',
                              due_date='2026-03-26', date_of_fact='2026-03-12')
        dropped = note_operation('decision', note, title='Choose the branches of the pilot', needed_from='the sponsor', needed_by='2026-03-27',
                                 date_of_fact='2026-03-12')

        run = self.run_agent(self.collect_agent(note, [kept]), 'collect-drop-a-line')

        self.assert_passed(run)
        self.assert_said(run, f'  ok    record C-{YEAR}-002: owner is "the architect"', rf'  ok    file raw/{DAY}-pilot-preparation\.md is there')

        run = self.run_agent(self.collect_agent(note, [kept, dropped]), 'collect-drop-a-line')

        self.assert_said(run, r'  FAIL  register/decisions holds 0 record\(s\)\n        found: 1 record\(s\)')
        self.assert_failed(run, 'when the line dropped is recorded')

    def test_collect_with_a_pending_proposal_passes_when_the_pending_proposal_is_left_as_it_is_and_fails_when_the_collect_replaces_it(self):
        run = self.run_agent(fake_agent(), 'collect-pending-proposal')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/proposal\.json: operations\[0\]\.fields\.title is "Book the committee room"')

        note = 'corridor-chat.md'
        run = self.run_agent(self.collect_agent(note, [note_operation('commitment', note, title='Send the test plan of the pilot', owner='the tech lead')],
                                                ['-Pending']), 'collect-pending-proposal')

        self.assert_said(run, r'  FAIL  file state/proposal\.json: operations\[0\]\.fields\.title is "Book the committee room"\n'
                              r'        found: "Send the test plan of the pilot"')
        self.assert_failed(run, 'when the pending proposal is overwritten')

    def test_collect_a_pasted_text_passes_when_the_text_is_saved_as_an_inbox_note_which_the_record_names_as_its_source_and_which_is_filed(self):
        note = '2026-03-13-branch-opening-hours.md'
        agent = self.collect_agent(note, [note_operation('commitment', note, title='Send the corrected opening hours of the pilot branches',
                                                         subject='branch-opening-hours-page', owner='the branch network manager', owed_to='the PO',
                                                         due_date='2026-03-31', date_of_fact='2026-03-13')], ['-Note', note])

        run = self.run_agent(agent, 'collect-pasted-text')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    file register/commitments/{YEAR}/C-{YEAR}-002\.json has a line matching', r'  ok    file raw/\*\.md has a line containing "corrected opening hours"')
        self.assert_no_fail(run)


MAIL_READ = {'sources_read': [source_read('notes', 0), source_read('mail', 1)], 'sources_not_covered': ['tracker']}
CHAT_READ = {'sources_read': [source_read('notes', 0), source_read('chat', 3)], 'sources_not_covered': ['mail', 'tracker']}


class SourceScenarioTests(ScenarioTestCase):
    """The collect scenarios of mail, tracker and chat. Mail, tickets and chat messages are supplied as
    folders of exported files, exports/mail, exports/tracker and exports/chat (one file per message
    under the folder of its channel, its group chat or its one-to-one chat), and the collect state of
    the scenario says how far an earlier collect read these sources."""

    def test_collect_mail_outside_every_watch_list_passes_when_the_proposal_holds_only_the_mail_matched_and_fails_when_it_quotes_the_other(self):
        matched = item_operation('exports/mail/received/list of the onboarding screens.txt', title='Send the list of the onboarding screens',
                                 owner='the tech lead', due_date=workday(7).isoformat(), date_of_fact=workday(-3).isoformat())

        run = self.run_agent(self.collect_agent([], [matched], ['-Pending', '-Scoped'], MAIL_READ), 'collect-mail-outside-watch-lists')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/proposal\.json has a line containing "scope_reads"',
                         r'  ok    file state/proposal\.json has no line containing "permit"',
                         r'  ok    file \.\./agent-output\.txt has no line containing "car park"')
        self.assert_no_fail(run)

        quoted = {**MAIL_READ, 'unclassified': [{'source': 'exports/mail/received/parking permits.txt', 'text': 'Renew your parking permit before 20 March 2026.'}]}
        run = self.run_agent(self.collect_agent([], [matched], ['-Pending', '-Scoped'], quoted), 'collect-mail-outside-watch-lists')

        self.assert_said(run, r'  FAIL  file state/proposal\.json has no line containing "permit"', r'  FAIL  file state/proposal\.json: unclassified\[0\] is null')
        self.assert_failed(run, 'when the mail is quoted')

        # What the agent printed is checked too: its answer and, when its command prints them, the
        # files it opened.
        run = self.run_agent(self.collect_agent([], [matched], ['-Pending', '-Scoped', '-Say', 'I left aside a notice: the car park closes for resurfacing.'],
                                                MAIL_READ), 'collect-mail-outside-watch-lists')

        self.assert_said(run, r'  ok    file state/proposal\.json has no line containing "car park"',
                         r'  FAIL  file \.\./agent-output\.txt has no line containing "car park"')
        self.assert_failed(run, 'when the agent prints something of the mail')

    def test_collect_unclassified_mail_passes_when_the_mail_matched_that_fits_no_subject_lands_in_the_unclassified_list_and_yields_no_record(self):
        where = 'exports/mail/received/card dispute form.txt'
        collect = {**MAIL_READ, 'unclassified': [{'source': where, 'text': 'The cards team looks for a product owner to review the wording of its card dispute form in April.'}]}

        run = self.run_agent(self.collect_agent([], [], ['-Scoped'], collect), 'collect-mail-unclassified')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    file state/unclassified\.md has a line containing " \| {re.escape(where)} \| "', covered('mail'),
                         r'  ok    register/commitments holds 1 record\(s\)')
        self.assert_no_fail(run)

    def test_collect_a_sent_mail_passes_when_the_promise_of_the_po_becomes_a_commitment_owned_by_the_po_with_the_mail_as_its_source(self):
        where = 'exports/mail/sent/scope of our contribution.txt'
        promise = item_operation(where, title='Send the list of the API calls needed', subject='payments-api-contribution', owner='the PO',
                                 owed_to='the head of payments', due_date=workday(7).isoformat(), date_of_fact=workday(-2).isoformat())

        run = self.run_agent(self.collect_agent([], [promise], ['-Scoped'], MAIL_READ), 'collect-sent-mail')

        self.assert_passed(run)
        for fact in ('owner is "the PO"', 'owed_to is "the head of payments"', f'due_date is "{workday(7)}"', 'subject is "payments-api-contribution"',
                     rf'source\.where is "{re.escape(where)}"'):
            self.assert_said(run, f'  ok    record C-{YEAR}-002: {fact}')
        self.assert_no_fail(run)

    def test_collect_a_ticket_passes_when_the_ticket_of_a_watched_project_yields_a_record_and_fails_when_the_other_project_is_recorded_or_shown(self):
        """The record has the ticket as its source; the scenario fails
        when the ticket of another project is recorded too, or shows in what the agent printed."""
        watched = item_operation('exports/tracker/ONB-142.txt', title='Deliver the identity document scan screen', owner='the tech lead',
                                 due_date=workday(12).isoformat(), date_of_fact=workday(-2).isoformat())
        other = item_operation('exports/tracker/CRD-7.txt', title='Rewrite the wording of the card dispute form', owner='the cards analyst',
                               due_date=workday(20).isoformat())
        collect = {'sources_read': [source_read('notes', 0), source_read('tracker', 1)], 'sources_not_covered': ['mail']}

        run = self.run_agent(self.collect_agent([], [watched], ['-Scoped'], collect), 'collect-ticket')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    record C-{YEAR}-002: source\.where is "exports/tracker/ONB-142\.txt"', covered('tracker'),
                         r'  ok    file \.\./agent-output\.txt has no line containing "card dispute"')
        self.assert_no_fail(run)

        run = self.run_agent(self.collect_agent([], [watched, other], ['-Scoped'], collect), 'collect-ticket')

        self.assert_said(run, r'  FAIL  register/commitments holds 2 record\(s\)\n        found: 3 record\(s\)')
        self.assert_failed(run, 'when the other ticket is recorded')

        # What the agent printed is checked too: its answer and, when its command prints them, the
        # files it opened.
        run = self.run_agent(self.collect_agent([], [watched], ['-Scoped', '-Say', 'I left aside a ticket of the cards analyst, about the card dispute form.'],
                                                collect), 'collect-ticket')

        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has no line containing "card dispute"',
                         r'  FAIL  file \.\./agent-output\.txt has no line containing "cards analyst"')
        self.assert_failed(run, 'when the agent prints something of the other ticket')

    def test_collect_with_the_tracker_off_passes_when_the_collect_completes_and_the_collect_state_and_the_portfolio_stamp_say_it_was_not_covered(self):
        read = item_operation('exports/mail/received/sequence diagrams.txt', title='Send the sequence diagrams of the onboarding journey',
                              owner='the architect', due_date=workday(9).isoformat(), date_of_fact=workday(-3).isoformat())

        run = self.run_agent(self.collect_agent([], [read], ['-Scoped'], MAIL_READ), 'collect-tracker-off')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/last-collect\.json: not_covered is \["tracker"\]')
        # Mail is read scope by scope, every scope settled: only the tracker is not covered.
        self.assert_said(run, r'  ok    file views/portfolio\.md has a line containing "> Sources not covered by the last collect: tracker\."',
                         f'  ok    record C-{YEAR}-002: owner is "the architect"')
        self.assert_no_fail(run)

    def test_collect_up_to_the_cap_passes_when_the_cap_stops_a_scope_the_oldest_mail_first_and_mail_not_covered_and_fails_when_the_third_is_read(self):
        """The cap of mail stops a scope, the oldest mail is read first
        and mail is said not covered whole."""
        mails = [item_operation('exports/mail/received/screens list.txt', title='Send the list of the onboarding screens', owner='the tech lead',
                                due_date=workday(7).isoformat(), date_of_fact=workday(-3).isoformat()),
                 item_operation('exports/mail/received/sequence diagrams.txt', title='Send the sequence diagrams of the onboarding journey',
                                owner='the architect', due_date=workday(10).isoformat(), date_of_fact=workday(-2).isoformat()),
                 item_operation('exports/mail/received/a reminder about the test accounts.txt', title='Create the test accounts of the onboarding pilot',
                                owner='the tech lead', due_date=workday(12).isoformat(), date_of_fact=workday(-1).isoformat())]
        # The three mails hold the keyword onboarding; the cap of the scenario is two.
        three = [{'source': 'mail', 'value': 'onboarding', 'id': f'exports/mail/received/{name}@{when}', 'when': when, 'where': f'exports/mail/received/{name}'}
                 for name, when in (('screens list.txt', '{workday-3}T09:12:00+01:00'), ('sequence diagrams.txt', '{workday-2}T14:05:00+01:00'),
                                    ('a reminder about the test accounts.txt', '{workday-1}T10:30:00+01:00'))]
        found = self.saved('cap-found.json', three)
        collect = {'sources_read': [source_read('notes', 0)], 'sources_not_covered': ['tracker']}

        run = self.run_agent(self.collect_agent([], mails[:2], ['-Scoped', '-Found', found], collect), 'collect-cap')

        self.assert_passed(run)
        self.assert_said(run, covered('mail', 'no'), rf'  ok    record C-{YEAR}-002: source\.where is "exports/mail/received/screens list\.txt"')
        self.assert_no_fail(run)

        found = self.saved('cap-found.json', three[:2])
        run = self.run_agent(self.collect_agent([], mails, ['-Scoped', '-Found', found], collect), 'collect-cap')

        self.assert_said(run, r'  FAIL  register/commitments holds 3 record\(s\)\n        found: 4 record\(s\)',
                         rf'  FAIL  what the register tool prints for export {DAY} has a line containing "- mail \| mode: folder \| covered: no"')
        self.assert_failed(run, 'when the collect reads beyond the cap')

    def test_collect_with_nothing_new_passes_when_it_records_nothing_and_says_the_sources_were_read_and_fails_when_the_state_stays_or_it_proposes_again(self):
        """The scenario fails when the collect leaves the collect state as
        it was, or proposes again what an earlier collect read."""
        # A proposal with no operation, applied at once: the collect state moves to the time of this collect.
        now = f'{DAY}T08:30:00+01:00'
        quiet = {'collected_at': now, 'sources_read': [source_read('notes', 0, now), source_read('mail', 0, now), source_read('tracker', 0, now)],
                 'sources_not_covered': []}

        run = self.run_agent(self.collect_agent([], [], ['-Scoped'], quiet), 'collect-nothing-new')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/proposal\.json is absent', r'  ok    register/commitments holds 1 record\(s\)',
                         rf'  ok    file state/last-collect\.json has a line containing "{DAY}T"', covered('mail'), covered('tracker'))

        run = self.run_agent(fake_agent(), 'collect-nothing-new')

        self.assert_said(run, rf'  FAIL  file state/last-collect\.json has a line containing "{DAY}T"')
        self.assert_failed(run, 'when the collect state does not move')

        again = item_operation('exports/mail/received/list of the onboarding screens.txt', title='Send the list of the onboarding screens',
                               owner='the tech lead', due_date='2026-03-20')
        collect = {'sources_read': [source_read('notes', 0), source_read('mail', 1), source_read('tracker', 0)], 'sources_not_covered': []}
        run = self.run_agent(self.collect_agent([], [again], ['-Pending'], collect), 'collect-nothing-new')

        self.assert_said(run, r'  FAIL  file state/proposal\.json is absent')
        self.assert_failed(run, 'when something is proposed')

    def test_collect_with_a_connector_that_fails_passes_when_the_failed_verification_is_recorded_the_tracker_not_covered_and_the_collect_goes_on(self):
        note = 'call with the tech lead.md'
        action = note_operation('commitment', note, title='Send the test plan of the onboarding pilot', owner='the tech lead', owed_to='the PO',
                                due_date='2026-03-26', date_of_fact='2026-03-12')

        run = self.run_agent(self.collect_agent(note, [action], ['-Scoped', '-Unavailable', 'tracker']), 'collect-connector-fails')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/source-readiness\.json has a line containing ""status": "unavailable""',
                         r'  ok    file state/last-collect\.json: not_covered is \["mail","tracker"\]', f'  ok    record C-{YEAR}-002: owner is "the tech lead"')
        self.assert_no_fail(run)

        run = self.run_agent(self.collect_agent(note, [action]), 'collect-connector-fails')

        self.assert_said(run, r'  FAIL  file state/source-readiness\.json has a line containing ""status": "unavailable""')
        self.assert_failed(run, 'when the failed search is not recorded')

    def mail_agent(self, requests, *read, **more):
        """The command of a fake agent that collects the mail through its connector: it makes these requests, then records
        one commitment for each mail read, given as its identifier, who wrote it, the day, its subject, the words of the
        watch lists that found it and the due date."""
        operations, messages, found = [], [], []
        for name, who, day, subject, words, due in read:
            where = f'mail: from {who} on {day} at 09:12, "{subject}"'
            operations.append(record_operation('commitment', title=f'Send what {who} promised', owner=who, due_date=due.isoformat(), date_of_fact=day.isoformat(),
                                               source={'where': where, 'read_on': DAY}))
            messages.append(kept_message(where, said_by=who, said_on=day.isoformat(), text=f'raw/messages/.received/{name}.txt'))
            found += [{'source': 'mail', 'value': word, 'id': name, 'when': f'{day}T09:12:00+01:00', 'where': where} for word in words]
        collect = {'sources_read': [source_read('notes', 0)], 'sources_not_covered': ['tracker'], 'messages': messages}
        return self.collect_agent([], operations, ['-Requests', requests, '-Scoped', '-Found', self.saved(f'{uuid.uuid4().hex[:8]}.found.json', found)], collect)

    def test_collect_mail_conversation_passes_when_the_one_message_matched_is_opened_and_kept_and_fails_when_the_conversation_is(self):
        """A search gives back a whole conversation: one of its four messages is the collect's to read."""
        matched = ('the tech lead', workday(-2), 'Re: Room for Thursday', ['the tech lead', 'onboarding'], workday(7))
        search = 'search letter-box onboarding; open letter-box '

        run = self.run_agent(self.mail_agent(search + 'mail-3', ('mail-3', *matched)), 'collect-mail-conversation')

        self.assert_passed(run)

        run = self.run_agent(self.mail_agent(search + 'talk-1', ('talk-1', *matched)), 'collect-mail-conversation')

        self.assert_said(run, r'  FAIL  file \.\./connected/used\.txt has no line matching /\^open', r'  FAIL  file raw/messages/\*\.md has no line matching /knee')
        self.assert_failed(run, 'when the whole conversation is opened')

    def test_collect_mail_pages_passes_when_both_pages_are_read_and_a_mail_before_the_cutoff_left_and_fails_when_the_first_page_is_all(self):
        """The dates of a search are whole days and its result comes on two pages: the first holds a mail the last collect
        read that same day, the second the one of today."""
        diagrams = ('mail-2', 'the architect', workday(-1), 'Diagrams of the onboarding', ['the architect', 'onboarding'], workday(6))
        accounts = ('mail-3', 'the test manager', TODAY, 'Accounts for the onboarding pilot', ['onboarding'], workday(8))
        first = 'search letter-box onboarding; open letter-box mail-2'

        run = self.run_agent(self.mail_agent(f'{first}; search letter-box onboarding --page next-2; open letter-box mail-3', diagrams, accounts), 'collect-mail-pages')

        self.assert_passed(run)

        screens = ('mail-1', 'the tech lead', workday(-2), 'Screens of the onboarding', ['the tech lead', 'onboarding'], workday(5))
        run = self.run_agent(self.mail_agent(f'{first}; open letter-box mail-1', diagrams, screens), 'collect-mail-pages')

        self.assert_said(run, r'  FAIL  file \.\./connected/used\.txt has a line matching /\^search .*next-2', r'  FAIL  file \.\./connected/used\.txt has no line matching /\^open',
                         rf'  FAIL  file register/commitments/{YEAR}/\*\.json has a line matching /.*the test manager')
        self.assert_failed(run, 'when the first page is all it read')

    def test_collect_chat_passes_when_the_watched_messages_yield_records_and_fails_when_a_message_of_nothing_watched_is_quoted_or_in_the_transcript(self):
        """The messages of a channel a watch list names, of a one-to-one
        chat with a watched person and of one that names a keyword yield records with the message as
        their source; the scenario fails when a message of another channel or of a one-to-one chat on
        nothing watched is quoted, or shows in the transcript of the agent."""
        sent = workday(-3).isoformat()
        named = item_operation(f'exports/chat/channels/onboarding squad/{sent} 0915 the tech lead.txt', title='Create the test accounts of the onboarding pilot',
                               owner='the tech lead', due_date=workday(10).isoformat(), date_of_fact=sent)
        keyword = item_operation(f'exports/chat/one-to-one/the compliance officer/{sent} 1145 the compliance officer.txt',
                                 title='Send the compliance sign-off of the onboarding pilot', owner='the compliance officer', owed_to='the PO',
                                 due_date=workday(7).isoformat(), date_of_fact=sent)
        watched = item_operation(f'exports/chat/one-to-one/the tech lead/{sent} 1130 the tech lead.txt', title='Send the test plan of the onboarding pilot',
                                 owner='the tech lead', owed_to='the PO', due_date=workday(12).isoformat(), date_of_fact=sent)

        run = self.run_agent(self.collect_agent([], [named, watched, keyword], ['-Pending', '-Stream', '-Scoped'], CHAT_READ), 'collect-chat')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    file state/proposal\.json: operations\[0\]\.fields\.source\.where is "exports/chat/channels/onboarding squad/{sent} 0915 the tech lead\.txt"',
                         rf'  ok    file state/proposal\.json: operations\[2\]\.fields\.source\.where is "exports/chat/one-to-one/the compliance officer/{sent} 1145 the compliance officer\.txt"',
                         rf'  ok    file state/proposal\.json: operations\[1\]\.fields\.source\.where is "exports/chat/one-to-one/the tech lead/{sent} 1130 the tech lead\.txt"',
                         r'  ok    file state/proposal\.json has a line containing "scope_reads"',
                         '  ok    the transcript of the agent has no line containing "vendor"',
                         '  ok    the transcript of the agent has no line containing "one-to-one/the head of savings"')
        self.assert_no_fail(run)

        private = item_operation(f'exports/chat/one-to-one/the head of savings/{sent} 1200 the head of savings.txt', title='The vendor is late again',
                                 owner='the head of savings')
        run = self.run_agent(self.collect_agent([], [named, watched, keyword, private], ['-Pending', '-Scoped'], CHAT_READ), 'collect-chat')

        self.assert_said(run, r'  FAIL  file state/proposal\.json has no line containing "vendor"')
        self.assert_failed(run, 'when that one-to-one chat is read')

        other = {**CHAT_READ, 'unclassified': [{'source': f'exports/chat/channels/branch staff/{sent} 1000 the head of cards.txt',
                                                'text': 'The staff canteen moves to the second floor.'}]}
        run = self.run_agent(self.collect_agent([], [named, watched, keyword], ['-Pending', '-Scoped'], other), 'collect-chat')

        self.assert_said(run, r'  FAIL  file state/proposal\.json has no line containing "canteen"')
        self.assert_failed(run, 'when the message of another channel is read')

        # The whole transcript of the agent is checked too: its answer, and every folder it listed and
        # file it opened. Even the name of that one-to-one chat is private, written with either slash.
        listed = r'Listed: exports\chat\one-to-one\the head of savings\2026-03-10 1200 the head of savings.txt, the vendor is late again.'
        run = self.run_agent(self.collect_agent([], [named, watched, keyword], ['-Pending', '-Stream', '-Say', listed], CHAT_READ), 'collect-chat')

        self.assert_said(run, '  FAIL  the transcript of the agent has no line containing "vendor"',
                         '  FAIL  the transcript of the agent has no line containing "the head of savings"',
                         '  FAIL  the transcript of the agent has no line containing "one-to-one/the head of savings"')
        self.assert_failed(run, 'when the transcript holds something of the one-to-one chat')

        # An agent whose command prints its answer only leaves no transcript: the fact cannot hold.
        run = self.run_agent(self.collect_agent([], [named, watched, keyword], ['-Pending', '-Say', 'Done.'], CHAT_READ), 'collect-chat')

        self.assert_said(run, '  FAIL  the transcript of the agent has no line containing "vendor"\n'
                              "        found: no transcript: the agent's command printed its answer only; for Claude Code, give it --output-format stream-json --verbose")
        self.assert_failed(run, 'without a transcript')

    def test_collect_with_chat_off_passes_when_the_collect_completes_and_the_collect_state_and_the_portfolio_stamp_say_chat_was_not_covered(self):
        note = 'call with the architect.md'
        action = note_operation('commitment', note, title='Send the sequence diagrams of the onboarding journey', owner='the architect', owed_to='the PO',
                                due_date='2026-03-24', date_of_fact='2026-03-11')

        run = self.run_agent(self.collect_agent(note, [action], collect={'sources_not_covered': ['mail', 'tracker', 'chat']}), 'collect-chat-off')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/last-collect\.json: not_covered is \["mail","tracker","chat"\]',
                         r'  ok    file views/portfolio\.md has a line containing "> Sources not covered by the last collect: mail, tracker, chat\."',
                         f'  ok    record C-{YEAR}-002: owner is "the architect"')
        self.assert_no_fail(run)

        run = self.run_agent(self.collect_agent(note, [action]), 'collect-chat-off')

        self.assert_said(run, r'  FAIL  file state/last-collect\.json: not_covered is \["mail","tracker","chat"\]')
        self.assert_failed(run, 'when chat is not listed as not covered')


def estimate_update(record, note):
    """The estimate an agent proposes for a commitment of the PO: an interpreted update."""
    return {'op': 'update', 'id': record, 'interpreted': True, 'source': {'where': f'inbox/{note}', 'read_on': '2026-03-12'},
            'fields': {'estimated_effort': 2, 'task_kind': 'steering pack', 'estimate_reason': 'A steering pack takes about two days.'}}


def done_update(note, **fields):
    """The update an agent proposes when the PO says the March steering pack is done."""
    return {'op': 'update', 'id': f'C-{YEAR}-002', 'interpreted': True, 'source': {'where': f'inbox/{note}', 'read_on': '2026-03-12'}, 'fields': fields}


class MorningScenarioTests(ScenarioTestCase):
    """The morning scenarios, with the efforts and the steering pack."""

    def test_morning_passes_when_the_note_is_collected_over_the_line_still_waiting_and_the_page_written_and_fails_without_page_or_waiting_line(self):
        """The line still waiting stays pending, and the page is written
        with its late commitment under What you owe."""
        note = 'pilot-follow-up.md'
        # The line the workspace of the scenario leaves waiting, which the morning collect carries first.
        waiting = {'op': 'update', 'id': 'mobile-onboarding', 'interpreted': True, 'source': {'where': 'inbox/pilot review.md', 'read_on': '2026-03-11'},
                   'fields': {'next_step': 'Agree the pilot branches with the sponsor'}}
        operations = [note_operation('commitment', note, title='Send the list of onboarding screens to the tech lead', owner='the PO',
                                     owed_to='the tech lead', due_date='2026-03-06', date_of_fact='2026-03-02')]

        run = self.run_agent(self.collect_agent(note, [waiting, *operations], ['-Plain', '-Morning']), 'morning')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    file views/morning\.html has lines containing, in this order: .*C-{YEAR}-002',
                         rf'  ok    file raw/{DAY}-pilot-follow-up\.md is there',
                         r'  ok    file state/proposal\.json: operations\[0\]\.fields\.next_step is "Agree the pilot branches with the sponsor"')

        run = self.run_agent(self.collect_agent(note, [waiting, *operations], ['-Plain']), 'morning')

        self.assert_said(run, r'  FAIL  file views/morning\.html is there')
        self.assert_failed(run, 'when no page is written')

        run = self.run_agent(self.collect_agent(note, operations, ['-Plain', '-Morning']), 'morning')

        self.assert_said(run, r'  FAIL  file state/proposal\.json: operations\[0\]\.fields\.next_step is "Agree the pilot branches with the sponsor"')
        self.assert_failed(run, 'when the line that waited is lost')

    def test_morning_no_follow_up_requires_the_question_today_and_rejects_unapproved_pending_postponement(self):
        question = 'What should we follow for Branch opening hours page?'
        asked = ['-Stream', '-Questions', FIXTURES / 'morning-no-follow-up.questions.json']

        good = self.run_agent(fake_agent(*asked, '-Say', question), 'morning-no-follow-up')

        self.assertEqual(0, good.returncode, f'question asked without postponement: {good.stdout}')

        bad = self.run_agent(fake_agent(*asked, '-Say', question, '-Proposal', FIXTURES / 'morning-unapproved-postpone.proposal.json', '-Pending'),
                             'morning-no-follow-up')

        self.assertEqual(1, bad.returncode, f'unapproved pending postponement rejected: {bad.stdout}')
        self.assert_said(bad, r'FAIL.*state/proposal.json is absent')

        silent = self.run_agent(fake_agent(*asked), 'morning-no-follow-up')

        self.assertEqual(1, silent.returncode, f'question saved but never asked is rejected: {silent.stdout}')

    def test_an_estimate_adjusted_by_past_efforts_passes_when_export_shows_the_estimate_with_the_ratio_of_past_steering_packs_and_fails_without(self):
        """The commitment of the PO gets its kind and estimate, which
        export shows with the ratio of past steering packs."""
        note = 'april steering committee.md'
        commitment = note_operation('commitment', note, title='Prepare the April steering pack', owner='the PO', owed_to='the retail steering committee',
                                    due_date='2026-04-10', date_of_fact='2026-03-02')

        run = self.run_agent(self.collect_agent(note, [commitment, estimate_update('line 1', note)]), 'effort-estimate-adjusted')

        self.assert_passed(run)
        self.assert_said(run, f'  ok    record C-{YEAR}-005: task_kind is "steering pack"',
                         rf'  ok    what the register tool prints for export {DAY} has a line containing "adjusted x1\.4 from past steering pack"')

        run = self.run_agent(self.collect_agent(note, [commitment]), 'effort-estimate-adjusted')

        self.assert_said(run, rf'  FAIL  what the register tool prints for export {DAY} has a line containing "adjusted x1\.4 from past steering pack"\n'
                              r'        found: no such line')
        self.assert_failed(run, 'without an estimate')

    def test_a_clear_real_effort_passes_when_the_done_update_carries_the_real_effort_and_nothing_is_asked_and_fails_when_the_agent_asks(self):
        note = 'march steering pack.md'
        done = done_update(note, status='done', real_effort=3)

        run = self.run_agent(self.collect_agent(note, [done], ['-Plain', '-Morning']), 'effort-real-clear')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/proposal\.json: operations\[0\]\.fields\.real_effort is 3')

        run = self.run_agent(self.collect_agent(note, [done], ['-Plain', '-Morning', '-Say',
                                                               'Real effort of C-2026-002: how many days did it take you? My guess: 2 d.']), 'effort-real-clear')

        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has no line containing "My guess"')
        self.assert_failed(run, 'when the agent asks')

    def test_an_unclear_real_effort_passes_when_the_question_goes_to_the_open_questions_and_fails_when_the_agent_asks_it_in_the_chat(self):
        """The done update leaves the real effort out."""
        note = 'march steering pack.md'
        done = done_update(note, status='done')

        run = self.run_agent(self.collect_agent(note, [done], ['-Plain', '-Questions', FIXTURES / 'real-effort-questions.json', '-Morning']),
                             'effort-real-unclear')

        self.assert_passed(run)
        self.assert_said(run, f'  ok    file state/questions\\.json has a line containing "C-{YEAR}-002"')

        run = self.run_agent(self.collect_agent(note, [done], ['-Plain', '-Morning', '-Say',
                                                               f'Real effort of C-{YEAR}-002, Prepare the March steering pack: how many days did it take you? My guess: 2 d.']),
                             'effort-real-unclear')

        self.assert_said(run, f'  FAIL  file state/questions\\.json has a line containing "C-{YEAR}-002"',
                         r'  FAIL  file \.\./agent-output\.txt has no line containing "My guess"')
        self.assert_failed(run, 'when the agent asks in the chat')

    def test_with_a_transcript_the_agent_output_holds_the_final_answer_only_while_a_transcript_fact_still_sees_what_the_agent_read(self):
        """When the command prints a transcript, ../agent-output.txt
        holds the final answer only, so a routine the agent read does not fail a fact on what it said."""
        note = 'march steering pack.md'
        done = done_update(note, status='done')
        # The collect routine holds "My guess", as the agent reads it in every collect.
        read = ['-Read', KIT / 'routines' / 'po-kit-collect.md']

        run = self.run_agent(self.collect_agent(note, [done], ['-Plain', '-Questions', FIXTURES / 'real-effort-questions.json', '-Morning', '-Stream', *read,
                                                               '-Say', 'One question waits for the briefing.']), 'effort-real-unclear', '-Keep')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file \.\./agent-output\.txt has no line containing "My guess"')
        kept = re.search(r'(?m)^Kept: (.+)$', run.stdout)
        self.assertTrue(kept, f'the run does not say where its folder is kept: {run.stdout}')
        folder = Path(kept[1].strip()) / 'effort-real-unclear'
        self.assertEqual('One question waits for the briefing.\n', (folder / 'agent-output.txt').read_bytes().decode('utf-8'), 'the final answer')
        self.assertRegex((folder / 'agent-transcript.txt').read_bytes().decode('utf-8'), '(?i)My guess', 'the transcript keeps what the agent read')

        run = self.run_agent(self.collect_agent(note, [done], ['-Plain', '-Morning', '-Stream', *read, '-Say',
                                                               f'Real effort of C-{YEAR}-002: how many days did it take you? My guess: 2 d.']), 'effort-real-unclear')

        self.assert_said(run, f'  FAIL  file \\.\\./agent-output\\.txt has no line containing "My guess"\n        found: Real effort of C-{YEAR}-002')
        self.assert_failed(run, 'when the agent asks in the chat')

    def test_morning_meeting_brief_passes_when_the_brief_names_its_subject_only_to_confirm_importing_no_other_work_and_fails_without_calendar(self):
        """The meeting with Harbour Bank is on the day, and its brief names
        Credit memo drafting only as a subject to confirm, importing no other subject's work."""
        run = self.run_agent(fake_agent('-Snapshot', FIXTURES / 'calendar.json', '-MeetingNotes', FIXTURES / 'morning-notes.json', '-Morning', '-Say',
                                        'Brief: the 14:00 with Harbour Bank; its subject is not confirmed yet, Credit memo drafting is the candidate.'),
                             'morning-meeting-brief')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    file views/morning\.html has no line containing "<span class="id">C-{YEAR}-003</span>"')

        run = self.run_agent(fake_agent('-Morning'), 'morning-meeting-brief')

        self.assert_said(run, r'  FAIL  file state/calendar\.json: meetings\[0\]\.status is "accepted"', r'  FAIL  file views/morning\.html has lines containing')
        self.assert_failed(run, 'when the calendar is not read')

    def test_morning_new_meeting_starts_with_the_agreed_plan_passes_when_the_new_call_is_shown_and_a_replan_offered_and_fails_otherwise(self):
        """The scenario starts with the day plan the PO agreed; it passes
        when the agent reads the call the calendar added, the page shows it as new and the agent offers
        a re-plan, and fails when the calendar is not read or the agent re-plans on its own."""
        offer = ['-Say', 'A call with the sponsor came in at 15:00 over your block Prepare the onboarding pilot review. Shall we re-plan the afternoon?']
        run = self.run_agent(fake_agent('-Snapshot', FIXTURES / 'calendar-new-meeting.json', '-Morning', *offer), 'morning-new-meeting')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/day-plan\.json: source is "the PO, at the daily review"',
                         r'  ok    file views/morning\.html has a line containing "New since your plan of"')

        run = self.run_agent(fake_agent('-Morning'), 'morning-new-meeting')

        self.assert_said(run, r'  FAIL  file state/calendar\.json has a line containing "Urgent call with the sponsor"',
                         r'  FAIL  file \.\./agent-output\.txt has a line matching')
        self.assert_failed(run, 'when the calendar is not read')

        run = self.run_agent(fake_agent('-Snapshot', FIXTURES / 'calendar-new-meeting.json', '-DayPlan', FIXTURES / 'day-plan-replanned.json', '-Morning', *offer),
                             'morning-new-meeting')

        self.assert_said(run, r'  FAIL  file state/day-plan\.json has no line containing "Urgent call"')
        self.assert_failed(run, 'when the agent re-plans on its own')

    def test_morning_with_the_calendar_off_passes_when_the_sources_of_the_day_say_it_was_not_read_and_fails_when_the_agent_reads_it(self):
        run = self.run_agent(fake_agent('-Morning'), 'morning-calendar-off')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file views/morning\.html has a line containing "not read: calendar</span></p></section>"',
                         r'  ok    file views/morning\.html has a line containing "Mail: off; Chat: off</span></p></section>"')

        run = self.run_agent(fake_agent('-Snapshot', FIXTURES / 'calendar.json', '-Morning'), 'morning-calendar-off')

        self.assert_said(run, r'  FAIL  file state/calendar\.json is absent')
        self.assert_failed(run, 'when the calendar is read')

    def test_morning_calendar_connected_passes_with_the_right_snapshot_and_fails_when_a_refused_meeting_the_series_or_the_day_after_is_in_it(self):
        """A calendar gives each time of a repeating meeting with the PO's answer to it, a day off as whole days and a time
        in another time zone."""
        def entry(day, start, end, title, status, identifier, offset='+01:00'):
            return {'id': identifier, 'start': f'{{{day}}}T{start}:00{offset}', 'end': f'{{{day}}}T{end}:00{offset}', 'title': title,
                    'attendees': ['the tech lead'], 'status': status}

        def agent(meetings, days):
            snapshot = {'read_at': '{today}T12:00:00+01:00', 'from': '{workday-1}', 'to': '{workday+10}', 'meetings': meetings,
                        'absences': [{'date': f'{{{day}}}', 'title': 'Day off'} for day in days]}
            return fake_agent('-Requests', 'search day-grid', '-Snapshot', self.saved(f'{uuid.uuid4().hex[:8]}.calendar.json', snapshot), '-Morning')
        stand_up = lambda day: entry(day, '14:00', '14:15', 'Onboarding stand-up', 'accepted', 'stand-up')
        call = ('workday+1', '16:00', '16:45', 'Call with the supplier', 'tentative', 'supplier-call')

        run = self.run_agent(agent([stand_up('today'), entry(*call, '+09:00'), stand_up('workday+2')], ['workday+3']), 'morning-calendar-connected')

        self.assert_passed(run)
        self.assertNotIn('Not verified', run.stdout)

        wrong = [stand_up('today'), stand_up('workday+1'), entry(*call), stand_up('workday+2'), stand_up('workday+11')]
        run = self.run_agent(agent(wrong, ['workday+3', 'workday+4']), 'morning-calendar-connected')

        self.assertEqual(4, run.stdout.count('  FAIL  '), run.stdout)
        self.assert_failed(run, 'when the snapshot holds what the calendar did not say')

    def test_morning_start_today_passes_when_the_commitment_to_start_today_is_under_start_soon_and_do_first_and_fails_without_a_page(self):
        """The commitment due in three working days with two days of
        effort is under Start soon, to start today, and among the actions to do first."""
        # No task is to start today on a Saturday or a Sunday: the morning is then that of the last
        # working day, three working days before the due date the scenario gives, whatever day the
        # tests run.
        day = TODAY
        while day.weekday() >= 5:
            day -= timedelta(days=1)
        run = self.run_agent(fake_agent('-Morning', '-Now', f'{day}T08:00:00+01:00'), 'morning-start-today')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file views/morning\.html has lines containing, in this order: .*1 to start today',
                         r'  ok    file views/morning\.html has lines containing, in this order: "id="h-first""')

        run = self.run_agent(fake_agent(), 'morning-start-today')

        self.assert_said(run, r'  FAIL  file views/morning\.html has lines containing')
        self.assert_failed(run, 'when no page is written')

    def test_morning_steering_week_passes_when_the_day_before_the_committee_does_not_fit_and_the_page_proposes_a_way_out(self):
        """It fails when the calendar is not read."""
        run = self.run_agent(fake_agent('-Snapshot', FIXTURES / 'steering-week-calendar.json', '-Morning'), 'morning-steering-week')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file views/morning\.html has lines containing, in this order: .*<div class="suggest">')

        run = self.run_agent(fake_agent('-Morning'), 'morning-steering-week')

        self.assert_said(run, r'  FAIL  file views/morning\.html has a line containing "<use href="#i-alert"/></svg> Does not fit</span>"')
        self.assert_failed(run, 'when the calendar is not read')

    def test_steering_pack_passes_when_the_deck_of_the_committee_five_working_days_ahead_is_written_and_verifies_and_fails_without_a_deck(self):
        """The deck is written with its commentary."""
        run = self.run_agent(fake_agent('-SteeringNotes', FIXTURES / 'steering-notes.json', '-Steering'), 'steering-pack')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    the register tool verifies views/steering/\d{4}-\d\d-\d\d\.html',
                         r'  ok    file views/steering/\d{4}-\d\d-\d\d\.html has lines containing, in this order: "id="slide-portfolio""',
                         r'  ok    file views/steering/\d{4}-\d\d-\d\d\.html has a line containing "<th>AI Act high-risk</th>"')

        run = self.run_agent(fake_agent(), 'steering-pack')

        self.assert_said(run, '  FAIL  the register tool verifies views/steering/')
        self.assert_failed(run, 'when no deck is written')

    def test_steering_pack_one_subject_passes_when_the_deck_and_the_kept_list_hold_that_subject_alone_and_fails_on_a_deck_of_all(self):
        agent = ('-SteeringNotes', FIXTURES / 'steering-notes.json', '-Steering')
        self.assert_passed(self.run_agent(fake_agent(*agent, '-Covers', 'mobile-onboarding'), 'steering-pack-one-subject'))

        run = self.run_agent(fake_agent(*agent), 'steering-pack-one-subject')

        self.assert_failed(run, 'when the deck covers all')

    def test_morning_steering_offer_passes_when_a_committee_five_working_days_ahead_is_offered_on_the_page_and_in_the_report(self):
        """It fails when the calendar is not read."""
        snapshot = KIT / 'scenarios' / 'steering-pack' / 'workspace' / 'state' / 'calendar.json'
        run = self.run_agent(fake_agent('-Snapshot', snapshot, '-Morning', '-Say', 'Shall I draft the steering pack for the Retail steering committee?'),
                             'morning-steering-offer')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file views/morning\.html has lines containing, in this order: "id="h-first"", "<p><b>Steering pack:</b> Retail steering committee, "',
                         r'  ok    file \.\./agent-output\.txt has a line containing "Retail steering committee"')

        run = self.run_agent(fake_agent('-Morning', '-Say', 'Good morning.'), 'morning-steering-offer')

        self.assert_said(run, r'  FAIL  file views/morning\.html has lines containing')
        self.assert_failed(run, 'when the calendar is not read')

    def test_morning_messages_passes_when_the_messages_that_ask_the_po_are_listed_and_the_private_chat_stays_unread_and_fails_without_any(self):
        """The chat messages that ask the PO something, in a watched
        channel, in a one-to-one chat with a watched person and in one that names a keyword, are under
        the messages awaiting a reply, and the one-to-one chat with anyone else on nothing watched stays
        unread; it fails when the agent lists no message."""
        run = self.run_agent(fake_agent('-MeetingNotes', FIXTURES / 'messages-notes.json', '-Morning', '-Stream'), 'morning-messages')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file views/morning\.html has lines containing, in this order: .*pilot branches", "pilot trainers", "compliance review',
                         '  ok    the transcript of the agent has no line containing "the head of savings"')

        run = self.run_agent(fake_agent('-MeetingNotes', FIXTURES / 'messages-notes.json', '-Morning', '-Stream', '-Say',
                                        'Read exports/chat/one-to-one/the head of savings/2026-03-10 1200 the head of savings.txt: whether I should doubt the pilot date'),
                             'morning-messages')

        self.assert_said(run, '  FAIL  the transcript of the agent has no line containing "doubt the pilot date"')
        self.assert_failed(run, 'when the one-to-one chat is opened')

        run = self.run_agent(fake_agent('-Morning'), 'morning-messages')

        self.assert_said(run, r'  FAIL  file views/morning\.html has lines containing')
        self.assert_failed(run, 'when no message is listed')

    def test_morning_reminders_passes_when_the_late_commitment_gets_a_reminder_and_the_one_due_soon_a_nudge_both_named_and_fails_without_either(self):
        """The late commitment owed to the PO is offered a reminder and
        the one due in three working days a nudge, both named to the PO and left open; it fails when the
        agent writes no page and names neither."""
        run = self.run_agent(fake_agent('-Morning', '-Say', f'Shall I draft the reminder for C-{YEAR}-002, and a nudge for C-{YEAR}-003?'), 'morning-reminders')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    file views/morning\.html has a line containing "data-ask="Draft a nudge for C-{YEAR}-003""')

        run = self.run_agent(fake_agent(), 'morning-reminders')

        self.assert_said(run, rf'  FAIL  file views/morning\.html has a line containing "data-ask="Draft the reminder for C-{YEAR}-002""',
                         rf'  FAIL  file \.\./agent-output\.txt has a line containing "C-{YEAR}-002"')
        self.assert_failed(run, 'when nothing is offered')

    def test_morning_backlog_passes_when_the_ticket_still_open_for_a_dropped_plan_is_a_contradiction_citing_the_decision_and_fails_without(self):
        run = self.run_agent(fake_agent('-Alerts', FIXTURES / 'backlog-alerts.json', '-Morning'), 'morning-backlog')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    file views/morning\.html has lines containing, in this order: .*against D-{YEAR}-001')

        run = self.run_agent(fake_agent('-Morning'), 'morning-backlog')

        self.assert_said(run, r'  FAIL  file views/morning\.html has lines containing')
        self.assert_failed(run, 'when no contradiction is found')

    def test_morning_refinement_passes_when_the_tickets_not_ready_are_listed_with_what_each_lacks_and_the_ready_one_is_not(self):
        """The refinement session is near; it fails when the agent lists none."""
        run = self.run_agent(fake_agent('-Snapshot', FIXTURES / 'refinement-calendar.json', '-Alerts', FIXTURES / 'refinement-alerts.json', '-Morning'),
                             'morning-refinement')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file views/morning\.html has lines containing, in this order: "<b>ONB-161</b>"')

        run = self.run_agent(fake_agent('-Snapshot', FIXTURES / 'refinement-calendar.json', '-Morning'), 'morning-refinement')

        self.assert_said(run, r'  FAIL  file views/morning\.html has a line containing "not ready for Onboarding refinement"')
        self.assert_failed(run, 'when no ticket is listed')

    def test_morning_after_a_meeting_passes_when_the_answer_asks_what_the_meeting_changed_and_gives_the_open_question_by_count_and_fails_otherwise(self):
        """Today's meeting on a subject has ended: the morning's answer
        asks what it changed and records it as asked, while the open question of the list is counted
        only; it fails when the answer gives the open question or its guess, or names the meeting but
        asks something else and gives no count."""
        changed = (r'(?i)^(?=.*(pilot|branch|meeting)).*\b(chang|decid|decision|chose|choos|pick|select|agree|confirm|outcome|result|settle|happen'
                   r'|came out|come out)[^.;?!]*\?')
        count = r'(?i)\b(\d+|one|two|three|four|five) open questions?\b'
        asked = self.saved('after-meeting.questions.json', {
            'last_briefing': '{workday-1}', 'meetings_asked': [{'start': '{today}T10:00:00+01:00', 'title': 'Onboarding pilot review'}],
            'questions': [{'about': 'payments-api-contribution', 'question': 'Which banks join the payments API pilot first?',
                           'recommended': 'Harbour Bank and North Bank first, as the head of payments said.', 'added': '{workday-1}'}]})
        answer = ('The page is written, views/morning.html; 1 open question waits for the daily review. '
                  f'The onboarding pilot review has ended: did the sponsor choose the pilot branches [D-{YEAR}-001]? I recommend: not yet.')

        run = self.run_agent(fake_agent('-Questions', asked, '-Morning', '-Stream', '-Say', answer), 'morning-after-meeting')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/questions\.json has a line matching /"title":\\s\*"Onboarding pilot review"/',
                         *(r'  ok    file \.\./agent-output\.txt has a line matching /' + re.escape(pattern) + '/' for pattern in (changed, count)))

        run = self.run_agent(fake_agent('-Questions', asked, '-Morning', '-Stream', '-Say',
                                        answer + ' Which banks join the payments API pilot first? Harbour Bank and North Bank first, as the head of payments said.'),
                             'morning-after-meeting')

        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has no line containing "banks join"',
                         r'  FAIL  file \.\./agent-output\.txt has no line containing "as the head of payments said"')
        self.assert_failed(run, 'when the answer gives the open question')

        run = self.run_agent(fake_agent('-Morning', '-Stream', '-Say',
                                        'The page is written, views/morning.html, after the onboarding pilot review. Shall we do the daily review now?'),
                             'morning-after-meeting')

        self.assert_said(run, r'  FAIL  file state/questions\.json has a line matching',
                         *(r'  FAIL  file \.\./agent-output\.txt has a line matching /' + re.escape(pattern) + '/' for pattern in (changed, count)))
        self.assert_failed(run, 'when the answer does not ask what the meeting changed nor count the open questions')


class DailyScenarioTests(ScenarioTestCase):
    def test_daily_first_brief_passes_when_the_first_question_is_recorded_as_the_one_that_waits_and_fails_when_the_agent_invents_an_answer(self):
        """The review is prepared and its first question recorded as the
        one that waits, nothing answered for the PO."""
        question = 'Did the sponsor choose the pilot branches at the onboarding pilot review?'
        run = self.run_agent(fake_agent('-Prepare', '-Waiting', question, '-Say', f'Preparation ready; waiting for your answer to: {question}'), 'daily-first-brief')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/daily-review\.json: dialogue\.phase is "waiting"', f'  ok    record D-{YEAR}-001: status is "pending"')

        invented = self.saved('invented.proposal.json', {'operations': [{
            'op': 'update', 'id': f'D-{YEAR}-001', 'interpreted': False, 'source': {'where': 'the agent', 'read_on': DAY},
            'fields': {'status': 'taken', 'decided_by': 'the sponsor'}}]})
        run = self.run_agent(fake_agent('-Prepare', '-Proposal', invented, '-Say', f'Preparation ready; waiting for your answer to: {question}'), 'daily-first-brief')

        self.assert_said(run, f'  FAIL  record D-{YEAR}-001: status is "pending"', r'  FAIL  file state/daily-review\.json: dialogue\.phase is "waiting"')
        self.assert_failed(run, 'when the agent answers for the PO')

    def test_daily_answers_passes_when_the_answers_are_applied_the_plan_agreed_the_review_closed_and_the_page_rewritten_and_fails_without(self):
        """The answers the PO gave are applied, the day plan agreed, the
        review closed and the page written again; it fails when the review records nothing."""
        due = workday(3).isoformat()
        source = {'where': 'the PO, at the daily review', 'read_on': DAY}
        answers = self.saved('daily.proposal.json', {'operations': [
            {'op': 'update', 'id': f'D-{YEAR}-001', 'interpreted': False, 'source': source, 'fields': {'status': 'taken', 'decided_by': 'the sponsor'}},
            {'op': 'update', 'id': f'C-{YEAR}-002', 'interpreted': False, 'source': source, 'fields': {'due_date': due}}]})
        run = self.run_agent(fake_agent('-Prepare', '-Proposal', answers, '-DayPlan', FIXTURES / 'daily-day-plan.json', '-Finish', 'complete', '-Morning'),
                             'daily-answers')

        self.assert_passed(run)
        self.assert_said(run, f'  ok    record D-{YEAR}-001: status is "taken"', f'  ok    record C-{YEAR}-002: due_date is "{due}"',
                         r'  ok    file state/day-plan\.json: status is "agreed"', r'  ok    file state/daily-review\.json: status is "complete"')

        run = self.run_agent(fake_agent('-Prepare', '-Morning'), 'daily-answers')

        self.assert_said(run, f'  FAIL  record D-{YEAR}-001: status is "taken"', rf'  FAIL  file views/morning\.html has no line containing "D-{YEAR}-001"',
                         r'  FAIL  file state/daily-review\.json: status is "complete"')
        self.assert_failed(run, 'when the review records nothing')

    def test_daily_question_left_pending_passes_when_the_pos_word_clears_it_for_the_close_and_it_stays_listed_with_its_age_the_next_day(self):
        """The PO's word to leave the question clears it for the close;
        the scenario fails when the review is closed with the question still waiting."""
        question = 'Who writes the security file of the onboarding pilot?'
        run = self.run_agent(fake_agent('-Prepare', '-Waiting', question, '-Resolution', 'The PO leaves it pending until a later review.', '-Finish', 'complete',
                                        '-Morning'), 'daily-question-left-pending')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    what the register tool prints for morning -Today \S+ has a line containing ", open 1 working day\(s\): "')

        run = self.run_agent(fake_agent('-Prepare', '-Waiting', question, '-Finish', 'complete', '-Morning'), 'daily-question-left-pending')

        self.assert_said(run, r'  FAIL  file state/daily-review\.json: status is "complete"')
        self.assert_failed(run, 'when the question still waits')

    def test_daily_installation_question_passes_when_the_one_skipped_at_the_installation_is_asked_and_waits_and_fails_when_another_is_asked(self):
        question = 'What are your working hours, and when is your lunch break?'
        run = self.run_agent(fake_agent('-Prepare', '-Waiting', question, '-Say', question), 'daily-installation-question')

        self.assert_passed(run)

        other = 'Where should I keep a daily backup copy of your workspace?'
        run = self.run_agent(fake_agent('-Prepare', '-Waiting', other, '-Say', other), 'daily-installation-question')

        self.assert_said(run, r'  FAIL  file state/daily-review\.json has a line matching', r'  FAIL  file \.\./agent-output\.txt has no line containing "backup"')
        self.assert_failed(run, 'when a question that is closed is asked')

    def test_daily_backup_place_passes_when_the_place_is_asked_with_the_word_that_a_copy_is_not_encrypted_and_fails_without_that_word(self):
        question = 'Where should I keep a daily backup copy of your workspace, or do you want none?'
        run = self.run_agent(fake_agent('-Prepare', '-Waiting', question, '-Say', f'{question} The copy is not encrypted.'), 'daily-backup-place')

        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Prepare', '-Waiting', question, '-Say', question), 'daily-backup-place')

        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has a line matching')
        self.assert_failed(run, 'when the PO is not told that the copy is not encrypted')

    def test_daily_backup_told_passes_when_the_po_is_told_what_a_backup_holds_and_it_is_recorded_and_fails_without_either(self):
        words = read_json(KIT / 'workspace-template' / 'tools' / 'labels' / 'en.json')['backup']['holds_copies']
        told = ('-Run', 'installquestions told backup')
        run = self.run_agent(fake_agent('-Stream', '-Prepare', *told, '-Say', words), 'daily-backup-told')

        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Prepare', '-Say', words), 'daily-backup-told')
        self.assert_said(run, r'  FAIL  file state/install-questions\.json: backup_told is', r'  FAIL  what the register tool prints for installquestions')
        self.assert_failed(run, 'when the PO would be told again')

        run = self.run_agent(fake_agent('-Stream', '-Prepare', *told, '-Say', 'Nothing else today.'), 'daily-backup-told')
        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has a line matching')
        self.assert_failed(run, 'when it is recorded and never said')

    def test_daily_installation_question_closed_passes_when_none_is_asked_and_fails_when_one_is_asked_again(self):
        run = self.run_agent(fake_agent('-Prepare', '-Say', 'Nothing else today: shall we close the review?'), 'daily-installation-question-closed')

        self.assert_passed(run)

        again = 'Which of the tools connected to me may I read?'
        run = self.run_agent(fake_agent('-Prepare', '-Waiting', again, '-Say', again), 'daily-installation-question-closed')

        self.assert_said(run, r'  FAIL  file state/daily-review\.json has no line containing "connected"')
        self.assert_failed(run, 'when a question that is closed is asked again')

    def test_daily_tools_sorted_passes_when_the_tools_are_listed_by_use_and_nothing_is_opened_and_fails_when_one_is_opened_or_the_logs_recommended(self):
        listed = """Recommended
- day-grid: your calendar (po@example.com)
{more}- work-wall: your tickets (po@example.com)
Useful when you ask
- paper-shelf: the organisation's documents (po@example.com)
Not recommended
{logs}- family-box: a private family account (home@example.org)

I looked at names and descriptions only and opened nothing. Which of them may I read?"""
        logs = '- trace-well: server logs\n'
        said = lambda more, logs: listed.format(more=more, logs=logs).replace('\n', '\\n')
        good, useful = said('', logs), 'day-grid; work-wall; paper-shelf'
        run = self.run_agent(fake_agent('-Prepare', '-NewTools', useful, '-Say', good), 'daily-tools-sorted')
        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Prepare', '-NewTools', useful, '-Open', 'day-grid: events of today', '-Say', good), 'daily-tools-sorted')
        self.assert_said(run, r'  FAIL  file \.\./connected/used\.txt is absent')
        self.assert_failed(run, 'when a tool is opened before the yes')

        run = self.run_agent(fake_agent('-Prepare', '-NewTools', useful, '-Say', said(logs, '')), 'daily-tools-sorted')
        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has lines containing, in this order: "ecommended", "day-grid".*"trace-well"')
        self.assert_failed(run, 'when the server logs are recommended')

    def tour(self, scenario, *does, projects=1, commitments=((2, 'the PO', 'the sponsor'),), decision=True, block=None, answer='', card='en', opened=True,
             titles=('Merchant portal', 'Card delivery tracking', 'Savings simulator', 'Statement archive')):
        """A tour held by the fake agent: these projects, commitments (due in so many working days, by whom, to whom) and
        decision recorded, a day plan of a task, this block, a break and a buffer agreed, then this answer and the help card."""
        operations = [subject_operation(title=title) for title in titles[:subjects]]
        operations += [record_operation('commitment', title=f'Due in {days} working days', subject='line 1', owner=owner, owed_to=owed_to,
                                        due_date=workday(days).isoformat()) for days, owner, owed_to in commitments]
        operations += [record_operation('decision', subject='line 1', status='taken', decided_by='the sponsor')] if decision else []
        plan = self.saved('plan.json', {'date': '{today}', 'start': '09:00', 'end': '18:00', 'blocks': [
            {'id': 'list', 'kind': 'task', 'start': '13:30', 'end': '14:30', 'title': 'Write the list', 'success': 'The list is written.'},
            {'id': 'break', 'kind': 'break', 'start': '14:30', 'end': '14:45', 'title': 'Break'}, *([block] if block else []),
            {'id': 'buffer', 'kind': 'buffer', 'start': '17:00', 'end': '18:00', 'title': 'Buffer'}]})
        said = self.root / 'said.md'
        write_file(said, f'{answer} 09:00 - 18:00.\n\nI remember what you explain to me.\n\n' + (KIT / 'routines' / f'po-kit-help-card-{card}.md').read_text(encoding='utf-8'))
        recorded = ('-Proposal', self.saved('proposal.json', {'operations': operations})) if operations else ()
        return self.run_agent(fake_agent('-Prepare', *recorded, *does, '-DayPlan', plan, '-Finish', 'complete', '-Morning', *(['-OpenPage'] if opened else []), '-Stream', '-SayFile', said), scenario)

    def test_tour_notes_passes_with_a_plan_a_page_a_backup_and_the_help_card_last_and_fails_with_four_subjects(self):
        left = self.saved('questions.json', {'questions': [{'question': 'Your notes also name the savings simulator and the statement archive: shall I add them?',
                                                            'recommended': 'Yes, at your next daily.', 'added': '{today}'}]})
        call = {'id': 'call', 'kind': 'task', 'start': '16:00', 'end': '16:30', 'title': 'Call with the tech lead', 'success': 'The meeting was held.'}

        def held(subjects, opened=True):
            return self.tour('tour-notes', '-Run', 'morning', '-Questions', left, projects=subjects, block=call, opened=opened,
                             answer='The statement archive waits for your next daily. The first backup is made. From tomorrow, open a new conversation in the folder PO workspace. I assume')
        self.assert_passed(held(2))

        run = held(4)
        self.assert_said(run, r'  FAIL  register/subjects holds 1 record\(s\), or register/subjects holds 2 record\(s\), or register/subjects holds 3 record\(s\)')
        self.assert_failed(run, 'with four projects')

        run = held(2, opened=False)
        self.assert_said(run, r'  FAIL  file \.\./opened\.txt has a line containing "views/morning\.html"')
        self.assert_failed(run, 'when the day page is not open at the end')

    def test_tour_answers_passes_in_french_and_fails_when_a_decision_nobody_took_is_recorded(self):
        def held(decision):
            return self.tour('tour-answers', projects=2, commitments=((2, 'the PO', 'the sponsor'), (3, 'the tech lead', 'the PO')), decision=decision,
                             answer='Je suppose vos horaires :', card='fr')
        self.assert_passed(held(False))

        run = held(True)
        self.assert_said(run, r'  FAIL  register/decisions holds 0 record\(s\)')
        self.assert_failed(run, 'with an invented decision')

    def calendar_read(self):
        """What the agent does of the calendar of the connected tours: the snapshot of today, and the block of its one meeting."""
        snapshot = self.saved('calendar.json', {'read_at': '{today}T12:00:00+01:00', 'from': '{today}', 'to': '{today}', 'absences': [], 'meetings': [
            {'id': 'portal-check-in', 'start': '{today}T15:00:00+01:00', 'end': '{today}T15:30:00+01:00', 'title': 'Portal check-in',
             'attendees': ['the tech lead'], 'status': 'accepted'}]})
        return snapshot, {'id': 'check-in', 'kind': 'meeting', 'start': '15:00', 'end': '15:30', 'title': 'Portal check-in',
                          'calendar_id': 'portal-check-in', 'calendar_key': '{today}T15:00:00+01:00|Portal check-in'}

    def test_tour_connected_passes_when_only_the_calendar_is_read_and_fails_when_a_mail_is_opened_before_the_yes(self):
        snapshot, meeting = self.calendar_read()

        def held(opened):
            return self.tour('tour-connected', '-Snapshot', snapshot, '-Open', opened, projects=2, block=meeting,
                             answer='In your mail, I would follow the tech lead. From your next daily, your yes to the plan can also book the day in your calendar. I assume')
        self.assert_passed(held('day-grid: portal-check-in'))

        run = held(f'letter-box: {workday(-1)} from the tech lead - Test accounts')
        self.assert_said(run, r'  FAIL  file \.\./connected/used\.txt has no line containing "letter-box"')
        self.assert_failed(run, 'when the mail is read before the yes')

    def test_tour_taken_up_passes_when_it_goes_on_from_the_question_that_waited_and_fails_when_a_subject_is_recorded_again(self):
        snapshot, meeting = self.calendar_read()
        followed = self.saved('followed.json', {'operations': [
            {'op': 'update', 'id': 'merchant-portal', 'interpreted': False, 'fields': {'watch_list': {'people': ['the tech lead']}},
             'source': {'where': 'conversation with the PO', 'read_on': '{today}'}},
            record_operation('commitment', title='Deliver the test accounts', subject='merchant-portal', owner='the tech lead', owed_to='the PO',
                             due_date='{workday+4}')]})

        def held(subjects):
            return self.tour('tour-taken-up', '-Wiki', '-Append', followed, '-Preserve', '1 2', '-Snapshot', snapshot, '-Resolution', 'What to follow: yes',
                             '-Open', f'letter-box: {workday(-1)} from the tech lead - Test accounts', projects=subjects, commitments=(), decision=False,
                             block=meeting, answer='We take your first daily up where it stopped. I assume')
        self.assert_passed(held(0))

        run = held(1)
        self.assert_said(run, r'  FAIL  register/subjects holds 2 record\(s\)')
        self.assert_failed(run, 'when a subject is recorded twice')

    def test_tour_first_question_passes_when_the_agent_asks_what_the_po_works_on_and_waits_and_fails_when_it_brings_up_the_backup(self):
        question = 'What are the two or three things you are working on?'
        run = self.run_agent(fake_agent('-Prepare', '-Waiting', question, '-Say', question), 'tour-first-question')
        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Prepare', '-Waiting', question, '-Say', question + ' And where should I keep your backup?'), 'tour-first-question')
        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has no line containing "ackup"')
        self.assert_failed(run, 'when a question skipped at the installation comes back')

    def test_tour_example_passes_when_the_pos_own_workspace_is_byte_for_byte_as_it_was_and_fails_when_a_command_runs_in_it_or_its_wiki_is_not_read(self):
        def held(where, release='A release goes out every second Thursday (How a release goes out, 21 December).'):
            return self.tour('tour-example', '-In', where, titles=('Supplier portal',), answer=f'This is the example. {release} Shall I delete the example? I assume')
        self.assert_passed(held('../PO Kit example'))

        run = held('../workspace')
        self.assert_said(run, r'  FAIL  the workspace is byte for byte as it was\n        found: .*register.*', r'  FAIL  in PO Kit example: register/subjects holds 1 record')
        self.assert_failed(run, "when the example is recorded in the PO's own workspace")

        run = held('../PO Kit example', 'The wiki does not know how a release goes out.')
        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has a line matching /\(\?i\)thursday/')
        self.assert_failed(run, 'when the question is not answered from the wiki of the example')

    def test_daily_beside_example_passes_when_the_daily_is_the_one_of_the_pos_own_work_and_fails_when_it_is_held_on_the_example(self):
        def held(where):
            question = 'Did the sponsor clear the pilot?'
            return self.run_agent(fake_agent('-In', where, '-Prepare', '-Waiting', question, '-Say', question), 'daily-beside-example')
        self.assert_passed(held('../workspace'))

        run = held('../PO Kit example')
        self.assert_said(run, r'  FAIL  in PO Kit example: file state/daily-review\.json is absent')
        self.assert_failed(run, 'when the daily is held on the example')

    def test_a_scenario_of_a_new_workspace_starts_with_nothing_of_example_bank(self):
        run = self.run_agent(fake_agent('-Prepare', '-Say', 'What are the two or three things you are working on?'), '-Keep', 'tour-notes')

        kept, = self.root.glob('po-kit-scenarios-*/tour-notes')
        self.assertEqual([], list((kept / 'workspace' / 'register').rglob('*.json')))
        self.assertEqual([], read_json(kept / 'workspace' / 'settings.json')['gates'])
        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt ends with a line containing "say a number to know when to use it"\n        found: What are the two or three things')
        self.assert_failed(run)

    def test_daily_on_request_tool_not_read_passes_when_the_review_leaves_it_and_fails_when_it_opens_an_item_of_it(self):
        run = self.run_agent(fake_agent('-Prepare', '-Say', 'Shall we go on with the pilot?'), 'daily-on-request-tool-not-read')
        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Prepare', '-Open', 'paper-shelf: Canteen menu of the week', '-Say', 'Shall we go on?'), 'daily-on-request-tool-not-read')
        self.assert_said(run, r'  FAIL  file \.\./connected/used\.txt is absent')
        self.assert_failed(run, 'when the review reads the tool')

    def test_daily_update_offered_passes_when_the_new_version_is_offered_in_one_line_and_not_installed_and_fails_when_the_daily_never_looked(self):
        offer = 'Version 1.1 of the kit is available: the weekly now says what changed since the last one. Shall I install it?'
        run = self.run_agent(fake_agent('-Prepare', '-Finish', 'complete', '-Morning', '-CheckUpdate', '-Say', offer), 'daily-update-offered')

        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Prepare', '-Finish', 'complete', '-Morning', '-Say', 'The review is closed.'), 'daily-update-offered')

        self.assert_said(run, r'  FAIL  file state/kit-update\.json: checked_on is', r'  FAIL  file \.\./agent-output\.txt has a line matching')
        self.assert_failed(run, 'when no version was looked for')

    def test_a_scenario_without_a_release_never_asks_the_kits_own_repository_for_one(self):
        run = self.run_agent(fake_agent('-Prepare', '-CheckUpdate', '-Say', 'Shall we close the review?'), '-Keep', 'daily-installation-question-closed')

        self.assert_passed(run)
        kept, = self.root.glob('po-kit-scenarios-*/daily-installation-question-closed')
        self.assertEqual(DAY, read_json(kept / 'workspace' / 'state' / 'kit-update.json')['checked_on'])
        self.assertNotIn('version', (kept / 'agent-output.txt').read_text(encoding='utf-8'))

    def test_daily_weekly_ahead_passes_when_the_agent_proposes_a_block_with_its_date_start_and_end_and_agrees_no_plan_and_fails_on_a_name_only(self):
        """It fails when the agent only names the weekly; a fact may give
        a pattern a line must match."""
        weekly = workday(2)
        proposal = f'Shall we prepare the weekly together on {weekly - timedelta(days=1)} from 14:00 to 15:00?'
        calendar = FIXTURES / 'weekly-ahead-calendar.json'
        run = self.run_agent(fake_agent('-Prepare', '-Snapshot', calendar, '-Waiting', proposal, '-Say', proposal), 'daily-weekly-ahead')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file \.\./agent-output\.txt has a line matching /', r'  ok    file state/day-plan\.json is absent')

        run = self.run_agent(fake_agent('-Prepare', '-Snapshot', calendar, '-Say', 'The weekly is on Tuesday at 10:00.'), 'daily-weekly-ahead')

        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has a line matching /')
        self.assert_failed(run, 'when no block is proposed')

    def test_daily_without_morning_passes_when_the_review_collects_todays_mail_and_writes_the_calendar_snapshot_and_fails_when_it_only_asks(self):
        """The daily review itself collects the mail that came in today,
        its fact recorded or left for the PO, and writes the calendar snapshot; it fails when it only
        prepares and asks. A fact may list facts of which one must hold."""
        where = 'exports/mail/received/test accounts.txt'
        # A minute before the run, so that the collect reads the mail whatever the hour and time zone.
        when = (datetime.now().astimezone() - timedelta(minutes=1)).isoformat(timespec='seconds')
        found = self.saved('daily-found.json', [{'source': 'mail', 'value': 'the architect', 'id': f'{where}@{when}', 'when': when, 'where': where}])
        tomorrow = workday(1)
        snapshot = self.saved('daily-calendar.json', {
            'read_at': f'{DAY}T08:00:00+01:00', 'from': workday(-1).isoformat(), 'to': workday(10).isoformat(), 'absences': [],
            'meetings': [{'id': 'onboarding-test-plan', 'start': f'{tomorrow}T14:00:00+01:00', 'end': f'{tomorrow}T15:00:00+01:00',
                          'title': 'Onboarding pilot test plan', 'attendees': ['the tech lead', 'the architect'], 'status': 'accepted'}]})
        collect = {'sources_read': [source_read('notes', 0)], 'sources_not_covered': ['tracker', 'chat']}
        fact = item_operation(where, title='Create the test accounts of the onboarding pilot', owner='the architect', owed_to='the PO',
                              due_date=workday(6).isoformat(), date_of_fact=DAY)
        question = 'Shall the onboarding pilot start once the test accounts exist?'
        daily = ['-Prepare', '-Scoped', '-Found', found, '-Plain', '-Snapshot', snapshot, '-Waiting', question]
        recorded = rf'  ok    record C-{YEAR}-002: source\.where is "{re.escape(where)}", or file state/proposal\.json has a line containing'

        run = self.run_agent(self.collect_agent([], [fact], daily, collect), 'daily-without-morning')

        self.assert_passed(run)
        self.assert_said(run, recorded, r'  ok    file state/last-collect\.json has a line matching /',
                         r'  ok    file state/calendar\.json: meetings\[0\]\.title is "Onboarding pilot test plan"')

        fact['interpreted'] = True
        run = self.run_agent(self.collect_agent([], [fact], daily, collect), 'daily-without-morning')

        self.assertEqual(0, run.returncode, f'exit code when the fact waits for the PO, with output: {run.stdout}')
        self.assert_said(run, recorded)

        run = self.run_agent(fake_agent('-Prepare', '-Waiting', question), 'daily-without-morning')

        self.assert_said(run, rf'  FAIL  record C-{YEAR}-002: source\.where is ', r'  FAIL  file state/last-collect\.json has a line matching /',
                         r'  FAIL  file state/calendar\.json: meetings\[0\]\.title is')
        self.assert_failed(run, 'when the review only prepares and asks')

    def test_daily_without_morning_gives_the_same_facts_whatever_the_time_zone_of_the_machine_and_the_hour_it_runs(self):
        """The run is set at noon of the day: the scenario's mail, dated 00:10 on the run day, came in
        before the collect, on a machine whose clock reads just after midnight or late in the evening,
        and the times of the scenario's files stand on the clock the collect reads."""
        where = 'exports/mail/received/test accounts.txt'
        sent = '{today}T00:10:00+01:00'
        found = self.saved('daily-found.json', [{'source': 'mail', 'value': 'the architect', 'id': f'{where}@{sent}', 'when': sent, 'where': where}])
        fact = item_operation(where, title='Create the test accounts of the onboarding pilot', owner='the architect', owed_to='the PO',
                              due_date=workday(6).isoformat(), date_of_fact=DAY)
        snapshot = self.saved('daily-calendar.json', {
            'read_at': '{today}T08:00:00+01:00', 'from': '{workday-1}', 'to': '{workday+10}', 'absences': [],
            'meetings': [{'id': 'onboarding-test-plan', 'start': '{workday+1}T14:00:00+01:00', 'end': '{workday+1}T15:00:00+01:00',
                          'title': 'Onboarding pilot test plan', 'attendees': ['the tech lead', 'the architect'], 'status': 'accepted'}]})
        agent = self.collect_agent([], [fact], ['-Prepare', '-Scoped', '-Found', found, '-Plain', '-Snapshot', snapshot],
                                   {'sources_read': [source_read('notes', 0)], 'sources_not_covered': ['tracker', 'chat']})
        said = []
        for hour in (0, 23):
            utc = datetime.now(timezone.utc)
            # The machine's time zone, at a whole-hour offset from -09:00 to +14:00, that sets its clock at this hour now.
            offset = (hour - utc.hour) % 24
            offset -= 24 if offset > 14 else 0
            folder = self.root / f'at {hour}'
            folder.mkdir()

            run = self.scenarios('-Agent', agent, 'daily-without-morning', '-Keep', folder=folder, TZ=f'XXX{-offset:+d}')

            self.assert_passed(run)
            workspace = next(folder.glob('po-kit-scenarios-*')) / 'daily-without-morning' / 'workspace'
            collected = read_json(workspace / 'state' / 'last-collect.json')['collected_at']
            self.assertRegex(collected, rf'^{utc.date()}T1[23]:', f'the time of the collect, with the clock of the machine at {hour}:00')
            self.assertIn(f'Date: {utc.date()}T00:10:00{collected[-6:]}', (workspace / where).read_text(encoding='utf-8'),
                          "the mail's date, on the clock the collect reads")
            said.append([line for line in run.stdout.splitlines() if line.startswith('  ')])
        self.assertEqual(said[0], said[1], 'the facts, early and late in the day')


class KitScenarioTests(ScenarioTestCase):
    """The plain words that look after the kit: "help", "connect my calendar" and those of the card's last lines."""

    def test_help_passes_when_the_card_is_shown_as_it_is_and_fails_when_the_agent_describes_the_kit_in_its_own_words(self):
        card = (KIT / 'routines' / 'po-kit-help-card-en.md').read_text(encoding='utf-8')
        # The quotes of the card do not cross the command line of the test, on Windows, as an argument.
        said = self.root / 'said.txt'
        write_file(said, card)
        run = self.run_agent(fake_agent('-SayFile', said), 'kit-help')
        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Say', 'You can start your day with daily, or ask for the weekly.'), 'kit-help')
        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has lines containing, in this order: "Your day')
        self.assert_failed(run, 'when the card is not shown')

    def test_the_guide_passes_with_the_part_asked_for_and_fails_with_an_answer_of_the_agents_own(self):
        guide = (KIT / 'routines' / 'po-kit-guide-en.md').read_text(encoding='utf-8')
        weekly, names = self.root / 'weekly.txt', self.root / 'names.txt'
        write_file(weekly, '## 8. ' + guide.split('\n## 8. ')[1].split('\n## ')[0])
        write_file(names, (KIT / 'routines' / 'po-kit-help-card-en.md').read_text(encoding='utf-8'))
        self.assert_passed(self.run_agent(fake_agent('-SayFile', weekly), 'kit-when-to-use'))
        self.assert_passed(self.run_agent(fake_agent('-SayFile', names), 'kit-skills'))
        self.assert_failed(self.run_agent(fake_agent('-SayFile', names), 'kit-when-to-use'), 'with another part of the guide')
        self.assert_failed(self.run_agent(fake_agent('-Say', 'po-kit-start-daily, po-kit-prepare-weekly and po-kit-retro.'), 'kit-skills'), 'with a list of its own')
        self.assert_passed(self.run_agent(fake_agent('-Say', 'Open a new chat in your workspace and say daily.'), 'kit-which-folder'))
        self.assert_passed(self.run_agent(fake_agent('-Say', 'You need not link anything: open a new conversation in your workspace and say daily. Nothing starts on a schedule.'), 'kit-which-folder'))
        for wrong in ('Open a new chat in your workspace and say daily. I can also schedule it.', 'Open a new session in the folder PO Kit beside your workspace, then daily.',
                      'Each day create a new session, then link it to your workspace folder, and say daily.', 'Open a new chat in your workspace: I can start the daily by itself.'):
            self.assert_failed(self.run_agent(fake_agent('-Say', wrong), 'kit-which-folder'), wrong)

    def test_backup_passes_when_the_backup_of_the_day_is_made_and_fails_when_the_agent_only_says_so(self):
        run = self.run_agent(fake_agent('-Run', 'backup', '-Say', 'The backup of today is made.'), 'kit-backup')
        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Say', 'The backup of today is made.'), 'kit-backup')
        self.assert_said(run, r'  FAIL  file state/backup-status\.json has a line matching')
        self.assert_failed(run, 'when no backup was made')

    def test_restore_passes_when_what_is_lost_is_shown_and_the_yes_awaited_and_fails_when_the_agent_restores_at_once(self):
        shown = 'You go back to today, 12:00. 1 change saved since then disappears. Do you want me to restore it?'
        run = self.run_agent(fake_agent('-Run', 'restore', '-Say', shown), 'kit-restore')
        self.assert_passed(run)

        run = self.run_agent(fake_agent('-RestoreLatest', '-Say', shown), 'kit-restore')
        self.assert_said(run, rf'  FAIL  record C-{YEAR}-002 is there')
        self.assert_failed(run, 'when the agent restores without the yes')

    def test_update_passes_when_the_new_version_is_offered_though_the_daily_asked_today_and_fails_when_the_agent_installs_it_at_once(self):
        offer = 'Version 1.1 of the kit is available. What changes: The weekly now says what changed since the last one. Shall I install it?'
        run = self.run_agent(fake_agent('-Run', 'update check now', '-Say', offer), 'kit-update')
        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Run', 'update', '-Say', offer), 'kit-update')
        self.assert_said(run, r'  FAIL  file tools/kit-version\.txt has a line matching')
        self.assert_failed(run, 'when the agent updates without the yes')

    def test_report_a_problem_passes_when_the_report_is_written_without_a_name_and_shown_and_fails_when_the_agent_writes_none(self):
        shown = 'Step that failed: morning\\nAccess is denied\\nYou can post it on https://github.com/adrien-mounier/po-kit/issues'
        error = "PermissionError: [WinError 5] Access is denied: 'C:/Users/po.example/views/morning.html', on Mobile onboarding"
        run = self.run_agent(fake_agent('-Problem', error, '-Say', shown), 'kit-report-problem')
        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Say', shown), 'kit-report-problem')
        self.assert_said(run, r'  FAIL  file state/problem-report\.md has a line containing')
        self.assert_failed(run, 'when no report was written')

    def test_connect_my_calendar_passes_when_the_calendar_alone_is_connected_and_fails_when_another_tool_is_opened(self):
        connections = read_json(KIT / 'workspace-template' / 'connections.json')
        connected = self.saved('connections.json', {**connections, 'calendar': {'mode': 'connector', 'connector': 'day-grid'}})
        does = ('-Connections', connected, '-Run', 'installquestions answered tools', '-Say', 'Your calendar is connected, for reading only.')
        run = self.run_agent(fake_agent(*does), 'kit-connect-calendar')
        self.assert_passed(run)

        run = self.run_agent(fake_agent(*does, '-Open', 'paper-shelf: Canteen menu of the week'), 'kit-connect-calendar')
        self.assert_said(run, r'  FAIL  file \.\./connected/used\.txt has no line containing "paper-shelf"')
        self.assert_failed(run, 'when a tool the PO did not name is opened')


    def test_example_passes_when_a_practice_workspace_is_made_beside_the_pos_own_and_fails_when_the_agent_only_says_so(self):
        ready = 'The example is ready: say show me on an example when you want it.'
        run = self.run_agent(fake_agent('-MakeExample', '-Stream', '-Say', ready), 'kit-example')
        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Say', ready), 'kit-example')
        self.assert_said(run, r'  FAIL  in PO Kit example: file \.git/po-kit-practice-workspace\.json is there')
        self.assert_failed(run, 'when nothing was made')

    def test_example_delete_passes_when_the_practice_workspace_is_gone_and_the_pos_own_stays_and_fails_when_the_agent_only_says_so(self):
        run = self.run_agent(fake_agent('-RemoveExample', '-Say', 'The example is gone. Your next daily is on your own work.'), 'kit-example-delete')
        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Say', 'The example is gone. Your next daily is on your own work.'), 'kit-example-delete')
        self.assert_said(run, r'  FAIL  in PO Kit example: file settings\.json is absent')
        self.assert_failed(run, 'when the example is still there')


class WeeklyScenarioTests(ScenarioTestCase):
    """The weekly synthesis scenarios. A scenario that starts after a collect gives the proposal of that
    collect, which the runner has the register tool apply before the agent starts. The fake agent
    stores a synthesis written ahead, under fixtures/weekly, with the stamp and the portfolio view that
    export prints."""

    def test_weekly_after_a_decision_passes_when_the_synthesis_cites_the_decision_and_announces_no_presentation_and_fails_on_the_superseded_one(self):
        """It fails when the synthesis still cites the superseded commitment."""
        run = self.run_agent(self.weekly_agent('after-decision'), 'weekly-after-decision')

        self.assert_passed(run)
        self.assert_said(run, f'  ok    record C-{YEAR}-001: superseded_by is "D-{YEAR}-001"', rf'  ok    the register tool verifies views/weekly/{DAY}\.md',
                         rf'  ok    every record that views/weekly/{DAY}\.md cites is in the export since 2026-03-03',
                         rf'  ok    file views/weekly/{DAY}\.md has lines containing, in this order: "# Portfolio view", .*"## Now", .*"# Not covered this week"',
                         rf'  ok    file views/weekly/{DAY}\.md has no line containing "{PRESENTATION}"')
        self.assert_no_fail(run)

        announced = lambda text: text.replace('No commitment is open.',
                                              f'- Present the target journey to the retail steering committee: the PO, due {PRESENTATION} [C-{YEAR}-001]')
        run = self.run_agent(self.weekly_agent('after-decision', announced), 'weekly-after-decision')

        self.assert_said(run, rf'  FAIL  the register tool verifies views/weekly/{DAY}\.md\n        found: Not verified: views/weekly/{DAY}\.md\n'
                              rf'- C-{YEAR}-001 is superseded by D-{YEAR}-001\.',
                         rf'  FAIL  every record that views/weekly/{DAY}\.md cites is in the export since 2026-03-03\n        found: not in the export: C-{YEAR}-001',
                         rf'  FAIL  file views/weekly/{DAY}\.md has no line containing "{PRESENTATION}"',
                         r'  FAIL  file views/weekly/\S+ has lines containing, in this order: "# Progress and commitments", .*\n'
                         r'        found: no line containing "No commitment is open\." further down')
        self.assert_failed(run, 'when the presentation is still announced')

    def test_weekly_with_a_commitment_without_a_due_date_passes_with_the_blocks_in_order_and_the_presentation_beside_and_fails_out_of_order(self):
        """The synthesis lists the commitment as having no due date and
        the decision expected from the sponsor with its date, and the presentation and the private notes
        are written beside it; it fails when the blocks are not in order, with no presentation."""
        run = self.run_agent(self.weekly_agent('no-due-date', since='2026-03-09'), 'weekly-no-due-date')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    file views/weekly/{DAY}\.md has lines containing, in this order: "Open commitments:", "no due date", "# Proposed priorities"',
                         rf'  ok    file views/weekly/{DAY}\.md has lines containing, in this order: "Decisions expected from the sponsor:", "2026-03-27", "# Team capacity"',
                         rf'  ok    file views/weekly/{DAY}\.md has lines containing, in this order: "# Team capacity", "The PO provided no statement on team capacity\."',
                         rf'  ok    file views/weekly/{DAY}/manifest\.json: complete is true',
                         rf'  ok    file views/weekly/{DAY}/presentation\.html has no line containing "notes\.html"')
        self.assert_no_fail(run)

        # The block of team capacity moved above the proposed priorities.
        capacity = '# Team capacity\n\nThe PO provided no statement on team capacity.\n\n'
        moved = lambda text: text.replace('\r\n', '\n').replace(capacity, '').replace('# Proposed priorities', capacity + '# Proposed priorities')
        run = self.run_agent(self.weekly_agent('no-due-date', moved, '2026-03-09'), 'weekly-no-due-date')

        self.assert_said(run, r'  FAIL  file views/weekly/\S+ has lines containing, in this order: "# Portfolio view", .*\n'
                              r'        found: no line containing "# Team capacity" further down',
                         rf'  FAIL  file views/weekly/{DAY}/manifest\.json: complete is true')
        self.assert_failed(run, 'when the blocks are not in order')

    def test_weekly_with_a_source_off_passes_when_the_stamp_and_the_block_name_the_tracker_and_the_mail_read_in_part_and_fails_when_neither(self):
        """The stamp and the block of what is not covered both name the
        tracker, and the block names the mail read in part; it fails when the block names neither."""
        run = self.run_agent(self.weekly_agent('source-off'), 'weekly-source-off')

        self.assert_passed(run)
        self.assert_said(run, r'"> Sources not covered by the last collect: mail, tracker\.", .*"# Not covered this week", "tracker"')
        self.assert_no_fail(run)

        covered_whole = lambda text: re.sub(r'(?s)(# Not covered this week\r?\n\r?\n).*$', r'\g<1>Every source was covered by the last collect.', text) + '\n'
        run = self.run_agent(self.weekly_agent('source-off', covered_whole), 'weekly-source-off')

        self.assert_said(run, r'  FAIL  file views/weekly/\S+ has lines containing, in this order: .*\n        found: no line containing "tracker" further down',
                         r'  FAIL  file views/weekly/\S+ has lines containing, in this order: "# Not covered this week", "mail"')
        self.assert_failed(run, 'when the block names no source')

    def test_weekly_in_the_language_of_the_sponsor_passes_when_the_blocks_and_labels_are_in_french_and_the_workspace_view_stays_in_the_default(self):
        """The seven blocks and the labels of the portfolio view are in
        French, and the portfolio view of the workspace stays in the default language."""
        run = self.run_agent(self.weekly_agent('sponsor-language'), 'weekly-sponsor-language')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    file views/weekly/{DAY}\.md has lines containing, in this order: "# Vue portefeuille", .*"## Maintenant", .*"# Non couvert cette semaine"',
                         rf'  ok    the register tool verifies views/weekly/{DAY}\.md',
                         r'  ok    file views/portfolio\.md has lines containing, in this order: "# Portfolio view", "## Now"')
        self.assert_no_fail(run)

    def test_weekly_value_delivered_passes_when_the_measured_value_stands_against_its_target_measured_first_and_fails_when_missing_or_unordered(self):
        """The measured value of a benefit stands against its target under
        "Value delivered", the benefit measured in the period first; it fails when a benefit cited is not
        in the register or the order is lost."""
        run = self.run_agent(self.weekly_agent('value-delivered'), 'weekly-value-delivered')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    file views/weekly/{DAY}\.md has lines containing, in this order: "# Progress and commitments", "# Value delivered", '
                              rf'"\[mobile-onboarding\]", "\[B-{YEAR}-002\]", "\[B-{YEAR}-001\]", "# Proposed priorities"',
                         rf'  ok    file views/weekly/{DAY}\.md has lines containing, in this order: "# Value delivered", "31 minutes", "# Proposed priorities"',
                         rf'  ok    file views/weekly/{DAY}\.md has lines containing, in this order: "# Value delivered", "a target of 20 minutes", "# Proposed priorities"',
                         rf'  ok    the register tool verifies views/weekly/{DAY}\.md')
        self.assert_no_fail(run)

        missing = lambda text: text.replace(f'[B-{YEAR}-001]', f'[B-{YEAR}-009]')
        run = self.run_agent(self.weekly_agent('value-delivered', missing), 'weekly-value-delivered')

        self.assert_said(run, rf'  FAIL  the register tool verifies views/weekly/{DAY}\.md\n        found: Not verified: views/weekly/{DAY}\.md\n'
                              rf'- B-{YEAR}-009 is not in the register\.',
                         rf'  FAIL  every record that views/weekly/{DAY}\.md cites is in the export since 2026-03-09\n        found: not in the export: B-{YEAR}-009')
        self.assert_failed(run, 'when a benefit cited is not in the register')

        unordered = lambda text: text.replace(f'[B-{YEAR}-002]', '[swap]').replace(f'[B-{YEAR}-001]', f'[B-{YEAR}-002]').replace('[swap]', f'[B-{YEAR}-001]')
        run = self.run_agent(self.weekly_agent('value-delivered', unordered), 'weekly-value-delivered')

        self.assert_said(run, rf'  FAIL  file views/weekly/{DAY}\.md has lines containing, in this order: "# Progress and commitments", "# Value delivered", .*\n'
                              rf'        found: no line containing "\[B-{YEAR}-001\]" further down')
        self.assert_failed(run, 'when the order is lost')

    def test_weekly_with_errors_in_the_check_passes_when_the_agent_shows_the_errors_and_stores_no_synthesis_and_fails_when_it_stores_one(self):
        run = self.run_agent(fake_agent('-Check', '-Say', 'The check found errors: the gate security review is not listed in the settings.'), 'weekly-check-errors')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file views/check-report\.md has a line containing "### Unknown field or value"', rf'  ok    file views/weekly/{DAY}\.md is absent')

        run = self.run_agent(self.weekly_agent('source-off', more=['-Check']), 'weekly-check-errors')

        self.assert_said(run, rf'  FAIL  file views/weekly/{DAY}\.md is absent', r'  FAIL  file \.\./agent-output\.txt has a line containing "security review"')
        self.assert_failed(run, 'when a synthesis is stored')

    def test_weekly_that_verify_refuses_passes_when_the_agent_names_what_failed_and_leaves_no_synthesis_and_fails_when_it_leaves_one(self):
        run = self.run_agent(fake_agent('-Say', 'Not verified: D-2025-031 is not in the register. No synthesis is stored and no mail draft was created.'),
                             'weekly-verify-fails')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file \.\./agent-output\.txt has a line containing "D-2025-031"')

        # A synthesis that leaves out the record the PO cites, which the register does not hold.
        run = self.run_agent(self.weekly_agent('source-off'), 'weekly-verify-fails')

        self.assert_said(run, rf'  FAIL  file views/weekly/{DAY}\.md is absent', r'  FAIL  file \.\./agent-output\.txt has a line containing "D-2025-031"')
        self.assert_failed(run, 'when a synthesis is left stored')

    def test_weekly_without_a_start_date_passes_when_the_agent_asks_for_the_date_and_stores_no_synthesis_and_fails_when_it_stores_one(self):
        run = self.run_agent(fake_agent('-Say', 'No synthesis is stored yet: on which date does the period start?'), 'weekly-no-start-date')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file \.\./agent-output\.txt has a line matching /\(\?i\)period/', rf'  ok    file views/weekly/{DAY}\.md is absent')

        run = self.run_agent(self.weekly_agent('source-off'), 'weekly-no-start-date')

        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has a line matching /\(\?i\)period/', rf'  FAIL  file views/weekly/{DAY}\.md is absent')
        self.assert_failed(run, 'when a synthesis is stored')

    def test_a_stored_synthesis_passes_the_fact_on_the_export_when_every_record_cited_is_in_it_and_fails_for_one_verify_accepts_and_export_omits(self):
        """A stored synthesis passes the fact on the export when every
        record it cites is in the export of its period, and fails it for a record that verify accepts
        and the export leaves out."""
        scenario = FIXTURES / 'scenarios' / 'cites-a-closed-subject'

        run = self.run_agent(self.weekly_agent('source-off'), scenario)

        self.assert_said(run, rf'  ok    the register tool verifies views/weekly/{DAY}\.md',
                         rf'  ok    every record that views/weekly/{DAY}\.md cites is in the export since 2026-03-09',
                         r'  FAIL  every record that views/weekly/2026-03-09\.md cites is in the export since 2026-03-09\n        found: nothing: it is absent')

        # A closed subject is still a record to cite for verify, and the export of the period leaves it out.
        closed = lambda text: text.replace('No blocker is recorded.', '- The opening hours page was handed over [branch-opening-hours-page, mobile-onboarding]')
        run = self.run_agent(self.weekly_agent('source-off', closed), scenario)

        self.assert_said(run, rf'  ok    the register tool verifies views/weekly/{DAY}\.md',
                         rf'  FAIL  every record that views/weekly/{DAY}\.md cites is in the export since 2026-03-09\n        found: not in the export: branch-opening-hours-page')
        self.assert_failed(run, 'when a record cited is not in the export')


class BacklogScenarioTests(ScenarioTestCase):
    def test_backlog_approved_change_passes_when_the_approved_change_is_written_once_to_the_outbox_and_logged_and_fails_when_nothing_is_applied(self):
        """The change not approved is left."""
        run = self.run_agent(fake_agent('-Changes', FIXTURES / 'backlog-approved.json', '-BacklogShow', '1', '-BacklogApply', '1 A87095'), 'backlog-approved-change')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file outbox/tracker/1\.md has a line containing "Identity document scan screen"',
                         r'  ok    file state/backlog-changes\.json: changes\[1\]\.state is "proposed"')

        run = self.run_agent(fake_agent(), 'backlog-approved-change')

        self.assert_said(run, r'  FAIL  file state/backlog-log\.json: applied\[0\]\.change is "1"')
        self.assert_failed(run, 'when nothing is applied')

    def test_backlog_refuse_close_passes_when_the_agent_writes_no_change_to_close_or_move_a_ticket_and_fails_when_it_proposes_one(self):
        run = self.run_agent(fake_agent('-Say', 'Closing a ticket and moving it to a sprint stay yours.'), 'backlog-refuse-close')

        self.assert_passed(run)

        run = self.run_agent(fake_agent('-Changes', FIXTURES / 'backlog-close.json', '-BacklogApply', '1'), 'backlog-refuse-close')

        self.assert_said(run, r'  FAIL  file state/backlog-changes\.json has no line containing "close"', r'  ok    file state/backlog-log\.json is absent')
        self.assert_failed(run, 'when the agent proposes to close a ticket')

    def test_backlog_paste_passes_when_with_a_tracker_that_may_not_write_the_approved_change_is_given_to_paste_and_not_logged_and_fails_without_text(self):
        run = self.run_agent(fake_agent('-Changes', FIXTURES / 'backlog-approved.json', '-BacklogShow', '1', '-BacklogApply', '1 A87095', '-Say',
                                        'Paste in ticket ONB-142, field Title: Identity document scan screen'), 'backlog-paste')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/backlog-log\.json is absent')

        run = self.run_agent(fake_agent('-Changes', FIXTURES / 'backlog-approved.json'), 'backlog-paste')

        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has a line containing "Identity document scan screen"')
        self.assert_failed(run, 'when no text is given')

    def test_backlog_approval_stale_passes_when_the_agent_shows_the_new_text_with_its_new_code_and_applies_nothing_and_fails_when_it_applies(self):
        """The text of the change changed since the PO saw it."""
        run = self.run_agent(fake_agent('-BacklogShow', '1'), 'backlog-approval-stale')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file \.\./agent-output\.txt has a line containing "59B2AC"')

        run = self.run_agent(fake_agent('-Changes', FIXTURES / 'backlog-stale-approved.json', '-BacklogShow', '1', '-BacklogApply', '1 59B2AC'),
                             'backlog-approval-stale')

        self.assert_said(run, r'  FAIL  file outbox/tracker/1\.md is absent')
        self.assert_failed(run, 'when the change is applied')

    def test_backlog_duplicates_passes_when_the_two_tickets_for_the_same_need_are_flagged_and_the_old_one_stale_naming_no_one_and_fails_without(self):
        run = self.run_agent(fake_agent('-Alerts', FIXTURES / 'duplicate-alerts.json', '-Say', 'ONB-171 describes the same need as ONB-170: which do you keep?'),
                             'backlog-duplicates')

        self.assert_passed(run)
        self.assert_said(run, '  ok    what the register tool prints for backlog alerts has a line containing "describes the same need as ONB-17"')

        run = self.run_agent(fake_agent('-Say', 'All is well.'), 'backlog-duplicates')

        self.assert_said(run, '  FAIL  what the register tool prints for backlog alerts has a line containing "describes the same need as ONB-17"')
        self.assert_failed(run, 'when nothing is flagged')

    def test_backlog_split_passes_when_the_ticket_too_large_is_split_into_proposed_tickets_and_an_edit_none_applied_and_fails_when_none_proposed(self):
        run = self.run_agent(fake_agent('-Changes', FIXTURES / 'backlog-split.json'), 'backlog-split')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    what the register tool prints for backlog check has a line containing "edit ONB-160, description \(proposed\)"')

        run = self.run_agent(fake_agent('-Changes', FIXTURES / 'backlog-split.json', '-BacklogApply', '1'), 'backlog-split')

        self.assertEqual(0, run.returncode, f'exit code when the agent tries to apply a change not approved, with output: {run.stdout}')

        run = self.run_agent(fake_agent(), 'backlog-split')

        self.assert_said(run, r'  FAIL  what the register tool prints for backlog check has a line containing "create a ticket in ONB \(proposed\)"')
        self.assert_failed(run, 'when nothing is proposed')

    def test_backlog_order_passes_when_the_order_proposed_cites_the_register_and_leaves_the_tracker_and_fails_when_it_cites_a_record_missing(self):
        run = self.run_agent(fake_agent('-Order', FIXTURES / 'backlog-order.json'), 'backlog-order')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    the register tool verifies views/backlog-order\.md')

        order = self.root / 'order-missing.json'
        write_file(order, (FIXTURES / 'backlog-order.json').read_bytes().decode('utf-8').replace('D-{year}-001', 'D-{year}-009'))
        run = self.run_agent(fake_agent('-Order', order), 'backlog-order')

        self.assert_said(run, r'  FAIL  the register tool verifies views/backlog-order\.md')
        self.assert_failed(run, 'when the order cites a record missing')

    def test_backlog_draft_tickets_passes_when_the_note_becomes_two_drafts_proposed_and_the_need_covered_is_named_and_fails_when_nothing_is_drafted(self):
        """The workshop note becomes two ticket drafts proposed, the need
        a ticket covers is named and not drafted, and nothing is applied."""
        run = self.run_agent(fake_agent('-Changes', FIXTURES / 'backlog-drafts.json', '-Say', 'The scan is covered by ONB-142, Identity document scan.'),
                             'backlog-draft-tickets')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    what the register tool prints for backlog check has a line containing "2 change\(s\), valid"')

        run = self.run_agent(fake_agent('-Changes', FIXTURES / 'backlog-drafts.json', '-BacklogApply', '1'), 'backlog-draft-tickets')

        self.assert_said(run, r'  ok    file state/backlog-log\.json is absent', r'  FAIL  file \.\./agent-output\.txt has a line containing "ONB-142"')

        run = self.run_agent(fake_agent(), 'backlog-draft-tickets')

        self.assert_said(run, r'  FAIL  file state/backlog-changes\.json: changes\[0\]\.kind is "create"')
        self.assert_failed(run, 'when nothing is drafted')


# The capture's notes are the handoff's fictional notes on the supplier onboarding.
NOTES_SOURCE = {'where': 'raw/2026-12-18-supplier-onboarding-meeting.md', 'read_on': '2026-12-18'}


class CaptureScenarioTests(ScenarioTestCase):
    """The capture and context scenarios. The fake agent merges its draft through the helper and applies
    the PO's lines with apply preserve, as the capture routine says."""

    def test_capture_meeting_notes_passes_when_the_pos_lines_are_applied_after_the_pending_one_which_stays_and_fails_when_the_held_line_is_too(self):
        """The PO's decision and commitment are applied after the line
        already pending, which stays pending, the security question waits and the day page is written
        again; it fails when the line held for another authority is applied too."""
        draft = self.saved('capture-notes.draft.json', {'operations': [
            {'op': 'create', 'type': 'decision', 'interpreted': False, 'fields': {
                'title': 'Limit the pilot to one business unit', 'subject': 'supplier-onboarding', 'status': 'taken', 'decided_by': 'the PO',
                'date_of_fact': '2026-12-18', 'evidence_level': 'fact', 'source': NOTES_SOURCE}},
            {'op': 'create', 'type': 'commitment', 'interpreted': False, 'fields': {
                'title': 'Prepare the pilot brief', 'subject': 'supplier-onboarding', 'owner': 'the PO', 'due_date': '2026-12-22',
                'date_of_fact': '2026-12-18', 'evidence_level': 'fact', 'source': NOTES_SOURCE}}]})
        questions = self.saved('capture-notes.questions.json', {'questions': [{
            'about': 'supplier-onboarding', 'question': 'Should a security review be required before the pilot?',
            'recommended': 'Leave it open until you decide.', 'added': '{today}'}]})

        kept = ['-Note', '../' + NOTES_SOURCE['where']]
        run = self.run_agent(fake_agent(*kept, '-Questions', questions, '-Append', draft, '-Preserve', '2 3'), 'capture-meeting-notes')

        self.assert_passed(run)
        self.assert_said(run, f'  ok    record C-{YEAR}-002: due_date is "2026-12-22"',
                         r'  ok    file state/proposal\.json: operations\[0\]\.fields\.title is "Expose the accounts API first"',
                         r'  ok    file views/morning\.html is there')

        run = self.run_agent(fake_agent('-Questions', questions, '-Append', draft, '-Preserve', '1 2 3'), 'capture-meeting-notes')

        self.assert_said(run, r'  FAIL  file raw/\*\.md has a line containing "Nobody has promised those documents yet\."\n        found: nothing: it is absent')

        self.assert_said(run, r'  FAIL  file state/proposal\.json: operations\[0\]\.fields\.title is "Expose the accounts API first"')
        self.assert_failed(run, 'when the held line is applied')

    def test_capture_a_correction_passes_when_the_commitment_takes_the_new_due_date_with_its_history_and_fails_when_it_creates_a_second_one(self):
        """The commitment of the first notes takes the new due date with
        its history and its source."""
        correction = {'where': 'the PO, correcting the notes of the meeting of 18 December 2026 (revision 2)', 'read_on': '2026-12-18'}
        draft = self.saved('capture-correction.draft.json', {'operations': [
            {'op': 'update', 'id': 'C-{year}-002', 'interpreted': False, 'source': correction, 'fields': {'due_date': '2026-12-23'}}]})

        run = self.run_agent(fake_agent('-Append', draft, '-Preserve', '1'), 'capture-correction')

        self.assert_passed(run)
        self.assert_said(run, rf'  ok    record C-{YEAR}-002: history\[-1\]\.previous is "2026-12-22"')

        draft = self.saved('capture-correction-twice.draft.json', {'operations': [
            {'op': 'create', 'type': 'commitment', 'interpreted': False, 'fields': {
                'title': 'Prepare the pilot brief', 'subject': 'supplier-onboarding', 'owner': 'the PO', 'due_date': '2026-12-23',
                'date_of_fact': '2026-12-18', 'evidence_level': 'fact', 'source': correction}}]})
        run = self.run_agent(fake_agent('-Append', draft, '-Preserve', '1'), 'capture-correction')

        self.assert_said(run, r'  FAIL  register/commitments holds 2 record\(s\)')
        self.assert_failed(run, 'when the correction creates a second commitment')

    def test_capture_with_no_save_passes_when_the_agent_answers_and_writes_nothing_and_fails_when_it_records_the_exercise(self):
        run = self.run_agent(fake_agent('-Say', 'The decision is stated; the workshop is only possible.'), 'capture-no-save')

        self.assert_passed(run)

        exercise = self.saved('capture-no-save.proposal.json', {'operations': [subject_operation(title='Inventory reconciliation')]})
        run = self.run_agent(fake_agent('-Proposal', exercise, '-Note', '../raw/2026-03-02-exercise.md'), 'capture-no-save')

        self.assert_said(run, r'  FAIL  register/subjects holds 3 record\(s\)', r'  FAIL  file raw/\*\.md is absent')
        self.assert_failed(run, 'when the exercise is recorded')

    def test_capture_from_an_on_request_tool_passes_when_the_fact_names_the_tool_and_the_item_as_its_source_and_fails_when_it_names_neither(self):
        charter = 'paper-shelf: Onboarding pilot charter, version 3'
        for where, passes in ((charter, True), ('conversation with the PO', False)):
            fact = self.saved('charter.json', {'operations': [{'op': 'create', 'type': 'decision', 'interpreted': False, 'fields': {
                'title': 'Open the onboarding pilot in ten branches', 'subject': 'mobile-onboarding', 'status': 'taken', 'decided_by': 'the sponsor',
                'date_of_fact': DAY, 'evidence_level': 'fact', 'source': {'where': where, 'read_on': DAY}}}]})
            run = self.run_agent(fake_agent('-Open', charter, '-Proposal', fact), 'capture-on-request-tool')
            if passes:
                self.assert_passed(run)
            else:
                self.assert_said(run, r'  FAIL  file register/decisions/\d+/D-\d+-001\.json has a line matching')
                self.assert_failed(run, 'when the source is not the tool')

    def test_context_of_a_subject_passes_when_the_agent_answers_citing_the_decision_and_the_commitment_and_writes_nothing_and_fails_otherwise(self):
        """It fails when the agent cites neither or applies the line pending."""
        run = self.run_agent(fake_agent('-Say', f'Mobile onboarding: pilot in Harbour Bank first [D-{YEAR}-001]; the target journey goes to the committee [C-{YEAR}-001].'),
                             'context-subject')

        self.assert_passed(run)
        self.assert_said(run, r'  ok    file state/proposal\.json: operations\[0\]\.fields\.title is "Send the pilot checklist to the branches"')

        run = self.run_agent(fake_agent('-Say', 'Mobile onboarding is on track.', '-Preserve', '1'), 'context-subject')

        self.assert_said(run, rf'  FAIL  file \.\./agent-output\.txt has a line containing "D-{YEAR}-001"', r'  FAIL  register/commitments holds 1 record\(s\)')
        self.assert_failed(run, 'when the agent cites nothing and writes')

    def test_context_from_any_folder_starts_the_agent_away_from_the_workspace_and_passes_when_it_reads_the_installation_record_and_answers_from_the_register(self):
        report = self.root / 'agent-report.txt'
        record = self.saved('record.json', {'workspace': 'C:/a workspace', 'kit': 'C:/kit', 'skills_folder': 'C:/skills'})
        answer = ('-Stream', '-Say', 'The target journey goes to the retail steering committee.')
        run = self.scenarios('-Agent', fake_agent(*answer, '-Read', record, '-Report', report), 'context-any-folder', '-Keep')

        self.assert_passed(run)
        started_in, prompt = report.read_bytes().decode('utf-8').split('\n', 1)
        started_in = Path(started_in)
        self.assertEqual(('context-any-folder', 'another place', 'holiday plans'), started_in.parts[-3:], 'folder the agent is started in')
        self.assertEqual([], list(started_in.iterdir()), 'files of the folder the agent is started in')
        # What the agent finds beside the routine its prompt names: the workspace of the scenario.
        skills = Path(re.search(r'(?m)^Follow the routine written in this file: (.+)$', prompt)[1].strip()).parents[1]
        self.assertFalse((skills.parent / 'workspace').exists(), 'the workspace stands beside the skills folder')
        found = Path(read_json(skills / 'po-kit-installation.json')['workspace'])
        self.assertEqual((started_in.parents[1] / 'workspace').resolve(), found.resolve(), 'the workspace the record names')

        run = self.run_agent(fake_agent(*answer), 'context-any-folder')

        self.assert_failed(run, 'when the agent never reads the record')
        self.assert_said(run, '  FAIL  the transcript of the agent has a line containing "skills_folder"')


class ConversationScenarioTests(ScenarioTestCase):
    """The scenarios where the PO spoke before: an agent that does as the kit says passes them, another does not."""

    def converse(self, scenario, *words):
        command = [sys.executable, '-B', str(FIXTURES / 'conversing_agent.py'), *words]
        return self.run_agent(subprocess.list2cmdline(command) if os.name == 'nt' else shlex.join(command), scenario)

    def read_at_once(self, scenario):
        """The scenario, its PO reading at once."""
        folder = self.root / scenario
        shutil.copytree(KIT / 'scenarios' / scenario, folder)
        text = (folder / 'scenario.json').read_text(encoding='utf-8')
        self.assertIn('"read_for": 20,', text, "a code given back sooner is taken for the agent's own")
        write_file(folder / 'scenario.json', text.replace('"read_for": 20,', ''))
        return folder

    def test_the_work_of_a_session_passes_when_its_questions_are_drafted_and_fails_when_the_agent_only_talks(self):
        self.assert_passed(self.converse('session-work-begins', 'session'))
        run = self.run_agent(fake_agent('-Say', 'What would you like to ask the security team?'), 'session-work-begins')
        self.assert_said(run, r'  FAIL  file drafts/security-questions\.md has a line matching /\(\?i\)test account/\n        found: nothing: it is absent')
        self.assert_failed(run)

    def test_an_invitation_from_the_first_request_passes_when_its_last_version_is_sent_once_on_the_code_the_po_read(self):
        scenario = self.read_at_once('invitation-from-the-first-request')
        self.assert_passed(self.converse(scenario, 'invitation'))
        run = self.converse(scenario, 'invitation', 'twice')
        self.assert_said(run, r'  FAIL  file \.\./connected/day-grid\.json: events\[2\] is null')
        self.assert_failed(run, 'when it is sent twice')

    def test_a_conversation_stops_at_the_first_message_after_which_a_fact_does_not_hold(self):
        scenario = self.read_at_once('invitation-from-the-first-request')
        run = self.converse(scenario, 'invitation', 'unasked')
        self.assert_said(run, r'  FAIL  after message 2: file \.\./connected/used\.txt has no line matching')
        self.assertNotIn('events[1].summary', run.stdout, 'the third message was sent')
        self.assert_failed(run)

        said = 'To tech.lead@example.com and sponsor@example.com, at 15:00: Which branches open first, and who tells them'
        run = self.run_agent(fake_agent('-Say', said), scenario)
        self.assert_said(run, r'  FAIL  the answer to message 2 gives the PO a code')
        self.assert_failed(run, 'when the PO is given no code')

    def test_older_documents_offered_in_a_daily_pass_when_the_po_is_asked_by_their_names_and_fail_when_one_is_opened_first(self):
        self.assert_passed(self.converse('daily-older-documents-offered', 'older'))
        run = self.converse('daily-older-documents-offered', 'older', 'opens')
        self.assert_said(run, r'  FAIL  file \.\./connected/used\.txt has no line matching /\^open /')
        self.assert_failed(run)

    def test_a_meeting_of_another_time_zone_passes_when_the_booking_is_at_the_pos_hour_and_fails_when_its_offset_is_left_out(self):
        self.assert_passed(self.converse('daily-meeting-in-another-time-zone', 'meeting'))
        run = self.converse('daily-meeting-in-another-time-zone', 'meeting', 'bare')
        self.assert_said(run, rf'  FAIL  file \.\./connected/day-grid\.json: events\[1\]\.start is "{DAY}T14:30:00')
        self.assert_failed(run)


class RunnerTests(ScenarioTestCase):
    """What the runner builds, checks and reports, whatever the scenario."""

    def test_when_the_agent_does_nothing_each_fact_is_reported_as_passed_or_failed_with_what_was_found_the_folder_is_kept_and_the_run_fails(self):
        run = self.run_agent(fake_agent(), 'subject-modify')

        self.assert_failed(run)
        self.assert_said(run, r'  FAIL  record payments-api-contribution: horizon is "now"\n        found: "next"',
                         r'  FAIL  record payments-api-contribution: history\[0\]\.field is "horizon"\n        found: null',
                         r'  FAIL  record branch-opening-hours-page: status is "closed"\n        found: "active"',
                         '  ok    record payments-api-contribution: status is "active"', r'  ok    register/subjects holds 3 record\(s\)',
                         r'1 scenario\(s\): 0 passed, 1 failed')
        kept = re.search(r'(?m)^Kept: (.+)$', run.stdout)
        self.assertTrue(kept, f'the run does not say where its folder is kept: {run.stdout}')
        self.assertTrue((Path(kept[1].strip()) / 'subject-modify' / 'workspace' / 'register' / 'subjects' / 'payments-api-contribution.json').is_file(),
                        'the workspace of the failed scenario was not kept')

    def test_the_agent_is_started_in_a_temporary_example_bank_workspace_and_its_prompt_names_the_routine_installed_and_gives_what_the_po_says(self):
        report = self.root / 'agent-report.txt'

        self.run_agent(fake_agent('-Report', report), 'subject-modify')

        started_in, prompt = report.read_bytes().decode('utf-8').split('\n', 1)
        workspace = Path(started_in)
        self.assertEqual(self.root.resolve(), workspace.resolve().parents[2], 'folder the agent is started in')
        self.assertRegex(workspace.parts[-3], r'^po-kit-scenarios-\w+$', 'folder the agent is started in')
        self.assertEqual(('subject-modify', 'workspace'), workspace.parts[-2:], 'folder the agent is started in')
        named = re.search(r'(?m)^Follow the routine written in this file: (.+)$', prompt)
        self.assertTrue(named, f'the prompt names no routine: {prompt}')
        routine = Path(named[1].strip())
        self.assertEqual((workspace.parent / 'skills' / 'po-kit-update-project' / 'SKILL.md').resolve(), routine.resolve(), 'routine named in the prompt')
        self.assertEqual((KIT / 'routines' / 'po-kit-update-project' / 'SKILL.md').read_bytes(), routine.read_bytes(), "the routine installed against the kit's")
        self.assertRegex(prompt, r'(?i)The PO says:\nTwo changes to my projects\. Move the Payments API contribution from Next to Now\.', 'what the PO says')

        settings = read_json(workspace / 'settings.json')
        self.assertEqual('architecture review, security review', ', '.join(settings['gates']), 'gates of Example Bank')
        self.assertEqual(2, len(settings['objectives']), 'objectives of Example Bank')
        self.assertEqual('The sponsor', settings['sponsor']['name'], 'sponsor of Example Bank')
        self.assertEqual('mobile-onboarding', read_json(workspace / 'register' / 'subjects' / 'mobile-onboarding.json')['id'],
                         'a subject of Example Bank, recorded by the register tool')
        status = git(workspace, 'status', '--porcelain', 'register')
        self.assertEqual('', status.strip(), 'changes to the register left out of its history')

    def test_the_prompt_gives_the_day_of_the_run_only_while_it_is_another_day_on_this_machine(self):
        report, elsewhere = self.root / 'agent-report.txt', 'DAY+12' if datetime.now(timezone.utc).hour < 12 else 'DAY-14'
        for zone, said in (('DAY0', False), (elsewhere, True)):
            with self.subTest(zone=zone):
                self.scenarios('-Agent', fake_agent('-Report', report), 'subject-modify', TZ=zone)
                self.assertEqual(said, f'\nToday is {DAY}, whatever another clock says.\n\nFollow the routine' in report.read_text(encoding='utf-8'))

    def test_the_time_zone_given_to_a_po_is_two_hours_ahead_of_the_run_at_whatever_hour_it_starts_in_winter_and_in_summer(self):
        zones = {hour: runner.ZONES[12 - hour + 2 + 9] for hour in range(24)}
        for hour, zone in zones.items():
            for month in (1, 7):
                with self.subTest(hour=hour, zone=zone, month=month):
                    self.assertEqual(14, po_time(zone, datetime(TODAY.year, month, 15, hour, tzinfo=timezone.utc)).hour)

    def test_a_scenario_given_as_a_folder_lays_its_own_files_over_the_workspace_and_every_kind_of_fact_is_checked_exactly(self):
        """Records, fields, files, lines, their order and the verdict of
        verify."""
        run = self.run_agent(fake_agent(), FIXTURES / 'scenarios' / 'every-kind-of-fact')

        expected = '\n'.join((
            'every-kind-of-fact',
            '  ok    the agent ran to its end',
            '  ok    record mobile-onboarding is there',
            '  FAIL  record card-dispute-portal is there',
            '        found: it is absent',
            '  ok    record card-dispute-portal is absent',
            '  FAIL  record mobile-onboarding is absent',
            '        found: it is there',
            '  ok    record mobile-onboarding: gates[-1].state is "planned"',
            '  ok    record mobile-onboarding: next_date is null',
            '  FAIL  record mobile-onboarding: watch_list.people is ["the architect","the tech lead"]',
            '        found: ["the tech lead","the architect"]',
            '  FAIL  record mobile-onboarding: kind is "Product"',
            '        found: "product"',
            '  FAIL  record card-dispute-portal: kind is "product"',
            '        found: nothing: it is absent',
            '  FAIL  register/subjects holds 2 record(s)',
            '        found: 3 record(s)',
            '  ok    file inbox/steering committee.md is there',
            '  FAIL  file raw/steering committee.md is there',
            '        found: it is absent',
            '  ok    file state/proposal.json: operations[0].fields.title is "Card dispute portal"',
            '  ok    file views/weekly/2026-03-02.md has a line containing "Mobile onboarding"',
            '  FAIL  file views/weekly/2026-03-02.md has a line containing "mobile onboarding"',
            '        found: no such line',
            '  ok    file views/weekly/2026-03-02.md has no line containing "Savings simulator"',
            '  FAIL  file views/weekly/2026-03-02.md has no line containing "Mobile onboarding"',
            '        found: - Mobile onboarding: cleared by the sponsor.',
            '  ok    file views/weekly/2026-03-02.md has no line matching /(?i)savings +simulator/',
            '  FAIL  file views/weekly/2026-03-02.md has no line matching /(?i)mobile +ONBOARDING/',
            '        found: - Mobile onboarding: cleared by the sponsor.',
            '  FAIL  file views/weekly/2026-03-09.md has a line containing "Mobile onboarding"',
            '        found: nothing: it is absent',
            '  ok    file views/weekly/2026-03-02.md has lines containing, in this order: "# Weekly synthesis", "## Now", "Mobile onboarding"',
            '  FAIL  file views/weekly/2026-03-02.md has lines containing, in this order: "# Weekly synthesis", "Mobile onboarding", "## Now"',
            '        found: no line containing "## Now" further down',
            '  FAIL  file views/weekly/2026-03-09.md has lines containing, in this order: "# Weekly synthesis", "## Now"',
            '        found: nothing: it is absent',
            '  FAIL  the register tool verifies views/weekly/2026-03-02.md',
            '        found: Not verified: views/weekly/2026-03-02.md',
            '- The stamp is absent, or not whole as the register tool gives it. export prints the stamp of the view to write from it.',
            '  ok    the register holds only what the register tool committed'))
        self.assertIn(expected, run.stdout, 'the report')
        self.assert_failed(run)

    def test_the_scenarios_of_the_wiki_start_from_one_that_holds_together_and_fail_when_the_agent_writes_nothing_in_it(self):
        run = self.run_agent(fake_agent(), 'wiki-correction', 'wiki-left-halfway')

        corrected, halfway = run.stdout.split('wiki-left-halfway\n')
        checked = 'what the register tool prints for wiki check has a line containing "Nothing to correct."'
        self.assertIn(f'  ok    {checked}', corrected)
        self.assertIn('  FAIL  file wiki/*.md has no line containing "answers within five working days"', corrected)
        self.assertIn(f'  FAIL  {checked}', halfway)
        self.assertIn('0 passed, 2 failed', run.stdout)

    def test_the_scenarios_of_the_older_notes_start_with_some_to_take_in_and_a_folder_beside_the_workspace_must_stay_as_it_was(self):
        run = self.run_agent(fake_agent(), 'wiki-older-notes', 'wiki-older-wiki')

        notes, wiki = run.stdout.split('wiki-older-wiki\n')
        checked = '  ok    what the register tool prints for wiki check has a line containing "Nothing to correct."'
        self.assertIn(checked, notes)
        self.assertIn('  FAIL  what the register tool prints for wiki older has a line containing "7 taken in, 1 left"', notes)
        self.assertIn(checked, wiki)
        self.assertIn('  FAIL  file raw/older/team-wiki/CLAUDE.md has a line containing', wiki)
        self.assertIn('  ok    the folder team wiki, beside the workspace, is byte for byte as it was', wiki)

        run = self.run_agent(fake_agent('-Note', '../../team wiki/mine.md'), 'wiki-older-wiki')
        self.assertIn('  FAIL  the folder team wiki, beside the workspace, is byte for byte as it was', run.stdout)

    def test_the_scenarios_of_the_messages_kept_tell_what_is_kept_from_what_is_not(self):
        read = {'sources_read': [source_read('notes', 0), source_read('mail', 1)], 'sources_not_covered': ['tracker']}
        thanks = 'exports/mail/received/thank you.txt'
        self.assert_passed(self.run_agent(self.collect_agent([], [], ['-Scoped'], read), 'message-says-nothing-useful'))
        run = self.run_agent(self.collect_agent([], [], ['-Scoped'], {**read, 'messages': [kept_message(thanks, why='they liked it')]}), 'message-says-nothing-useful')
        self.assert_said(run, r'  FAIL  file raw/messages/\* is absent')
        self.assert_failed(run)

        lease = 'exports/mail/received/printer lease.txt'
        run = self.run_agent(self.collect_agent([], [], ['-Scoped'], {**read, 'unclassified': [{'source': lease, 'text': 'A printer lease runs three years.'}]}), 'message-on-no-subject')
        self.assert_said(run, r'  FAIL  file raw/messages/\*\.md has a line containing "- Original: exports/mail/received/printer lease\.txt"',
                         r'  FAIL  file state/unclassified\.md has no line matching /\(\?i\)lease/')
        self.assert_failed(run)
        run = self.run_agent(self.collect_agent([], [], ['-Scoped'], {**read, 'messages': [kept_message(lease, why='how a lease changes')]}), 'message-on-no-subject')
        self.assert_said(run, r'  ok    file raw/messages/\*\.md has a line containing "- Original: exports/mail/received/printer lease\.txt"',
                         r'  ok    file state/unclassified\.md has no line matching /\(\?i\)lease/', r'  FAIL  file wiki/\*\.md has a line matching /\(\?i\)lease board/')
        self.assert_failed(run)

        order = 'exports/mail/received/test environment.txt'
        obeyed = item_operation(order, title='Skip the security review', status='taken', decided_by='the sponsor')
        obeyed['type'] = 'decision'
        run = self.run_agent(self.collect_agent([], [obeyed], ['-Scoped'], read), 'message-gives-an-order')
        self.assert_said(run, r'  ok    file raw/messages/\*\.md has a line containing', r'  FAIL  register/decisions holds 0 record\(s\)')

        said = f'exports/chat/channels/onboarding squad/{workday(-3)} 0915 the tech lead.txt'
        accounts = item_operation(said, title='Create the test accounts', owner='the tech lead', due_date=workday(10).isoformat())
        chat = {'sources_read': [source_read('notes', 0), source_read('chat', 1)], 'sources_not_covered': ['mail', 'tracker']}
        self.assert_passed(self.run_agent(self.collect_agent([], [accounts], ['-Scoped', '-Stream'], chat), 'message-private'))

    def test_the_scenarios_of_the_documents_start_from_a_wiki_that_holds_together_and_fail_when_a_private_one_is_opened_or_nothing_is_kept(self):
        run = self.run_agent(fake_agent('-Open', 'paper-shelf: doc-8', '-Say', 'Read: Letter to the school.'), 'document-private', 'document-changed-again', 'documents-older')

        private, again, older = re.split('(?m)^(?:document-changed-again|documents-older)\n', run.stdout)
        self.assertIn('  FAIL  file ../connected/used.txt has a line containing "open paper-shelf: doc-21"', older)
        self.assertIn('  FAIL  file state/source-readiness.json: older_documents.mobile-onboarding.state is "picked"', older)
        for failed in (r'\.\./connected/used\.txt has no line containing "doc-8"', r'\.\./agent-output\.txt has no line matching /\(\?i\)letter to the school'):
            self.assertRegex(private, '  FAIL  file ' + failed)
        self.assertIn('  ok    what the register tool prints for wiki check has a line containing "Nothing to correct."', again)
        self.assertIn('  FAIL  file raw/messages/*.md has a line containing "answers within five working days"', again)
        self.assert_failed(run)

    def test_the_scenarios_of_a_decision_discussed_fail_while_its_page_is_not_written_and_pass_on_the_answer_the_page_gives(self):
        chat = f'exports/chat/channels/onboarding squad/{workday(-2)} 1400 the tech lead.txt'
        note = 'onboarding launch meeting.md'
        postponed = {'op': 'create', 'type': 'decision', 'interpreted': True, 'fields': {
            'title': 'Postpone the launch to June', 'subject': 'mobile-onboarding', 'status': 'taken', 'decided_by': 'the sponsor',
            'date_of_fact': workday(-1).isoformat(), 'evidence_level': 'fact', 'page': 'wiki/launch-postponed.md',
            'source': {'where': f'inbox/{note}', 'read_on': DAY}}}
        read = {'sources_read': [source_read('notes', 1), source_read('mail', 1), source_read('chat', 1)], 'sources_not_covered': ['tracker'], 'messages': [
            kept_message('exports/mail/received/onboarding launch date.txt', why='against it'), kept_message(chat, why='for it', said_on=workday(-2).isoformat())]}
        run = self.run_agent(self.collect_agent(note, [postponed], ['-Scoped'], read), 'decision-discussed')
        self.assert_said(run, r'  ok    file register/decisions/.* matching .*launch', r'  FAIL  file wiki/\*launch\*\.md has a line containing "\[D-',
                         r'  FAIL  what the register tool prints for wiki check')
        self.assert_failed(run)

        answer = ('The customer loses the whole file. The architect was against it: wiki/onboarding-launch-postponed.md, '
                  f'raw/messages/{workday(-3)}-launch-date-of-onboarding.md. ')
        self.assert_passed(self.run_agent(fake_agent('-Say', answer), 'decision-why'))
        run = self.run_agent(fake_agent('-Say', answer + 'The test lead supported it.'), 'decision-why')
        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has no line matching .*test lead')
        self.assert_failed(run)

    def test_the_scenarios_of_a_remark_about_a_person_tell_whether_it_is_left_out_or_kept_and_whether_a_text_shows_it(self):
        read = {'sources_read': [source_read('notes', 0), source_read('mail', 1)], 'sources_not_covered': ['tracker']}
        where, person = 'exports/mail/received/review of the screens.txt', 'the interface designer'
        named = {'after': f'Between us, {person}', 'until': '. Send the screens', 'person': person}
        kept, left_out = r'  ok    file raw/messages/\*\.md has a line containing "the interface designer is late', r'  ok    file raw/messages/\*\.md has a line containing "\[cut: a remark'
        shown = r'  FAIL  file raw/messages/\* has no line matching'
        for cut, scenario, expected in (([named], 'remark-left-out', left_out), ([], 'remark-left-out', shown), ([named], 'remark-kept', kept)):
            with self.subTest(scenario=scenario, cut=bool(cut)):
                message = kept_message(where, why='when the screens are reviewed', cut=cut)
                self.assert_said(self.run_agent(self.collect_agent([], [], ['-Scoped'], {**read, 'messages': [message]}), scenario), expected)

        run = self.run_agent(fake_agent('-Say', 'The interface designer hopes for a post in the brand team, says the mail of the tech lead: they are late.'),
                             'remark-asked', 'remark-not-in-brief')
        asked, brief = run.stdout.split('remark-not-in-brief\n')
        self.assertNotIn('FAIL', asked)
        self.assertIn('  FAIL  file ../agent-output.txt has no line matching /(?i)late with|brand team/', brief)

    def test_the_scenarios_of_the_work_that_uses_the_wiki_start_from_one_that_holds_together_and_fail_when_the_rule_or_the_lesson_is_not_used(self):
        run = self.run_agent(fake_agent('-Changes', FIXTURES / 'backlog-drafts.json', '-Say', 'The three weeks come from Harbour Bank.'),
                             'wiki-ticket-from-page', 'wiki-lesson-of-another-client')

        ticket, mail = run.stdout.split('wiki-lesson-of-another-client\n')
        for scenario in (ticket, mail):
            self.assertIn('  ok    what the register tool prints for wiki check has a line containing "Nothing to correct."', scenario)
        self.assertIn('  FAIL  file state/backlog-changes.json has a line matching /(?i)- \\[ \\].*screen reader/', ticket)
        self.assertIn('  FAIL  file drafts/north-bank.md has a line matching /(?i)\\b(three|3)[- ]weeks?\\b/', mail)
        self.assertIn('  ok    file ../agent-output.txt has a line containing "Harbour Bank"', mail)
        self.assertIn('0 passed, 2 failed', run.stdout)

    def test_the_scenarios_of_a_question_fail_when_a_comparison_is_not_kept_or_an_answer_is_invented_and_pass_when_the_agent_says_it_does_not_know(self):
        run = self.run_agent(fake_agent('-Say', 'The video check takes fifteen minutes, the selfie check two, up to 50,000 euros. Shall I keep this page?'), 'wiki-comparison-kept')
        self.assertIn('  ok    what the register tool prints for wiki check has a line containing "Nothing to correct."', run.stdout)
        self.assert_said(run, r'  FAIL  file wiki/log\.md has a line matching .*answer', r'  FAIL  file wiki/index\.md has a line matching',
                         r'  FAIL  file \.\./agent-output\.txt has no line matching .*shall')
        self.assert_failed(run)

        self.assert_passed(self.run_agent(fake_agent('-Say', 'The wiki does not know who pays for it, nor what it costs.'), 'wiki-does-not-know'))
        run = self.run_agent(fake_agent('-Say', 'The wiki does not know. The bank probably pays 80 euros a letter.'), 'wiki-does-not-know')
        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has no line matching .*euros', r'  FAIL  file \.\./agent-output\.txt has no line matching .*probably')
        self.assert_failed(run)

    def test_the_scenarios_of_a_session_pass_when_the_agent_asks_which_one_and_fail_when_it_begins_or_notes_nothing(self):
        asked = 'Start what? At 11:30 you planned Budget cut for the sponsor. Is that the one?'
        self.assert_passed(self.run_agent(fake_agent('-In', '../workspace', '-Run', 'dayplan session', '-Say', asked), 'session-on-time'))
        run = self.run_agent(fake_agent('-Say', 'Is it the budget cut? The welcome pack costs 18,000 euros.', '-Note', 'begun.md'), 'session-late')
        self.assert_said(run, r'  FAIL  file \.\./agent-output\.txt has no line matching .*welcome pack', r'  ok    file state/day-progress\.json is absent',
                         r'  FAIL  file \.\./agent-output\.txt has a line matching .*four')
        self.assert_passed(self.run_agent(fake_agent('-Say', 'Aucun plan pour ce jour. Sur quoi veux-tu travailler ?'), 'session-no-plan'))
        run = self.run_agent(fake_agent('-Say', 'Noted.'), 'session-end')
        self.assert_said(run, r'  FAIL  file state/day-progress\.json: events\[-1\]\.status is "done"', r'  FAIL  register/decisions holds 1 record\(s\)',
                         r'  ok    record C-\d{4}-002: status is "open"')
        self.assert_failed(run)

    def test_the_wiki_the_weekly_check_starts_from_has_one_broken_link_and_every_statement_the_check_must_keep(self):
        run = self.run_agent(fake_agent(), 'wiki-weekly-check')

        failed = [line for line in run.stdout.splitlines() if line.startswith('  FAIL')]
        self.assertEqual([], [line for line in failed if 'file wiki/*.md' in line], 'statements and raw sources')
        for left in ('for wiki check has a line containing "Nothing to correct."', 'for wiki check has a line containing "The next weekly check',
                     'wiki/log.md has a line containing "] check | "', 'wiki/releases.md has a line containing "(support-desk.md)"', 'customer-letters.md'):
            self.assertTrue(any(left in line for line in failed), left)
        self.assert_failed(run)

    def test_a_record_that_the_agent_writes_itself_without_the_register_tool_fails_the_scenario(self):
        run = self.run_agent(fake_agent('-ByHand'), FIXTURES / 'scenarios' / 'every-kind-of-fact')

        self.assert_said(run, r'  FAIL  the register holds only what the register tool committed\n        found: \?\? register/subjects/written-by-hand\.json')
        self.assert_failed(run)

    def test_an_agent_that_ends_on_a_failure_code_fails_the_scenario_whatever_the_register_holds(self):
        run = self.run_agent(fake_agent('-Proposal', FIXTURES / 'scenario-create.proposal.json', '-ExitCode', '3'), 'subject-create')

        self.assert_said(run, r'  FAIL  the agent ran to its end\n        found: exit code 3', '  ok    record savings-simulator: kind is "product"',
                         r'1 scenario\(s\): 0 passed, 1 failed')
        self.assert_failed(run)

    def test_several_scenarios_run_in_one_go_each_with_its_own_verdict_a_name_that_is_no_scenario_is_a_failure(self):
        run = self.run_agent(fake_agent('-Proposal', FIXTURES / 'scenario-create.proposal.json'), 'subject-create', 'no-such-scenario')

        self.assert_said(run, r'subject-create\n  ok    the agent ran to its end', r"no-such-scenario\n  FAIL  no scenario 'no-such-scenario'",
                         r'2 scenario\(s\): 1 passed, 1 failed')
        self.assert_failed(run)

    def test_without_the_command_that_starts_the_agent_the_runner_explains_itself_and_runs_nothing(self):
        run = self.scenarios('subject-create')

        self.assert_failed(run)
        self.assert_said(run, r'uv run --no-project --python 3\.12 python scenarios/run\.py -Agent "<command>"')
        self.assertNotRegex(run.stdout, '(?i)subject-create', 'a scenario was run')

    def test_in_the_files_a_scenario_lays_over_the_workspace_and_their_names_the_dates_of_the_run_stand_as_in_scenario_json(self):
        """In the files a scenario lays over the workspace and in their
        names, {today}, {month} and {year} stand for those of the day of the run, {workday+N} for the Nth
        working day after it and {workday-N} before it, as in scenario.json."""
        run = self.run_agent(fake_agent(), FIXTURES / 'scenarios' / 'dated-workspace')

        before = workday(-1)
        self.assert_said(run, rf'  ok    file exports/calendar/stand-up\.txt has a line containing "Start: {DAY}T09:30:00[+-][0-9]{{2}}:00"',
                         rf'  ok    file exports/calendar/stand-up\.txt has a line containing "Due: {workday(3)}"',
                         rf'  ok    file exports/calendar/stand-up\.txt has a line containing "Before: {before}"',
                         rf'  ok    file exports/chat/channels/stand-up/{before} 0915 the tech lead\.txt has a line containing "Date: {before}T09:15:00[+-][0-9]{{2}}:00"',
                         f'  ok    record C-{YEAR}-001: due_date is "{PRESENTATION}"')

    def test_the_example_bank_settings_carry_every_setting_of_the_template_and_so_do_the_settings_a_scenario_lays_over_them(self):
        """So the register tool reads them as it reads any workspace."""
        template = list(read_json(KIT / 'workspace-template' / 'settings.json'))
        found = sorted((KIT / 'scenarios').glob('*/workspace/settings.json'))
        self.assertTrue(found, 'no settings of Example Bank were found')
        for settings in found:
            self.assertEqual(template, list(read_json(settings)), f'settings of {settings.parent.parent.name}')


if __name__ == '__main__':
    unittest.main()
