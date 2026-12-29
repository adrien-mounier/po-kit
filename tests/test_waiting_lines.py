"""The lines that wait for the PO's answer: a new proposal that forgets one is refused and gives it back, whole; one that the
PO dropped, changed or accepted is not taken for a forgotten one (#175). And a source not covered settles no item (#176)."""
import json
import unittest
from copy import deepcopy

from helpers import (KIT, commit_all, edit_json, git, new_workspace, po, read_json, record_operation, set_collect_proposal, set_proposal,
                     snapshot, start, subject_operation, succeeded, update_operation, workspace_with_subject, write_file, write_json)

TODAY, TOMORROW, THIRD_DAY = '2026-03-10T08:00:00+01:00', '2026-03-11T08:00:00+01:00', '2026-03-12T08:00:00+01:00'
NOTE = {'where': 'inbox/steering-notes.md', 'read_on': '2026-03-10'}


def promise(title, owner='the tech lead', source=NOTE):
    return {**record_operation('commitment', title=title, owner=owner, source=dict(source)), 'interpreted': True}


def collect(at, *operations, **parts):
    return {'collected_at': at, 'sources_read': [{'source': 'notes', 'cutoff': at, 'items': 0}], 'operations': deepcopy(list(operations)), **parts}


class WaitingLinesTests(unittest.TestCase):
    def setUp(self):
        self.workspace = workspace_with_subject(self)
        self.lines = [promise('Send the test plan'), promise('Book the usability lab')]

    def mode(self, mode):
        edit_json(self.workspace / 'settings.json', lambda settings: settings.update(validation_mode=mode))
        commit_all(self.workspace, 'The validation mode')

    def left_waiting(self, mode):
        """The two lines, left waiting by a first collect as this validation mode has it."""
        self.mode(mode)
        set_proposal(self.workspace, collect(TODAY, *self.lines))
        succeeded(self, self.workspace, *(('preview',) if mode == 'all' else ('apply', 'plain')), '-Now', TODAY)

    def pending(self):
        return read_json(self.workspace / 'state' / 'proposal.json')['operations']

    def accepted(self, proposal, now=TOMORROW):
        set_proposal(self.workspace, proposal)
        return succeeded(self, self.workspace, 'preview', '-Now', now).stdout

    def refused(self, proposal, *forgotten):
        set_proposal(self.workspace, proposal)
        before = snapshot(self.workspace)
        for command in (('preview',), ('apply', 'plain'), ('apply',), ('apply', 'none')):
            run = po(self.workspace, *command, '-Now', TOMORROW)
            self.assertEqual(1, run.returncode, f'{command}: {run.stdout}')
            self.assertEqual(len(forgotten), sum(line.startswith('- ') for line in run.stdout.splitlines()), run.stdout)
            for line in forgotten:
                self.assertIn(f'- {line}', run.stdout)
            self.assertEqual(before, snapshot(self.workspace), f'files of the workspace after {command}')
        return run.stdout

    def test_a_line_that_the_next_collect_forgets_is_named_and_given_back_whole_and_nothing_is_written(self):
        for mode in ('all', 'interpreted'):
            with self.subTest(mode=mode):
                self.setUp()
                self.left_waiting(mode)
                first, second = self.pending()

                said = self.refused(collect(TOMORROW, first, promise('Order the devices')), 'Book the usability lab')
                self.assertNotIn('- Send the test plan', said, 'the line carried over')
                given = next(json.loads(line) for line in said.splitlines() if line.startswith('{'))
                self.assertEqual(second, given, 'the line to put back, as it was')

                self.refused(collect(TOMORROW), 'Send the test plan', 'Book the usability lab')
                self.assertIn('Book the usability lab', self.accepted(collect(TOMORROW, first, given, promise('Order the devices'))))

    def test_it_is_told_after_two_collects_and_when_the_proposal_itself_was_deleted(self):
        self.left_waiting('all')
        self.accepted(collect(TOMORROW, *self.lines, promise('Order the devices')))
        self.refused(collect(THIRD_DAY.replace('T08', 'T07'), promise('Order the devices')), 'Send the test plan', 'Book the usability lab')
        (self.workspace / 'state' / 'proposal.json').unlink()
        self.refused({'operations': [update_operation('mobile-onboarding', horizon='next')]},
                     'Send the test plan', 'Book the usability lab', 'Order the devices')

    def test_a_line_that_the_po_accepts_or_drops_through_the_register_tool_is_not_asked_for_again(self):
        for selection in ((), ('1',), ('none',), ('preserve', '1')):
            with self.subTest(selection=selection):
                self.setUp()
                self.left_waiting('interpreted')
                succeeded(self, self.workspace, 'apply', *selection, '-Now', TODAY)
                left = self.pending() if selection[:1] == ('preserve',) else []
                if left:
                    self.refused(collect(TOMORROW), 'Book the usability lab')
                self.accepted(collect(TOMORROW, *left))

    def test_a_line_that_the_po_changes_is_the_same_line_and_one_reworded_is_said_to_be_so(self):
        for mode in ('all', 'interpreted'):
            with self.subTest(mode=mode):
                self.setUp()
                self.left_waiting(mode)
                first, second = self.pending()
                first['fields'].update(title='send the test plan.', due_date='2026-04-01')
                self.accepted(collect(TOMORROW, second, first))
                first['fields']['title'] = 'Send the test plan and its budget'
                self.refused(collect(TOMORROW, second, first), 'send the test plan.')
                said = self.accepted(collect(TOMORROW, second, first, left_out=[{'line': 'Send the test plan', 'why': 'the PO added the budget to it'}]))
                self.assertIn('Left out: send the test plan. (the PO added the budget to it)', said)

    def test_a_new_line_of_the_same_source_never_hides_a_forgotten_one_whatever_words_they_share(self):
        for mode in ('all', 'interpreted'):
            with self.subTest(mode=mode):
                self.setUp()
                self.left_waiting(mode)
                self.refused(collect(TOMORROW, promise('Send the test plan'), promise('Book the train to the usability fair')), 'Book the usability lab')

    def test_of_two_lines_with_one_title_the_one_forgotten_is_given_back(self):
        self.mode('all')
        call, mail = promise('Send the figures'), promise('Send the figures', owner='the architect', source={'where': 'inbox/call.md', 'read_on': '2026-03-10'})
        self.accepted(collect(TODAY, call, mail), TODAY)
        for kept, lost in ((call, mail), (mail, call)):
            said = self.refused(collect(TOMORROW, kept), 'Send the figures')
            self.assertEqual(lost, next(json.loads(line) for line in said.splitlines() if line.startswith('{')))

    def test_a_line_of_another_owner_or_another_note_never_stands_for_the_one_forgotten(self):
        call, decision = {'where': 'inbox/call.md', 'read_on': '2026-03-10'}, {**record_operation('decision', title='Open the pilot', source=dict(NOTE)), 'interpreted': True}
        elsewhere = deepcopy(decision)
        elsewhere['fields']['source'] = call
        for label, waits, new, same in (
                ('another owner, another note', promise('Send the figures'), promise('Send the figures', owner='the analyst', source=call), False),
                ('another owner, the same talk', promise('Send the figures'), promise('Send the figures', owner='the analyst'), False),
                ('no owner to tell them apart, another note', decision, elsewhere, False),
                ('the same owner, told in another note', promise('Send the figures'), promise('Send the figures', source=call), True),
                ('a sign makes another title', promise('Hire a C++ tester'), promise('Hire a C# tester'), False),
                ('the marks of a sentence do not', promise('Book the usability-lab, "today"'), promise('Book the usability lab \u201ctoday\u201d.'), True)):
            for mode in ('all', 'interpreted'):
                with self.subTest(label, mode=mode):
                    self.setUp()
                    self.lines = [waits]
                    self.left_waiting(mode)
                    if same:
                        self.accepted(collect(TOMORROW, new))
                        continue
                    self.assertEqual(waits['fields']['title'], self.refused(collect(TOMORROW, new), waits['fields']['title']).split('\n- ')[1].split('\n')[0])
                    self.accepted(collect(TOMORROW, waits, new))
                    self.accepted(collect(THIRD_DAY, new, left_out=[{'line': waits['fields']['title'], 'why': 'the PO dropped it'}]), THIRD_DAY)

    def test_a_line_taken_out_within_its_own_collect_is_said(self):
        self.mode('all')
        self.accepted(collect(TODAY, *self.lines), TODAY)
        said = self.accepted(collect(TODAY, promise('Send the test plan and its budget')), TODAY)
        self.assertRegex(said, r'(?m)^Left out: Send the test plan \(the proposal does not say why\)$')
        self.assertRegex(said, r'(?m)^Left out: Book the usability lab \(the proposal does not say why\)$')
        self.assertNotIn('Left out', self.accepted(collect(TODAY, promise('Send the test plan and its budget')), TODAY))

    def test_what_the_po_refused_whole_is_dropped_through_the_register_tool_and_no_routine_deletes_the_proposal(self):
        self.mode('all')
        self.accepted({'operations': [subject_operation(title='Branch kiosks')]})
        succeeded(self, self.workspace, 'apply', 'none', '-Now', TODAY)
        self.accepted(collect(TOMORROW))
        for text in [*(KIT / 'routines').rglob('*.md'), KIT / 'workspace-template' / 'AGENTS.md']:
            self.assertNotRegex(text.read_text(encoding='utf-8'), r'(?<![Nn]ever )delete `state/proposal\.json`|or delete it, and end', text.name)

    def test_the_names_of_a_line_given_back_are_taken_out_of_the_problem_report_even_once_it_is_dropped(self):
        self.mode('all')
        line = promise('Settle the Falcone penalty with the whole team of the harbour', owner='Marta Lindqvist')
        self.accepted(collect(TODAY, line, {**update_operation('line 1', due_date='2026-04-01'), 'interpreted': True}), TODAY)
        title = line['fields']['title']
        refusal = self.refused(collect(TOMORROW), title, f'{title} (due_date)')
        for label, text in (('whole', refusal), ('its first lines', '\n'.join(refusal.splitlines()[:2])), ('cut in a line', refusal[:refusal.index('Lindqvist') + 4]),
                            ('its end alone, cut in a line', refusal[refusal.index('Falcone', refusal.index('\n{')):]),
                            ('a long one', 'x\n' * 9000 + refusal)):
            for dropped in (False, True):
                with self.subTest(label, dropped=dropped):
                    self.setUp()
                    self.mode('all')
                    self.accepted(collect(TODAY, line), TODAY)
                    error = self.workspace / 'state' / 'problem-error.txt'
                    if dropped:
                        self.accepted(collect(TOMORROW, left_out=[{'line': title, 'why': 'the PO dropped it'}]))
                        succeeded(self, self.workspace, 'apply', '-Now', TOMORROW)
                    write_file(error, text)
                    run = start(self.workspace / 'tools' / 'problem_report.py', '--step', 'apply', '--agent', 'the fake agent', '--error-file', error)
                    self.assertEqual(0, run.returncode, run.stdout)
                    said = (self.workspace / 'state' / 'problem-report.md').read_text(encoding='utf-8')
                    self.assertIn('[name]', said)
                    self.assertNotRegex(said, '(?i)Falcone|Marta|Lind|harbour')
                    if 'its end' not in label:
                        self.assertIn('Proposal refused. Nothing was written.', said)
                        self.assertIn('leaves out line(s)', said)  # A machine named as pc4it9x has "It" taken for its name.
                        self.assertIn('"operations"', said)

    def test_after_an_apply_that_was_killed_once_it_had_recorded_its_lines_they_are_not_asked_for(self):
        self.left_waiting('interpreted')
        journal = self.workspace / '.git' / 'po-kit-apply' / 'journal.json'
        write_json(journal, {'head': git(self.workspace, 'rev-parse', 'HEAD~1').strip(), 'kept': {}, 'notes': [], 'copied': []})
        set_proposal(self.workspace, {'operations': [self.lines[1]]})
        self.accepted({'operations': [self.lines[1]]})

    def test_one_that_the_po_dropped_in_conversation_is_left_out_with_their_word_which_the_preview_shows_and_only_that_one(self):
        self.left_waiting('all')
        dropped = {'line': 'Book the usability lab', 'why': 'the PO said the lab is no longer needed'}
        self.refused(collect(TOMORROW, left_out=[dropped]), 'Send the test plan')
        for wrong in ({'line': 'Book the usability lab'}, {'line': 'Book the usability lab', 'why': ' '}, 'Book the usability lab'):
            self.refused(collect(TOMORROW, self.lines[0], left_out=[wrong]), 'Book the usability lab')
        said = self.accepted(collect(TOMORROW, self.lines[0], left_out=[dropped]))
        self.assertIn('Left out: Book the usability lab (the PO said the lab is no longer needed)', said)
        # Said once: the next collect is not asked again.
        self.accepted(collect(THIRD_DAY, self.lines[0]), THIRD_DAY)
        succeeded(self, self.workspace, 'apply', '-Now', THIRD_DAY)
        self.assertFalse((self.workspace / 'state' / 'proposal.json').exists())

    def test_the_agent_corrects_its_own_lines_freely_within_one_collect_but_not_those_it_carried_over(self):
        self.left_waiting('all')
        own = promise('Order the devices')
        self.accepted(collect(TOMORROW, *self.lines, own))
        self.accepted(collect(TOMORROW, *self.lines))
        self.refused(collect(TOMORROW, self.lines[0]), 'Book the usability lab')

    def test_a_subject_shown_in_conversation_is_corrected_freely_and_kept_by_the_next_collect(self):
        self.mode('all')
        kiosks = subject_operation(title='Branch kiosks')
        self.accepted({'operations': [kiosks, promise('Order the devices')]})
        self.accepted({'operations': [kiosks]})
        self.refused(collect(TOMORROW), 'Branch kiosks')
        # Another subject is no correction of this one.
        self.refused({'operations': [subject_operation(title='Card limits')]}, 'Branch kiosks')

    def test_an_update_that_waits_is_followed_too_with_the_line_that_creates_its_record(self):
        self.mode('all')
        mine = promise('Prepare the pilot', owner='the PO')
        effort = {**update_operation('line 1', estimated_effort=1, estimate_reason='A short plan.'), 'interpreted': True}
        horizon = {**update_operation('mobile-onboarding', horizon='next'), 'interpreted': True}
        set_proposal(self.workspace, collect(TODAY, mine, effort, horizon))
        succeeded(self, self.workspace, 'preview', '-Now', TODAY)

        self.refused(collect(TOMORROW, mine, horizon), 'Prepare the pilot (estimated_effort, estimate_reason)')
        self.refused(collect(TOMORROW, mine, effort), 'mobile-onboarding (horizon)')
        self.accepted(collect(TOMORROW, horizon, mine, {**effort, 'id': 'line 2'}))

    def test_an_update_that_the_register_already_holds_is_no_longer_to_carry(self):
        self.mode('all')
        horizon = {**update_operation('mobile-onboarding', horizon='next'), 'interpreted': True}
        set_proposal(self.workspace, collect(TODAY, self.lines[0], horizon))
        succeeded(self, self.workspace, 'preview', '-Now', TODAY)
        path = self.workspace / 'register' / 'subjects' / 'mobile-onboarding.json'
        edit_json(path, lambda subject: subject.update(horizon='next'))
        commit_all(self.workspace, 'As another way recorded it')
        self.accepted(collect(TOMORROW, self.lines[0]))

    def forget(self, words, note=None, corrected=None):
        """What the PO takes back, with the raw note that says it, once shown, agreed to and corrected by hand in the proposal."""
        if note:
            write_file(self.workspace / 'raw' / '2026-03-10-note.md', note)
        write_json(self.workspace / 'state' / 'forget.json', {'words': [words], 'remove': [{'file': 'raw/2026-03-10-note.md', 'whole': True}] if note else []})
        shown = succeeded(self, self.workspace, 'wiki', 'forget', '-Now', TODAY).stdout
        if corrected:
            set_proposal(self.workspace, corrected)
        succeeded(self, self.workspace, 'wiki', 'forget', next(line.split()[-1] for line in shown.splitlines() if line.startswith('  wiki forget ')), '-Now', TODAY)

    def test_what_the_po_has_forgotten_is_kept_nowhere_and_never_asked_for_again(self):
        raw = {'where': 'raw/2026-03-10-note.md', 'read_on': '2026-03-10'}
        for label, words, line, note in (
                ('written alike', 'usability lab', promise('Book the usability lab'), 'The usability lab costs too much.'),
                ('only its source goes', 'usability lab', promise('Book the room of the tests', source=raw), 'The usability lab costs too much. The room is to book.'),
                ('another apostrophe', "l'enveloppe", promise('Demander l\u2019enveloppe'), "Il faut demander l'enveloppe."),
                ('a no-break space', '40 000 euros', promise('Sign for 40\u00a0000 euros'), 'The lot costs 40 000 euros.')):
            for mode in ('all', 'interpreted'):
                with self.subTest(label, mode=mode):
                    self.setUp()
                    self.lines = [self.lines[0], line]
                    self.left_waiting(mode)
                    kept = self.workspace / '.git' / 'po-kit-waiting.json'
                    title = line['fields']['title']
                    self.assertIn(title, kept.read_text(encoding='utf-8'))
                    self.forget(words, note, corrected=collect(TODAY, self.lines[0]))
                    self.assertNotIn(title, kept.read_text(encoding='utf-8'))
                    self.refused(collect(TOMORROW), 'Send the test plan')
                    self.accepted(collect(TOMORROW, self.lines[0]))

    def test_a_forget_takes_out_its_line_alone_whatever_became_of_the_proposal(self):
        for label in ('deleted', 'forgetful', 'corrected before'):
            with self.subTest(label):
                self.setUp()
                self.left_waiting('all')
                updates = [{**update_operation(line, due_date='2026-04-01'), 'interpreted': True} for line in ('line 1', 'line 2')]
                self.accepted(collect(TODAY, self.lines[1], self.lines[0], *updates), TODAY)
                if label == 'deleted':
                    (self.workspace / 'state' / 'proposal.json').unlink()
                else:
                    set_proposal(self.workspace, collect(TOMORROW, *(self.lines[:1] if label == 'corrected before' else [])))
                kept = self.workspace / '.git' / 'po-kit-waiting.json'
                before = kept.read_bytes()
                write_json(self.workspace / 'state' / 'forget.json', {'words': ['usability lab'], 'remove': []})
                said = succeeded(self, self.workspace, 'wiki', 'forget', '-Now', TODAY).stdout
                self.assertIn('lines that wait', said)
                self.assertIn('\n- Book the usability lab\n', said)
                self.assertEqual(before, kept.read_bytes(), 'nothing goes before the yes of the PO')
                self.forget('usability lab')
                self.assertNotIn('usability lab', kept.read_text(encoding='utf-8'))
                self.refused(collect(THIRD_DAY), 'Send the test plan', 'Send the test plan (due_date)')

    def test_a_list_cut_short_when_the_computer_went_off_stops_nothing_and_is_made_again(self):
        self.left_waiting('all')
        kept = self.workspace / '.git' / 'po-kit-waiting.json'
        for broken in ('{ "lines": [', '', '"text"', '{ "lines": [ 1 ], "read": 2 }'):
            kept.write_text(broken, encoding='utf-8')
            self.accepted(collect(TODAY, *self.lines))
            self.assertEqual(2, len(read_json(kept)['lines']))


class MessageThatWaitsTests(unittest.TestCase):
    """The mail of the tech lead, watched by a subject; every line waits for the PO."""

    def setUp(self):
        self.workspace = new_workspace(self)
        edit_json(self.workspace / 'connections.json', lambda connections: connections.update(mail={'mode': 'folder', 'folder': 'exports/mail'}))
        edit_json(self.workspace / 'settings.json', lambda settings: settings.update(validation_mode='all'))
        commit_all(self.workspace, 'The mail, and every line waits')
        set_proposal(self.workspace, {'operations': [subject_operation(watch_list={'people': ['the tech lead']})]})
        succeeded(self, self.workspace, 'apply', '-Now', '2026-03-09T08:00:00+01:00')
        self.mails = {}
        for name, when in (('plan', '2026-03-09T10:00:00+01:00'), ('menu', '2026-03-09T11:00:00+01:00')):
            where = f'exports/mail/received/{name}.txt'
            write_file(self.workspace / where, f'From: the tech lead\nTo: the PO\nDate: {when}\nSubject: The {name}\n\nI will send the test plan by 2026-03-20.\n')
            self.mails[name] = {'id': f'{where}@{when}', 'when': when, 'where': where}

    def select(self, now, *names):
        plan = json.loads(succeeded(self, self.workspace, 'readiness', 'refresh', '-Now', now).stdout)
        scope = next(scope['id'] for scope in plan['scopes'] if scope['source'] == 'mail')
        write_json(self.workspace / 'state' / 'mail-matches.json', [{**self.mails[name], 'scope': scope} for name in names])
        return json.loads(succeeded(self, self.workspace, 'select', 'mail', 'state/mail-matches.json', scope, '-Now', now).stdout)

    def proposal(self, now, receipt, *operations, **parts):
        kept = [{'where': self.mails['plan']['where'], 'said_by': 'the tech lead', 'said_on': '2026-03-09', 'about': 'the test plan'}] if operations else []
        return collect(now, *operations, scope_reads=[receipt] if receipt else [], messages=kept, **parts)

    def line(self):
        return promise('Send the test plan', source={'where': self.mails['plan']['where'], 'read_on': '2026-03-10'})

    def test_a_mail_whose_line_waits_is_not_opened_again_until_it_changes_and_stays_read_once_the_po_answered(self):
        first = self.select(TODAY, 'plan', 'menu')
        self.assertEqual(2, len(first['selected']))
        set_proposal(self.workspace, self.proposal(TODAY, first['scope_read'], self.line()))
        succeeded(self, self.workspace, 'preview', '-Now', TODAY)

        second = self.select(TOMORROW, 'plan', 'menu')
        self.assertEqual([self.mails['menu']['where']], [item['where'] for item in second['selected']], 'to open: the line of the other waits')
        self.assertEqual([self.mails['plan']['where']], second['already_waiting'])
        self.assertEqual(2, second['scope_read']['items'], 'both are settled once the proposal is applied')

        # A later version of the same item says something new.
        old = dict(self.mails['plan'])
        self.mails['plan'].update(id=f"{old['where']}@2026-03-10T20:00:00+01:00", when='2026-03-10T20:00:00+01:00')
        self.assertEqual(2, len(self.select(TOMORROW, 'plan', 'menu')['selected']))
        self.mails['plan'] = old

        set_proposal(self.workspace, self.proposal(TOMORROW, second['scope_read'], self.line()))
        third = self.select(THIRD_DAY, 'plan', 'menu')
        self.assertEqual([self.mails['plan']['where']], third['already_waiting'], 'on the third day too')
        succeeded(self, self.workspace, 'apply', '-Now', THIRD_DAY)
        self.assertEqual([], self.select(THIRD_DAY.replace('T08', 'T09'), 'plan', 'menu')['selected'])

    def test_nor_after_a_day_when_the_mail_could_not_be_read(self):
        first = self.select(TODAY, 'plan')
        set_proposal(self.workspace, self.proposal(TODAY, first['scope_read'], self.line()))
        succeeded(self, self.workspace, 'preview', '-Now', TODAY)
        set_proposal(self.workspace, self.proposal(TOMORROW, None, self.line(), sources_not_covered=['mail']))
        succeeded(self, self.workspace, 'preview', '-Now', TOMORROW)
        third = self.select(THIRD_DAY, 'plan', 'menu')
        self.assertEqual([self.mails['plan']['where']], third['already_waiting'])
        self.assertEqual([self.mails['menu']['where']], [item['where'] for item in third['selected']])

    def test_a_source_not_covered_settles_no_mail_which_is_selected_again(self):
        found = self.select(TODAY, 'plan')
        set_proposal(self.workspace, self.proposal(TODAY, found['scope_read'], sources_not_covered=['mail']))
        before = snapshot(self.workspace)
        for command in ('preview', 'apply'):
            run = po(self.workspace, command, '-Now', TODAY)
            self.assertEqual(1, run.returncode, run.stdout)
            self.assertIn("'mail' is in sources_not_covered", run.stdout)
            self.assertIn("take out of 'scope_reads'", run.stdout)
        self.assertEqual(before, snapshot(self.workspace))

        set_proposal(self.workspace, self.proposal(TODAY, None, sources_not_covered=['mail']))
        succeeded(self, self.workspace, 'apply', '-Now', TODAY)
        self.assertEqual(1, len(self.select(TOMORROW, 'plan')['selected']), 'offered again at the next daily')

        # A search that found nothing was made; and a source read in part is not one that was not covered.
        set_proposal(self.workspace, self.proposal(TOMORROW, self.select(TOMORROW)['scope_read'], sources_not_covered=['mail']))
        succeeded(self, self.workspace, 'preview', '-Now', TOMORROW)
        set_proposal(self.workspace, self.proposal(TOMORROW, self.select(TOMORROW, 'plan')['scope_read'], sources_not_covered=['tracker']))
        succeeded(self, self.workspace, 'preview', '-Now', TOMORROW)

    def test_nor_does_a_source_without_watches(self):
        workspace = new_workspace(self)
        edit_json(workspace / 'connections.json', lambda connections: connections.update(mail={'mode': 'folder', 'folder': 'exports/mail'}))
        commit_all(workspace, 'The mail')
        set_collect_proposal(workspace, TODAY, ['mail'], ['mail'])
        run = po(workspace, 'preview', '-Now', TODAY)
        self.assertEqual(1, run.returncode)
        self.assertIn("take out of 'sources_read'", run.stdout)


if __name__ == '__main__':
    unittest.main()
