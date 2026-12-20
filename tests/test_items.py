"""The blocks of the morning page that need the agent's judgement: Do first and the messages awaiting
the PO's reply, which the agent leaves in state/morning.json beside its notes on the meetings, and the
reminders and nudges for what others owe the PO. The backlog alerts are in test_alerts.py. Ported
from items.tests.ps1."""
import json
import re
import unittest

from helpers import applied, new_workspace, po, read_json, record_operation, set_proposal, subject_operation, update_operation, write_json
from test_morning import block, block_order, button, count, first_match, read_page, text

# Monday 2 March 2026.
NOW = '2026-03-02T07:12:00+01:00'


def action(html_block, number):
    """The HTML of one action of Do first, by its number."""
    return first_match(f'(?is)<li id="first-{number}">.*?</li>', html_block)


def row(html_text, record):
    """The HTML of the line of a ruled block that names a record."""
    return first_match(f'(?is)<li class="row[^"]*"[^>]*>(?:(?!</li>).)*(<span class="ref-id">|<span class="ref">){record}</span>.*?</li>', html_text)


def set_items(workspace, items):
    write_json(workspace / 'state' / 'morning.json', items)


def items_workspace(test):
    """A workspace of Example Bank seen on Monday 2 March 2026:
      C-2026-001  the PO owes the sponsor, due Thu 26 Feb: late
      C-2026-002  the PO owes, due Thu 5, 2 days of effort, not started: to start today
      C-2026-003  the tech lead owes the PO, due Fri 27 Feb: late
      C-2026-004  the architect owes the PO, due Wed 4: within three working days
      C-2026-005  the data lead owes the PO, due Thu 5: within three working days
      C-2026-006  the head of payments owes the PO, due Fri 6: beyond three working days
      D-2026-001  pending, awaited from the PO by Wed 4
      D-2026-002  taken: the paper form is dropped"""
    workspace = new_workspace(test)
    c = lambda **fields: record_operation('commitment', subject='line 1', **fields)
    d = lambda **fields: record_operation('decision', subject='line 1', **fields)
    set_proposal(workspace, {'operations': [
        subject_operation(watch_list={'people': ['the tech lead'], 'keywords': ['onboarding'], 'tracker_projects': ['ONB'], 'chat_channels': ['onboarding squad']}),
        c(title='Send the onboarding figures', owner='the PO', owed_to='the sponsor', due_date='2026-02-26'),
        c(title='Review the target journey', owner='the PO', due_date='2026-03-05', estimated_effort=2),
        c(title='Deliver the test accounts', owner='the tech lead', owed_to='the PO', due_date='2026-02-27'),
        c(title='Send the hosting options', owner='the architect', owed_to='the PO', due_date='2026-03-04'),
        c(title='Share the test dataset', owner='the data lead', owed_to='the PO', due_date='2026-03-05'),
        c(title='Confirm the rates', owner='the head of payments', owed_to='the PO', due_date='2026-03-06'),
        d(title='Choose the pilot branches', needed_from='the PO', needed_by='2026-03-04'),
        d(title='Drop the paper form', status='taken', decided_by='the sponsor')]})
    applied(test, workspace, '-Today', '2026-03-02')
    return workspace


def set_sources(test, workspace, read):
    """Declares mail, the tracker and chat read from folders, and leaves a collect that read these."""
    connections = read_json(workspace / 'connections.json')
    for source in ('mail', 'tracker', 'chat'):
        connections[source] = {'mode': 'folder', 'folder': f'exports\\{source}'}
    write_json(workspace / 'connections.json', connections)
    scoped_collect(test, workspace, read, '2026-03-02T06:50:00+01:00')


def scoped_collect(test, workspace, read, at):
    """Synthetic settled scope evidence for renderer tests. A global legacy cursor cannot certify newly
    mapped watches."""
    run = po(workspace, 'readiness', 'refresh', '-Now', at)
    test.assertEqual(0, run.returncode, f'readiness, {run.stdout}')
    plan = json.loads(run.stdout)
    proof = workspace / 'state' / 'test-proof.json'
    for probe in (probe for probe in plan['probes_needed'] if probe['source'] in read):
        write_json(proof, {'source': probe['source'], 'capability': probe['capability'], 'identity': probe['identity'], 'status': 'supported',
                           'evidence': 'Synthetic bounded renderer fixture', 'tested_at': at, 'bounded': True, 'matched_only': True})
        proved = po(workspace, 'readiness', 'capability', proof, '-Now', at)
        test.assertEqual(0, proved.returncode, f'capability, {proved.stdout}')
    empty = workspace / 'state' / 'test-empty-matches.json'
    write_json(empty, [])
    receipts = []
    for scope in (scope for scope in plan['scopes'] if scope['source'] in read):
        selection = po(workspace, 'select', scope['source'], empty, scope['id'], '-Now', at)
        test.assertEqual(0, selection.returncode, f'scope selection, {selection.stdout}')
        receipts.append(json.loads(selection.stdout)['scope_read'])
    set_proposal(workspace, {'operations': [], 'collected_at': at, 'scope_reads': receipts,
                             'sources_read': [{'source': 'notes', 'cutoff': at, 'items': 0}],
                             'sources_not_covered': [source for source in ('mail', 'tracker', 'chat') if source not in read]})
    run = po(workspace, 'apply', '-Now', at)
    test.assertEqual(0, run.returncode, f'exit code of the collect, with output: {run.stdout}')


class ItemsTests(unittest.TestCase):
    def morning(self, workspace):
        run = po(workspace, 'morning', '-Now', NOW)
        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        return run

    def test_do_first_opens_the_white_sheet_left_of_the_meetings_and_the_blocks_follow_in_the_order_of_the_spec(self):
        """Ported from items.tests.ps1."""
        workspace = items_workspace(self)

        self.morning(workspace)

        page = read_page(workspace)
        self.assertEqual('first owe owed decisions messages backlog start sort', block_order(page), 'blocks of the page, in order')
        self.assertRegex(page, '(?is)<details class="review-suggestions" open><summary>Suggestions for the review</summary><section class="block pg" id="first"',
                         'Do first among the suggestions for the review, under the day')

    def test_do_first_shows_the_actions_the_agent_wrote_numbered_each_with_one_line_of_why_and_a_filled_button(self):
        """Ported from items.tests.ps1: a record's own button, or the one an action gives."""
        workspace = items_workspace(self)
        set_items(workspace, {'first': [
            {'record': 'C-2026-002', 'title': 'Start the target journey review', 'why': 'Due Thursday, two days of work [C-2026-002].'},
            {'record': 'C-2026-003', 'title': 'Chase the tech lead for the test accounts', 'why': 'The pilot waits on them.', 'button': 'Ignored', 'ask': 'Ignored'},
            {'title': 'Prepare the 14:00 with Harbour Bank', 'why': 'They will ask for the pilot scope.', 'button': 'Brief me', 'ask': 'Brief me for the 14:00 with Harbour Bank'}]})

        self.morning(workspace)

        first = block(read_page(workspace), 'first')
        self.assertEqual('3 action(s)', count(first), 'counts of Do first')
        self.assertRegex(action(first, 1), '(?is)<span class="pick" aria-hidden="true">1</span>\\s*<div><p class="a-title"><span class="sr">1\\. </span>Start the target journey review</p>'
                                           '<p class="a-why">Due Thursday, two days of work \\(<span class="id">C-2026-002</span>\\)\\.</p></div>', 'the first action, its record shown discreetly')
        self.assertEqual('What it needs | Tell me what C-2026-002 needs: Review the target journey', button(action(first, 1)), 'the button of a commitment to start')
        self.assertRegex(action(first, 1), '(?i)<button class="ask btn strong"', 'a filled button')
        self.assertEqual('Draft reminder | Draft the reminder for C-2026-003', button(action(first, 2)), 'the button of a commitment owed late, whatever the action gives')
        self.assertEqual('Brief me | Brief me for the 14:00 with Harbour Bank', button(action(first, 3)), 'the button an action without a record gives')

    def test_an_action_about_a_record_no_longer_awaited_gets_no_button_that_says_it_is_still_awaited(self):
        """Ported from items.tests.ps1: the action's own button, or a neutral one."""
        workspace = items_workspace(self)
        set_items(workspace, {'first': [
            {'record': 'D-2026-002', 'title': 'Tell the branches the paper form is dropped', 'why': 'Taken by the sponsor [D-2026-002].'},
            {'record': 'D-2026-002', 'title': 'Announce the paper form is dropped', 'why': 'The branches ask.', 'button': 'Draft the note',
             'ask': 'Draft the note to the branches on D-2026-002'}]})

        self.morning(workspace)

        first = block(read_page(workspace), 'first')
        self.assertEqual('Show it | Show me D-2026-002: Drop the paper form', button(action(first, 2)), 'the neutral button of a decision taken')
        self.assertEqual('Draft the note | Draft the note to the branches on D-2026-002', button(action(first, 3)), 'the button the action gives, for a decision taken')
        self.assertNotRegex(first, '(?i)still waiting for', f'a decision taken is said to be still waiting: {first}')

    def test_the_reference_of_a_line_shows_its_subject_and_its_identifier_apart(self):
        """Ported from items.tests.ps1: so that a long subject is cut and the identifier never is."""
        workspace = items_workspace(self)

        po(workspace, 'morning', '-Now', NOW)

        self.assertRegex(row(block(read_page(workspace), 'owe'), 'C-2026-001'),
                         '(?i)<span class="ref"><span class="subj">mobile-onboarding</span> &middot; <span class="ref-id">C-2026-001</span></span>', 'the reference of a line')

    def test_a_commitment_of_the_po_to_start_today_or_late_to_start_not_started_is_always_among_the_actions(self):
        """Ported from items.tests.ps1: first, in the page's words, when the agent left it out."""
        workspace = items_workspace(self)
        set_items(workspace, {'first': [
            {'record': 'C-2026-003', 'title': 'Chase the tech lead', 'why': 'The pilot waits.'},
            {'record': 'D-2026-001', 'title': 'Choose the pilot branches', 'why': 'Awaited from you by Wednesday.'},
            {'record': 'C-2026-001', 'title': 'Send the figures', 'why': 'Late.'}]})

        run = self.morning(workspace)

        first = block(read_page(workspace), 'first')
        self.assertEqual('1 1. Review the target journey Due Thu 5, 2 d of work, not started: today is the latest start. What it needs',
                         text(action(first, 1)), 'the action to start today')
        records = [first_match('(?i)(C|D)-2026-00\\d', button(action(first, number)) or '') for number in (2, 3)]
        self.assertEqual('C-2026-003 D-2026-001', ' '.join(record for record in records if record), "the agent's actions after it, up to three")
        self.assertFalse(action(first, 4), 'a fourth action')
        self.assertRegex(run.stdout, '(?im)^Start today: Review the target journey \\[C-2026-002\\]$', 'what morning prints')

        # Late to start, it says so in red.
        set_proposal(workspace, {'operations': [update_operation('C-2026-002', due_date='2026-03-04')]})
        po(workspace, 'apply', '-Today', '2026-03-02')
        po(workspace, 'morning', '-Now', NOW)
        self.assertRegex(action(block(read_page(workspace), 'first'), 1),
                         '(?i)<p class="a-why"><span class="late"><svg class="i" aria-hidden="true"><use href="#i-alert"/></svg> Due Wed 4, 2 d of work, not started: '
                         'the latest start was Fri 27\\.</span></p>', 'an action late to start')

    def test_an_item_has_its_button_once_in_its_highest_block_elsewhere_its_line_keeps_its_place_with_a_pointer_to_that_block(self):
        """Ported from items.tests.ps1."""
        workspace = items_workspace(self)
        set_items(workspace, {'first': [{'record': 'C-2026-003', 'title': 'Chase the tech lead', 'why': 'The pilot waits.'}]})

        po(workspace, 'morning', '-Now', NOW)

        page = read_page(workspace)
        owed = row(block(page, 'owed'), 'C-2026-003')
        self.assertRegex(owed, '(?i)<span class="act"><a class="up" href="#first-2"><span class="pick" aria-hidden="true">2</span><span>In Do first<span class="sr">, number 2</span>'
                               '</span><svg class="i" aria-hidden="true"><use href="#i-up"/></svg></a></span>', 'the line owed points to Do first')
        self.assertNotRegex(owed, '(?i)<button', 'the line owed has a second button')
        self.assertRegex(row(block(page, 'start'), 'C-2026-002'), '(?i)<a class="up" href="#first-1">', 'Start soon points to Do first')
        self.assertRegex(row(block(page, 'owe'), 'C-2026-002'), '(?i)<a class="up" href="#first-1">', 'What you owe points to Do first')
        self.assertRegex(row(block(page, 'decisions'), 'D-2026-001'), '(?i)<button class="ask btn"', 'a decision in no higher block keeps its button')

    def test_a_commitment_under_start_soon_and_not_in_do_first_keeps_its_button_there_and_what_you_owe_points_to_it(self):
        """Ported from items.tests.ps1."""
        workspace = items_workspace(self)
        set_proposal(workspace, {'operations': [update_operation('C-2026-002', due_date='2026-03-06')]})
        po(workspace, 'apply', '-Today', '2026-03-02')

        po(workspace, 'morning', '-Now', NOW)

        page = read_page(workspace)
        self.assertRegex(row(block(page, 'start'), 'C-2026-002'), '(?i)<li class="row prow start is-soon" id="start-C-2026-002">(?s:.*)<button class="ask btn"',
                         'Start soon keeps the button, in amber for this week')
        self.assertRegex(row(block(page, 'owe'), 'C-2026-002'), '(?i)<a class="up" href="#start-C-2026-002"><span>In Start soon</span>', 'What you owe points to Start soon')

    def test_a_file_of_items_that_cites_a_missing_or_superseded_record_is_refused(self):
        """Ported from items.tests.ps1: Do first and the messages say they could not be written, and
        morning prints why."""
        workspace = items_workspace(self)
        set_items(workspace, {'first': [{'record': 'C-2026-099', 'title': 'Chase', 'why': 'Late.'}], 'messages': []})

        run = self.morning(workspace)

        page = read_page(workspace)
        first = block(page, 'first')
        # A warning of a block's count moves to the block's source limits, which the count leads to.
        self.assertEqual('1 action(s)', count(first), 'counts of Do first')
        self.assertRegex(first, '(?i)Review the target journey', 'the action to start today stays')
        self.assertRegex(first, '(?i)<p class="refused warn"><svg class="i" aria-hidden="true"><use href="#i-warn"/></svg> The agent&#39;s notes are not shown: '
                                'C-2026-099 is not in the register\\.</p>', 'why, as a warning, not in red')
        self.assertRegex(page, '(?is)id="source-limits-first">.*?<span class="warn"><svg class="i" aria-hidden="true"><use href="#i-warn"/></svg> could not be written</span>',
                         'Do first says it could not be written, as a warning, not in red')
        self.assertNotRegex(page, '(?i)class="late">[^<]*(<svg[^>]*><use[^>]*/></svg>)? ?(could not be written|not read)',
                            'a block not written or a source not read is said in red')
        self.assertRegex(page, '(?is)id="source-limits-messages">.*?<span class="warn"><svg class="i" aria-hidden="true"><use href="#i-warn"/></svg> could not be written</span>',
                         'what the messages say')
        self.assertRegex(run.stdout, '(?im)^Not verified: state\\\\morning\\.json\\..*\\n- C-2026-099 is not in the register\\.$', 'what morning prints')

    def test_an_action_that_names_no_record_and_gives_no_button_and_request_is_refused(self):
        """Ported from items.tests.ps1."""
        workspace = items_workspace(self)
        set_items(workspace, {'first': [{'title': 'Think about it', 'why': 'Because.'}]})

        run = po(workspace, 'morning', '-Now', NOW)

        self.assertRegex(run.stdout, '(?im)^- Action 1 of first names no record and gives no button and ask\\.$', 'what morning prints')

    def test_without_the_agents_file_the_blocks_of_the_agent_say_it_wrote_nothing_for_them(self):
        """Ported from items.tests.ps1."""
        workspace = items_workspace(self)

        po(workspace, 'morning', '-Now', NOW)

        page = read_page(workspace)
        self.assertEqual('1 action(s), the agent wrote nothing for it', count(block(page, 'first')), 'counts of Do first')
        self.assertEqual('the agent wrote nothing for it', count(block(page, 'backlog')), 'counts of the backlog alerts')

    def test_the_messages_awaiting_the_pos_reply_are_a_line_each_the_oldest_first(self):
        """Ported from items.tests.ps1: with who asked, where and a button to draft the reply; a source
        not read is said."""
        workspace = items_workspace(self)
        set_sources(self, workspace, ['mail', 'chat', 'tracker'])
        set_items(workspace, {'messages': [
            {'source': 'chat', 'from': 'the tech lead', 'where': 'onboarding squad', 'sent': '2026-03-02T06:15:00+01:00', 'text': 'Can you confirm the pilot branches?'},
            {'source': 'mail', 'from': 'the architect', 'where': 'Hosting options', 'sent': '2026-02-27T16:40:00+01:00', 'text': 'Which hosting do you prefer?'}]})

        po(workspace, 'morning', '-Now', NOW)

        messages = block(read_page(workspace), 'messages')
        self.assertEqual('1 in mail, 1 in chat', count(messages), 'counts of the messages')
        self.assertEqual('Fri 27 16:40 Which hosting do you prefer? from the architect in Hosting options mail Draft reply 06:15 Can you confirm the pilot branches? '
                         'from the tech lead in onboarding squad chat Draft reply', text(re.sub('(?is)^.*?</h2>', '', messages, count=1)), 'the lines')
        self.assertEqual('Draft reply | Draft my reply to the tech lead in onboarding squad: Can you confirm the pilot branches?',
                         button(re.sub('(?is)^.*?onboarding squad', '', messages, count=1)), 'the button of a message')

        # Chat off, the block says it was not read rather than disappearing.
        connections = read_json(workspace / 'connections.json')
        connections['chat'] = {'mode': 'off'}
        write_json(workspace / 'connections.json', connections)
        set_items(workspace, {'messages': []})
        scoped_collect(self, workspace, ['mail', 'tracker'], '2026-03-02T07:00:00+01:00')
        po(workspace, 'morning', '-Now', NOW)
        self.assertEqual('none', count(block(read_page(workspace), 'messages')), 'counts with chat off')

    def test_a_reminder_is_offered_for_what_is_owed_late_a_nudge_for_what_is_due_within_three_working_days_with_no_sign_of_progress(self):
        """Ported from items.tests.ps1: morning prints them."""
        workspace = items_workspace(self)
        set_items(workspace, {'progress': {'C-2026-005': 'the data lead shared a first extract on Friday'}})

        run = po(workspace, 'morning', '-Now', NOW)

        owed = block(read_page(workspace), 'owed')
        self.assertEqual('Draft reminder | Draft the reminder for C-2026-003', button(row(owed, 'C-2026-003')), 'late')
        self.assertEqual('Nudge | Draft a nudge for C-2026-004', button(row(owed, 'C-2026-004')), 'due within three working days')
        self.assertEqual('Show it | Show me where C-2026-005 stands', button(row(owed, 'C-2026-005')), 'due within three working days, with a sign of progress')
        self.assertRegex(row(owed, 'C-2026-005'), '(?i)<span class="who">from the data lead, progress: the data lead shared a first extract on Friday</span>', 'the sign of progress')
        self.assertEqual('Show it | Show me where C-2026-006 stands', button(row(owed, 'C-2026-006')), 'due beyond three working days')
        self.assertRegex(run.stdout, '(?im)^Reminder to offer: Deliver the test accounts \\[C-2026-003\\], from the tech lead, due 2026-02-27\\.$', 'the reminder printed')
        self.assertRegex(run.stdout, '(?im)^Nudge to offer: Send the hosting options \\[C-2026-004\\], from the architect, due 2026-03-04\\.$', 'the nudge printed')
        self.assertNotRegex(run.stdout, '(?i)C-2026-005\\], from', 'a commitment with progress is offered')


if __name__ == '__main__':
    unittest.main()
