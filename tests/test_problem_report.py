"""The problem report: a short file on what went wrong with the kit, which the PO may post in public.
The program is started as the agent starts it, from a workspace or from the clone of the kit, and the
tests read the file it leaves. Every name is fictional."""
import json
import os
import re
import shutil
import unicodedata
import unittest
from pathlib import Path

from helpers import (KIT, edit_json, new_workspace, operation_lock, record_operation, set_proposal, start, subject_operation, succeeded,
                     temporary_folder, unsaved, write_file)

PAGE = 'https://github.com/adrien-mounier/po-kit'


def a_po(test):
    """The environment of a PO whose account, home folder and git name are fictional."""
    home = temporary_folder(test) / 'Zoé Marchetti'
    home.mkdir()
    write_file(home / 'gitconfig', '[user]\n\tname = Zoé Marchetti\n\temail = zoe@example.com\n')
    known = ('USERNAME', 'USER', 'LOGNAME', 'USERPROFILE', 'HOME', 'HOMEPATH', 'GIT_AUTHOR_NAME', 'GIT_COMMITTER_NAME',
             'GIT_AUTHOR_EMAIL', 'GIT_COMMITTER_EMAIL', 'COMPUTERNAME', 'HOSTNAME', 'USERDOMAIN')
    return dict({name: value for name, value in os.environ.items() if name.upper() not in known},
                USERNAME='zmarchetti7', USER='zmarchetti7', LOGNAME='zmarchetti7', COMPUTERNAME='ZM-LAPTOP', USERDOMAIN='ZM-LAPTOP', USERPROFILE=str(home), HOME=str(home),
                GIT_CONFIG_GLOBAL=str(home / 'gitconfig'), GIT_CONFIG_NOSYSTEM='1')


def report(test, program_folder, error, *args, step='apply', env=None):
    """Starts the program on an error the agent left in a file, and gives back its run and its report."""
    file = temporary_folder(test) / 'error.txt'
    file.write_bytes(error if isinstance(error, bytes) else error.encode('utf-8'))
    run = start(program_folder / 'tools' / 'problem_report.py', '--step', step, '--agent', 'the fake agent', '--error-file', file, *args,
                env=env or a_po(test))
    test.assertEqual(0, run.returncode, run.stdout)
    return run, Path(run.stdout.splitlines()[0].partition(': ')[2]).read_text(encoding='utf-8')


def plain(text):
    """A text without its accents and its case, to find a name however it is written."""
    return ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c)).casefold()


def a_workspace_with_names(test):
    """A workspace whose register and settings name people, clients, a sponsor and projects."""
    workspace = new_workspace(test)
    edit_json(workspace / 'settings.json', lambda settings: settings.update(
        clients=['Harbour Crédit', 'the lagoon team', 'Data'], sponsor={'name': 'Ingrid Sørensen', 'email': 'ingrid.sorensen@example.com'}))
    set_proposal(workspace, {'operations': [
        subject_operation(title='Mobile onboarding', clients=['Harbour Crédit'], sponsor='Ingrid Sørensen',
                          watch_list={'people': ['Mark Page', 'Jean-Benoît Quéré'], 'tracker_projects': ['ONBX'], 'chat_channels': ['falcon-squad']}),
        subject_operation(title='Data', notes='Seen with Oksana on Monday.'),
        record_operation('commitment', title='Send the tariff grid to Harbour Crédit before the end of the quarter', subject='line 1', owner='Li Wei')]})
    succeeded(test, workspace, 'apply', '-Today', '2026-03-02')
    return workspace


class ProblemReportTests(unittest.TestCase):
    def assertHoldsNone(self, text, *names):
        # The kit's own page, which the report may name, holds a name of its own.
        # The system may be a Windows Server, which is no name either.
        said = plain(re.sub('(?m)^- System: .*', '', text.replace(PAGE, '')))
        self.assertEqual([], [name for name in names if plain(name) in said], text)

    def test_from_a_workspace_the_report_holds_the_step_the_error_and_the_versions(self):
        workspace = new_workspace(self)
        write_file(workspace / 'tools' / 'kit-version.txt', 'v1.2.0\n')

        run, text = report(self, workspace, 'PermissionError: [WinError 5] Access is denied')

        for part in ('Step that failed: apply', 'PermissionError: [WinError 5] Access is denied', 'Kit: v1.2.0',
                     'Agent: the fake agent', 'Python: 3.12'):
            self.assertIn(part, text)
        self.assertRegex(text, r'System: \w+')
        self.assertRegex(text, r'uv: \d+\.\d+')
        self.assertRegex(text, r'Git: \d+\.\d+')
        self.assertIn(str(workspace / 'state' / 'problem-report.md'), run.stdout)
        self.assertIn(PAGE + '/issues', run.stdout)

    def test_the_names_of_the_register_and_the_settings_are_taken_out_in_any_case_with_or_without_accents_whole_or_in_part(self):
        workspace, env = a_workspace_with_names(self), a_po(self)
        planted = ('Ingrid Sørensen', 'INGRID SORENSEN', 'ingrid.sorensen', 'IngridSorensen', 'sørensen', 'Harbour Crédit', 'HARBOUR-CREDIT',
                   'harbour_credit', 'credit', 'Cre\u0301dit', 'the Lagoon Team', 'mobile-onboarding', 'Mobile Onboarding', 'MobileOnboarding',
                   'Onboarding', 'Jean-Benoit', 'quere', 'QUÉRÉ', 'Mark Page', 'mark page', 'Mark', 'ONBX-142', 'falcon-squad', 'Falcon',
                   'Oksana', 'li wei', 'Wei', 'tariff grid to harbour', 'Zoé', 'zoe', 'MARCHETTI', 'zmarchetti7', 'Cr\\u00e9dit', 'Cr\\xe9dit',
                   'Cr\\xc3\\xa9dit', 'Cr\\303\\251dit', 'Cr%C3%A9dit', 'CrÃ©dit', 'Cr├®dit', 'Har\nbour Cr\n  édit')
        _, text = report(self, workspace, ''.join(f'line {number}: the value {name} is not allowed here\n' for number, name in enumerate(planted)),
                         step='apply for Ingrid', env=env)

        said = plain(text.replace(PAGE, ''))
        for number, name in enumerate(planted):
            with self.subTest(name):
                line = re.search(rf'line {number}: the value ([\s\S]*?) is not allowed here', said)
                self.assertIsNotNone(line, text)
                self.assertNotRegex(line[1].replace('[name]', '').removeprefix('the '), '[a-z]')
        self.assertHoldsNone(text, 'Ingrid')

    def test_an_error_that_is_no_refusal_keeps_its_own_words(self):
        workspace = new_workspace(self)
        for error in ('{"error": {"code": 429, "message": "Rate limit exceeded", "status": "RESOURCE_EXHAUSTED"}}', 'HTTP 403: {"title": "Forbidden", "detail": "Insufficient permission"}',
                      'Traceback: bad value {"mode": "connector"} in connections.json'):
            with self.subTest(error):
                self.assertIn(error, report(self, workspace, error)[1])

    def test_a_line_of_a_proposal_loses_its_names_wherever_it_is_cut_and_whatever_holds_it(self):
        workspace = new_workspace(self)
        line = '{"op":"create","fields":{"title":"Settle the Falcone penalty","source":{"where":"inbox/falcone.md","read_on":"2026-03-10"},"owner":"Marta Lindqvist","due_date":"2026-04-01"}}'
        for label, error in {'whole': line, 'cut at both ends': line[line.index('Falcone'):line.index(',"due_date')], 'cut inside a name': line[line.index('Falcone'):line.index('qvist')],
                             'inside other JSON': json.dumps({'output': line})}.items():
            with self.subTest(label):
                self.assertHoldsNone(report(self, workspace, error)[1], 'Falcone', 'Marta', 'Lind')

    def test_the_wiki_and_its_raw_sources_leave_neither_their_names_nor_their_text(self):
        workspace = new_workspace(self)
        write_file(workspace / 'wiki' / 'supplier-access.md', '# Supplier access\n\nDate: 2026-04-01\n\nThe buyer asks for the badge, never the supplier.\n'
                   '\nNobody replies.\n\nSee [the turnstile desk](turnstile-desk.md).\n')
        write_file(workspace / 'wiki' / 'systems.md', '# Systems\n')
        write_file(workspace / 'wiki' / 'weekly.md', '# Weekly\n')
        write_file(workspace / 'wiki' / 'old versions' / 'the last list.md', '# The last list\n')
        write_file(workspace / 'raw' / '2026-04-01-access-delay.md', 'Said by mail, kept for the delay.\n\n> From: Priya Nair\n> the badge takes five days\n')
        write_file(workspace / 'raw' / 'budget.xlsx', b'PK\x03\x04\x00'.decode('latin-1'))
        error = f'''- wiki/supplier-access.md links to turnstile-desk.md, which is not there.
- wiki/systems.md is missing from the list, wiki/index.md.
- wiki/weekly.md: no other page links to it.
- wiki/old versions/the last list.md names no raw source.
- raw/2026-04-01-access-delay.md is named neither by a page nor by the log: an item left halfway. Finish it.
- raw\\budget.xlsx was changed since it was saved.
- wiki/spare-keys.md and wiki/keys-spare.md are two pages on the same thing, by their names: make them one.
No page says this in the same words any more, since the last save.
- "The porter keeps the "spare" keys"
OSError: cannot open {workspace}\\wiki\\systems.md
  File "{workspace.as_posix()}/raw/2026-04-01-access-delay.md", line 4
ValueError: 'the buyer asks for the badge, never the supplier'
KeyError: 'Nobody replies.'
the badge takes five days, wrote Priya
systems.md, weekly.md and [[Supplier access]] cannot be read
'''

        _, text = report(self, workspace, error, step='wiki save, on the page Supplier access')

        self.assertHoldsNone(text, 'supplier', 'turnstile', 'systems', 'weekly', 'versions', 'the last list', 'delay', 'budget', 'buyer', 'badge', 'nobody',
                             'replies', 'five days', 'priya', 'porter', 'keys', 'spare')
        for kept in ('- wiki/[name].md links to [name].md, which is not there.', '- wiki/[name].md is missing from the list, wiki/index.md.',
                     '- raw/[name].md is named neither by a page nor by the log: an item left halfway. Finish it.', '[folder]/wiki/[name].md'):
            self.assertIn(kept, text)

    def test_a_workspace_made_before_the_wiki_is_read_whole_without_it(self):
        workspace = new_workspace(self)
        for folder in ('raw', 'wiki'):
            shutil.rmtree(workspace / folder)

        run, text = report(self, workspace, 'ValueError: Quarterly is not a number')

        self.assertNotIn('could not be read', run.stdout + text)
        self.assertIn('ValueError: Quarterly is not a number', text)

    def test_a_subject_named_by_a_common_word_leaves_the_error_readable(self):
        workspace = a_workspace_with_names(self)
        # The subject alone bears it: a client's name goes whatever its case.
        edit_json(workspace / 'settings.json', lambda settings: settings['clients'].remove('Data'))

        _, text = report(self, workspace, 'ValueError: the data of the page cannot be read: mark it, no data was written\nSubject Data is closed')

        self.assertIn('ValueError: the data of the page cannot be read: mark it, no data was written\nSubject [name] is closed', text)

    def test_a_client_or_a_sponsor_named_with_common_words_is_taken_out_whatever_its_case_even_where_the_error_reads_less_well(self):
        workspace = new_workspace(self)
        edit_json(workspace / 'settings.json', lambda settings: settings.update(
            clients=['Target', 'The Key', 'Steering Committee', 'N26', 'ON'], sponsor={'name': 'Will Page', 'email': ''}))

        _, text = report(self, workspace, 'cannot read the target\ntarget_table is missing\nexports/target/list.txt\nno key here\nTARGET!\n'
                                          'the steering committee\nthe n26 file\nwork for on\nthe page of will\nthe column stays')

        self.assertHoldsNone(text.partition('```text')[2].partition('```')[0], 'target', 'key', 'steering', 'committee', 'n26', 'will', 'page')
        self.assertIn('work for [name]\n', text)
        self.assertIn('the column stays', text)

    def test_folders_are_taken_out_however_they_are_written_and_the_files_of_the_kit_stay(self):
        workspace, env = a_workspace_with_names(self), a_po(self)
        folders = (r'C:\Users\Zoé Marchetti\Big Plan\ws', r'C:\\Users\\Zoé Marchetti\\Big Plan\\ws', 'C:/Users/ZOE MARCHETTI/Big Plan/ws',
                   'c:/users/zoe.marchetti/plan-falcon-2/ws', '/c/Users/zmarchetti7/ws', '/Users/bertrand/Big Plan/ws', '/home/bertrand/ws',
                   '~/Bertrand/ws', '~bertrand/ws', '$HOME/Bertrand/ws', '%USERPROFILE%\\Bertrand\\ws', '$env:USERPROFILE\\Bertrand\\ws',
                   r'\\server-bertrand\share\ws', r'\\?\C:\Users\Bertrand\ws', r'C:\Users\BERTRA~1\ws', str(workspace), workspace.as_posix(),
                   '../Bertrand/ws')
        for quote in ('', '"', "'"):
            _, text = report(self, workspace, ''.join(
                f'  File {quote}{folder}/tools/records.py{quote}, line 40, in read\n'
                f'OSError: cannot open {quote}{folder}\\register\\subjects\\Bertrand plan.json{quote}: Permission denied\n' for folder in folders), env=env)

            with self.subTest(quote):
                self.assertHoldsNone(text, 'zoe', 'marchetti', 'bertra', 'falcon', 'Big Plan', 'server', 'share', 'Users', '/ws', '\\ws', 'po-kit-tests')
                self.assertEqual(len(folders), text.count(f'  File {quote}[folder]/tools/records.py{quote}, line 40, in read\n'), text)
                self.assertEqual(len(folders), text.count(f'OSError: cannot open {quote}[folder]/register/subjects/[name].json{quote}: Permission denied\n'), text)

    def test_a_folder_named_after_several_words_leaves_none_of_them(self):
        workspace = new_workspace(self)

        _, text = report(self, workspace, "It cannot copy C:\\Users\\Pat O'Brien\\Projets (Kestrel)\\Kestrel notes\\Ada Bright to D:\\Kestrel\\old and stopped\n"
                                          'C:\\Users\\Ada Bright holds files and is not a workspace.\ninbox/réunion avec Ada.md was not read, Kestrel.docx neither')

        self.assertHoldsNone(text, 'brien', 'kestrel', 'ada', 'bright', 'projets', 'réunion')
        for part in ('It cannot copy [folder]', 'and stopped', '[folder] holds files and is not a workspace.', 'was not read'):
            self.assertIn(part, text)

    def test_mail_and_web_addresses_are_taken_out_but_the_kits_own(self):
        workspace = new_workspace(self)

        _, text = report(self, workspace, "fatal: unable to access 'https://ada:s3cret@git.kestrel.example/team/x.git?token=abc 123&u=Ada%20Bright': refused\n"
                                          'Bearer abcDEF123 and token=zzTop99 for ada.bright+po@kestrel.example or mailto:ada@kestrel.example, git@kestrel.example:team/x.git\n'
                                          'see tickets.kestrel.com/browse/AB-1?key=qqq, www.kestrel.example, 10.20.30.40:8080, kestrel.sharepoint.com, file:///C:/Users/Ada\n'
                                          f'cloned from {PAGE}/issues, not {PAGE}/issues?user=ada\nkey ghp_abcdefghij0123456789abcdefghij')

        self.assertHoldsNone(text, 'ada', 'bright', 'kestrel', 's3cret', 'abc', 'zztop', 'browse', 'qqq', '10.20', 'sharepoint', 'ghp')
        for part in ('fatal: unable to access ', ': refused', f'cloned from {PAGE}/issues, not '):
            self.assertIn(part, text)

    def test_a_client_named_by_a_word_of_the_kit_goes_even_when_the_settings_are_cut_short(self):
        workspace = new_workspace(self)
        edit_json(workspace / 'settings.json', lambda settings: settings.update(clients=['Target', 'Page'], sponsor={'name': 'Mark State'}))
        settings = (workspace / 'settings.json').read_text(encoding='utf-8')
        (workspace / 'settings.json').write_text(settings[:settings.rindex('State') + 3], encoding='utf-8')

        _, text = report(self, workspace, 'the target of page 2 is refused by mark')

        self.assertIn('the [name] of [name] 2 is refused by [name]', text)

    def test_a_password_is_taken_out_however_it_is_written(self):
        workspace = new_workspace(self)

        _, text = report(self, workspace, 'password: hunter2 api_key: sk-live-998, {"client_secret": "my cat 7", \'pwd\' : \'oh no\'}\n'
                                          'Authorization: Basic dXNlcjpwYXNz\nAuthorization: Bearer abc.DEF\nKeyError: missing key: the line is refused')

        self.assertHoldsNone(text, 'hunter', 'sk-live', 'my cat', 'oh no', 'dxnl', 'abc.def')
        for part in ('password: ', 'KeyError: ', 'line is refused'):
            self.assertIn(part, text)

    def test_a_password_said_in_a_sentence_and_a_word_that_holds_a_name_go_whole(self):
        workspace = a_workspace_with_names(self)
        for said, expected in (('The password is Kestrel-7719.', 'The password is [name].'), ('le mot de passe du portail est kes-7719, merci', 'est [name], merci'),
                               ('Mot de passe : kes-7719', 'Mot de passe : [name]'), ('password: "kes-7719", the new one: "Osprey-7719"', 'the new one: "[name]"'),
                               ('The password is kes-7719 until May, then Osprey-7719, line 12', '[name] until May, then [name], line 12'),
                               ('Oksana-7719 is refused', '[name] is refused'), ('see 7719-Oksana_b-x', 'see [name]')):
            with self.subTest(said):
                _, text = report(self, workspace, f'{said}\nThe password is refused: C-2026-001')
                self.assertHoldsNone(text, '7719', 'kes', 'oksana')
                self.assertIn(f'{expected}\nThe password is refused: C-2026-001', text)

    def test_a_traceback_of_the_kit_stays_whole_but_for_its_folders(self):
        workspace = a_workspace_with_names(self)
        rest = ('    settings = read_json(TOOLS / \'settings.json\')\njson.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)\n'
                'KeyError: \'horizon\' of C-2026-001, 2026-03-02 and/or 3.12.1')

        _, text = report(self, workspace, f'Traceback (most recent call last):\n  File "{workspace}\\tools\\commands\\apply.py", line 12, in run\n{rest}')

        self.assertIn(f'Traceback (most recent call last):\n  File "[folder]/tools/commands/apply.py", line 12, in run\n{rest}', text)

    def test_an_error_in_the_encodings_a_windows_shell_writes_loses_its_names_too(self):
        workspace, env = a_workspace_with_names(self), a_po(self)
        for encoding in ('utf-16', 'utf-8-sig', 'cp1252', 'cp850'):
            with self.subTest(encoding):
                _, text = report(self, workspace, 'Accès refusé for Jean-Benoît Quéré and Crédit'.encode(encoding), env=env)

                self.assertIn('Acc', text)
                self.assertNotRegex(plain(text), r'jean|beno|qu.r|cr.?dit')

    def test_a_register_or_settings_that_cannot_be_read_still_gives_a_report_without_their_names_which_says_so(self):
        def a_record_cut_short(workspace):
            path = workspace / 'register' / 'subjects' / 'mobile-onboarding.json'
            path.write_bytes(path.read_bytes()[:-9].replace(b'"title": "', b'"title": '))

        def a_folder_in_place_of_the_settings(workspace):
            (workspace / 'settings.json').unlink()
            (workspace / 'settings.json').mkdir()

        def no_register(workspace):
            (workspace / 'register').rename(workspace / 'elsewhere')

        for broken in (a_record_cut_short, a_folder_in_place_of_the_settings, no_register):
            with self.subTest(broken.__name__):
                workspace = a_workspace_with_names(self)
                broken(workspace)

                _, text = report(self, workspace, "ValueError: Expecting value for Mobile Onboarding of 'Harbour Crédit', Ingrid Sørensen and Jean-Benoît Quéré: line 1 column 5")

                self.assertHoldsNone(text, 'mobile', 'onboarding', 'harbour', 'credit', 'ingrid', 'sorensen', 'sørensen', 'benoit', 'quere')
                self.assertRegex(text, r'ValueError: Expecting value for .* of .* and .*: line 1 column 5')
                self.assertIn('could not be read', text)

    def test_it_works_while_another_operation_holds_the_workspace(self):
        workspace = a_workspace_with_names(self)

        with operation_lock(workspace):
            _, text = report(self, workspace, 'The save failed for Ingrid')

        self.assertIn('The save failed for [name]', text)

    def test_from_the_clone_alone_the_report_goes_to_the_home_folder_and_from_the_clone_with_a_workspace_to_that_workspace(self):
        env = a_po(self)
        error = "The kit needs git: C:\\Users\\zmarchetti7\\kit was not cloned by Zoé Marchetti for 'Kestrel' and Bertrand"

        run, text = report(self, KIT / 'workspace-template', error, step='the installation', env=env)

        self.assertHoldsNone(text, 'zoe', 'marchetti', 'users', 'kestrel', 'bertrand')
        self.assertIn('The kit needs git: [folder] was not cloned by [name] for ', text)
        self.assertNotIn('Kit: unknown', text)
        self.assertIn(str(Path(env['HOME']) / 'po-kit-problem-report.md'), run.stdout)

        workspace = a_workspace_with_names(self)
        run, text = report(self, KIT / 'workspace-template', 'The update failed for ingrid', '--workspace', workspace, env=env)

        self.assertIn('The update failed for [name]', text)
        self.assertIn(str(workspace / 'state' / 'problem-report.md'), run.stdout)

    def test_without_git_and_without_the_error_file_there_is_still_a_report(self):
        workspace = new_workspace(self)
        run = start(workspace / 'tools' / 'problem_report.py', '--step', 'morning', '--error-file', workspace / 'none.txt',
                    env=dict(a_po(self), PATH=str(temporary_folder(self))))

        self.assertEqual(0, run.returncode, run.stdout)
        text = (workspace / 'state' / 'problem-report.md').read_text(encoding='utf-8')
        for part in ('Git: not found', 'Step that failed: morning', 'The error could not be read'):
            self.assertIn(part, text)

    def test_the_report_and_the_error_stay_out_of_the_history_of_the_workspace(self):
        workspace = new_workspace(self)
        write_file(workspace / 'state' / 'problem-error.txt', 'An error')

        report(self, workspace, 'An error')

        self.assertEqual([], unsaved(workspace))

    def test_it_calls_no_network_and_starts_git_and_uv_for_what_this_machine_knows_only(self):
        workspace, watch = a_workspace_with_names(self), temporary_folder(self)
        write_file(watch / 'sitecustomize.py', '\n'.join((
            'import json, os, sys',
            'def seen(event, args):',
            '    if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto", "urllib.Request"):',
            '        os._exit(9)',
            '    if event == "subprocess.Popen":',
            '        with open(os.environ["PO_KIT_SEEN"], "a", encoding="utf-8") as file: file.write(json.dumps(args[1]) + "\\n")',
            'sys.addaudithook(seen)')))

        report(self, workspace, 'An error', env=dict(a_po(self), PYTHONPATH=str(watch), PO_KIT_SEEN=str(watch / 'seen.txt')))

        started = [json.loads(line) for line in (watch / 'seen.txt').read_text(encoding='utf-8').splitlines()]
        started = [' '.join(line) if isinstance(line, list) else line for line in started]
        self.assertTrue(any('config' in line for line in started), started)
        self.assertEqual([], [line for line in started if not re.search(r'--version|\bconfig\b|\bdescribe\b|xcode-select|\bver\b', line)])


if __name__ == '__main__':
    unittest.main()
