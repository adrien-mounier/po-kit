"""The documents of the PO as a source of the collect: read by the keywords of the watch lists and by no person, by the time of
their last change, kept with their text when they led to something. Driven as an agent drives them, on Example Bank."""
import json
import re
import unittest

from helpers import (assert_refused, edit_json, po, read_json, read_page, record, record_operation, set_proposal, start, succeeded,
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


class ProblemReportTests(unittest.TestCase):
    def test_a_problem_report_holds_no_name_of_a_document_even_one_the_workspace_never_held(self):
        workspace = workspace_with_subject(self)
        _, text = report(self, workspace, "Message 1: 'documents: salary review of the team, doc-9' is no file of a folder\n"
                                          'could not read documents: redundancy plan, doc-7\nthe file is locked\n')
        for name in ('salary', 'review of the team', 'doc-9', 'redundancy', 'doc-7'):
            self.assertNotIn(name, text)
        self.assertIn('is no file of a folder', text)
        self.assertIn('the file is locked', text)


if __name__ == '__main__':
    unittest.main()
