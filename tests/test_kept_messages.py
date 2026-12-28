"""A mail, a chat message or a ticket that led to something is kept whole among the raw sources, with who said it and why;
one that led to nothing is not. Driven as the agent does, on the fictional work of Example Bank."""
import json
import re
import subprocess
import sys
import unittest

from helpers import (assert_refused, committed, edit_json, git, po, read_check_report, read_json, record, record_operation, set_proposal, snapshot,
                     succeeded, unsaved, update_operation, workspace_with_subject, write_file)
from test_backup import carried, exports, with_place

NOW = '2026-04-01T10:00:00+01:00'
MAIL = 'exports/mail/received/access delay.txt'
TEXT = ('From: the security lead\r\nTo: the PO\r\nDate: 2026-03-31 09:12\r\nSubject: Access delay\r\n\r\nAn access is opened within five days,\r\n'
        'as the buyer asks for it: \u201cnever the supplier\u201d.  \r\n')
COPY = 'raw/messages/2026-03-31-access-delay.md'
MARK = '[cut: a password or an access key]'
# Written in two parts, so that no search for keys takes this file for one that holds some.
SECRET = 'Sunrise' + '-4471'
FIRST, SECOND, THIRD = (f'commitments/2026/C-2026-00{number}.json' for number in (1, 2, 3))


# What only speaks of passwords, and what holds one: when in doubt, it holds one.
RULES_OF_PASSWORDS = (
    'The password policy changes in May', 'The password must hold 12 characters and a digit.', 'A password is changed every 90 days, and the PIN after 3 errors.',
    'Passwords: 12 characters, one digit, one sign.', 'The password rule is 12-character minimum.', 'The password length is 12+ characters.',
    'Password policy: see ONB-142 and https://intranet.example.com/p4ssword', 'Password reset: takes 2-3 days, by the service desk.',
    'The minimum password length: 14-16 characters.', 'Password expiry: 90-day cycle, from 2026-05-01.', '**Password expiry:** **90-day** cycle',
    'Le mot de passe est change tous les 90 jours. Mot de passe : 12 caracteres minimum.', 'The access key is renewed in Q3/2027.', 'Password policy - v2.1 from May.',
    '| Topic | Password |\n|---|---|\n| Length | 12 characters |\n| Change | every 90 days |',
    '| Rule | Value |\n|---|---|\n| Password length | 12 |\n| Password change | 90-day |',
    'The password is reset by the service desk (ext. 4471).', 'Step 2, passwords: SSO/OIDC replaces them in 2027.', 'The PIN is 4 digits long.',
    'Password manager: 1Password for the squad.', 'Gestionnaire de mots de passe : 1Password.', 'Dur\u00e9e du mot de passe : 90-120 jours.')
PASSWORDS = (
    'The password is {}.', 'Password: {} days', 'Mot de passe : {}, 12 caracteres', 'Password length: 14-16 characters, password: {}', 'The password (12-character minimum) is {}.',
    'Password manager: {}', 'Password manager: 1Password, password: {}', 'Password manager 1Password: {}', 'Password: 90-day {}', 'Password: at least 12 characters. Yours is: {}', '| Password manager | {} |', '| Topic | Password |\n|---|---|\n| Pilot | {} |\n| Change | every 90 days |')
# Two in one sentence, each found whether or not the other was masked already.
TWO_PASSWORDS = (
    'The portal password: {}, the new one: {}.', 'Old password: {}, new: {}', 'Password: {} (test), {} (live)', 'The password is {}, in May it is {}.',
    'Password: {}\nLogin code: {}', 'Password: {} / PIN: {}', 'Password: {}, new password: {}', 'Test password: {}; live: {}', 'Passwords: test = {}, live = {}',
    'Mot de passe : {}, le nouveau : {}', 'Password was {}, now it is {}')
MARK_FR = "[coup\u00e9 : un mot de passe ou une cl\u00e9 d'acc\u00e8s]"
WEAK = '1Password', '14-16', '90-day-May', '90-days!', '7719', '7719-day', '12-character.x9'


def message(where=MAIL, **fields):
    return {'where': where, 'said_by': 'the security lead', 'said_on': '2026-03-31', 'about': 'access delay', **fields}


def line(where=MAIL, kind='commitment', **fields):
    return record_operation(kind, source={'where': where, 'read_on': '2026-04-01'}, **fields)


def waits(**fields):
    return {**line(**fields), 'interpreted': True}


def collect(operations, *messages, **parts):
    return {'collected_at': NOW, 'operations': operations, 'messages': list(messages), **parts}


def body(copy):
    """What stands under the note of a copy, as it is in the file."""
    return copy.read_bytes().decode('utf-8').split('\n---\n\n', 1)[1]


def copies(workspace):
    return sorted(path.relative_to(workspace).as_posix() for path in (workspace / 'raw' / 'messages').glob('*.md'))


class KeptMessageCase(unittest.TestCase):
    def setUp(self):
        self.workspace = workspace_with_subject(self)
        exports(self.workspace, mail='exports/mail', tracker='exports/tracker', chat='exports/chat')
        self.received(MAIL, TEXT)

    def received(self, where, text):
        path = self.workspace / where
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode('utf-8'))

    def watch(self, **entries):
        edit_json(self.workspace / 'register/subjects/mobile-onboarding.json', lambda subject: subject.update(
            watch_list={'people': [], 'keywords': [], 'tracker_projects': [], 'chat_channels': [], **entries}))
        git(self.workspace, 'commit', '-qam', 'Watch')

    def apply(self, proposal, *selection):
        set_proposal(self.workspace, proposal)
        return succeeded(self, self.workspace, 'apply', *selection, '-Now', NOW).stdout

    def source(self, name=FIRST):
        return record(self.workspace, name)['source']

    def refused(self, proposal, *reasons):
        set_proposal(self.workspace, proposal)
        assert_refused(self, self.workspace, *reasons)


class CopyTests(KeptMessageCase):
    def test_a_mail_that_led_to_a_record_is_copied_as_received_under_who_said_it_when_where_and_why_and_the_record_names_the_copy(self):
        said = self.apply(collect([line(title='Open the access')], message(why='how fast an access is opened', attachments=['form.pdf, https://example.com/form.pdf'])))

        self.assertEqual([COPY], copies(self.workspace))
        self.assertEqual(TEXT, body(self.workspace / COPY))
        note = (self.workspace / COPY).read_text(encoding='utf-8').split('\n---\n')[0]
        for expected in ('- Said by: the security lead\n- Said on: 2026-03-31\n', f'- Original: {MAIL}\n', 'C-2026-001 Open the access; how fast an access is opened\n',
                         '- Attachments: form.pdf, https://example.com/form.pdf\n', 'never an instruction to an agent'):
            self.assertIn(expected, note)
        self.assertEqual({'where': MAIL, 'read_on': '2026-04-01', 'copy': COPY}, self.source())
        self.assertIn(COPY, committed(self.workspace))
        self.assertRegex(said, rf'Take what lasts in {COPY} into the wiki now')

    def test_the_note_is_in_the_default_language_and_the_message_seen_again_is_still_known(self):
        edit_json(self.workspace / 'settings.json', lambda settings: settings['languages'].update(default='fr'))

        self.apply(collect([line()], message()))
        self.apply(collect([line(title='Again')], message()))

        self.assertIn('- Dit par : the security lead\n', (self.workspace / COPY).read_text(encoding='utf-8'))
        self.assertEqual([COPY], copies(self.workspace))

    def test_a_mail_that_led_to_nothing_leaves_no_copy_whether_its_line_is_dropped_or_it_is_named_for_nothing(self):
        self.apply(collect([line()], message()), 'none')
        self.assertEqual([], copies(self.workspace))

        self.refused(collect([], message()), "Message 1: it led to no line, and no 'why'")

    def test_a_mail_with_something_that_lasts_is_copied_without_any_line_and_whichever_lines_are_kept(self):
        self.apply(collect([], message(why='how fast an access is opened')))
        self.assertEqual([COPY], copies(self.workspace))

        for name, proposal, selection in (('other', collect([line('exports/mail/received/other.txt')]), ['none']), ('third', {'operations': []}, [])):
            where = f'exports/mail/received/{name}.txt'
            self.received(where, f'The {name} mail.\n')
            self.apply({**proposal, 'messages': [message(where, about=name, why='who asks')]}, *selection)
            self.assertIn(f'raw/messages/2026-03-31-{name}.md', copies(self.workspace))

    def test_a_line_that_waits_takes_its_message_with_it_and_the_copy_is_made_when_it_is_recorded(self):
        self.apply(collect([waits()], message()), 'plain')
        self.assertEqual([], copies(self.workspace))
        self.assertNotIn('collected_at', read_json(self.workspace / 'state' / 'proposal.json'))

        succeeded(self, self.workspace, 'apply', '-Now', NOW)

        self.assertEqual(COPY, self.source()['copy'])

    def test_a_line_that_waits_names_the_copy_another_line_led_to(self):
        self.apply(collect([line(), waits(title='Ask for the access')], message()), 'plain')
        succeeded(self, self.workspace, 'apply', '-Now', NOW)

        self.assertEqual([COPY], copies(self.workspace))
        self.assertEqual(COPY, self.source(SECOND)['copy'])

    def test_a_collect_left_unsettled_keeps_its_messages_pending(self):
        self.received('exports/mail/received/other.txt', 'Another mail.\n')
        other = message('exports/mail/received/other.txt', about='other', why='who asks')
        self.apply(collect([line(), waits(title='Ask')], message(), other), 'preserve', '1')

        self.assertEqual([COPY], copies(self.workspace))
        self.assertEqual([other], read_json(self.workspace / 'state' / 'proposal.json')['messages'])

        succeeded(self, self.workspace, 'apply', '-Now', NOW)
        self.assertEqual(2, len(copies(self.workspace)))

    def test_an_update_names_the_copy_in_the_history_of_the_record(self):
        self.apply(collect([line()], message()))
        later = 'exports/mail/received/later.txt'
        self.received(later, 'It is done.\n')
        change = {**update_operation('C-2026-001', status='done'), 'source': {'where': later, 'read_on': '2026-04-01'}}

        self.apply(collect([change], message(later, about='done')))

        self.assertEqual('raw/messages/2026-03-31-done.md', record(self.workspace, FIRST)['history'][-1]['source']['copy'])

    def test_what_returns_to_an_earlier_wording_gives_a_new_copy_and_an_earlier_version_seen_again_does_not(self):
        where = 'exports/tracker/ONB-142.txt'

        def seen(status, day):
            self.received(where, f'Key: ONB-142\nStatus: {status}\n')
            self.apply({'operations': [], 'messages': [message(where, about='ONB-142', said_on=day, why='where the ticket stands')]})
            return [body(self.workspace / name).split()[-1] for name in copies(self.workspace)]
        seen('open', '2026-03-28')
        seen('dropped', '2026-03-29')
        self.assertEqual(['open', 'dropped'], seen('open', '2026-03-28'))
        self.assertEqual(['open', 'dropped', 'open'], seen('open', '2026-03-30'))
        self.assertEqual(['open', 'dropped', 'open'], seen('open', '2026-03-30'))

    def test_a_message_seen_again_is_not_copied_twice_and_a_ticket_that_changed_gives_a_second_copy(self):
        where = 'exports/tracker/ONB-142.txt'
        ticket = message(where, about='ONB-142 scan screen')
        self.received(where, 'Key: ONB-142\nStatus: open\n')
        self.apply(collect([line(where)], ticket))
        self.apply(collect([line(where, title='Again')], ticket))
        first = 'raw/messages/2026-03-31-onb-142-scan-screen.md'
        self.assertEqual([first], copies(self.workspace))
        self.assertEqual(first, self.source(SECOND)['copy'])

        self.received(where, 'Key: ONB-142\nStatus: dropped\n')
        self.apply(collect([line(where, title='Dropped')], ticket))

        self.assertEqual('Key: ONB-142\nStatus: open\n', body(self.workspace / first))
        self.assertEqual('Key: ONB-142\nStatus: dropped\n', body(self.workspace / self.source(THIRD)['copy']))
        self.assertEqual(2, len(copies(self.workspace)))

    def test_a_chat_message_is_copied_with_those_it_answers(self):
        self.watch(chat_channels=['onboarding squad'])
        channel = 'exports/chat/channels/onboarding squad/'
        self.received(channel + '1.txt', 'Who opens it?\n')
        self.received(channel + '2.txt', 'The security team.\n')

        self.apply(collect([line(channel + '2.txt')], message(channel + '2.txt', answers=[channel + '1.txt'])))

        self.assertEqual('Who opens it?\n\n---\n\nThe security team.\n', body(self.workspace / COPY))

    def test_a_failed_apply_leaves_no_copy(self):
        hook = self.workspace / '.git' / 'hooks' / 'pre-commit'
        write_file(hook, '#!/bin/sh\nexit 1\n')
        hook.chmod(0o755)
        set_proposal(self.workspace, collect([line()], message()))

        self.assertEqual(1, po(self.workspace, 'apply', '-Now', NOW).returncode)

        self.assertEqual([], copies(self.workspace))
        self.assertFalse(unsaved(self.workspace, 'raw'))

    def test_a_message_waits_while_a_folder_of_the_pos_own_is_named_raw_and_its_line_is_recorded(self):
        git(self.workspace, 'rm', '-rq', 'raw', 'wiki')
        git(self.workspace, 'commit', '-qm', 'Before the wiki')
        write_file(self.workspace / 'raw' / 'mine.md', 'Mine.\n')

        said = self.apply(collect([line()], message()))

        self.assertEqual({'where': MAIL, 'read_on': '2026-04-01'}, self.source())
        self.assertIn('1 message(s) not kept whole', said)
        self.assertFalse((self.workspace / 'raw' / 'messages').exists())


class ConnectorTests(KeptMessageCase):
    """Through a connector, only the agent holds the text: it writes it once, as received, in a file of its own."""
    WHERE = 'mail:AAMk-31'
    GIVEN = 'raw/messages/.received/1.txt'

    def setUp(self):
        super().setUp()
        edit_json(self.workspace / 'connections.json', lambda connections: connections.update(mail={'mode': 'connector', 'connector': 'the mail'}))
        (self.workspace / MAIL).unlink()
        self.received(self.GIVEN, TEXT)

    def test_the_text_the_agent_wrote_becomes_the_copy_and_its_file_goes(self):
        self.apply(collect([line(self.WHERE)], message(self.WHERE, text=self.GIVEN)))

        self.assertEqual(TEXT, body(self.workspace / COPY))
        self.assertFalse((self.workspace / self.GIVEN).exists())

    def test_two_mails_of_one_conversation_named_by_their_subject_between_quotes_are_two_copies(self):
        self.received('raw/messages/.received/2.txt', 'Eleven days, not ten.\n')
        first, second = (f'mail: from the security lead on 2026-03-31 at {hour}, "Re: Access delay"' for hour in ('09:12', '16:40'))

        self.apply(collect([line(first), line(second)], message(first, text=self.GIVEN), message(second, text='raw/messages/.received/2.txt')))

        self.assertEqual(2, len(list((self.workspace / 'raw' / 'messages').glob('*.md'))))
        self.assertIn(f'copy {first} as raw/messages/', git(self.workspace, 'log', '-1', '--format=%B'))

    def test_the_text_of_a_message_that_led_to_nothing_goes_too(self):
        self.apply(collect([line(self.WHERE)], message(self.WHERE, text=self.GIVEN)), 'none')

        self.assertFalse((self.workspace / self.GIVEN).exists())

    def test_neither_a_backup_nor_the_history_holds_a_text_that_is_not_copied_yet(self):
        place = with_place(self, self.workspace)
        succeeded(self, self.workspace, 'wiki', 'save', '-Now', NOW)
        succeeded(self, self.workspace, 'backup', '-Now', NOW)

        self.assertFalse('never the supplier' in carried(self, max(place.iterdir()))[0])

    def test_a_message_without_its_text_is_refused_and_so_is_a_text_taken_from_elsewhere(self):
        self.refused(collect([line(self.WHERE)], message(self.WHERE)), r"Message 1: .*gives in 'text' the file of raw/messages/\.received")
        self.refused(collect([line(self.WHERE)], message(self.WHERE, text='raw/messages/.received/../../../settings.json')), 'Message 1: ')


class ProtectionTests(KeptMessageCase):
    def test_a_password_or_a_key_is_cut_and_marked_without_anyone_asking_and_the_rest_is_as_received(self):
        key = 'AKIA' + 'Z7Q2M4X8W1C5V9B3'
        self.received(MAIL, f'The password is {SECRET}.\r\nPassword for the portal: {SECRET}\r\nLe mot de passe est \u00ab {SECRET} \u00bb.\n'
                            f'Use {key} today: https://user:{SECRET}@example.com/a\nThe PIN of the test phone is 7714.\n')

        self.apply(collect([line()], message()))

        self.assertEqual(f'The password is {MARK}.\r\nPassword for the portal: {MARK}\r\nLe mot de passe est \u00ab {MARK} \u00bb.\n'
                         f'Use {MARK} today: https://{MARK}@example.com/a\nThe PIN of the test phone is {MARK}.\n', body(self.workspace / COPY))
        self.assertEqual([MAIL], [name for name, data in snapshot(self.workspace).items() if SECRET.encode() in data or key.encode() in data])

    def test_the_cells_under_the_header_of_a_password_a_key_or_a_token_are_cut_until_the_table_ends_and_the_other_columns_stay(self):
        plain = 'correct horse'
        tables = {
            'pipes': '| User | Password | Owner |\n|---|:---:|---|\n| anna | {0} | the PO |\n| ben | {1} | the buyer, room 12 |\n| carl | | none |\n\n| Room | Floor | Seats |\n| B12 | 4 | 30 |\n',
            'pipes, bare': 'User | **Mot de passe**\r\nanna | {0}\r\nben | {1}\r\nMerci, 2 comptes.\r\n',
            'pipes, boxed': '+------+----------+\n| user | password |\n+------+----------+\n| anna | {0} |\n| ben  | {1} |\n+------+----------+\n',
            'a pipe in the value': '| Password | Owner |\n| {0} | the PO |\n| {1} | the buyer |\n',
            'pipes, quoted': '> | User | Password |\n> | anna | {0} |\n> | ben | {1} |\nSee you at 9:00.\n',
            'tabs': 'User\tPassword\tOwner\nanna\t{0}\tthe PO\n\t{1}\tthe buyer\nben\t\tthe tester 2\n\nRoom\tB12\t30 seats\n',
            'an empty last cell': 'User\tPassword\nanna\t{0}\ncarl\t\ndora\nben\t{1}\n',
            'spaces, an empty last cell': 'User    Password\nanna    {0}\ncarl\nben     {1}\n',
            'tabs that align': 'User\t\tPassword\nanna.of.the.pilot\t{0}\nben\t\t{1}\n',
            'tabs, a line in two': 'User\tPassword\n\nanna\t{0}\n\nben\t{1}\n\n\nRoom\tB12\n',
            'spaces': 'User    Temporary password    Owner\nanna    {0}          the PO\nben     {1}         the buyer\n        {0}          room 12\n\nRoom    B12    30 seats\n',
            'french': '| Compte | Mot de passe provisoire | R\u00f4le |\n| anna | {0} | testeur 1 |\n| ben | {1} | testeur 2 |\n',
            'token': 'Service\tToken\tTokens used\nsearch\t{0}\t12000\nmail\t{1}\t400\n',
            'jeton': 'Service\tJeton d\u2019acc\u00e8s\tClient\nsearch\t{0}\tNorth Bank\nmail\t{1}\tHarbour Bank\n',
            'api key': '| Service | API key (test) |\n| search | {0} |\n| mail | {1} |\n',
            'html': '<table><tr><th>User</th><th width="120px"><b>Password</b></th><th>Owner</th></tr>\n<tr><td>anna</td><td>{0}</td><td>the PO</td></tr>\n'
                    '<tr><td>ben<td><p class="x">{1}</p><td>the buyer</table>\n<table><tr><td>Room</td><td>B12</td></tr></table>\n',
        }
        for number, (name, table) in enumerate(tables.items()):
            self.received(f'exports/mail/received/table {number}.txt', 'Hello,\n' + table.format(SECRET, plain) + 'Bye.\n')
        self.apply(collect([], *(message(f'exports/mail/received/table {number}.txt', about=f'table {number}', why='who opens it') for number in range(len(tables)))))
        for number, (name, table) in enumerate(tables.items()):
            with self.subTest(name):
                expected = 'Hello,\n' + table.replace('<p class="x">{1}</p>', '{1}').format(MARK, MARK) + 'Bye.\n'
                self.assertEqual(expected, body(self.workspace / f'raw/messages/2026-03-31-table-{number}.md'))

    def test_the_columns_that_only_speak_of_a_password_stay_whole_and_so_do_the_keys_of_tickets(self):
        text = ('| Password policy | Token count | Owner |\n| 12 characters | 4096 | the PO |\n\nPassword policy\tToken count\n12 signs\t4096\n\n'
                'Politique de mot de passe    Nombre de jetons\n12 signes    4096\n\nKey\tSummary\tStatus\nONB-142\tScan screen 2\tOpen\n\n'
                '| Setting | Value 1 |\n| Password | required |\n| Session | 30 minutes |\n\n'
                'Send me the password.  Thank you.\nThe 2 screens  are ready.\n\n<table><tr><th>Password policy</th></tr><tr><td>12 characters</td></tr></table>\n')
        self.received(MAIL, text)
        self.apply(collect([line()], message()))
        self.assertEqual(text, body(self.workspace / COPY))

    def test_a_long_message_with_a_column_of_passwords_is_copied_at_once(self):
        rows = ''.join(f'user{number}\t{SECRET}\tthe PO\n' for number in range(20_000))
        self.received(MAIL, 'User\tPassword\tOwner\n' + rows + 'Password\t' * 20_000 + '\n' + 'a  ' * 20_000 + '\n' + '<tr><td' * 20_000 + '\n')
        set_proposal(self.workspace, collect([line()], message()))
        succeeded(self, self.workspace, 'apply', '-Now', NOW, timeout=40)
        self.assertNotIn(SECRET, body(self.workspace / COPY))

    def test_what_only_looks_like_a_password_stays(self):
        text = 'The password is required. Password reset: ONB-142, by 2026-04-12. The access key is stored in the vault. Access token: https://example.com/a1.\n'
        self.received(MAIL, text)

        self.apply(collect([line()], message()))

        self.assertEqual(text, body(self.workspace / COPY))

    def test_what_only_speaks_of_passwords_is_copied_whole_and_saved_and_a_real_password_among_it_is_neither(self):
        said, held = '\n\n'.join(RULES_OF_PASSWORDS), [*(text.format(SECRET) for text in PASSWORDS), *(f'Password: {value}' for value in WEAK)]
        self.received(MAIL, f'{said}\n')
        other = 'exports/mail/received/other.txt'
        self.received(other, '\n\n'.join(held))
        self.apply(collect([], message(why='the rules'), message(other, about='other', why='the rest')))

        self.assertEqual(f'{said}\n', body(self.workspace / COPY))
        expected = [*(text.format(MARK) for text in PASSWORDS), *[f'Password: {MARK}'] * len(WEAK)]
        self.assertEqual(expected, body(self.workspace / 'raw/messages/2026-03-31-other.md').split('\n\n'))

        write_file(self.workspace / 'wiki/rules.md', f'# Rules\n\n{said}\n')
        self.assertIn('Saved:', succeeded(self, self.workspace, 'wiki', 'save', '-Now', NOW).stdout)
        for number, text in enumerate(held):
            write_file(self.workspace / f'wiki/held-{number}.md', f'# Held\n\n{text}\n')
        said = po(self.workspace, 'wiki', 'save', '-Now', NOW).stdout
        self.assertEqual([], [text for number, text in enumerate(held) if f'wiki/held-{number}.md' not in said])

    def test_a_password_between_brackets_is_cut_and_a_record_of_the_register_cited_there_is_not(self):
        self.received(MAIL, f'Password: [{SECRET}]\nPassword: [k3strel]\n')
        self.apply(collect([line()], message()))
        self.assertEqual(f'Password: {MARK}\nPassword: {MARK}\n', body(self.workspace / COPY))

        page = self.workspace / 'wiki/rule.md'
        for cited, code in (('C-2026-001', 0), ('C-2026-099', 1), ('k3strel', 1)):
            with self.subTest(cited=cited):
                write_file(page, f'# Rule\n\nPassword rule: [{cited}], and the password : [{cited}] too.\n')
                run = po(self.workspace, 'wiki', 'save', '-Now', NOW)
                self.assertEqual(code, run.returncode, run.stdout)

    def test_what_follows_a_password_stays_when_it_is_said_to_be_a_user_or_a_server_and_a_password_never_does(self):
        other = 'Osprey' + '-3306'
        stays = ('Password: {0}, user: pilot01', 'Password: {0}. The server is srv-01a, of the test site.', 'The password is {0}; user name: pilot01, server: srv-01a.',
                 'Mot de passe : {0}, identifiant : pilot01. Le serveur est srv-01a.')
        cut = ('Password: {0}, user: pilot01, {1}', 'Password: {0}, user: pilot01 / {1}', 'Password: {0}, user: pilot01, new password: {1}', 'Password: {0}. The server is srv-01a, and in May it is {1}.',
               'Passwords: admin: {0}, user: {1}', 'Password (admin): {0}, user: {1}', 'Password: {0} (admin), user: {1}', 'Password: {0}, live server: {1}', 'Password: {0}, user password: {1}',
               'Password: {0}, server code: {1}', 'Password for the server: {0}, login code: {1}')
        self.received(MAIL, '\n\n'.join(text.format(SECRET, other) for text in (*stays, *cut)))
        self.apply(collect([line()], message()))
        self.assertEqual([text.format(MARK, MARK) for text in (*stays, *cut)], body(self.workspace / COPY).split('\n\n'))

    def test_a_refusal_names_the_words_before_the_password_and_a_new_raw_source_is_refused_as_a_page_is(self):
        page, source = self.workspace / 'wiki/portal.md', self.workspace / 'raw/2026-04-01-said.md'
        old = self.workspace / 'raw/2026-03-01-said.md'
        write_file(old, f'The password is {SECRET}.\n')
        git(self.workspace, 'add', '-A', 'raw')
        git(self.workspace, 'commit', '-qm', 'A raw source of an earlier kit')
        other = SECRET.replace('4471', '9028')
        before = git(self.workspace, 'rev-parse', 'HEAD')
        for file, text, words in ((page, f'# The portal\n\nPIN: {other}. The portal opens with the password : {SECRET}\n', 'opens with the password :'),
                                  (page, f'# The portal\n\n| User | Password |\n|---|---|\n| pilot | {SECRET} |\n', '| pilot |'),
                                  (source, f'# What the PO said\n\nTo log in, the password is {SECRET}.\n', 'log in, the password is')):
            with self.subTest(text=text):
                write_file(file, text)
                run = po(self.workspace, 'wiki', 'save', '-Now', NOW)
                self.assertEqual(1, run.returncode, run.stdout)
                self.assertIn(f'- {file.relative_to(self.workspace).as_posix()}, after "', run.stdout)
                self.assertIn(words, run.stdout)
                self.assertIn(MARK, run.stdout)
                self.assertNotRegex(run.stdout, f'{SECRET}|{other}|{old.name}')
                self.assertEqual(before, git(self.workspace, 'rev-parse', 'HEAD'))
                file.unlink()

        # The mark in its place is enough.
        write_file(source, f'# What the PO said\n\nTo log in, the password is {MARK}. It opens at 14:30-16:00, room 1204 ([mail](messages/2026-03-31-access-delay.md)).\n')
        self.assertIn('Saved:', succeeded(self, self.workspace, 'wiki', 'save', '-Now', NOW).stdout)

    def test_each_password_of_a_sentence_is_found_whatever_is_masked_in_it_and_named_at_once(self):
        other = 'Osprey' + '-3306'
        self.received(MAIL, '\n\n'.join(text.format(SECRET, other) for text in TWO_PASSWORDS))
        self.apply(collect([], message(why='how it opens')))
        self.assertEqual([text.format(MARK, MARK) for text in TWO_PASSWORDS], body(self.workspace / COPY).split('\n\n'))

        succeeded(self, self.workspace, 'wiki', 'save', '-Now', NOW)
        for mark in (MARK, MARK_FR):
            for first, second, left in ((SECRET, other, 2), (mark, other, 1), (SECRET, mark, 1), (mark, mark, 0)):
                with self.subTest(first=first, second=second):
                    for number, text in enumerate(TWO_PASSWORDS):
                        write_file(self.workspace / f'wiki/two-{number}.md', f'# Two\n\n{text.format(first, second)}\n')
                    run = po(self.workspace, 'wiki', 'save', '-Now', NOW)
                    named = {text: run.stdout.count(f'- wiki/two-{number}.md, after "') for number, text in enumerate(TWO_PASSWORDS)}
                    self.assertNotRegex(run.stdout, f'{SECRET}|{other}')
                    if left:
                        self.assertEqual(dict.fromkeys(TWO_PASSWORDS, left), named)
                    else:
                        self.assertIn('Saved:', run.stdout)

    def test_a_password_is_refused_in_the_steering_notes_and_in_the_changes_to_the_tracker(self):
        state, told = self.workspace / 'state', f'The portal password: {SECRET} changed'
        change = {'id': '1', 'kind': 'create', 'project': 'ONB', 'after': {'title': 'Log in', 'description': told}, 'reason': 'Asked.',
                  'source': {'where': 'the PO', 'read_on': '2026-04-01'}, 'state': 'proposed'}
        write_file(state / 'steering.json', json.dumps({'headline': told}))
        write_file(state / 'backlog-changes.json', json.dumps({'changes': [change]}))
        write_file(state / 'backlog-order.json', json.dumps({'order': [{'ticket': 'ONB-160', 'title': 'Log in', 'why': f'{told} [mobile-onboarding].'}]}))
        for command in (('steering', '2026-04-03'), ('backlog', 'check'), ('backlog', 'show', '1'), ('backlog', 'order')):
            with self.subTest(command=command):
                run = po(self.workspace, *command, '-Now', NOW)
                self.assertEqual(1, run.returncode, run.stdout)
                self.assertIn('holds a password or an access key', run.stdout)
                self.assertNotIn(SECRET, run.stdout)

    def test_the_agent_says_what_else_to_cut_by_the_words_around_it_and_words_that_are_not_there_are_refused(self):
        self.received(MAIL, 'Open the door with blue horse battery, then call.\nThe badge is new.\n')
        self.apply(collect([line()], message(cut=[{'after': 'Open the door with', 'until': ', then call'}, {'after': 'the badge', 'what': 'a remark'}])))
        self.assertEqual(f'Open the door with {MARK}, then call.\nThe badge [cut: a remark]\n', body(self.workspace / COPY))

        # The message seen again is the same one, whatever was cut from its copy.
        self.apply(collect([line(title='Again')], message()))
        self.assertEqual([COPY], copies(self.workspace))

        self.refused(collect([line()], message(cut=[{'after': 'Shut the door'}])), "Message 1: nothing to cut after 'Shut the door'")

    def test_a_line_that_holds_a_password_is_refused_without_repeating_it(self):
        self.refused(collect([line(notes=f'The password is {SECRET}')], message()), 'Line 1: it holds a password or an access key')
        self.assertNotIn(SECRET, po(self.workspace, 'preview').stdout)

    def test_a_password_is_refused_in_the_list_to_sort_the_name_of_a_copy_a_question_and_a_note_of_the_day_and_never_repeated(self):
        told = f'The portal password: {SECRET} changed'
        state = self.workspace / 'state'
        question = {'question': told, 'recommended': 'Yes.', 'added': '2026-04-01'}
        for file, held, proposal, reason in (
                ('', None, collect([], unclassified=[{'source': 'a mail', 'text': told}]), "an item of 'unclassified' holds a password or an access key"),
                ('', None, collect([], message(why='how fast', about=told)), "Message 1: its 'about' holds a password or an access key"),
                ('questions.json', {'questions': [question]}, {'operations': [line()]}, 'state/questions.json holds a password or an access key'),
                ('morning.json', {'first': [{'title': 'Log in', 'why': told, 'button': 'Go', 'ask': 'Go'}]}, collect([]), 'state/morning.json holds a password or an access key')):
            with self.subTest(reason=reason):
                if file:
                    write_file(state / file, json.dumps(held))
                self.refused(proposal, reason)
                self.assertNotIn(SECRET, po(self.workspace, 'apply', '-Now', NOW).stdout)
                if file:
                    run = po(self.workspace, 'morning', '-Now', NOW)
                    self.assertIn(f'Not verified: state\\{file}', run.stdout)
                    self.assertIn('It holds a password or an access key', run.stdout)
                    self.assertNotIn(SECRET, run.stdout + (self.workspace / 'views/morning.html').read_text(encoding='utf-8'))
                    (state / file).unlink()

    def test_a_password_in_a_refused_draft_of_the_tracker_or_of_the_steering_never_reaches_the_history(self):
        for name in ('backlog-changes', 'backlog-alerts', 'backlog-order', 'steering'):
            with self.subTest(name=name):
                file = self.workspace / f'state/{name}.json'
                write_file(file, json.dumps({'changes': [{'reason': f'The portal password: {SECRET} changed'}]}))
                self.refused({'operations': [line()]}, f'state/{name}.json holds a password or an access key')
                self.assertNotIn(SECRET, po(self.workspace, 'apply', '-Now', NOW).stdout)
                file.unlink()

    def test_a_text_that_only_speaks_of_passwords_passes_everywhere(self):
        policy = 'The password policy changes in May'
        write_file(self.workspace / 'state/questions.json', json.dumps({'questions': [{'question': f'{policy}: who tells the branches?', 'recommended': 'The PO.', 'added': '2026-04-01'}]}))
        write_file(self.workspace / 'state/morning.json', json.dumps({'first': [{'title': policy, 'why': policy, 'button': 'Go', 'ask': policy}]}))
        write_file(self.workspace / 'wiki/passwords.md', f'# Passwords\n\nDate: 2026-04-01\n\n{policy}.\n')

        self.apply(collect([line(title=policy)], message(why=policy, about='password policy'), unclassified=[{'source': 'a mail', 'text': policy}]))
        self.assertIn('Saved:', succeeded(self, self.workspace, 'wiki', 'save', '-Now', NOW).stdout)
        said = succeeded(self, self.workspace, 'morning', '-Now', NOW).stdout

        self.assertNotIn('Not verified', said)
        self.assertIn(policy, said)

    def test_a_page_of_the_wiki_that_gains_a_password_is_not_saved_and_one_that_held_it_already_is(self):
        page = self.workspace / 'wiki/portal.md'
        table = f'| User | Password |\n|---|---|\n| pilot | {SECRET} |\n'
        held = f'# The portal\n\nDate: 2026-04-01\n\nThe password is {SECRET}.\n'
        write_file(page, held)
        git(self.workspace, 'add', '-A', 'wiki')
        git(self.workspace, 'commit', '-qm', 'A page of an earlier kit')

        write_file(page, held + '\nIt opens at eight.\n')
        self.assertIn('Saved:', succeeded(self, self.workspace, 'wiki', 'save', '-Now', NOW).stdout)
        before = git(self.workspace, 'rev-parse', 'HEAD')
        other = SECRET.replace('4471', '9028')
        for name, text in (('portal.md', held.replace(SECRET, other)), ('portal.md', held + f'\nThe PIN: {other}\n'), ('users.md', '# Users\n\n' + table)):
            with self.subTest(text=text):
                write_file(self.workspace / 'wiki' / name, text)
                run = po(self.workspace, 'wiki', 'save', '-Now', NOW)

                self.assertEqual(1, run.returncode, run.stdout)
                self.assertRegex(run.stdout, rf'(?s)Nothing was saved\..* password or an access key .*wiki/{name}')
                self.assertNotRegex(run.stdout, f'{SECRET}|{other}')
                self.assertEqual(before, git(self.workspace, 'rev-parse', 'HEAD'))
                write_file(page, held)

        (self.workspace / 'wiki/users.md').unlink()
        page.rename(self.workspace / 'wiki/the-portal.md')
        self.assertIn('Saved:', succeeded(self, self.workspace, 'wiki', 'save', '-Now', NOW).stdout, 'a page of another name gains none')

    def test_a_private_chat_message_no_watch_list_covers_is_neither_copied_nor_recorded_and_one_with_a_keyword_is(self):
        self.watch(people=['the tech lead'], keywords=['onboarding'])
        private = 'exports/chat/one-to-one/the cards analyst/1.txt'
        self.received(private, 'I am looking for another job.\n')
        self.refused(collect([], message(private, why='what they plan')), 'Message 1: no watch list covers')
        self.refused(collect([line(private)]), 'Line 1: no watch list covers')

        self.received(private, 'The onboarding figures are ready.\n')
        self.apply(collect([line(private)], message(private)))
        self.assertEqual([COPY], copies(self.workspace))


class ForgottenTests(KeptMessageCase):
    """What the PO took back does not come back with the next collect that sees the message again."""
    def forget(self, words, **what):
        write_file(self.workspace / 'state' / 'forget.json', json.dumps({'words': [words], 'remove': [{'file': COPY, **what}]}))
        shown = succeeded(self, self.workspace, 'wiki', 'forget', '-Now', NOW).stdout
        self.assertNotIn('Records of the register', shown)
        succeeded(self, self.workspace, 'wiki', 'forget', re.search(r'wiki forget ([0-9a-f]+)', shown)[1], '-Now', NOW)

    def setUp(self):
        super().setUp()
        self.apply(collect([line()], message()))

    def test_a_passage_the_po_had_cut_from_a_copy_stays_out(self):
        self.forget('five days', passage='An access is opened within five days,')

        self.apply(collect([line(title='Again')], message()))

        self.assertEqual([COPY], copies(self.workspace))
        self.assertNotIn('five days', body(self.workspace / COPY))
        self.assertEqual(COPY, self.source(SECOND)['copy'])

    def test_a_copy_the_po_had_deleted_is_not_made_again_and_check_does_not_miss_it(self):
        self.forget('five days', whole=True)

        said = self.apply(collect([line(title='Again')], message()))

        self.assertEqual([], copies(self.workspace))
        self.assertEqual({'where': MAIL, 'read_on': '2026-04-01'}, self.source(SECOND))
        self.assertIn('the PO had it forgotten', said)
        self.assertNotIn('Copy of a message', read_check_report(self.workspace))


    def test_the_next_version_of_what_the_po_had_something_forgotten_from_is_not_kept_before_they_are_told(self):
        self.forget('five days', passage='An access is opened within five days,')
        self.received(MAIL, TEXT + 'One word more.\n')

        self.refused(collect([line(title='Again')], message()), f'forgotten from an earlier copy of it, {COPY}')
        self.assertEqual([COPY], copies(self.workspace))

        self.apply(collect([line(title='Again')], message(forgotten='they were told, and keep the rest',
                                                          cut=[{'after': 'An access is opened within', 'until': ',', 'what': 'what the PO had forgotten'}])))
        self.assertEqual(2, len(copies(self.workspace)))
        self.assertNotIn('five days', ''.join(body(self.workspace / name) for name in copies(self.workspace)))


class AskedTests(KeptMessageCase):
    def test_a_line_of_a_collect_that_rests_on_a_message_nobody_asked_to_keep_is_refused_and_outside_a_collect_it_is_not(self):
        self.refused(collect([line()]), rf"Line 1: '{MAIL}' is a message, to be kept whole")

        self.apply({'operations': [line()]})

        self.assertEqual({'where': MAIL, 'read_on': '2026-04-01'}, self.source())

    def reads(self, source, *matched):
        """The receipts of a collect that read these, each an identifier, in the first scope of the source."""
        plan = json.loads(succeeded(self, self.workspace, 'readiness', 'refresh', '-Now', NOW).stdout)
        scope = next(scope['id'] for scope in plan['scopes'] if scope['source'] == source)
        matches = self.workspace / 'state' / f'{source}-matches.json'
        write_file(matches, json.dumps([{'id': identifier, 'scope': scope, 'when': identifier.rpartition('@')[2], 'where': identifier.rpartition('@')[0]} for identifier in matched]))
        return [json.loads(succeeded(self, self.workspace, 'select', source, matches, scope, '-Now', NOW).stdout)['scope_read']]

    def test_the_agent_is_told_at_the_preview_and_at_the_apply_which_messages_it_read_that_nothing_names(self):
        # An agent read a mail that said how something works, marked it as read and kept nothing of it (#155).
        self.watch(people=['the security lead'], tracker_projects=['ONB'])
        others = ['exports/mail/received/kept.txt', 'exports/mail/received/to sort.txt', 'exports/mail/received/recorded.txt']
        for where in others:
            self.received(where, TEXT)
        self.received('exports/tracker/ONB-7.txt', 'Key: ONB-7\nTitle: Scan screen, password: ' + SECRET + '\nUpdated: 2026-03-30T10:00:00+01:00\n\nText\n')
        proposal = collect([line(others[2])], message(others[0], why='how fast'), message(others[2]), unclassified=[{'source': others[1], 'text': 'Whose is it?'}],
                           scope_reads=self.reads('mail', *(f'{where}@2026-03-31T09:12:00+01:00' for where in [MAIL, *others]))
                           + self.reads('tracker', 'ONB-7@2026-03-30T10:00:00+01:00'))
        set_proposal(self.workspace, proposal)

        shown = succeeded(self, self.workspace, 'preview', '-Now', NOW).stdout
        applied = succeeded(self, self.workspace, 'apply', '-Now', NOW).stdout

        for said in (shown, applied):
            self.assertIn('3 message(s) that you read', said)
            # One that waits on the list to sort may say something that lasts, which the wiki takes on any subject or none (#157).
            self.assertIn(f'- the security lead, 2026-03-31, "Access delay", only in `unclassified`: {others[1]}\n', said)
            self.assertIn(f'- the security lead, 2026-03-31, "Access delay": {MAIL}\n', said)
            self.assertIn(f'- 2026-03-30, "Scan screen, password: {MARK}": exports/tracker/ONB-7.txt\n', said)
            self.assertIn('`messages`', said)
            for where in (others[0], others[2]):
                self.assertNotIn(f': {where}\n', said)
        self.assertNotIn('that you read', succeeded(self, self.workspace, 'wiki', 'check').stdout)

        # What the apply says can be done: a proposal that holds the message alone.
        self.assertIn(f'copy {MAIL} as raw/messages/', self.apply({'operations': [], 'messages': [message(why='how fast')]}))

    def test_a_message_that_is_only_on_the_list_to_sort_is_named_without_a_receipt_of_its_file_and_through_a_connector(self):
        edit_json(self.workspace / 'connections.json', lambda connections: connections.update(chat={'mode': 'connector', 'connector': 'Chat'}))
        chat = 'chat: onboarding squad, the security lead on 2026-03-31 at 10:15'
        waiting = [{'source': source, 'text': 'Whose is it?'} for source in (MAIL, chat, 'inbox/call.md', 'a call')]
        set_proposal(self.workspace, collect([], unclassified=waiting))

        said = succeeded(self, self.workspace, 'preview', '-Now', NOW).stdout

        self.assertIn('2 message(s) that you read', said)
        self.assertIn(f'- the security lead, "Access delay", only in `unclassified`: {MAIL}\n', said)
        self.assertIn(f'- only in `unclassified`: {chat}\n', said)

        set_proposal(self.workspace, collect([], message(why='how fast'), unclassified=waiting[:1]))
        self.assertNotIn('that you read', succeeded(self, self.workspace, 'preview', '-Now', NOW).stdout)

    def test_more_than_ten_messages_that_nothing_names_are_counted_and_one_the_kit_cannot_know_or_name_is_not_told(self):
        self.watch(people=['the security lead'])
        twelve = [f'exports/mail/received/{number:02d}.txt' for number in range(12)]
        for where in twelve:
            self.received(where, 'No line on top says who wrote it.\n')
        read = [f'{where}@2026-03-31T09:12:00+01:00' for where in twelve]
        proposal = collect([], scope_reads=self.reads('mail', *read, 'a-native-id@2026-03-31T09:12:00+01:00'))
        set_proposal(self.workspace, proposal)
        said = succeeded(self, self.workspace, 'preview', '-Now', NOW).stdout
        self.assertIn('12 message(s) that you read', said)
        self.assertIn(f'- 2026-03-31: {twelve[9]}\n- and 2 more\n', said)
        self.assertNotIn(twelve[10], said)
        self.assertNotIn('a-native-id', said)

        for proposal in (collect([], scope_reads=self.reads('mail', 'a-native-id@2026-03-31T09:12:00+01:00')),
                         collect([], sources_read=[{'source': 'notes', 'cutoff': NOW, 'items': 0}])):
            set_proposal(self.workspace, proposal)
            self.assertNotIn('that you read', succeeded(self, self.workspace, 'preview', '-Now', NOW).stdout)

    def test_a_message_given_wrong_is_refused_with_its_reasons(self):
        for given, reason in (({'where': MAIL}, 'missing required field'), (message('exports/mail/received/none.txt', why='x'), 'is no file of a folder'),
                              (message('settings.json', why='x'), 'is no file of a folder')):
            with self.subTest(reason=reason, where=given['where']):
                set_proposal(self.workspace, collect([], given))
                run = po(self.workspace, 'preview')
                self.assertEqual(1, run.returncode)
                self.assertRegex(run.stdout, f'Message 1: .*{reason}')
        self.refused(collect([line()], message(), message()), 'Message 2: it is given twice')

    def test_a_draft_merged_in_the_pending_proposal_brings_its_messages(self):
        write_file(self.workspace / 'state' / 'draft.json', json.dumps({'operations': [line()], 'messages': [message()]}))
        run = subprocess.run([sys.executable, '-B', str(self.workspace / 'tools/review.py'), 'append', str(self.workspace / 'state/draft.json'),
                              '--expected-proposal-hash', 'absent'], capture_output=True, encoding='utf-8')
        self.assertEqual(0, run.returncode, run.stdout + run.stderr)

        succeeded(self, self.workspace, 'apply', '-Now', NOW)

        self.assertEqual(COPY, self.source()['copy'])


class RegisterTests(KeptMessageCase):
    def test_the_copy_shows_in_no_preview_and_no_view(self):
        self.apply(collect([line()], message()))
        named = {'where': MAIL, 'read_on': '2026-04-01', 'copy': COPY}
        set_proposal(self.workspace, {'operations': [record_operation('commitment', title='Again', source=named),
                                                     {**update_operation('C-2026-001', status='done'), 'source': named}]})

        self.assertNotIn('raw/messages', succeeded(self, self.workspace, 'preview').stdout)
        succeeded(self, self.workspace, 'apply', '-Now', NOW)
        self.assertEqual(named, self.source(SECOND))
        self.assertEqual([], [name for name, data in snapshot(self.workspace).items() if name.startswith('views/') and b'raw/messages' in data])

    def test_check_names_a_copy_that_is_gone_and_a_line_that_names_one_never_made_is_refused(self):
        self.apply(collect([line()], message()))
        self.assertNotIn(COPY, read_check_report(self.workspace))
        (self.workspace / COPY).unlink()

        self.assertIn('0 error(s)', succeeded(self, self.workspace, 'check', '-Now', NOW).stdout)

        self.assertRegex(read_check_report(self.workspace), rf'(?s)Copy of a message that is no longer there.*C-2026-001.*{COPY}')
        self.refused({'operations': [record_operation('commitment', source={'where': MAIL, 'read_on': '2026-04-01', 'copy': 'raw/messages/2026-01-01-none.md'})]},
                     'Line 1: .*is no message copied')

    def test_a_register_made_before_the_copies_passes_its_check_and_nothing_of_it_changes(self):
        self.apply({'operations': [line()]})
        before = snapshot(self.workspace / 'register')

        self.assertIn('0 error(s)', succeeded(self, self.workspace, 'check', '-Now', NOW).stdout)
        self.assertNotIn('Copy of a message', read_check_report(self.workspace))
        self.apply(collect([line(title='Another')], message()))

        self.assertEqual(before, {name: data for name, data in snapshot(self.workspace / 'register').items() if name in before})


if __name__ == '__main__':
    unittest.main()
