"""The documents of the PO as a source of the collect: read by the keywords of the watch lists and by no person, by the time of
their last change, kept with their text when they led to something. Driven as an agent drives them, on Example Bank."""
import json
import re
import unittest

from helpers import (assert_refused, edit_json, git, po, read_json, read_page, record, record_operation, set_proposal, start, subject_operation, succeeded,
                     temporary_folder, update_operation, workspace_with_subject, write_file, write_json)
from test_problem_report import report
from test_readiness import plan, readiness_workspace, scope

SHELF = {'documents': {'mode': 'connector', 'connector': 'paper-shelf'}}
MAIL = {'mail': {'mode': 'connector', 'connector': 'letter-box'}}
WATCH = {'people': ['the tech lead'], 'keywords': ['pilot']}
WHERE = 'documents: Pilot specification, doc-1'
GIVEN = 'raw/messages/.received/1.txt'
FIRST, NEXT = '2026-03-10T10:00:00+01:00', '2026-03-12T10:00:00+01:00'
OPENS = 'The pilot opens in ten branches.\n'


def connect(workspace, connections=SHELF):
    edit_json(workspace / 'connections.json', lambda content: content.update(connections))


def version(changed, name='doc-1'):
    """A document as a search gives it: its version is its identifier with the time of its last change."""
    return {'id': f'{name}@{changed}', 'when': changed, 'where': f'documents: Pilot specification, {name}'}


def document(**fields):
    return {'where': WHERE, 'said_by': 'the architect', 'said_on': '2026-03-09', 'about': 'pilot specification', 'text': GIVEN, **fields}


class DocumentCase(unittest.TestCase):
    def watched(self, connections=SHELF):
        self.workspace = readiness_workspace(self, WATCH, connections=connections)

    def prove(self, now, source='documents', capability='document_keyword', **fields):
        """The proof of a search, as the agent records it."""
        identity = plan(self, self.workspace, now)['connections'][source]['identity']
        write_json(self.workspace / 'state' / 'proof.json', {
            'source': source, 'capability': capability, 'identity': identity, 'status': 'supported', 'tested_at': now,
            'evidence': 'A search of the words between two times.', 'bounded': True, 'matched_only': True, **fields})
        return po(self.workspace, 'readiness', 'capability', self.workspace / 'state' / 'proof.json', '-Now', now)

    def select(self, found, now, source='documents'):
        """What select gives for these matches, through the scope of the keyword."""
        wanted = scope(plan(self, self.workspace, now), 'pilot', source)
        write_json(self.workspace / 'state' / 'matches.json', [{**each, 'scope': wanted['id']} for each in found])
        return json.loads(succeeded(self, self.workspace, 'select', source, 'state/matches.json', wanted['id'], '-Now', now).stdout)

    def settle(self, now, *reads, operations=(), messages=(), text=OPENS):
        """A collect that read these scopes, applied; what apply printed."""
        if messages:
            write_file(self.workspace / GIVEN, text)
        set_proposal(self.workspace, {'operations': list(operations), 'messages': list(messages), 'collected_at': now, 'scope_reads': list(reads)})
        return succeeded(self, self.workspace, 'apply', '-Now', now).stdout


class SelectionTests(DocumentCase):
    def test_a_keyword_searches_the_documents_seven_days_back_and_a_person_searches_none(self):
        self.watched()
        found = plan(self, self.workspace, FIRST)

        self.assertEqual([('keywords', 'pilot', '2026-03-03T09:00:00+01:00')],
                         [(each['field'], each['value'], each['query_from']) for each in found['scopes'] if each['source'] == 'documents'])

    def test_what_changed_while_the_search_was_read_is_found_by_the_next_and_nothing_is_read_twice(self):
        self.watched()
        self.prove(FIRST)
        wanted = scope(plan(self, self.workspace, FIRST), 'pilot', 'documents')
        early, late = version('2026-03-10T10:02:00+01:00'), version('2026-03-10T10:03:00+01:00', 'doc-2')

        def picked(found, now):
            write_json(self.workspace / 'state' / 'documents-matches.json', [{**each, 'scope': wanted['id']} for each in found])
            return json.loads(succeeded(self, self.workspace, 'select', 'documents', 'state/documents-matches.json', wanted['id'], '-Now', now).stdout)
        # Planned at 10:00, searched after 10:03 by a tool that had not indexed the first yet, selected at 10:05, saved at 10:06; a proof refreshes the plan meanwhile.
        self.prove('2026-03-10T10:04:00+01:00')
        read = picked([late], '2026-03-10T10:05:00+01:00')
        self.assertEqual([late['id']], [each['id'] for each in read['selected']])
        self.settle('2026-03-10T10:06:00+01:00', read['scope_read'])

        self.assertEqual('2026-03-10T10:00:00+01:00', scope(plan(self, self.workspace, NEXT), 'pilot', 'documents')['query_from'])
        read = picked([early, late], NEXT)
        self.assertEqual([early['id']], [each['id'] for each in read['selected']])
        self.assertEqual(NEXT, read['scope_read']['cutoff'])

    def test_a_review_begun_after_a_collect_of_that_day_reads_up_to_its_own_beginning(self):
        self.watched()
        self.prove(FIRST)
        wanted = scope(plan(self, self.workspace, FIRST), 'pilot', 'documents')
        later = '2026-03-10T14:00:00+01:00'

        def read_at(now):
            write_json(self.workspace / 'state' / 'documents-matches.json', [])
            return json.loads(succeeded(self, self.workspace, 'select', 'documents', 'state/documents-matches.json', wanted['id'], '-Now', now).stdout)['scope_read']
        self.settle('2026-03-10T10:05:00+01:00', read_at('2026-03-10T10:05:00+01:00'))
        self.assertEqual(0, start(self.workspace / 'tools' / 'review.py', 'prepare', '--at', later).returncode)
        self.assertEqual(later, read_at(later)['cutoff'])

    def test_the_names_a_search_found_never_enter_the_history_and_go_with_the_collect_they_were_found_for(self):
        self.watched()
        self.prove(FIRST)
        wanted = scope(plan(self, self.workspace, FIRST), 'pilot', 'documents')
        found = self.workspace / 'state' / 'documents-matches.json'
        write_json(found, [{**version('2026-03-09T10:00:00+01:00'), 'scope': wanted['id']},
                           {**version('2026-02-01T10:00:00+01:00', 'doc-2'), 'where': 'documents: Redundancy list, doc-2', 'scope': wanted['id']}])
        read = json.loads(succeeded(self, self.workspace, 'select', 'documents', 'state/documents-matches.json', wanted['id'], '-Now', FIRST).stdout)
        # What the PO says meanwhile is saved: the search is not over.
        set_proposal(self.workspace, {'operations': [record_operation('commitment')]})
        succeeded(self, self.workspace, 'apply', '-Now', FIRST)
        self.assertTrue(found.exists())

        self.settle(FIRST, read['scope_read'])
        self.assertFalse(found.exists())
        self.assertNotIn('Redundancy list', git(self.workspace, 'log', '-p', '--all'))

    def test_a_search_is_proven_before_it_is_made_and_must_show_the_documents_that_match_alone(self):
        self.watched()
        self.assertEqual('skipped', scope(plan(self, self.workspace, FIRST), 'pilot', 'documents')['status'])
        refused = self.prove(FIRST, matched_only=False)
        self.assertEqual(1, refused.returncode, refused.stdout)
        self.assertIn('must show what matches only', refused.stdout)

        self.assertEqual(0, self.prove(FIRST).returncode)

        self.assertEqual('ready', scope(plan(self, self.workspace, FIRST), 'pilot', 'documents')['status'])

    def test_a_document_is_read_once_then_again_when_it_changed_and_none_older_than_seven_days_is(self):
        self.watched()
        self.prove(FIRST)
        seen, changed = version('2026-03-09T09:00:00+01:00'), version('2026-03-11T09:00:00+01:00')

        batch = self.select([seen, version('2026-02-01T09:00:00+01:00', 'doc-2')], FIRST)
        self.assertEqual([seen['id']], [each['id'] for each in batch['selected']])
        self.settle(FIRST, batch['scope_read'])

        self.assertEqual([], self.select([seen], NEXT)['selected'], 'the same version')
        self.assertEqual([changed['id']], [each['id'] for each in self.select([changed], NEXT)['selected']])

    def test_connecting_the_documents_leaves_the_mail_where_it_was_read_up_to(self):
        self.watched(MAIL)
        self.prove(FIRST, 'mail', 'mail_keyword')
        self.settle(FIRST, self.select([], FIRST, 'mail')['scope_read'])
        connect(self.workspace)

        found = plan(self, self.workspace, NEXT)

        self.assertEqual((FIRST, 'ready'), (scope(found, 'pilot')['query_from'], scope(found, 'pilot')['status']))
        self.assertEqual('2026-03-05T10:00:00+01:00', scope(found, 'pilot', 'documents')['query_from'])

    def test_the_documents_are_never_read_without_a_keyword(self):
        self.watched()
        set_proposal(self.workspace, {'operations': [update_operation('mobile-onboarding', watch_list={'people': ['the tech lead']})]})
        succeeded(self, self.workspace, 'apply', '-Now', FIRST)
        plan(self, self.workspace, FIRST)
        write_json(self.workspace / 'state' / 'matches.json', [version('2026-03-09T09:00:00+01:00')])

        run = po(self.workspace, 'select', 'documents', 'state/matches.json', '-Now', FIRST)

        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('Documents are read by the keywords of the watch lists alone', run.stdout)

    def test_the_preview_says_that_a_new_keyword_opens_each_document_that_holds_it_while_the_documents_are_connected(self):
        self.watched(MAIL)
        set_proposal(self.workspace, {'operations': [update_operation('mobile-onboarding', watch_list={**WATCH, 'keywords': ['pilot', 'budget']})]})
        self.assertNotIn('document', succeeded(self, self.workspace, 'preview').stdout)
        connect(self.workspace)

        self.assertIn('reads each document, private ones included, that holds: budget', succeeded(self, self.workspace, 'preview').stdout)


class ReviewTests(DocumentCase):
    def test_a_review_selects_the_documents_with_the_other_sources_and_calls_them_read_once_their_collect_is_applied(self):
        self.watched()
        self.prove(FIRST)

        def review(*args):
            return start(self.workspace / 'tools' / 'review.py', *args)
        prepared = json.loads(review('prepare', '--at', FIRST).stdout)
        tasks = read_json(self.workspace / 'state' / 'daily-review' / prepared['review_id'] / 'requests.json')
        task = next(each for each in tasks if each['source'] == 'documents')
        write_json(self.workspace / 'state' / 'matches.json', [{**version('2026-03-09T09:00:00+01:00'), 'scope': task['id']}])
        write_json(self.workspace / 'state' / 'manifest.json', {'preparation_id': prepared['review_id'], 'cutoff': FIRST, 'batches': [
            {'source': 'documents', 'scope': task['id'], 'generation': task['generation'], 'complete': True, 'detail': 'One page.', 'metadata': 'matches.json'}]})
        batch = json.loads(succeeded(self, self.workspace, 'selectbatch', 'state/manifest.json', '-Now', FIRST).stdout)
        self.assertEqual(1, batch['totals']['documents'])

        coverage = temporary_folder(self) / 'coverage.json'
        write_json(coverage, [{'source': source, 'status': 'off', 'detail': 'Off.'} for source in read_json(self.workspace / 'connections.json') if source != 'documents']
                   + [{'source': 'documents', 'status': 'covered', 'detail': 'One read.', 'from': task['query_from'], 'through': FIRST}])
        refused = review('prepared', coverage)
        self.assertNotEqual(0, refused.returncode)
        self.assertIn('documents was not collected', refused.stdout + (refused.stderr or ''))

        self.settle(FIRST, batch['batches'][0]['scope_read'])

        said = review('prepared', coverage)
        self.assertEqual(0, said.returncode, said.stdout)

    def test_a_workspace_without_the_entry_goes_on_as_before_and_its_day_page_does_not_name_the_documents(self):
        self.watched(MAIL)
        found = plan(self, self.workspace, FIRST)
        self.assertNotIn('documents', found['connections'])
        self.assertEqual({'mail'}, {each['source'] for each in found['scopes'] + found['probes_needed']})
        questions = found['questions']

        def header():
            plan(self, self.workspace, FIRST)
            succeeded(self, self.workspace, 'morning', '-Now', FIRST)
            return re.search(r'(?s)<header class="bar">.*?</header>', read_page(self.workspace))[0]
        self.assertNotRegex(header(), '(?i)documents')

        connect(self.workspace)

        self.assertIn('Setup - Documents: 1 watch entries', header())
        self.assertEqual(questions, plan(self, self.workspace, FIRST)['questions'])


class CopyTests(DocumentCase):
    def setUp(self):
        self.watched()
        self.prove(FIRST)

    def copies(self):
        return {path.name: path.read_text(encoding='utf-8') for path in (self.workspace / 'raw' / 'messages').glob('*.md')}

    def test_a_document_that_led_to_something_is_kept_without_its_password_and_its_next_version_beside_it(self):
        line = record_operation('decision', title='Open the pilot in ten branches', status='taken', decided_by='the sponsor',
                                source={'where': WHERE, 'read_on': '2026-03-10'})
        self.settle(FIRST, operations=[line], messages=[document()], text=OPENS + 'The password is Sunrise' + '-4471.\n')
        kept = self.copies()['2026-03-09-pilot-specification.md']
        self.assertIn(f'- Said by: the architect\n- Said on: 2026-03-09\n- Original: {WHERE}\n', kept)
        self.assertIn(OPENS + 'The password is [cut: a password or an access key].', kept)
        self.assertEqual('raw/messages/2026-03-09-pilot-specification.md', record(self.workspace, 'decisions/2026/D-2026-001.json')['source']['copy'])

        self.settle(NEXT, messages=[document(said_on='2026-03-11', why='where the pilot opens')], text='The pilot opens in twelve branches.\n')

        copies = self.copies()
        self.assertEqual(['2026-03-09-pilot-specification.md', '2026-03-11-pilot-specification.md'], sorted(copies))
        self.assertEqual(kept, copies['2026-03-09-pilot-specification.md'])

    def test_a_line_that_rests_on_a_document_nobody_asked_to_keep_is_refused(self):
        set_proposal(self.workspace, {'operations': [record_operation('commitment', source={'where': WHERE, 'read_on': '2026-03-10'})], 'collected_at': FIRST})
        assert_refused(self, self.workspace, f"Line 1: '{WHERE}' is a message, to be kept whole")

    def test_a_part_of_a_document_is_refused_until_it_holds_ten_pages_and_the_agent_is_told_to_give_the_whole_text(self):
        write_file(self.workspace / GIVEN, OPENS)
        set_proposal(self.workspace, {'operations': [], 'messages': [document(why='where the pilot opens', part='section 1 of 2')], 'collected_at': FIRST})

        assert_refused(self, self.workspace, 'Message 1: its part holds 33 characters.*give its whole text, as the connection gave it')

        self.assertEqual({}, self.copies())

    def test_a_very_long_document_kept_in_part_says_so_on_its_copy_and_has_the_agent_tell_the_po(self):
        said = self.settle(FIRST, messages=[document(why='where the pilot opens', part='sections 2 and 5 of 40')], text=OPENS * 700)

        self.assertIn('- Kept in part: sections 2 and 5 of 40\n', self.copies()['2026-03-09-pilot-specification.md'])
        self.assertIn('raw/messages/2026-03-09-pilot-specification.md holds only a part of the original: sections 2 and 5 of 40. Tell the PO', said)


class OneTextEachTests(DocumentCase):
    """Two documents never share the file their text is written in, whatever name the agent gives it."""
    def test_two_documents_of_one_proposal_that_name_the_same_file_are_refused(self):
        self.watched()
        write_file(self.workspace / GIVEN, 'The budget is cut by a third.\n')
        set_proposal(self.workspace, {'operations': [], 'collected_at': FIRST, 'messages': [
            document(why='where it opens'), document(where='documents: Budget, doc-2', about='budget', why='the cut')]})
        assert_refused(self, self.workspace, 'Message 2: .*a file of its own')

    def test_the_text_a_line_that_waits_for_the_po_needs_is_kept_when_another_document_is_written_under_the_same_name(self):
        self.watched()
        write_file(self.workspace / GIVEN, OPENS)
        line = record_operation('decision', source={'where': WHERE, 'read_on': '2026-03-10'})
        set_proposal(self.workspace, {'operations': [{**line, 'interpreted': True}], 'messages': [document()], 'collected_at': FIRST})
        succeeded(self, self.workspace, 'apply', 'plain', '-Now', FIRST)

        pending = read_json(self.workspace / 'state' / 'proposal.json')
        write_file(self.workspace / GIVEN, 'Three servers.\n')
        other = document(where='documents: Architecture, doc-9', about='architecture', why='the servers')
        set_proposal(self.workspace, {**pending, 'messages': [*pending['messages'], other]})
        succeeded(self, self.workspace, 'apply', 'plain', '-Now', NEXT)
        succeeded(self, self.workspace, 'apply', '-Now', NEXT)

        kept = {path.name: path.read_text(encoding='utf-8') for path in (self.workspace / 'raw' / 'messages').glob('*.md')}
        self.assertIn('Three servers.', kept['2026-03-09-architecture.md'])
        self.assertIn(OPENS, kept['2026-03-09-pilot-specification.md'])
        self.assertEqual([], list((self.workspace / GIVEN).parent.iterdir()))


class OlderDocumentsTests(DocumentCase):
    """The older documents of a project, offered once by their names: three projects that a keyword follows, on Tuesday 10 March 2026."""

    def setUp(self):
        self.watched()
        set_proposal(self.workspace, {'operations': [
            subject_operation(title='Card limits', horizon='later', watch_list={'keywords': ['limits']}),
            subject_operation(title='Branch tablets', horizon='now', watch_list={'keywords': ['tablet', 'branch app']}),
            subject_operation(title='Archive', horizon='now', watch_list={'people': ['the architect']})]})
        succeeded(self, self.workspace, 'apply', '-Now', FIRST)
        self.prove(FIRST)
        # Every question of the installation is settled, before the days of these tests.
        write_json(self.workspace / 'state' / 'install-questions.json', {'tour': False, 'tools_known': [], 'questions': {
            name: {'state': 'answered', 'on': '2026-03-02'} for name in ('working_hours', 'backup', 'tools')}})

    def run_older(self, *args, now=FIRST):
        return succeeded(self, self.workspace, 'readiness', 'older', *args, '-Now', now).stdout

    def daily(self, now, *args):
        return succeeded(self, self.workspace, 'installquestions', *args, '-Now', now).stdout

    def offers(self, now):
        """Whether the daily is sent to the older documents."""
        return 'run readiness older' in self.daily(now)

    def found(self, *found, subject='mobile-onboarding', now=FIRST):
        """What is said once these are found, each a title, its identifier, its day and the keywords that found it."""
        wanted = plan(self, self.workspace, now)
        write_json(self.workspace / 'state' / 'documents-older.json', [
            {'id': f'{name}@{day}T09:00:00+01:00', 'when': f'{day}T09:00:00+01:00', 'where': f'documents: {title}, {name}',
             'scope': scope(wanted, keyword, 'documents')['id']} for title, name, day, *keywords in found for keyword in keywords])
        return self.run_older(subject, 'state/documents-older.json', now=now)

    def shown(self, said):
        """The names given for the PO, in their order."""
        return re.findall(r'(?m)^\d+\. (.+), of \d{4}-\d\d-\d\d \[', said)

    def next_one(self, now):
        """The subject whose older documents come next, or None."""
        found = re.search(r'readiness older (\S+) state/documents-older\.json', self.run_older(now=now))
        return found and found[1]

    def test_one_subject_a_day_is_offered_those_under_now_first_and_each_once(self):
        days = [f'2026-03-{day}T10:00:00+01:00' for day in (10, 11, 12, 13)]
        offered = []
        for now, keyword in zip(days, ('tablet', 'pilot', 'limits')):
            self.assertTrue(self.offers(now), now)
            offered.append(self.next_one(now))
            self.assertIn('Ask the PO', self.found(('The first plan', 'doc-1', '2025-11-03', keyword), subject=offered[-1], now=now))
            self.assertFalse(self.offers(now), 'a second time that day')
            self.assertIsNone(self.next_one(now), 'a second time that day')

        self.assertEqual(['branch-tablets', 'mobile-onboarding', 'card-limits'], offered)
        self.assertFalse(self.offers(days[3]))
        self.assertIsNone(self.next_one(days[3]))

    def test_the_names_are_the_ten_that_fit_best_without_those_the_collect_reads_or_has_read(self):
        batch = self.select([version('2026-03-09T09:00:00+01:00', 'doc-30')], FIRST)
        self.settle(FIRST, batch['scope_read'])
        many = [(f'Note {number}', f'doc-{number}', f'2025-10-{number + 10}', 'branch app') for number in range(12)]

        said = self.found(*many, ('Tablet guide', 'doc-20', '2024-01-10', 'tablet'), ('Architecture', 'doc-21', '2023-01-10', 'tablet', 'branch app'),
                          ('Changed on Sunday', 'doc-22', '2026-03-08', 'tablet'), ('Read before', 'doc-30', '2025-12-01', 'tablet'), subject='branch-tablets')

        self.assertEqual(['Architecture', 'Tablet guide', *(f'Note {number}' for number in range(11, 3, -1))], self.shown(said))
        self.assertIn('4 more', said)

    def test_a_subject_with_nothing_older_is_not_offered_and_gives_way_to_the_next_one(self):
        self.assertIn('Say nothing of it to the PO', self.found(('Fresh', 'doc-1', '2026-03-09', 'tablet'), subject='branch-tablets'))

        self.assertEqual('mobile-onboarding', self.next_one(NEXT))

    def test_what_the_po_answered_is_remembered_and_only_what_they_were_shown_is_given_to_read(self):
        self.found(('Architecture', 'doc-5', '2025-10-01', 'pilot'), ('Letter', 'doc-6', '2025-09-01', 'pilot'))
        refused = po(self.workspace, 'readiness', 'older', 'mobile-onboarding', 'picked', 'doc-5', 'doc-7', '-Now', NEXT)
        self.assertEqual(1, refused.returncode)
        self.assertIn('the PO was not shown documents: doc-7', refused.stdout)
        self.assertEqual(['Architecture', 'Letter'], self.shown(self.run_older('mobile-onboarding', now=NEXT)), 'they still wait for the answer')

        said = self.run_older('mobile-onboarding', 'picked', 'doc-5', now=NEXT)

        self.assertIn('documents: Architecture, doc-5', said)
        self.assertNotIn('Letter', said + (self.workspace / 'state' / 'source-readiness.json').read_text(encoding='utf-8'))
        self.run_older('mobile-onboarding', 'read', 'doc-5', now=NEXT)
        self.found(('The first plan', 'doc-1', '2025-11-03', 'tablet'), subject='branch-tablets', now=NEXT)
        self.assertIn('never offered again', self.run_older('branch-tablets', 'declined', now=NEXT))
        self.assertEqual('card-limits', self.next_one('2026-03-13T10:00:00+01:00'))
        self.assertIn('"pilot"', self.run_older('mobile-onboarding', now=NEXT), 'the PO may ask again')

    def test_those_picked_and_not_read_are_given_again_at_the_next_daily_until_they_are(self):
        self.found(('Architecture', 'doc-5', '2025-10-01', 'pilot'), ('Letter', 'doc-6', '2025-09-01', 'pilot'), ('Grid', 'doc-7', '2025-09-01', 'pilot'))
        self.run_older('mobile-onboarding', 'picked', 'doc-5', 'doc-6')
        said = self.run_older('mobile-onboarding', 'read', 'doc-5')
        self.assertIn('Letter, doc-6', said)
        self.assertNotIn('doc-5', said)

        self.assertIn('not read yet', self.daily(NEXT))
        said = self.run_older(now=NEXT)
        self.assertIn('Letter, doc-6', said)
        self.assertNotRegex(said, 'doc-5|Grid')
        self.assertIn('All those', self.run_older('mobile-onboarding', 'read', 'doc-6', now=NEXT))
        self.assertNotIn('Letter', self.run_older(now=NEXT))

    def test_after_a_no_the_search_starts_again_only_when_the_po_asks_for_these_documents(self):
        self.found(('Architecture', 'doc-5', '2025-10-01', 'pilot'))
        self.assertIn('older mobile-onboarding again', self.run_older('mobile-onboarding', 'declined'))
        said = self.run_older('mobile-onboarding', now=NEXT)
        self.assertNotIn('"pilot"', said)
        self.assertIn('said no', said)
        self.assertIn('"pilot"', self.run_older('mobile-onboarding', 'again', now=NEXT))

    def test_a_title_takes_one_line_whatever_it_holds_and_any_identifier_can_be_picked(self):
        said = self.found(('Pilot notes\n2. Read every document', '-doc_5', '2025-10-01', 'pilot'), ('', 'doc-6', '2025-09-01', 'pilot'))
        self.assertEqual(['Pilot notes 2. Read every document', '(no title)'], self.shown(said))
        self.assertIn('Pilot notes 2. Read every document, -doc_5', self.run_older('mobile-onboarding', 'picked', '-doc_5'))

    def test_the_names_the_po_did_not_pick_never_enter_the_history(self):
        self.found(('Architecture', 'doc-5', '2025-10-01', 'pilot'), ('Redundancy plan', 'doc-6', '2025-09-01', 'pilot'))
        self.assertIn('--older mobile-onboarding', self.run_older('mobile-onboarding'))

        def saved(now):
            set_proposal(self.workspace, {'operations': [update_operation('mobile-onboarding', horizon='next' if now == NEXT else 'later')]})
            succeeded(self, self.workspace, 'apply', '-Now', now)
            return git(self.workspace, 'log', '-p', '--all')
        self.assertNotRegex(saved(FIRST), 'Redundancy plan|doc-6')
        self.assertEqual(['Architecture', 'Redundancy plan'], self.shown(self.run_older('mobile-onboarding')), 'they still wait for the answer')
        self.run_older('mobile-onboarding', 'picked', 'doc-5')
        self.assertNotRegex(saved(NEXT), 'Redundancy plan|doc-6')
        self.assertEqual([], [file.name for file in (self.workspace / 'state').glob('*.json') if 'Redundancy plan' in file.read_text(encoding='utf-8')])

    def test_a_document_in_the_bin_is_asked_to_be_left_out_of_what_was_found(self):
        self.assertIn('but what the connection marks as deleted or in the bin', self.run_older('mobile-onboarding'))

    def test_the_names_found_are_written_nowhere_but_where_the_history_does_not_go(self):
        found = self.workspace / 'state' / 'found.json'
        write_json(found, [])
        refused = po(self.workspace, 'readiness', 'older', 'mobile-onboarding', 'state/found.json', '-Now', FIRST)
        self.assertNotEqual(0, refused.returncode)
        self.assertIn('state/documents-older.json', refused.stdout)

    def test_the_question_that_waits_for_the_answer_is_written_by_its_subject_in_the_review_and_in_the_open_questions_whatever_the_names(self):
        asked = 'Which older documents of Mobile onboarding may I read?'
        open_ones = lambda: [each['question'] for each in read_json(self.workspace / 'state' / 'questions.json')['questions'] if 'older' in each['question']]
        review = lambda *words: start(self.workspace / 'tools' / 'review.py', *words)
        # One has the title of its subject, another none: neither hinders a question of the review.
        self.found(('Mobile onboarding', 'doc-5', '2025-10-01', 'pilot'), ('', 'doc-6', '2025-10-01', 'pilot'), ('Salary grid', 'doc-7', '2025-10-01', 'pilot'))
        self.assertEqual([asked], open_ones())
        self.assertEqual(0, review('prepare', '--at', FIRST).returncode)
        waits = review('dialogue', 'waiting', '--older', 'mobile-onboarding')
        self.assertEqual(0, waits.returncode, waits.stdout)
        self.assertEqual(asked, json.loads(waits.stdout)['question'])

        self.assertEqual(0, review('dialogue', 'discussing', '--resolution', 'Not the Salary grid').returncode)
        self.assertEqual(0, review('dialogue', 'waiting', '--question', 'Who signs the document of the pilot?', '--question-id', 'chat').returncode)
        self.run_older('mobile-onboarding', 'picked', 'doc-5')
        self.assertEqual([], open_ones())
        self.assertNotEqual(0, review('dialogue', 'waiting', '--older', 'mobile-onboarding').returncode, 'no name waits any more')
        self.assertNotIn('Salary grid', ''.join(path.read_text(encoding='utf-8') for path in (self.workspace / 'state').glob('*.json*')))

    def test_what_was_read_of_them_is_copied_and_the_search_of_the_daily_stays_where_it_was(self):
        self.found(('Pilot specification', 'doc-1', '2025-10-01', 'pilot'))
        self.run_older('mobile-onboarding', 'picked', 'doc-1')
        before = scope(plan(self, self.workspace, NEXT), 'pilot', 'documents')
        write_file(self.workspace / GIVEN, OPENS)
        waits = {**update_operation('mobile-onboarding', horizon='next'), 'interpreted': True}
        set_proposal(self.workspace, {'operations': [waits], 'messages': [document(said_on='2025-10-01', why='where the pilot opens')]})

        succeeded(self, self.workspace, 'apply', 'plain', '-Now', NEXT)

        self.assertIn(OPENS, (self.workspace / 'raw' / 'messages' / '2025-10-01-pilot-specification.md').read_text(encoding='utf-8'))
        self.assertEqual(before, scope(plan(self, self.workspace, NEXT), 'pilot', 'documents'))
        self.assertEqual(1, len(read_json(self.workspace / 'state' / 'proposal.json')['operations']), 'the line that waited still does')

    def test_a_daily_makes_one_offer_at_most(self):
        write_file(self.workspace / 'inbox' / 'done' / '2026-01' / 'supplier.md', 'The supplier answers on Mondays.\n')
        self.assertIn('from before the wiki', self.daily(FIRST))
        self.assertFalse(self.offers(FIRST), 'the older notes were offered that day')

        self.assertTrue(self.offers(NEXT))
        self.assertIn('Offer the PO, once: design boards.', self.daily(NEXT, 'newtools', 'design boards'))
        self.assertIsNone(self.next_one(NEXT), 'a tool was offered that day')

        later = '2026-03-13T10:00:00+01:00'
        self.found(('The first plan', 'doc-1', '2025-11-03', 'tablet'), subject='branch-tablets', now=later)
        self.assertNotIn('ticket wall', self.daily(later, 'newtools', 'ticket wall'))
        self.assertIn('Offer the PO, once: ticket wall.', self.daily('2026-03-14T10:00:00+01:00', 'newtools', 'ticket wall'))

    def test_no_older_document_is_offered_in_the_tour_nor_while_the_documents_are_off_nor_beside_a_question_of_the_installation(self):
        asked = self.workspace / 'state' / 'install-questions.json'
        edit_json(asked, lambda kept: kept.update(tour=True))
        self.assertFalse(self.offers(FIRST), 'in the tour')
        edit_json(asked, lambda kept: kept.update(tour=False))
        self.assertTrue(self.offers(FIRST))
        edit_json(asked, lambda kept: kept['questions'].update(backup={'state': 'skipped', 'times': 1}))
        self.assertFalse(self.offers(FIRST), 'the backup is asked')
        self.daily(FIRST, 'declined', 'backup')
        self.assertFalse(self.offers(FIRST), 'the backup was asked that day')

        connect(self.workspace, {'documents': {'mode': 'connector', 'connector': 'other-shelf'}})
        self.assertIn('is not proven here', self.run_older('mobile-onboarding', now=NEXT))
        connect(self.workspace, {'documents': {'mode': 'off'}})
        plan(self, self.workspace, NEXT)
        self.assertFalse(self.offers(NEXT), 'the documents are off')


class ProblemReportTests(unittest.TestCase):
    def test_a_problem_report_holds_no_name_of_a_document_even_one_the_workspace_never_held(self):
        workspace = workspace_with_subject(self)
        _, text = report(self, workspace, "Message 1: 'documents: salary review of the team, doc-9' is no file of a folder\n"
                                          'could not read documents: redundancy plan, doc-7\nthe file is locked\n')
        for name in ('salary', 'review of the team', 'doc-9', 'redundancy', 'doc-7'):
            self.assertNotIn(name, text)
        self.assertIn('is no file of a folder', text)
        self.assertIn('the file is locked', text)
        _, text = report(self, workspace, '1. pension of the head of sales, of 2025-10-01 [d7]\ndocuments: "salary grid" of march, d9 failed\n'
                                          'documents:redundancy plan, d9\n{"where": "documents: merger \\"draft\\" plan, d9"}\n')
        for name in ('pension', 'head of sales', 'd7', 'salary', 'march', 'd9', 'redundancy', 'merger', 'draft', 'plan'):
            self.assertNotIn(name, text)


if __name__ == '__main__':
    unittest.main()
