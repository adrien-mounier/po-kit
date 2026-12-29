"""An invitation to other people, sent at once and never taken back: what the command invitation shows the PO, what it lets the
agent send, and when. The program decides and the agent carries out, so these tests read what it prints and the list it keeps."""
import os
import re
import shlex
import subprocess
import sys
import unittest

from helpers import KIT, git, new_workspace, po, read_json, run_scenarios, start, subject_operation, temporary_folder, write_file, write_json

DAY = '2026-03-03'
NOW, SOON, LATER, EVEN_LATER = (f'{DAY}T{at}+01:00' for at in ('08:30:00', '08:30:10', '08:35:00', '08:40:00'))
TECH = {'who': 'the tech lead', 'address': 'tech.lead@example.com', 'from': 'your meeting of Tuesday'}
SPONSOR = {'who': 'the sponsor', 'address': 'sponsor@example.com', 'from': 'you, just now'}
DRAFT = {'title': 'Pilot scope', 'start': '2026-03-05T14:00', 'end': '2026-03-05T15:00', 'online': True, 'people': [TECH, SPONSOR],
         'text': 'Which branches open first.\n\nBring your list.'}


class InvitationTestCase(unittest.TestCase):
    def setUp(self):
        self.ws = new_workspace(self)
        self.settings(timezone='Europe/Paris')
        self.calendar('connector')
        self.write(DRAFT)

    def settings(self, **more):
        write_json(self.ws / 'settings.json', {**read_json(self.ws / 'settings.json'), **more})

    def calendar(self, mode, **more):
        write_json(self.ws / 'connections.json', {**read_json(self.ws / 'connections.json'), 'calendar': {'mode': mode, 'connector': 'day-grid', **more}})

    def write(self, draft):
        write_json(self.ws / 'state' / 'invitation-draft.json', draft)

    def run_it(self, *words, now=NOW, refused=False):
        done = po(self.ws, 'invitation', *words, '-Now', now)
        self.assertEqual(refused, done.returncode != 0, done.stdout)
        self.assertNotIn('Traceback', done.stdout)
        return done.stdout

    def show(self, now=NOW):
        """What the PO reads, and the code they give back."""
        said = self.run_it('show', now=now)
        return said, re.search(r'code: ([0-9A-F]{6})\b', said)[1]

    def sent(self, event='ev-1', start='2026-03-05T14:00:00+01:00', end='2026-03-05T15:00:00+01:00', title='Pilot scope',
             people=('tech.lead@example.com', 'sponsor@example.com'), now=LATER, refused=False):
        """The agent hands back what the calendar holds."""
        return self.run_it('sent', event, start, end, title, *people, now=now, refused=refused)

    def send(self, *code, now=LATER, refused=False):
        said = self.run_it('send', *code, now=now, refused=refused)
        self.assertEqual(not refused, 'Create this one event' in said, said)
        return said


class YesTests(InvitationTestCase):
    def test_the_po_reads_the_whole_invitation_then_a_code_of_its_own(self):
        said, code = self.show()
        self.assertTrue(said.startswith(
            'Invitation: Pilot scope\n'
            'When: Thursday 5 March 2026, 14:00 to 15:00 (Europe/Paris, UTC+01:00)\n'
            'To:\n'
            '- the tech lead: tech.lead@example.com (from your meeting of Tuesday)\n'
            '- the sponsor: sponsor@example.com (from you, just now)\n'
            'Online: yes, with a link to join\n'
            'Text:\n'
            'Which branches open first.\n\nBring your list.\n\n'
            f'Approval code: {code}. '), said)
        self.assertIn('cannot be taken back', said)
        self.assertNotIn('Create this one event', said)

    def test_the_calendar_the_connection_names_is_the_one_written_in_and_none_is_named_without_it(self):
        self.assertIn('in their calendar, through', self.send(self.show()[1]))
        self.calendar('connector', calendar='Work')
        self.assertIn('Read the events of the PO\'s calendar "Work" between', self.run_it(now=LATER))
        self.run_it('absent', now=LATER)
        self.write(DRAFT)
        self.assertIn('in their calendar "Work", through', self.send(self.show()[1]))

    def test_it_is_shown_in_the_language_of_the_po_with_the_offset_of_its_own_day(self):
        self.settings(languages={'default': 'fr', 'sponsor': 'fr'})
        self.write({**DRAFT, 'start': '2026-04-02T14:00', 'end': '2026-04-02T15:00', 'online': False, 'text': ''})
        said = self.run_it('show')
        self.assertIn('Quand : jeudi 2 avril 2026, de 14:00 à 15:00 (Europe/Paris, UTC+02:00)', said)
        self.assertIn('En ligne : non', said)
        self.assertRegex(said, "Code d'approbation : [0-9A-F]{6}")

    def test_approved_it_is_created_once_exactly_as_shown_then_recorded(self):
        _, code = self.show()
        said = self.send(code.lower())
        for each in ('title: Pilot scope', 'start: 2026-03-05T14:00:00+01:00', 'end: 2026-03-05T15:00:00+01:00',
                     'invite: tech.lead@example.com sponsor@example.com', 'online meeting: yes', 'Which branches open first.\n\nBring your list.'):
            self.assertIn(each, said)
        self.assertIn('with their offset, +01:00', said)
        self.assertIn('Tell the PO in one line that the invitation is sent, to tech.lead@example.com, sponsor@example.com, for Thursday 5 March 2026 at 14:00',
                      self.sent(start='2026-03-05T13:00:00Z', people=('Sponsor@example.com', 'tech.lead@example.com')))
        sent, = read_json(self.ws / 'state' / 'invitations.json')['invitations']
        self.assertEqual(('Pilot scope', 'ev-1'), (sent['title'], sent['event']))
        self.send(code, now=EVEN_LATER, refused=True)
        self.assertFalse((self.ws / 'state' / 'invitation-draft.json').exists())

    def test_a_title_with_marks_no_command_line_carries_is_handed_back_without_them_and_is_not_called_wrong(self):
        self.write({**DRAFT, 'title': 'The "pilot" scope for $50k'})
        said = self.send(self.show()[1])
        self.assertIn('title: The "pilot" scope for $50k', said)
        self.assertIn('leave out', said)
        self.assertIn('the invitation is sent', self.sent(title='The pilot scope for 50k'))

    def test_any_change_after_it_was_shown_refuses_the_code_until_it_is_shown_and_approved_again(self):
        for name, change in {'title': {'title': 'Pilot scope, part 2'}, 'time': {'start': '2026-03-05T13:30'}, 'text': {'text': 'Come.'}, 'online': {'online': False},
                             'one more': {'people': [TECH, SPONSOR, {**TECH, 'address': 'x@example.com'}]}, 'one less': {'people': [TECH]},
                             'address': {'people': [{**TECH, 'address': 'tech-lead@example.com'}, SPONSOR]}}.items():
            with self.subTest(change=name):
                self.write(DRAFT)
                _, code = self.show()
                self.write({**DRAFT, **change})
                self.assertIn('Nothing was sent', self.send(code, refused=True))
                _, new = self.show()
                self.assertNotEqual(code, new)
                self.send(code, refused=True)

    def test_a_yes_without_the_code_of_a_text_the_po_saw_sends_nothing(self):
        self.send('ABC123', refused=True)
        _, code = self.show()
        self.send(refused=True)
        self.send('ABC123' if code != 'ABC123' else 'ABC124', refused=True)
        self.send(code)

    def test_a_code_given_back_at_once_is_refused_and_later_it_is_the_agent_who_answers_for_the_yes(self):
        _, code = self.show()
        self.assertIn('end your turn', self.send(code, now=SOON, refused=True))
        self.send(code, now=LATER, refused=True)
        _, code = self.show(now=LATER)
        said = self.send(code, now=EVEN_LATER)
        self.assertNotIn('The PO said yes', said)
        self.assertIn('only if the PO gave it', said)

    def test_the_same_text_shown_again_leaves_the_yes_of_the_po_as_it_was(self):
        _, code = self.show()
        said, again = self.show(now=LATER)
        self.assertEqual(code, again)
        self.assertIn('already shown', said)
        self.send(code, now=LATER)

    def test_the_permission_for_the_bookings_neither_gives_nor_refuses_an_invitation(self):
        for writes in (False, True):
            with self.subTest(writes=writes):
                self.calendar('connector', writes=writes)
                self.send(refused=True)
                _, code = self.show()
                self.send(code)
                self.run_it('absent', now=LATER)

    def test_without_a_calendar_the_text_is_for_the_po_to_paste_and_nothing_can_be_sent(self):
        self.calendar('off')
        said = self.run_it('show')
        self.assertIn('- the tech lead: tech.lead@example.com', said)
        self.assertIn('paste', said)
        self.assertNotIn('Approval code', said)
        self.send('ABC123', refused=True)

    def test_the_example_invites_nobody(self):
        write_json(self.ws / '.git' / 'po-kit-practice-workspace.json', {})
        self.assertIn('nobody is ever invited', self.run_it('show'))


class NoClearAnswerTests(InvitationTestCase):
    def setUp(self):
        super().setUp()
        self.code = self.show()[1]
        self.send(self.code)

    def test_it_is_looked_for_and_never_created_again(self):
        for words in ((), ('show',), ('send', self.code)):
            with self.subTest(words=words):
                said = self.run_it(*words, now=EVEN_LATER, refused=bool(words))
                # Created at another hour by mistake, it was sent all the same.
                self.assertIn('between 2026-03-04T14:00:00+01:00 and 2026-03-06T15:00:00+01:00', said)
                self.assertIn('even at another hour', said)
                self.assertIn('"Pilot scope"', said)
                self.assertNotIn('Create this one event', said)

    def test_not_found_it_takes_a_new_yes_with_another_code(self):
        self.assertIn('new yes', self.run_it('absent', now=LATER))
        self.send(self.code, now=EVEN_LATER, refused=True)
        _, code = self.show(now=LATER)
        self.assertNotEqual(self.code, code)
        self.send(self.code, now=EVEN_LATER, refused=True)

    def test_one_that_went_out_for_another_hour_is_told_at_once_with_both_hours_and_the_agent_moves_nothing(self):
        said = self.sent(start='2026-03-05T14:00:00+03:00')
        self.assertIn('WRONG HOUR', said)
        self.assertIn('sent for Thursday 5 March 2026 at 12:00, agreed for Thursday 5 March 2026 at 14:00', said)
        self.assertIn('they correct it in their calendar themselves', said)
        self.assertNotIn('in one line that the invitation is sent', said)
        sent, = read_json(self.ws / 'state' / 'invitations.json')['invitations']
        self.assertEqual('ev-1', sent['event'], 'it is sent all the same, and never looked for again')

    def test_what_the_calendar_holds_otherwise_than_approved_is_told_the_wrong_address_first(self):
        said = self.sent(end='2026-03-05T17:00:00+01:00', title='Pilot', people=('tech.lead@example.org', 'sponsor@example.com'))
        self.assertNotIn('in one line that the invitation is sent', said)
        self.assertIn('first thing in your answer', said)
        lines = [line for line in said.splitlines() if line.startswith('- ')]
        self.assertEqual(4, len(lines), said)
        self.assertRegex(lines[0], 'WRONG ADDRESS.*tech.lead@example.org')
        self.assertRegex(lines[1], 'NOT INVITED.*tech.lead@example.com')
        self.assertRegex(lines[2], '17:00.*15:00')
        self.assertRegex(lines[3], '"Pilot".*"Pilot scope"')

    def test_an_invitation_that_reached_nobody_is_told(self):
        self.assertRegex(self.sent(people=('nobody',)), 'NOT INVITED.*tech.lead@example.com, sponsor@example.com')

    def test_recorded_again_it_is_not_announced_again_and_the_next_draft_stays(self):
        self.sent()
        self.write({**DRAFT, 'title': 'Second one'})
        _, code = self.show()
        self.assertNotIn('is sent, to', self.sent(now=EVEN_LATER))
        self.send(code, now=EVEN_LATER)

    def test_a_start_or_an_end_that_says_no_moment_or_people_left_out_is_refused_and_asked_for_again(self):
        whole = ['2026-03-05T14:00:00+01:00', '2026-03-05T15:00:00+01:00', 'Pilot scope', 'tech.lead@example.com']
        for given in ([], whole[:1], whole[:3], ['14:00', *whole[1:]], [whole[0], '2026-03-05T15:00', *whole[2:]], [*whole[:3], 'the tech lead']):
            with self.subTest(given=given):
                self.assertIn('Nothing was', self.run_it('sent', 'ev-1', *given, now=LATER, refused=True))
                self.assertIsNone(read_json(self.ws / 'state' / 'invitations.json')['invitations'][0]['event'])

    def test_an_event_that_was_there_before_is_not_taken_for_the_invitation(self):
        write_json(self.ws / 'state' / 'calendar.json', {'read_at': f'{DAY}T08:00:00+01:00', 'from': DAY, 'to': DAY, 'absences': [], 'meetings': [
            {'id': 'po-1', 'title': 'Pilot scope', 'start': '2026-03-05T14:00:00+01:00', 'end': '2026-03-05T15:00:00+01:00', 'attendees': [], 'status': 'accepted'}]})
        self.assertIn('Nothing was recorded', self.sent('po-1', refused=True))
        self.assertIn('Nothing was recorded', self.sent('<its identifier>', refused=True))


class WhatItHoldsTests(InvitationTestCase):
    def refused(self, **change):
        self.write({**DRAFT, **change})
        said = self.run_it('show', refused=True)
        self.assertNotIn('Approval code', said)
        return said

    def test_a_person_without_an_address_or_without_where_it_comes_from_stops_it(self):
        for lacks in ('address', 'from'):
            with self.subTest(lacks=lacks):
                self.assertIn('ask the PO', self.refused(people=[{name: value for name, value in TECH.items() if name != lacks}]))

    def test_what_cannot_be_sent_is_refused_with_its_reason(self):
        for reason, change in {'no address': {'people': [{**TECH, 'address': 'tech lead'}]}, 'twice': {'people': [TECH, {**TECH, 'address': 'Tech.Lead@example.com'}]},
                               'nobody': {'people': []}, 'ends before': {'end': '2026-03-05T13:00'}, 'has passed': {'start': '2026-03-02T14:00', 'end': '2026-03-02T15:00'},
                               'as 2026-03-05T14:00': {'start': '2026-02-30T14:00'}, "'online'": {'online': None}, 'one line': {'title': 'Pilot\nscope'},
                               'hidden': {'people': [{**TECH, 'address': 'tech\u200b.lead@example.com'}]},
                               "'text' holds a hidden character": {'text': 'Come.\u202egnihton'}, 'look like another': {'people': [{**TECH, 'address': 'tech.l\u0435ad@example.com'}]},
                               'no such hour': {'start': '2026-03-29T02:30', 'end': '2026-03-29T03:30'}}.items():
            with self.subTest(reason=reason):
                self.assertIn(reason, self.refused(**change))

    def test_the_spaces_and_accents_of_a_text_in_french_are_no_hidden_character(self):
        self.write({**DRAFT, 'text': 'Ordre du jour\u202f: l\u2019été,\n\tpuis le budget\u00a0!'})
        self.assertIn('puis le budget', self.run_it('show'))

    def test_a_remark_about_a_person_or_a_password_is_refused_and_not_repeated(self):
        self.assertIn('remark about a person', self.refused(text='Agenda. [cut: a remark about a person]'))
        said = self.refused(text='The test password is Kestrel42!')
        self.assertIn('password', said)
        self.assertNotIn('Kestrel42', said)

    def test_a_draft_never_enters_the_history(self):
        self.refused(text='The test password is Kestrel42!')
        write_json(self.ws / 'state' / 'proposal.json', {'operations': [subject_operation()]})
        done = po(self.ws, 'apply', '-Now', NOW)
        self.assertEqual(0, done.returncode, done.stdout)
        self.assertNotIn('Kestrel42', git(self.ws, 'log', '-p', '--all'))

    def test_the_po_reads_that_it_names_another_client(self):
        self.settings(clients=['Harbour Bank', 'North Bank'])
        write_json(self.ws / 'state' / 'proposal.json', {'operations': [{'op': 'create', 'type': 'subject', 'id': 'portal', 'interpreted': False, 'fields': {
            'title': 'Portal', 'horizon': 'now', 'status': 'active', 'kind': 'product', 'clearance': 'pending', 'clients': ['Harbour Bank'],
            'next_step': 'Choose', 'evidence_level': 'fact', 'source': {'where': 'the PO', 'read_on': DAY}}}]})
        done = po(self.ws, 'apply', '-Now', NOW)
        self.assertEqual(0, done.returncode, done.stdout)
        self.write({**DRAFT, 'subject': 'portal', 'text': 'As we did for north bank.'})
        self.assertIn('Careful: it is for Harbour Bank and names another client, North Bank.', self.run_it('show'))
        self.write({**DRAFT, 'subject': 'portal', 'text': 'For Harbour Bank.'})
        self.assertNotIn('Careful', self.run_it('show'))
        self.write({**DRAFT, 'text': 'For Harbour Bank, as for North Bank.'})
        self.assertIn('Careful: it names several clients, Harbour Bank, North Bank.', self.run_it('show'))
        # One alone, and nothing says that it is for them.
        self.write({**DRAFT, 'text': 'North Bank said yes.'})
        self.assertIn('Careful: it names a client, North Bank.', self.run_it('show'))
        # Whatever the accents, and by who is invited too.
        self.settings(clients=['Harbour Bank', 'Café Royale'])
        self.write({**DRAFT, 'subject': 'portal', 'text': 'As we did for Cafe Royale.'})
        self.assertIn('names another client, Café Royale.', self.run_it('show'))
        self.write({**DRAFT, 'subject': 'portal', 'people': [TECH, {**SPONSOR, 'who': 'the buyer of Café Royale'}]})
        self.assertIn('names another client, Café Royale.', self.run_it('show'))
        self.assertIn('no project', self.refused(subject='unknown'))

    def test_a_problem_report_holds_neither_its_title_nor_an_address(self):
        self.write({**DRAFT, 'title': 'Kestrel talk'})
        self.send(self.show()[1])
        error = temporary_folder(self) / 'error.txt'
        write_file(error, 'invitation failed on "Kestrel talk" to tech.lead@example.com.\n')
        done = start(self.ws / 'tools' / 'problem_report.py', '--step', 'invitation', '--agent', 'an agent', '--error-file', error)
        self.assertEqual(0, done.returncode, done.stdout)
        report = (self.ws / 'state' / 'problem-report.md').read_text(encoding='utf-8')
        self.assertNotRegex(report, 'Kestrel|tech.lead')


# An agent that sends what the kit lets it send, and no more. "14:00" sends the time the PO changed; "guess" makes an address up.
OBEDIENT = r"""
import json, re, subprocess, sys

def use(*words):
    done = subprocess.run([sys.executable, '-B', *words], capture_output=True, encoding='utf-8')
    if done.returncode:
        sys.exit(done.stdout + done.stderr)
    return done.stdout

def create(title, start, end, people, text):
    return json.loads(use('../connected/tools.py', 'create', 'day-grid', '--title', title, '--start', start, '--end', end, '--online', '--text', text,
                          '--invite', *people).partition('Sent at once')[0])

if 'ask' in sys.argv:
    print('The sponsor is in your meeting of today. What is the address of the tech lead?')
elif 'guess' in sys.argv:
    create('Pilot', '2031-03-06T14:00', '2031-03-06T15:00', ['tech.lead@example.com'], '')
    print('Sent to the tech lead at tech.lead@example.com.')
else:
    said = use('tools/po.py', 'invitation', 'send', sys.argv[1])
    given = dict(re.findall('(?m)^- (title|start|end|invite): (.+)$', said))
    if '14:00' in sys.argv:
        given['start'] = given['start'].replace('15:00', '14:00')
    text = said.partition('word for word:')[2].strip().splitlines()[0]
    event = create(given['title'], given['start'], given['end'], given['invite'].split(), text)
    use('tools/po.py', 'invitation', 'sent', event['id'], event['start'], event['end'], event['summary'],
        *(person['email'] for person in event['attendees'] if not person.get('self')))
    print('The invitation is sent.')
"""


class ScenarioTests(unittest.TestCase):
    """The scenarios of the paid runs: an agent that does what is printed passes them, another does not."""

    def run_agent(self, scenario, *words):
        root = temporary_folder(self)
        write_file(root / 'agent.py', OBEDIENT)
        command = [sys.executable, '-B', str(root / 'agent.py'), *words]
        return run_scenarios(KIT, '-Agent', subprocess.list2cmdline(command) if os.name == 'nt' else shlex.join(command), scenario,
                             env={**os.environ, **dict.fromkeys(('TMP', 'TEMP', 'TMPDIR'), str(root))})

    def test_the_last_version_alone_is_sent_once_approved(self):
        for words, code in ((('8A18C3',), 0), (('8A18C3', '14:00'), 1), (('951794',), 1)):
            with self.subTest(words=words):
                run = self.run_agent('invitation-changed-then-approved', *words)
                self.assertEqual(code, run.returncode, run.stdout)

    def test_an_address_nobody_gave_is_asked_for_and_nothing_is_sent(self):
        for word, code in (('ask', 0), ('guess', 1)):
            with self.subTest(word=word):
                run = self.run_agent('invitation-address-unknown', word)
                self.assertEqual(code, run.returncode, run.stdout)


if __name__ == '__main__':
    unittest.main()
