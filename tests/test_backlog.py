"""The change proposal for the tracker: the agent only creates a ticket or edits its text, one change at
a time, once the PO has approved that exact change; every applied change is logged. Ported from
backlog.tests.ps1."""
import hashlib
import subprocess
import unittest

from helpers import (KIT, applied, changed, new_workspace, po, read_json, set_proposal, snapshot, subject_operation, workspace_with_week,
                     write_file, write_json)
from test_intake import commit_all
from test_subject import set_settings
from test_view import committed, unsaved

TICKET = 'Key: ONB-142\nProject: ONB\nTitle: Scan screen\nStatus: In progress\n\nThe customer scans an identity document.\n'
CHANGES = 'state/backlog-changes.json'


def backlog_workspace(test, tracker=None):
    """A workspace whose tracker is declared as given, read from a folder of exported tickets by
    default, with one ticket: ONB-142."""
    workspace = new_workspace(test)
    connections = read_json(workspace / 'connections.json')
    connections['tracker'] = tracker or {'mode': 'folder', 'folder': 'exports/tracker'}
    write_json(workspace / 'connections.json', connections)
    write_file(workspace / 'exports' / 'tracker' / 'ONB-142.txt', TICKET)
    return workspace


def change(**fields):
    """One valid change: an edit of the title of ONB-142, approved by the PO; fields works as in
    subject_operation."""
    return changed({'id': '1', 'kind': 'edit', 'ticket': 'ONB-142', 'field': 'title', 'before': 'Scan screen', 'after': 'Identity document scan screen',
                    'reason': 'The title does not say what is scanned.', 'source': {'where': 'the PO, in conversation', 'read_on': '2026-03-02'},
                    'state': 'approved'}, fields)


def create(**fields):
    """A change that creates a ticket in project ONB; fields works as in subject_operation."""
    return change(**{'kind': 'create', 'ticket': None, 'field': None, 'before': None, 'project': 'ONB', **fields})


def set_changes(test, workspace, *changes, shown=False):
    """Leaves the change proposal; shown has backlog show give each change to the PO, as the routine
    does before the PO approves it."""
    write_json(workspace / CHANGES, {'changes': list(changes)})
    if shown:
        for each in changes:
            run = po(workspace, 'backlog', 'show', each['id'])
            test.assertEqual(0, run.returncode, f"exit code of backlog show {each['id']}, with output: {run.stdout}")


def read_changes(workspace):
    return read_json(workspace / CHANGES)['changes']


def code(workspace, id='1'):
    """The approval code backlog show printed for a change, as the PO gives it back: the first six
    characters of its fingerprint, in upper case."""
    return next(each for each in read_changes(workspace) if each['id'] == id)['shown'][:6].upper()


def other_than_changes(files):
    """A snapshot without the change proposal."""
    return {name: content for name, content in files.items() if name != CHANGES}


def read_log(workspace):
    return read_json(workspace / 'state' / 'backlog-log.json')['applied']


def kit_text(*parts):
    return KIT.joinpath(*parts).read_text(encoding='utf-8')


class BacklogTests(unittest.TestCase):
    def test_backlog_check_accepts_a_change_proposal_that_creates_a_ticket_and_edits_the_text_of_another(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        set_changes(self, workspace, change(), create(id='2', state='proposed', after={
            'title': 'Branch finder', 'description': 'The customer finds the nearest branch.', 'acceptance criteria': 'Given a postcode, the three nearest branches are listed.'}))

        run = po(workspace, 'backlog', 'check')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?m)^Change proposal: 2 change\(s\), valid\.', 'output')

    def test_backlog_show_gives_one_change_as_the_exact_text_before_and_after_lines_kept_and_writes_nothing_but_the_fingerprint_of_that_text_on_the_change(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        set_changes(self, workspace,
                    change(field='description', before='The customer scans an identity document.',
                           after='The customer scans an identity document.\nThe scan is checked before the account opens.'),
                    create(id='2', state='proposed', after={'title': 'Branch finder', 'acceptance criteria': 'Given a postcode, the three nearest branches are listed.'}))
        proposed = read_changes(workspace)
        before = snapshot(workspace)

        run = po(workspace, 'backlog', 'show', '1')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        shown = ('Change 1: edit ticket ONB-142, field Description\nWhy: The title does not say what is scanned.\nSource: the PO, in conversation, read on 2026-03-02\n\n'
                 'Text before:\nThe customer scans an identity document.\n\nText after:\nThe customer scans an identity document.\nThe scan is checked before the account opens.')
        # The fingerprint is the SHA-256 of the text shown; its first six characters are the code the
        # PO answers with to approve that exact text.
        fingerprint = hashlib.sha256(shown.encode('utf-8')).hexdigest()
        self.assertEqual(f'{shown}\n\nApproval code: {fingerprint[:6].upper()}. To approve this exact text, answer with this code.\n', run.stdout,
                         'the change shown, then its approval code')
        self.assertEqual(fingerprint, read_changes(workspace)[0]['shown'], 'the fingerprint recorded on the change')

        run = po(workspace, 'backlog', 'show', '2')

        self.assertEqual(0, run.returncode, f'exit code of the create, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?m)^Change 2: create a ticket in project ONB$', 'the create shown')
        self.assertRegex(run.stdout, r'(?m)^Title:\nBranch finder$', 'its title')
        self.assertRegex(run.stdout, r'(?m)^Acceptance criteria:\nGiven a postcode, the three nearest branches are listed\.$', 'its acceptance criteria')
        changes = read_changes(workspace)
        self.assertRegex(changes[1].get('shown', ''), r'^[0-9a-f]{64}$', 'no fingerprint on the create')
        self.assertEqual(proposed, [{name: value for name, value in each.items() if name != 'shown'} for each in changes], 'the changes but for their fingerprint')
        self.assertEqual(other_than_changes(before), other_than_changes(snapshot(workspace)), 'the other files of the workspace')

        run = po(workspace, 'backlog', 'show', '3')

        self.assertEqual(1, run.returncode, f'exit code for a change not proposed, with output: {run.stdout}')
        self.assertIn("The change proposal holds no change '3'", run.stdout, 'output for a change not proposed')

    # --- Ticket drafts: a create change written from the ticket template ---------------------------

    def test_backlog_template_gives_the_kits_ticket_template_as_the_texts_of_a_create_change_a_title_a_user_story_with_a_definition_of_ready_and_acceptance_criteria_as_a_checklist_it_writes_nothing_and_needs_no_change_proposal(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        before = snapshot(workspace)

        run = po(workspace, 'backlog', 'template')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r"(?m)^Ticket template: tools/templates/ticket-en\.md, the kit's\.", 'which template')
        self.assertRegex(run.stdout, r'(?m)^"title":\n\{title\}$', 'the title')
        self.assertRegex(run.stdout, r'(?ms)^"description":\nAs a \{role\}, I want \{need\}, so that \{benefit\}\..+^Definition of ready:\n- \[ \] ',
                         'the user story and the definition of ready')
        self.assertRegex(run.stdout, r'(?m)^"acceptance criteria":\n- \[ \] \{criterion\}$', 'the acceptance criteria')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

        run = po(workspace, 'backlog', 'template', 'fr')

        self.assertEqual(0, run.returncode, f'exit code in French, with output: {run.stdout}')
        self.assertRegex(run.stdout, r"(?m)^Ticket template: tools/templates/ticket-fr\.md, the kit's\.", 'the French template')
        self.assertRegex(run.stdout, r'(?m)^"description":\nEn tant que \{role\}, je veux \{need\}, afin de \{benefit\}\.', 'the French user story')
        self.assertRegex(run.stdout, r'(?m)^"acceptance criteria":\n- \[ \] \{criterion\}$', 'the French acceptance criteria, under the name of the text')

    def test_a_ticket_template_of_the_organisation_in_the_workspace_replaces_the_kits_for_that_workspace_one_whose_sections_are_not_the_texts_of_a_ticket_is_refused_and_writes_nothing(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        template = workspace / 'templates' / 'ticket-en.md'
        write_file(template, '## Title\n\n[ONB] {title}\n\n## Description\n\nStory: as {role}, I need {need} for {benefit}.\n\n'
                             '## Acceptance criteria\n\nGiven {context}, when {action}, then {outcome}.\n')

        run = po(workspace, 'backlog', 'template')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r"(?m)^Ticket template: templates/ticket-en\.md, the organisation's\.", 'which template')
        self.assertRegex(run.stdout, r'(?m)^"title":\n\[ONB\] \{title\}$', 'the title of the organisation')
        self.assertRegex(run.stdout, r'(?m)^"acceptance criteria":\nGiven \{context\}, when \{action\}, then \{outcome\}\.$', 'its acceptance criteria')
        self.assertNotRegex(run.stdout, r'(?i)Definition of ready', "the kit's template is shown too")

        for text, reason in (('## Title\n\n{title}\n\n## Description\n\n{need}\n', 'lacks the section(s) ## Acceptance criteria'),
                             ('## Title\n\n{title}\n\n## Description\n\n{need}\n\n## Acceptance criteria\n\n- [ ] {criterion}\n\n## Sprint\n\n{sprint}\n',
                              'holds the section(s) ## Sprint, which are no text of a ticket')):
            with self.subTest(reason=reason):
                write_file(template, text)
                before = snapshot(workspace)

                run = po(workspace, 'backlog', 'template')

                self.assertEqual(1, run.returncode, f'exit code when it {reason}, with output: {run.stdout}')
                self.assertIn(f'The template templates/ticket-en.md {reason}', run.stdout, 'why')
                self.assertIn('one section per text of a ticket, headed ## Title, ## Description, ## Acceptance criteria', run.stdout, 'how to correct it')
                self.assertEqual(before, snapshot(workspace), f'files of the workspace when it {reason}')

    def test_the_kit_ships_a_ticket_template_in_every_language_it_has_labels_for_each_written_as_utf_8_without_a_byte_order_mark(self):
        """Ported from backlog.tests.ps1."""
        tools = KIT / 'workspace-template' / 'tools'
        languages = sorted(path.stem for path in (tools / 'labels').glob('*.json'))
        self.assertIn('en', languages, 'the labels of the kit')
        for language in languages:
            path = tools / 'templates' / f'ticket-{language}.md'
            self.assertTrue(path.is_file(), f"no ticket template in '{language}'")
            self.assertNotEqual(0xEF, path.read_bytes()[0], f"the template in '{language}' opens with a byte order mark")

    def test_a_ticket_draft_names_the_subject_of_the_register_it_serves_shown_with_the_change_a_subject_the_register_does_not_hold_refuses_the_proposal(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        set_proposal(workspace, {'operations': [subject_operation()]})
        applied(self, workspace, '-Today', '2026-03-02')
        draft = dict(subject='mobile-onboarding', state='proposed', source={'where': 'inbox/onboarding workshop.md', 'read_on': '2026-03-02'},
                     after={'title': 'Branch finder', 'description': 'As a customer, I want to find a branch, so that I can open my account there.',
                            'acceptance criteria': '- [ ] Given a postcode, the three nearest branches are listed.'})
        set_changes(self, workspace, create(**draft))

        run = po(workspace, 'backlog', 'show', '1')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertRegex(run.stdout, r'(?m)^Subject: mobile-onboarding$', 'the subject shown')

        set_changes(self, workspace, create(**{**draft, 'subject': 'branch-finder'}))
        before = snapshot(workspace)

        run = po(workspace, 'backlog', 'check')

        self.assertEqual(1, run.returncode, f'exit code for a subject not held, with output: {run.stdout}')
        self.assertIn("- Change 1: the subject 'branch-finder' is no subject of the register", run.stdout, 'the reason')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')

    def test_the_backlog_routine_drafts_tickets_from_a_note_the_collect_only_offers_to_and_the_workspace_rules_say_where_a_ticket_template_of_the_organisation_goes(self):
        """Ported from backlog.tests.ps1."""
        routine = kit_text('routines', 'backlog', 'SKILL.md')
        self.assertRegex(routine, r'(?m)^## Draft tickets from a note\r?$', 'the step of the backlog routine')
        self.assertIn('One draft per need the note states', routine, 'one draft per need')
        self.assertIn('A need one of them already covers is not drafted again: tell the PO which ticket covers it', routine, 'a duplicate')
        self.assertIn('A criterion, a role or a benefit the note leaves unclear is never invented**: leave it out, and keep an open question', routine, 'an unclear need')
        self.assertIn('`backlog template`', routine, 'the template')
        self.assertRegex(kit_text('routines', 'collect', 'SKILL.md'), r'describes work for the team.+offer to draft its tickets.+the collect drafts no ticket', 'the offer of the collect')
        self.assertIn("A template of the organisation goes in `templates/ticket-<language>.md` in this workspace**, never under `tools/`, which every update replaces: "
                      "it then replaces the kit's for this workspace only", kit_text('workspace-template', 'AGENTS.md'), 'where the template of the organisation goes')

    def test_with_the_tracker_read_from_a_folder_backlog_apply_writes_the_approved_change_in_the_outbox_marks_it_applied_and_logs_it_once_leaving_the_other_changes_as_they_are(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        set_changes(self, workspace, change(), change(id='2', after='Document scan', state='proposed'), shown=True)

        run = po(workspace, 'backlog', 'apply', '1', code(workspace), '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn('Change 1 applied: written to outbox/tracker/1.md, and logged in state/backlog-log.json.', run.stdout, 'output')
        outbox = (workspace / 'outbox' / 'tracker' / '1.md').read_text(encoding='utf-8')
        self.assertRegex(outbox, r'(?m)^Change 1: edit ticket ONB-142, field Title$', 'the outbox file')
        self.assertRegex(outbox, r'(?m)^Text after:\nIdentity document scan screen$', 'the text after, in the outbox file')
        self.assertEqual(['1.md'], [path.name for path in (workspace / 'outbox' / 'tracker').iterdir()], 'files of the outbox')
        self.assertEqual(['applied', 'proposed'], [each['state'] for each in read_changes(workspace)], 'states of the changes')
        log = read_log(workspace)
        self.assertEqual(1, len(log), 'entries of the log')
        self.assertEqual('2026-03-03|1|edit|ONB-142|title|Scan screen|Identity document scan screen|the PO|outbox/tracker/1.md',
                         '|'.join(str(log[0][name]) for name in ('date', 'change', 'kind', 'ticket', 'field', 'before', 'after', 'approved_by', 'applied')), 'the entry of the log')
        self.assertEqual(TICKET.encode('utf-8'), (workspace / 'exports' / 'tracker' / 'ONB-142.txt').read_bytes(), 'the ticket itself is left as it is')

        before = snapshot(workspace)
        run = po(workspace, 'backlog', 'apply', '1', code(workspace), '-Today', '2026-03-03')

        self.assertEqual(1, run.returncode, f'exit code when applied again, with output: {run.stdout}')
        self.assertIn('Change 1 is applied already, on 2026-03-03: a change is applied once. Nothing was done.', run.stdout, 'output when applied again')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace when applied again')

    def test_backlog_apply_refuses_a_change_the_po_has_not_approved_writing_nothing(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        for state in ('proposed', 'accepted', 'refused'):
            with self.subTest(state=state):
                set_changes(self, workspace, change(state=state))
                before = snapshot(workspace)

                run = po(workspace, 'backlog', 'apply', '1')

                self.assertEqual(1, run.returncode, f'exit code for a change {state}, with output: {run.stdout}')
                self.assertIn(f'Change 1 is {state}, not approved: a change is applied only once the PO has approved it as backlog show gives it. Nothing was done.',
                              run.stdout, f'output for a change {state}')
                self.assertEqual(before, snapshot(workspace), f'files of the workspace for a change {state}')

    def test_backlog_apply_refuses_a_change_approved_without_being_shown_or_changed_since_backlog_show_gave_it_so_that_the_po_approves_only_the_text_they_saw(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        for why, proposed, was_shown in (('never shown', change(), False),
                                         ('its text after changed since', change(after='Identity document scan screen and selfie'), True),
                                         ('its reason changed since', change(reason='The team asked for it.'), True)):
            with self.subTest(why=why):
                set_changes(self, workspace, change(state='accepted'), shown=True)
                if was_shown:
                    proposed = {**proposed, 'shown': read_changes(workspace)[0]['shown']}
                set_changes(self, workspace, proposed)
                before = snapshot(workspace)

                run = po(workspace, 'backlog', 'apply', '1')

                self.assertEqual(1, run.returncode, f'exit code for a change {why}, with output: {run.stdout}')
                self.assertIn('Change 1 is not applied: it is not the text backlog show last gave the PO. Nothing was done. Show it again with backlog show 1, '
                              'and apply it only once the PO approved that exact text.', run.stdout, f'output for a change {why}')
                self.assertEqual(before, snapshot(workspace), f'files of the workspace for a change {why}')

    def test_backlog_apply_takes_the_approval_code_the_po_gave_back_for_the_text_backlog_show_printed_and_refuses_without_it_with_a_wrong_one_or_with_the_code_of_an_older_text(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        set_changes(self, workspace, change(after='Document scan screen'), shown=True)
        old = code(workspace)
        set_changes(self, workspace, change(), shown=True)
        wrong = 'ABC124' if code(workspace) == 'ABC123' else 'ABC123'
        for why, given, reason in (
                ('without a code', [], 'Change 1 is not applied: no approval code. The PO approves a change by answering with the code backlog show printed for it: '
                                       'backlog apply 1 <code>. Nothing was done. Show the change to the PO again with backlog show 1.'),
                ('with a wrong code', [wrong], f'Change 1 is not applied: the approval code {wrong} is not the code of its text as it stands. Nothing was done. '
                                               'Show the change to the PO again with backlog show 1, and apply it only with the code the PO gives back.'),
                ('with the code of an older text', [old], f'Change 1 is not applied: the approval code {old} is not the code of its text as it stands.')):
            with self.subTest(why=why):
                before = snapshot(workspace)

                run = po(workspace, 'backlog', 'apply', '1', *given)

                self.assertEqual(1, run.returncode, f'exit code {why}, with output: {run.stdout}')
                self.assertIn(reason, run.stdout, f'output {why}')
                self.assertEqual(before, snapshot(workspace), f'files of the workspace {why}')

        run = po(workspace, 'backlog', 'apply', '1', code(workspace).lower())

        self.assertEqual(0, run.returncode, f'exit code with the right code, in any case, with output: {run.stdout}')

        # The text to paste, given with the code, is recorded as done only while the change is that text.
        workspace = backlog_workspace(self, {'mode': 'off'})
        set_changes(self, workspace, change(), shown=True)
        run = po(workspace, 'backlog', 'apply', '1', code(workspace))
        self.assertEqual(0, run.returncode, f'exit code of the text to paste, with output: {run.stdout}')
        changes = read_json(workspace / CHANGES)
        changes['changes'][0]['after'] = 'Document scan screen'
        write_json(workspace / CHANGES, changes)

        run = po(workspace, 'backlog', 'apply', '1', 'done')

        self.assertEqual(1, run.returncode, f'exit code of done for a change changed since, with output: {run.stdout}')
        self.assertFalse((workspace / 'state' / 'backlog-log.json').exists(), 'a change changed since was logged')

    def test_backlog_apply_refuses_an_edit_whose_text_before_is_not_the_whole_field_as_the_ticket_now_holds_it_so_that_the_agent_proposes_it_again(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        for why, fields in (('another text', dict(before='Scan page')),
                            ('a part of the title', dict(before='Scan')),
                            ('an empty text for a field that holds one', dict(field='description', before='', after='The customer scans a passport.')),
                            ('a part of the description', dict(field='description', before='The customer scans', after='The customer scans a passport.'))):
            with self.subTest(why=why):
                set_changes(self, workspace, change(**fields), shown=True)
                before = snapshot(workspace)

                run = po(workspace, 'backlog', 'apply', '1', code(workspace))

                self.assertEqual(1, run.returncode, f'exit code for {why}, with output: {run.stdout}')
                self.assertIn('Change 1 is not applied: ticket ONB-142, as last read in exports/tracker/ONB-142.txt, no longer holds its text before. Nothing was done. '
                              'Tell the PO, read the ticket again and propose the change again.', run.stdout, f'output for {why}')
                self.assertEqual(before, snapshot(workspace), f'files of the workspace for {why}')

        # The whole field passes, whatever the line endings and the spaces at its ends; an empty text
        # passes for a field the ticket does not hold.
        for why, fields in (('the description with other line endings', dict(field='description', before='  The customer scans an identity document.\r\n',
                                                                                  after='The customer scans a passport.')),
                            ('empty acceptance criteria for a ticket that has none', dict(field='acceptance criteria', before='',
                                                                                          after='- [ ] Given a passport, the scan is accepted.'))):
            with self.subTest(why=why):
                workspace = backlog_workspace(self)
                set_changes(self, workspace, change(**fields), shown=True)

                run = po(workspace, 'backlog', 'apply', '1', code(workspace))

                self.assertEqual(0, run.returncode, f'exit code for {why}, with output: {run.stdout}')

        # The acceptance criteria of a ticket follow its description, under their heading; "none" there
        # is no criterion.
        for held, field, text_before in (
                ('Acceptance criteria:\n- Given a passport, the scan is accepted.\n- Given a blurred image, the customer scans again.\n', 'acceptance criteria',
                 '- Given a passport, the scan is accepted.\n- Given a blurred image, the customer scans again.'),
                ('Acceptance criteria:\n- Given a passport, the scan is accepted.\n', 'description', 'The customer scans an identity document.'),
                ('Acceptance criteria: none\n', 'acceptance criteria', '')):
            with self.subTest(held=held, field=field):
                workspace = backlog_workspace(self)
                write_file(workspace / 'exports' / 'tracker' / 'ONB-142.txt', f'{TICKET}\n{held}')
                set_changes(self, workspace, change(field=field, before=text_before, after='Reworded.'), shown=True)

                run = po(workspace, 'backlog', 'apply', '1', code(workspace))

                self.assertEqual(0, run.returncode, f"exit code for the {field} of a ticket holding '{held}', with output: {run.stdout}")

    def test_with_a_tracker_connector_that_may_write_backlog_apply_records_the_change_the_routine_applied_through_it_and_writes_no_outbox(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self, {'mode': 'connector', 'connector': 'tracker', 'writes': True})
        set_changes(self, workspace, change(), shown=True)

        run = po(workspace, 'backlog', 'apply', '1', code(workspace), '-Today', '2026-03-03')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn('Change 1 recorded as applied through the connector, and logged', run.stdout, 'output')
        self.assertEqual('through the connector', read_log(workspace)[0]['applied'], 'how it was applied')
        self.assertFalse((workspace / 'outbox').exists(), 'an outbox was written')

    def test_a_tracker_entry_whose_writes_is_not_true_itself_as_the_text_true_does_not_let_the_agent_write_backlog_apply_gives_the_text_to_paste(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self, {'mode': 'connector', 'connector': 'tracker', 'writes': 'true'})
        set_changes(self, workspace, change(), shown=True)

        run = po(workspace, 'backlog', 'apply', '1', code(workspace))

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn('Not recorded: the tracker does not let the agent write', run.stdout, 'output')
        self.assertFalse((workspace / 'state' / 'backlog-log.json').exists(), 'the change was logged as written')

    def test_backlog_ready_checks_the_approval_code_and_the_text_shown_before_a_connector_writes_refusing_without_a_code_with_a_wrong_one_or_the_code_of_an_older_text_and_writes_nothing(self):
        """Ported from backlog.tests.ps1."""
        writes = {'mode': 'connector', 'connector': 'tracker', 'writes': True}
        workspace = backlog_workspace(self, writes)
        set_changes(self, workspace, change(after='Document scan screen'), shown=True)
        old = code(workspace)
        set_changes(self, workspace, change(), shown=True)
        wrong = 'ABC124' if code(workspace) == 'ABC123' else 'ABC123'
        for why, given, reason in (('without a code', [], 'Change 1 is not ready to write: no approval code'),
                                   ('with a wrong code', [wrong], f'Change 1 is not ready to write: the approval code {wrong} is not the code of its text as it stands'),
                                   ('with the code of an older text', [old], f'Change 1 is not ready to write: the approval code {old} is not the code of its text as it stands'),
                                   ('with done', ['done'], 'Change 1 is not ready to write: the approval code done is not the code')):
            with self.subTest(why=why):
                before = snapshot(workspace)

                run = po(workspace, 'backlog', 'ready', '1', *given)

                self.assertEqual(1, run.returncode, f'exit code {why}, with output: {run.stdout}')
                self.assertIn(reason, run.stdout, f'output {why}')
                self.assertEqual(before, snapshot(workspace), f'files of the workspace {why}')
        changes = read_json(workspace / CHANGES)
        changes['changes'][0]['after'] = 'Document scan screen'
        write_json(workspace / CHANGES, changes)
        run = po(workspace, 'backlog', 'ready', '1', code(workspace))
        self.assertEqual(1, run.returncode, f'exit code for a text changed since it was shown, with output: {run.stdout}')
        self.assertIn('it is not the text backlog show last gave the PO', run.stdout, 'output for a text changed since it was shown')

        # A tracker the PO has not let the agent write: ready never vouches for a write.
        for tracker in ({'mode': 'connector', 'connector': 'tracker'}, {'mode': 'connector', 'connector': 'tracker', 'writes': 'true'},
                        {'mode': 'folder', 'folder': 'exports/tracker'}, {'mode': 'off'}):
            with self.subTest(tracker=tracker):
                closed = backlog_workspace(self, tracker)
                set_changes(self, closed, change(), shown=True)
                before = snapshot(closed)

                run = po(closed, 'backlog', 'ready', '1', code(closed))

                self.assertEqual(1, run.returncode, f'exit code for the tracker {tracker}, with output: {run.stdout}')
                self.assertIn("Change 1 is not ready to write: the tracker's entry in connections.json does not let the agent write in it", run.stdout,
                              f'output for the tracker {tracker}')
                self.assertEqual(before, snapshot(closed), f'files of the workspace for the tracker {tracker}')

        set_changes(self, workspace, change(), shown=True)
        before = snapshot(workspace)

        run = po(workspace, 'backlog', 'ready', '1', f' {code(workspace)} ')

        self.assertEqual(0, run.returncode, f'exit code with the right code, spaces around it, with output: {run.stdout}')
        self.assertIn('Change 1 may be written through the connector now: ticket ONB-142, field title, the text after and nothing else. Nothing was done. '
                      'Once written, record it: backlog apply 1 <code>', run.stdout, 'output')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace once ready')
        self.assertIn('run `backlog ready <id> <code>` first', kit_text('routines', 'backlog', 'SKILL.md'), 'the routine runs backlog ready before a connector write')
        self.assertIn('`backlog ready 2 <code>`', kit_text('workspace-template', 'AGENTS.md'), 'the workspace rules name backlog ready')

    def test_with_a_tracker_that_may_not_write_backlog_apply_gives_the_text_to_paste_and_where_it_goes_and_records_the_change_only_once_the_po_says_it_is_done(self):
        """Ported from backlog.tests.ps1."""
        for tracker in ({'mode': 'connector', 'connector': 'tracker'}, {'mode': 'connector', 'connector': 'tracker', 'writes': False}, {'mode': 'off'}):
            with self.subTest(tracker=tracker):
                workspace = backlog_workspace(self, tracker)
                set_changes(self, workspace, change(), shown=True)
                before = snapshot(workspace)

                # Done is recorded only once the text to paste was given with the PO's code.
                run = po(workspace, 'backlog', 'apply', '1', 'done', '-Today', '2026-03-03')

                self.assertEqual(1, run.returncode, f'exit code of done before the text was given, with output: {run.stdout}')
                self.assertIn("Change 1 is not recorded: its text to paste was not given with the PO's approval code, or it changed since. Nothing was done. "
                              'Show the change to the PO again with backlog show 1.', run.stdout, 'output of done before the text was given')
                self.assertEqual(before, snapshot(workspace), 'files of the workspace after done before the text was given')

                run = po(workspace, 'backlog', 'apply', '1', code(workspace), '-Today', '2026-03-03')

                self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
                self.assertRegex(run.stdout, r'(?m)^Text after:\nIdentity document scan screen$', 'the text to paste')
                self.assertRegex(run.stdout, r'(?m)^To paste in the tracker: in ticket ONB-142, replace the text before of the field Title with the text after\.', 'where it goes')
                self.assertIn('once the PO says it is done, record it: backlog apply 1 done', run.stdout, 'how it is recorded')
                self.assertEqual(other_than_changes(before), other_than_changes(snapshot(workspace)), 'files of the workspace but the change proposal before the PO pasted it')
                self.assertEqual('approved', read_changes(workspace)[0]['state'], 'state of the change before the PO pasted it')

                run = po(workspace, 'backlog', 'apply', '1', 'done', '-Today', '2026-03-04')

                self.assertEqual(0, run.returncode, f'exit code once pasted, with output: {run.stdout}')
                self.assertEqual(['2026-03-04 pasted by the PO'], [f"{entry['date']} {entry['applied']}" for entry in read_log(workspace)], 'the log')
                self.assertEqual('applied', read_changes(workspace)[0]['state'], 'state of the change')

    def test_the_applied_change_log_is_committed_with_the_next_apply_of_the_register(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        subprocess.run(['git', '-C', str(workspace), 'add', '-A'], check=True)
        commit_all(workspace, 'The tracker, read from a folder')
        set_changes(self, workspace, change(), shown=True)
        run = po(workspace, 'backlog', 'apply', '1', code(workspace), '-Today', '2026-03-03')
        self.assertEqual(0, run.returncode, f'exit code of backlog apply, with output: {run.stdout}')
        self.assertTrue(any(line.endswith('state/backlog-log.json') for line in unsaved(workspace)),
                        'backlog apply committed the log itself: the next apply of the register commits it')

        set_proposal(workspace, {'operations': [subject_operation()]})
        applied(self, workspace, '-Today', '2026-03-03')

        self.assertIn('state/backlog-log.json', committed(workspace), 'the commit lacks the log')

    def test_the_workspace_rules_the_backlog_routine_and_the_collect_routine_state_the_exception_and_its_limits_and_the_rules_give_the_change_proposal_its_format(self):
        """Ported from backlog.tests.ps1."""
        rules = kit_text('workspace-template', 'AGENTS.md')
        self.assertRegex(rules, r'(?s)you create a ticket or edit its text.+only after the PO approved that exact change, one change at a time; you never delete, close, '
                                r'reopen or move a ticket, and never change another field', 'the exception in the workspace rules')
        self.assertIn('"id": "1", "kind": "edit", "ticket": "ONB-142", "field": "title"', rules, 'the format of the change proposal')
        self.assertIn('"writes": true', rules, 'a tracker that may write')
        self.assertRegex(kit_text('routines', 'collect', 'SKILL.md'), r'(?s)create a ticket or edit its text.+only after the PO.s approval of that exact change, one at a time.+'
                                                                      r'never delete, close or move a ticket, never change another field', 'the exception in the collect routine')
        routine = kit_text('routines', 'backlog', 'SKILL.md')
        self.assertIn('Only after the PO approved that exact change, one change at a time', routine, 'the approval in the backlog routine')
        self.assertIn('never delete, close, reopen or move a ticket, and you never change another field', routine, 'the limits in the backlog routine')
        self.assertRegex(routine, r"(?s)## 3\. Show.+`backlog show <id>`.+approval code.+then stop: wait for the PO's next message.+## 4\. Record.+gives back the approval code.+"
                                  r'never type a code the PO did not give.+Never show and apply a change in the same turn.+## 5\. Apply.+`backlog apply <id> <code>`',
                         'the approval code in the backlog routine')
        self.assertRegex(rules, r'(?s)`shown`: the fingerprint `backlog show` writes.+approval code.+An approval given before the change was shown, or without its code, is no approval',
                         'the approval code in the workspace rules')

    def test_backlog_check_refuses_a_change_that_would_delete_close_reopen_or_move_a_ticket_or_touch_any_field_but_its_text_and_says_why_writing_nothing(self):
        """Ported from backlog.tests.ps1."""
        workspace = backlog_workspace(self)
        for refused, reason in (
                (change(kind='delete'), "field 'kind' is 'delete'; allowed: create, edit"),
                (change(kind='close'), "field 'kind' is 'close'"),
                (change(kind='reopen'), "field 'kind' is 'reopen'"),
                (change(kind='move'), "field 'kind' is 'move'"),
                (change(field='status'), "field 'field' is 'status'; allowed: title, description, acceptance criteria"),
                (change(field='assignee'), "field 'field' is 'assignee'"),
                (change(field='estimate'), "field 'field' is 'estimate'"),
                (change(field='sprint'), "field 'field' is 'sprint'"),
                (change(field='priority'), "field 'field' is 'priority'"),
                (change(field='labels'), "field 'field' is 'labels'"),
                (change(status='Done'), "unknown field 'status'"),
                (create(after={'title': 'Branch finder', 'sprint': 'Sprint 12'}), "field 'after.sprint' is not a text of a ticket")):
            with self.subTest(reason=reason):
                set_changes(self, workspace, refused)
                before = snapshot(workspace)

                run = po(workspace, 'backlog', 'check')

                self.assertEqual(1, run.returncode, f'exit code for {reason}, with output: {run.stdout}')
                self.assertIn('Change proposal refused.', run.stdout, f'output for {reason}')
                self.assertIn(f'- Change 1: {reason}', run.stdout, 'the reason')
                self.assertIn("deleting, closing, reopening or moving a ticket, and its status, assignee, estimate, sprint and priority, stay the PO's", run.stdout, 'why')
                self.assertEqual(before, snapshot(workspace), f'files of the workspace for {reason}')

    def test_the_backlog_routine_splits_a_ticket_too_large_into_two_to_four_created_tickets_and_an_edit_of_the_original_never_closing_it_and_proposes_an_order_of_the_top_of_the_backlog_that_moves_nothing(self):
        """Ported from backlog.tests.ps1."""
        routine = kit_text('routines', 'backlog', 'SKILL.md')
        self.assertRegex(routine, r'(?s)## Split a ticket too large.+estimate is above `split_estimate_above`.+several needs.+two to four smaller tickets.+`create` change.+'
                                  r'written from the ticket template.+`backlog template`.+one `edit` change.+what remains.+never closed', 'the split')
        self.assertRegex(routine, r'(?s)## Propose an order for the top of the backlog.+Reordering is a move, which stays the PO.s.+`backlog_top`.+10 when it is not set.+'
                                  r'cites by its identifier.+`"inferred": true`.+`backlog order`.+nothing was moved in the tracker', 'the order')
        rules = kit_text('workspace-template', 'AGENTS.md')
        self.assertRegex(rules, r'(?s)"order": \[.+"inferred": true.+`inferred`', 'the inferred link in the workspace rules')
        self.assertRegex(rules, r'(?s)`backlog_top`: as `10`.+`split_estimate_above`: as `8`', 'the settings in the workspace rules')

    def test_backlog_order_writes_the_order_the_agent_proposes_for_the_top_of_the_backlog_as_a_stamped_view_each_ticket_with_its_reason_citing_the_register_that_verify_passes_and_says_reordering_is_the_pos(self):
        """Ported from backlog.tests.ps1."""
        workspace = workspace_with_week(self)
        write_json(workspace / 'state' / 'backlog-order.json', {'order': [
            {'ticket': 'ONB-160', 'title': 'Choose a pilot branch', 'why': 'The pilot branches are awaited by 2026-03-27 [D-2026-002], and the subject is under Now [mobile-onboarding].'},
            {'ticket': 'ONB-142', 'title': 'Identity document scan screen', 'why': 'The subject is under Now [mobile-onboarding].', 'inferred': True}]})

        run = po(workspace, 'backlog', 'order', '-Now', '2026-03-11T09:00:00+01:00')

        self.assertEqual(0, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn('Proposed order written: views/backlog-order.md, 2 ticket(s). Nothing was moved in the tracker', run.stdout, 'output')
        view = (workspace / 'views' / 'backlog-order.md').read_text(encoding='utf-8')
        self.assertRegex(view, r'(?m)^# Proposed order of the backlog', 'its title')
        self.assertRegex(view, r'(?m)^> Generated: 2026-03-11T09:00:00\+01:00\.', 'its stamp')
        self.assertIn('Nothing is moved in the tracker: reordering the backlog is yours, in the tracker.', view, 'who reorders')
        self.assertRegex(view, r'(?s)\| 1 +\| ONB-160 \| Choose a pilot branch +\| The pilot branches are awaited by 2026-03-27 \[D-2026-002\].+'
                               r'\| 2 +\| ONB-142 \| Identity document scan screen \| The subject is under Now \[mobile-onboarding\]\. \(inferred\) \|',
                         'the tickets in order, each with its reason, the one the agent inferred marked so')
        self.assertNotRegex(view, r'(?i)D-2026-002\][^|]*\(inferred\)', 'a reason read in the tracker is marked inferred')
        self.assertEqual('d\u00e9duit', read_json(KIT / 'workspace-template' / 'tools' / 'labels' / 'fr.json')['backlog_order']['inferred'], 'the mark in French')
        run = po(workspace, 'verify', 'views/backlog-order.md')
        self.assertEqual(0, run.returncode, f'verify, with output: {run.stdout}')

    def test_backlog_order_refuses_an_order_citing_a_record_missing_or_superseded_a_ticket_placed_without_a_record_cited_and_more_tickets_than_the_top_of_the_backlog_10_by_default_saying_why_and_writing_nothing(self):
        """Ported from backlog.tests.ps1."""
        self.assertEqual(10, read_json(KIT / 'workspace-template' / 'settings.json')['backlog_top'], 'the top of the backlog by default')
        workspace = workspace_with_week(self)
        set_settings(workspace, backlog_top=2)
        write_json(workspace / 'state' / 'backlog-order.json', {'order': [
            {'ticket': 'ONB-160', 'why': 'The pilot is presented to the committee [C-2026-001].'},
            {'ticket': 'ONB-142', 'why': 'The team asked for it.'},
            {'ticket': 'ONB-150', 'why': 'The branches are chosen [D-2026-099].'}]})
        before = snapshot(workspace)

        run = po(workspace, 'backlog', 'order')

        self.assertEqual(1, run.returncode, f'exit code, with output: {run.stdout}')
        self.assertIn(r'Order refused: state\backlog-order.json. Nothing was written', run.stdout, 'output')
        self.assertRegex(run.stdout, r'(?m)^- C-2026-001 is superseded by D-2026-005\.$', 'the record superseded')
        self.assertRegex(run.stdout, r'(?m)^- D-2026-099 is not in the register\.$', 'the record missing')
        self.assertRegex(run.stdout, r'(?m)^- the reason of ticket ONB-142 cites no record', 'the ticket placed without a record')
        self.assertRegex(run.stdout, r'(?m)^- the order holds 3 tickets, and the top of the backlog is 2, as backlog_top in settings\.json says$', 'the top')
        self.assertEqual(before, snapshot(workspace), 'files of the workspace')


if __name__ == '__main__':
    unittest.main()
