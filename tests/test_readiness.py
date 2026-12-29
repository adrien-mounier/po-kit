"""Source readiness, through the register tool: one scope per entry of a watch list, read seven days back
when it is new and from its own cutoff after that; a proof for each search a connection makes;
suggestions that wait for the PO; questions deferred a week; the batch selection of a review."""
import json
import unittest

from helpers import (commit_all, edit_json, exported, git, new_workspace, po, read_check_report, read_json, read_page,
                     record_operation, set_collect_proposal, set_proposal, snapshot, subject_operation, subject_record, succeeded,
                     update_operation, write_file, write_json)

MAIL = {'mail': {'mode': 'folder', 'folder': 'exports/mail'}}
TRACKER = {'tracker': {'mode': 'folder', 'folder': 'exports/tracker'}}
# The question of the set-up on a subject under Now that follows nothing in the tracker.
TRACKER_GAP = 'ticket, queue or tracker project'


def commit(workspace, path, message):
    git(workspace, 'add', '-A', path)
    commit_all(workspace, message)


def readiness_workspace(test, watch=None, horizon='now', connections=MAIL):
    """A workspace of Example Bank with these connections on, and one subject whose watch list is
    watch, applied on 2026-03-10 at 09:00."""
    workspace = new_workspace(test)
    edit_json(workspace / 'connections.json', lambda content: content.update(connections))
    set_proposal(workspace, {'operations': [subject_operation(horizon=horizon, watch_list=watch or {'people': ['the tech lead']})]})
    succeeded(test, workspace, 'apply', '-Now', '2026-03-10T09:00:00+01:00')
    return workspace


def plan(test, workspace, now):
    run = succeeded(test, workspace, 'readiness', 'refresh', '-Now', now)
    return json.loads(run.stdout)


def scope(plan, value, source='mail'):
    return next((each for each in plan['scopes'] if each['value'] == value and each['source'] == source), None)


def ids(found):
    return ' '.join(each['id'] for each in found)


def gap_questions(plan):
    return [each for each in plan['questions'] if TRACKER_GAP in each['question']]


def select_scope(test, workspace, scope, found, now):
    """The batch select gives for these matches of one scope, as a routine runs it."""
    write_json(workspace / 'state' / 'mail-matches.json', [{**each, 'scope': scope['id']} for each in found])
    run = succeeded(test, workspace, 'select', scope['source'], 'state/mail-matches.json', scope['id'], '-Now', now)
    return json.loads(run.stdout)


def save_scope_read(test, workspace, scope_read, now):
    """The collect that read the batch, applied."""
    set_proposal(workspace, {'operations': [], 'collected_at': now, 'sources_read': [{'source': 'notes', 'cutoff': now, 'items': 0}], 'scope_reads': [scope_read]})
    succeeded(test, workspace, 'apply', '-Now', now)


def mail(id, when, name):
    return {'id': id, 'when': when, 'where': f'exports/mail/received/{name}'}


class ReadinessTests(unittest.TestCase):
    def test_an_entry_added_to_a_watch_list_is_read_seven_days_back_through_its_own_scope_then_from_its_own_cutoff_and_the_cutoff_of_the_source_never_moves_back(self):
        workspace = readiness_workspace(self)
        write_json(workspace / 'state' / 'last-collect.json', {'collected_at': '2026-03-11T18:00:00+01:00', 'not_covered': [], 'sources': {
            'mail': {'cutoff': '2026-03-11T18:00:00+01:00', 'items': 0, 'collected_at': '2026-03-11T18:00:00+01:00', 'cap_reached': False}}})
        commit(workspace, 'state', 'Mail read globally')
        set_proposal(workspace, {'operations': [update_operation('mobile-onboarding', watch_list={'people': ['the tech lead', 'the architect']})]})
        succeeded(self, workspace, 'apply', '-Now', '2026-03-12T09:00:00+01:00')

        architect = scope(plan(self, workspace, '2026-03-12T10:00:00+01:00'), 'the architect')
        self.assertEqual('ready', architect['status'], 'a folder of exports needs no proof')
        self.assertEqual('2026-03-05T09:00:00+01:00', architect['query_from'], 'seven days before the entry was applied, although mail was read up to the 11th')
        self.assertEqual({'from': '2026-03-04', 'to': '2026-03-13'}, architect['search_days'], 'whole days, today never the last one, which a search leaves out')
        batch = select_scope(self, workspace, architect, [mail('m-back', '2026-03-06T11:00:00+01:00', 'back.txt'),
                                                          mail('m-too-old', '2026-03-04T12:00:00+01:00', 'too old.txt')], '2026-03-12T10:00:00+01:00')
        self.assertEqual('m-back', ids(batch['selected']), 'the mail of the week before, and nothing older')
        save_scope_read(self, workspace, batch['scope_read'], '2026-03-12T10:00:00+01:00')

        architect = scope(plan(self, workspace, '2026-03-13T09:00:00+01:00'), 'the architect')
        self.assertEqual('2026-03-12T10:00:00+01:00', architect['query_from'], 'the next read starts at the cutoff of the scope')
        self.assertEqual('2026-03-11T18:00:00+01:00', read_json(workspace / 'state' / 'last-collect.json')['sources']['mail']['cutoff'], 'the cutoff of the source, unmoved')

    def test_a_source_folder_written_with_backslashes_is_read_by_the_collect_on_a_mac_as_on_windows(self):
        workspace = readiness_workspace(self, connections={'mail': {'mode': 'folder', 'folder': 'exports\\mail'}})

        tech_lead = scope(plan(self, workspace, '2026-03-12T10:00:00+01:00'), 'the tech lead')
        self.assertEqual('ready', tech_lead['status'], 'a folder of exports needs no proof')
        batch = select_scope(self, workspace, tech_lead, [mail('m-rates', '2026-03-11T11:00:00+01:00', 'rates.txt')], '2026-03-12T10:00:00+01:00')
        self.assertEqual('m-rates', ids(batch['selected']), 'the mail matched')
        save_scope_read(self, workspace, batch['scope_read'], '2026-03-12T10:00:00+01:00')

        export = succeeded(self, workspace, 'export', '2026-03-01', '-Now', '2026-03-12T10:05:00+01:00')
        self.assertRegex(export.stdout, r'- mail \| mode: folder \| covered: yes', 'the mail, covered by the collect')

    def test_a_scope_stopped_at_the_cap_goes_on_from_where_it_stopped_at_the_next_collect(self):
        workspace = readiness_workspace(self)
        edit_json(workspace / 'settings.json', lambda settings: settings.update(per_source_cap=1))
        commit(workspace, 'settings.json', 'Cap of one')
        found = [mail('m-1', '2026-03-04T10:00:00+01:00', 'one.txt'), mail('m-2', '2026-03-06T10:00:00+01:00', 'two.txt')]
        tech = scope(plan(self, workspace, '2026-03-10T10:00:00+01:00'), 'the tech lead')
        batch = select_scope(self, workspace, tech, found, '2026-03-10T10:00:00+01:00')
        self.assertEqual('m-1', ids(batch['selected']), 'the oldest, alone under the cap')
        self.assertIs(True, batch['scope_read']['cap_reached'], 'the cap')
        self.assertEqual('2026-03-04T10:00:00+01:00', batch['scope_read']['cutoff'], 'the scope stops at the last mail read')
        save_scope_read(self, workspace, batch['scope_read'], '2026-03-10T10:00:00+01:00')
        self.assertIn('- mail | mode: folder | covered: no', exported(self, workspace, '2026-03-10', '2026-03-10T10:05:00+01:00'),
                      'a scope left at the cap leaves mail not covered')

        tech = scope(plan(self, workspace, '2026-03-10T11:00:00+01:00'), 'the tech lead')
        self.assertEqual('2026-03-04T10:00:00+01:00', tech['query_from'], 'the next read starts where the scope stopped')
        batch = select_scope(self, workspace, tech, found, '2026-03-10T11:00:00+01:00')
        self.assertEqual('m-2', ids(batch['selected']), 'the mail left, and not the one read')
        self.assertIs(False, batch['scope_read']['cap_reached'], 'read whole now')
        save_scope_read(self, workspace, batch['scope_read'], '2026-03-10T11:00:00+01:00')
        self.assertIn('- mail | mode: folder | covered: yes', exported(self, workspace, '2026-03-10', '2026-03-10T11:05:00+01:00'),
                      'every scope of mail read: mail is covered')

    def test_an_apply_that_fails_settles_no_scope_and_leaves_the_collect_pending(self):
        workspace = readiness_workspace(self)
        tech = scope(plan(self, workspace, '2026-03-10T10:00:00+01:00'), 'the tech lead')
        batch = select_scope(self, workspace, tech, [mail('m-1', '2026-03-06T10:00:00+01:00', 'one.txt')], '2026-03-10T10:00:00+01:00')
        readiness = workspace / 'state' / 'source-readiness.json'
        before = readiness.read_bytes()
        # The open questions cannot be read, so the set-up refreshed at the end of apply fails.
        write_file(workspace / 'state' / 'questions.json', '{ not JSON')
        set_proposal(workspace, {'operations': [], 'collected_at': '2026-03-10T10:00:00+01:00',
                                 'sources_read': [{'source': 'notes', 'cutoff': '2026-03-10T10:00:00+01:00', 'items': 0}], 'scope_reads': [batch['scope_read']]})

        run = po(workspace, 'apply', '-Now', '2026-03-10T10:00:00+01:00')

        self.assertEqual(1, run.returncode, f'apply, with output: {run.stdout}')
        self.assertIn('Nothing was applied', run.stdout, 'the run is undone')
        self.assertEqual(before, readiness.read_bytes(), 'the scope, as it was')
        self.assertTrue((workspace / 'state' / 'proposal.json').exists(), 'the collect still pending')

    def test_a_receipt_of_another_generation_of_the_scope_or_that_moves_its_cutoff_back_is_refused(self):
        workspace = readiness_workspace(self)
        tech = scope(plan(self, workspace, '2026-03-10T10:00:00+01:00'), 'the tech lead')
        read = select_scope(self, workspace, tech, [], '2026-03-10T10:00:00+01:00')['scope_read']
        read.update(generation='an-older-generation', cutoff='2026-03-01T10:00:00+01:00')
        set_proposal(workspace, {'operations': [], 'collected_at': '2026-03-10T10:00:00+01:00', 'scope_reads': [read]})

        run = po(workspace, 'apply', '-Now', '2026-03-10T10:00:00+01:00')

        self.assertEqual(1, run.returncode, f'apply, with output: {run.stdout}')
        self.assertIn('obsolete watch-entry generation', run.stdout, 'the generation')
        self.assertIn('moves backwards', run.stdout, 'the cutoff')

    def test_a_source_with_scoped_watches_is_not_read_by_a_cutoff_of_its_own_select_without_a_scope_and_a_global_read_are_refused(self):
        workspace = readiness_workspace(self)
        write_json(workspace / 'state' / 'mail-matches.json', [])

        run = po(workspace, 'select', 'mail', 'state/mail-matches.json', '-Now', '2026-03-10T10:00:00+01:00')

        self.assertEqual(1, run.returncode, f'select, with output: {run.stdout}')
        self.assertIn('This source has scoped watches', run.stdout, 'the reason')
        set_collect_proposal(workspace, '2026-03-10T10:00:00+01:00', ['notes', 'mail'])
        run = po(workspace, 'apply', '-Now', '2026-03-10T10:00:00+01:00')
        self.assertEqual(1, run.returncode, f'apply, with output: {run.stdout}')
        self.assertIn("Source 'mail' has scoped watches; settle scope_reads", run.stdout, 'the reason')

    def test_a_source_turned_on_after_the_set_up_was_saved_is_not_read_whole_until_the_set_up_is_refreshed(self):
        # Saved with the tracker off; the tracker turned on in the connections after.
        workspace = readiness_workspace(self, connections={})
        edit_json(workspace / 'connections.json', lambda content: content.update(TRACKER))
        write_json(workspace / 'state' / 'matches.json', [{'id': 'ONB-142', 'when': '2026-03-09T10:00:00+01:00'}])
        before = snapshot(workspace)

        run = po(workspace, 'select', 'tracker', 'state/matches.json', '-Now', '2026-03-10T10:00:00+01:00')

        self.assertEqual(1, run.returncode, f'select, with output: {run.stdout}')
        self.assertEqual('Connection configuration changed; run readiness refresh and retest the required searches.', run.stdout.strip())
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

        plan(self, workspace, '2026-03-10T10:00:00+01:00')
        run = succeeded(self, workspace, 'select', 'tracker', 'state/matches.json', '-Now', '2026-03-10T10:00:00+01:00')
        self.assertEqual(['ONB-142'], [each['id'] for each in json.loads(run.stdout)['selected']])

    def test_a_search_of_a_connection_with_no_proof_or_proven_unsupported_is_skipped_and_the_source_reported_as_not_covered_a_supported_proof_makes_it_ready(self):
        workspace = readiness_workspace(self, connections={'mail': {'mode': 'connector', 'connector': 'mailbox', 'verified': {'result': 'ok', 'on': '2026-03-09'}}})
        now = '2026-03-10T10:00:00+01:00'
        found = plan(self, workspace, now)
        tech = scope(found, 'the tech lead')
        self.assertEqual('skipped', tech['status'], 'a connection that answers is no proof of a search')
        self.assertEqual(['mail_person'], [each['capability'] for each in found['probes_needed'] if each['source'] == 'mail'], 'the proof to make')
        write_json(workspace / 'state' / 'mail-matches.json', [{'id': 'm-1', 'when': '2026-03-06T10:00:00+01:00', 'where': 'mail: from the tech lead', 'scope': tech['id']}])
        run = po(workspace, 'select', 'mail', 'state/mail-matches.json', tech['id'], '-Now', now)
        self.assertEqual(1, run.returncode, f'select of a scope never proven, with output: {run.stdout}')
        self.assertIn("Search 'mail_person' has no current supported capability proof", run.stdout, 'the reason')
        self.assertIn('- mail | mode: connector | covered: no', exported(self, workspace, '2026-03-10', '2026-03-10T10:05:00+01:00'), 'mail not covered')

        proof = workspace / 'state' / 'proof.json'
        tested = {'source': 'mail', 'capability': 'mail_person', 'identity': tech['identity'], 'tested_at': now}
        write_json(proof, {**tested, 'status': 'unsupported', 'evidence': 'The mailbox lists folders but cannot search by sender.'})
        run = succeeded(self, workspace, 'readiness', 'capability', proof, '-Now', now)
        found = json.loads(run.stdout)
        self.assertEqual('skipped', scope(found, 'the tech lead')['status'], 'proven unsupported: skipped, never replaced by a wider read')
        self.assertEqual([], [each for each in found['probes_needed'] if each['source'] == 'mail'], 'not asked again')

        write_json(proof, {**tested, 'status': 'supported', 'evidence': 'Searched the mail of the tech lead between two dates.'})
        run = po(workspace, 'readiness', 'capability', proof, '-Now', now)
        self.assertEqual(1, run.returncode, 'a supported proof that does not say the search is bounded')
        write_json(proof, {**tested, 'status': 'supported', 'bounded': True, 'evidence': 'Searched the mail of the tech lead between two dates.'})
        run = po(workspace, 'readiness', 'capability', proof, '-Now', now)
        self.assertEqual('ready', scope(json.loads(run.stdout), 'the tech lead')['status'], 'proven: ready')
        succeeded(self, workspace, 'select', 'mail', 'state/mail-matches.json', tech['id'], '-Now', now)

    def test_the_program_writes_the_time_of_a_proof_that_gives_none_and_refuses_one_to_come_with_the_time_it_is(self):
        workspace, now = readiness_workspace(self), '2026-03-10T10:00:00+01:00'
        proof = workspace / 'state' / 'proof.json'
        tested = {'source': 'mail', 'capability': 'mail_person', 'identity': scope(plan(self, workspace, now), 'the tech lead')['identity'],
                  'status': 'supported', 'bounded': True, 'evidence': 'Searched the mail of the tech lead between two dates.'}
        write_json(proof, {**tested, 'tested_at': '2026-03-10T14:00:00+01:00'})
        run = po(workspace, 'readiness', 'capability', proof, '-Now', now)
        self.assertNotEqual(0, run.returncode)
        self.assertIn(f'It is {now}', run.stdout)
        write_json(proof, tested)
        found = json.loads(succeeded(self, workspace, 'readiness', 'capability', proof, '-Now', now).stdout)
        self.assertEqual(now, found['connections']['mail']['capabilities']['mail_person']['tested_at'])
        self.assertEqual('ready', scope(found, 'the tech lead')['status'])

    def test_what_the_evidence_reveals_waits_for_the_po_as_a_question_one_refused_is_not_offered_again_one_deferred_comes_back_seven_days_later(self):
        workspace = readiness_workspace(self, connections={**MAIL, **TRACKER})
        file = workspace / 'state' / 'suggestions.json'
        source = {'where': 'inbox/call.md', 'read_on': '2026-03-10'}
        write_json(file, [{'about': 'mobile-onboarding', 'field': 'people', 'value': 'the architect', 'reason': 'Owns the target journey in the note.', 'source': source},
                          {'about': 'mobile-onboarding', 'field': 'tracker_tickets', 'value': 'ONB-177', 'reason': 'The note names this ticket for the project.', 'source': source}])

        succeeded(self, workspace, 'readiness', 'suggest', file, '-Now', '2026-03-10T10:00:00+01:00')

        self.assertEqual(['the tech lead'], subject_record(workspace)['watch_list']['people'], 'the watch list, unchanged')
        questions = read_json(workspace / 'state' / 'questions.json')['questions']
        person = next(each for each in questions if 'the architect' in each['question'])
        self.assertIn('full one-to-one chat conversation', person['question'], 'what following the person opens')
        ticket = next(each for each in questions if 'ONB-177' in each['question'])
        self.assertRegex(ticket['readiness_id'], r'^source:', 'a question of the set-up')

        succeeded(self, workspace, 'readiness', 'reject', ticket['readiness_id'], '-Now', '2026-03-10T10:00:00+01:00')
        po(workspace, 'readiness', 'suggest', file, '-Now', '2026-03-11T10:00:00+01:00')
        self.assertNotIn('ONB-177', (workspace / 'state' / 'questions.json').read_text(encoding='utf-8'), 'the refused ticket is not offered again')

        gap = next((each for each in read_json(workspace / 'state' / 'questions.json')['questions'] if TRACKER_GAP in each['question']), None)
        self.assertIsNotNone(gap, 'a subject under Now with nothing to follow in the tracker is a set-up question')
        succeeded(self, workspace, 'readiness', 'defer', gap['readiness_id'], '-Now', '2026-03-11T10:00:00+01:00')
        self.assertEqual([], gap_questions(plan(self, workspace, '2026-03-17T10:00:00+01:00')), 'not asked within the week')
        self.assertEqual(1, len(gap_questions(plan(self, workspace, '2026-03-18T10:00:00+01:00'))), 'asked again seven days later')

    def test_check_and_morning_print_no_watch_gap_morning_counts_the_set_up_questions_and_leaves_them_to_the_review(self):
        workspace = readiness_workspace(self, connections={**MAIL, **TRACKER})
        now = '2026-03-10T10:00:00+01:00'

        succeeded(self, workspace, 'check', '-Now', now)

        self.assertNotRegex(read_check_report(workspace), r'(?i)nothing to follow|never tested|cannot search', 'no watch gap in the check report')
        run = succeeded(self, workspace, 'morning', '-Now', now)
        self.assertNotRegex(run.stdout, r'(?i)Nothing to follow|Search limit', 'no watch gap printed')
        self.assertIn('Source set-up: 2 question(s) wait for the daily review.', run.stdout, 'the count of the set-up questions')
        self.assertNotIn(TRACKER_GAP, run.stdout, "the question itself is the review's")
        self.assertIn('Source set-up: 2 question(s) wait for the daily review.', read_page(workspace), 'the count on the page')
        # The gap is there, for the review to ask about: what check and morning leave out exists.
        self.assertEqual(1, len(gap_questions(plan(self, workspace, now))), 'the question of the set-up on the tracker')

    def test_the_scopes_of_a_review_are_selected_in_one_call_under_one_cap_per_source_and_none_is_settled_by_it(self):
        workspace = readiness_workspace(self, {'people': ['the tech lead', 'the architect']})
        edit_json(workspace / 'settings.json', lambda settings: settings.update(per_source_cap=2))
        cutoff = '2026-03-10T10:00:00+01:00'
        found = plan(self, workspace, cutoff)
        tech, architect = scope(found, 'the tech lead'), scope(found, 'the architect')
        write_json(workspace / 'state' / 'daily-review.json', {'id': 'review-1', 'preparation_cutoff': cutoff, 'scope': ['mobile-onboarding']})
        write_json(workspace / 'state' / 'tech-matches.json', [{**mail('t-1', '2026-03-05T10:00:00+01:00', 't1.txt'), 'scope': tech['id']},
                                                               {**mail('t-2', '2026-03-06T10:00:00+01:00', 't2.txt'), 'scope': tech['id']}])
        write_json(workspace / 'state' / 'architect-matches.json', [{**mail('a-1', '2026-03-07T10:00:00+01:00', 'a1.txt'), 'scope': architect['id']}])
        batches = [{'source': 'mail', 'scope': each['id'], 'generation': each['generation'], 'complete': True, 'detail': 'Every page of the folder search read.', 'metadata': file}
                   for each, file in ((tech, 'tech-matches.json'), (architect, 'architect-matches.json'))]
        write_json(workspace / 'state' / 'manifest.json', {'preparation_id': 'review-1', 'cutoff': cutoff, 'batches': batches})
        readiness = workspace / 'state' / 'source-readiness.json'
        before = readiness.read_bytes()

        run = succeeded(self, workspace, 'selectbatch', 'state/manifest.json', '-Now', cutoff)

        result = json.loads(run.stdout)
        self.assertEqual('t-1 t-2', ids(result['batches'][0]['selected']), 'the first scope, up to the cap of mail')
        self.assertEqual('deferred', result['batches'][1]['status'], 'the second scope waits: the cap of mail is spent')
        self.assertIs(False, result['collection_settled'], 'nothing settled')
        self.assertEqual('next', next(iter(result)), 'what comes next is what is read first')
        for said in ('state/proposal.json', cutoff, 'scope_reads', 'a promise is a commitment', '"where"', 'apply plain'):
            self.assertIn(said, result['next'], 'what comes next, up to the record')
        self.assertNotIn('wait for the PO', result['next'], 'no line waits')

        # A line that waits for the PO is lost when the next proposal is written without it: next names it, whatever was selected.
        write_json(workspace / 'state' / 'proposal.json', {'operations': [{'op': 'create'}, {'op': 'create'}]})
        waiting = json.loads(succeeded(self, workspace, 'selectbatch', 'state/manifest.json', '-Now', cutoff).stdout)['next']
        self.assertIn('holds 2 line(s) that wait for the PO: keep every one', waiting)
        for file in ('tech-matches.json', 'architect-matches.json'):
            write_json(workspace / 'state' / file, [])
        nothing = json.loads(succeeded(self, workspace, 'selectbatch', 'state/manifest.json', '-Now', cutoff).stdout)['next']
        self.assertIn('holds 2 line(s) that wait for the PO: keep every one', nothing)
        self.assertIn('with the "messages" they rest on', nothing)
        self.assertNotIn('open each', nothing, 'nothing to open')
        for said in (result['next'], waiting, nothing):
            self.assertIn('a note of the inbox establishes', said, 'a note is in the same proposal, and is never selected')
        for written in ('', '{}', '{"operations": []}'):
            write_file(workspace / 'state' / 'proposal.json', written)
            self.assertNotIn('wait for the PO', succeeded(self, workspace, 'selectbatch', 'state/manifest.json', '-Now', cutoff).stdout, 'no line waits')
        write_file(workspace / 'state' / 'proposal.json', '{ "operations": [')
        run = po(workspace, 'selectbatch', 'state/manifest.json', '-Now', cutoff)
        self.assertEqual(1, run.returncode, 'a proposal that cannot be read may hold lines that wait')
        self.assertIn('state/proposal.json', run.stdout, 'the file to correct')
        (workspace / 'state' / 'proposal.json').unlink()
        edit_json(workspace / 'settings.json', lambda settings: settings.update(validation_mode='all'))
        nothing = json.loads(succeeded(self, workspace, 'selectbatch', 'state/manifest.json', '-Now', cutoff).stdout)['next']
        self.assertNotIn('apply plain', nothing, 'under all, every line waits')
        self.assertIn('run apply at once when it holds none', nothing)
        self.assertEqual(before, readiness.read_bytes(), 'the scopes, as they were')

        run = po(workspace, 'selectbatch', 'state/manifest.json', '-Now', '2026-03-10T11:00:00+01:00')
        self.assertEqual(1, run.returncode, 'a selection at another time than the cutoff of the review')
        self.assertIn('exact preparation cutoff', run.stdout, 'the reason')

        for wrong in (mail('a-1', '2026-03-07T10:00:00+01:00', 'a1.txt'), {'scope': architect['id'], 'where': 'a1.txt'},
                      {'id': 'a-1', 'when': '2026-03-07T10:00:00+01:00', 'where': ' ', 'scope': architect['id']}):
            write_json(workspace / 'state' / 'architect-matches.json', [wrong])
            run = po(workspace, 'select', 'mail', 'state/architect-matches.json', architect['id'], '-Now', cutoff)
            self.assertEqual(1, run.returncode, 'a match that lacks its scope, its identifier and time, or where it is')
            for name in ('id', 'when', 'where', 'scope'):
                self.assertIn(f'"{name}": ', run.stdout, 'the refusal shows the format')

    def test_a_watch_list_follows_single_tickets_and_queues_of_the_tracker(self):
        now = '2026-03-10T10:00:00+01:00'
        # Without them, the project under Now is asked about: what the last check finds absent exists.
        self.assertEqual(1, len(gap_questions(plan(self, readiness_workspace(self, connections=TRACKER), now))), 'the question on a subject following nothing in the tracker')

        workspace = readiness_workspace(self, {'people': ['the tech lead'], 'tracker_tickets': ['ONB-177'], 'tracker_queues': ['Onboarding support']}, connections=TRACKER)

        watch = subject_record(workspace)['watch_list']
        self.assertEqual(['ONB-177'], watch['tracker_tickets'], 'the ticket followed')
        self.assertEqual(['Onboarding support'], watch['tracker_queues'], 'the queue followed')
        found = plan(self, workspace, now)
        self.assertEqual('ONB-177', scope(found, 'ONB-177', 'tracker')['value'], 'a scope of its own')
        self.assertEqual('tracker_queues', scope(found, 'Onboarding support', 'tracker')['field'], 'a scope of its own')
        self.assertEqual([], gap_questions(found), 'no set-up question on the tracker')

    def test_a_line_that_adds_to_a_watch_list_waits_for_the_po_in_apply_plain_and_preview_says_what_following_a_person_opens_in_chat(self):
        workspace = readiness_workspace(self)
        edit_json(workspace / 'connections.json', lambda connections: connections.update({'chat': {'mode': 'folder', 'folder': 'exports/chat'}}))
        commit(workspace, 'connections.json', 'Chat on')
        widen = update_operation('mobile-onboarding', watch_list={'people': ['the tech lead', 'the architect'], 'tracker_queues': ['Onboarding support']})
        narrow = update_operation('mobile-onboarding', next_step='Agree the pilot branches')
        set_proposal(workspace, {'operations': [record_operation('commitment'), widen]})

        preview = po(workspace, 'preview')

        self.assertIn('adds to the watch list, which waits for the PO even in apply plain: people: the architect, tracker_queues: Onboarding support', preview.stdout, 'what the line adds')
        self.assertIn('reads in full the one-to-one chat of the PO with: the architect', preview.stdout, 'what following the person opens')

        succeeded(self, workspace, 'apply', 'plain', '-Now', '2026-03-10T09:00:00+01:00')

        self.assertEqual(['the tech lead'], subject_record(workspace)['watch_list']['people'], 'the watch list, not widened')
        pending = read_json(workspace / 'state' / 'proposal.json')
        self.assertEqual(1, len(pending['operations']), 'the line left pending')
        self.assertEqual('mobile-onboarding', pending['operations'][0]['id'], 'the update that waits')

        succeeded(self, workspace, 'apply', 'none', '-Now', '2026-03-10T09:00:00+01:00')
        set_proposal(workspace, {'operations': [narrow]})
        succeeded(self, workspace, 'apply', 'plain', '-Now', '2026-03-10T09:00:00+01:00')
        self.assertFalse((workspace / 'state' / 'proposal.json').exists(), 'nothing waits')


if __name__ == '__main__':
    unittest.main()
