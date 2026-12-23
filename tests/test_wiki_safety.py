"""What may never happen to the PO's data through the wiki: a hidden file or a password saved in the history, a file behind a
link read, saved or deleted, a page left out of the history by a save that says it succeeded, a command that never ends.
Driven as the agent does, on the fictional work of Example Bank."""
import os
import re
import shutil
import time
import unittest

from helpers import (IDENTITY, KIT, add_inbox_note, git, install, link, new_workspace, po, set_proposal, snapshot, start, succeeded, temporary_folder,
                     write_file, write_json)
from test_backup import carried, with_place
from test_kept_messages import MARK, KeptMessageCase, body, collect, line, message
from test_problem_report import report
from test_wiki import add, head, page, saved_files

NOW = ('-Now', '2026-04-02T10:00:00+01:00')
WORDS = 'ten thousand euros'
SAID = f'The lot costs {WORDS}.'
SOURCE = 'raw/2026-03-02-supplier-meeting.md'
# Written in two parts, so that no search for keys takes this file for one that holds some.
SECRET = 'Sunrise' + '-4471'


def in_the_history(workspace, words):
    """The files of the last commit that hold these words."""
    return [name.removeprefix('HEAD:') for name in git(workspace, 'grep', '-l', '-F', words, 'HEAD', check=False).splitlines()]


def forget(test, workspace, *remove, words=(WORDS,)):
    """What wiki forget shows, then the fingerprint it gives."""
    write_json(workspace / 'state' / 'forget.json', {'words': list(words), 'remove': list(remove)})
    said = succeeded(test, workspace, 'wiki', 'forget', *NOW).stdout
    return said, re.search(r'wiki forget ([0-9a-f]{12})$', said, re.M)[1]


def without_the_wiki(workspace):
    """Makes a workspace one of the kit from before the wiki."""
    git(workspace, 'rm', '-rq', 'raw', 'wiki')
    for folder in ('raw', 'wiki'):
        shutil.rmtree(workspace / folder, ignore_errors=True)
    git(workspace, 'commit', '-q', '-m', 'Before the wiki')


def held_by_another(test, path):
    """Holds a file as another program does on Windows, which then lets nobody read it."""
    import ctypes
    kernel = ctypes.WinDLL('kernel32')
    kernel.CreateFileW.restype = ctypes.c_void_p
    handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)
    test.addCleanup(kernel.CloseHandle, ctypes.c_void_p(handle))


def started_with(folder, code):
    """The environment in which every Python program of the kit runs this code first."""
    write_file(folder / 'sitecustomize.py', code)
    return dict(os.environ, PYTHONPATH=str(folder))


class HiddenFilesTests(unittest.TestCase):
    def test_no_command_saves_a_hidden_file_and_the_preview_of_forget_names_those_it_did_not_search(self):
        workspace = new_workspace(self)
        write_file(workspace / SOURCE, f'{SAID}\nThe rest stays.\n')
        write_file(workspace / 'raw/messages/.received/1.txt', f'password: {SECRET}\n')
        write_file(workspace / 'wiki/.trash/old.md', f'{SAID}\n')
        write_file(workspace / 'raw/~$26-03-02-plan.docx', 'Held open by Word.')
        self.assertNotIn('~$', succeeded(self, workspace, 'wiki', 'save', *NOW).stdout)

        said, code = forget(self, workspace, {'file': SOURCE, 'passage': SAID})
        self.assertRegex(said, r'Not searched, being hidden: raw/~\$26-03-02-plan\.docx, raw/messages/\.received/, wiki/\.trash/\.')
        succeeded(self, workspace, 'wiki', 'forget', code, *NOW)

        self.assertEqual([[], []], [in_the_history(workspace, words) for words in (SECRET, SAID)])
        self.assertNotIn('~$', git(workspace, 'ls-files', 'raw'))
        self.assertEqual([SOURCE, 'wiki/log.md'], saved_files(workspace))


class LinkTests(unittest.TestCase):
    def test_nothing_behind_a_link_is_read_saved_or_deleted_and_the_link_is_named(self):
        workspace, documents = new_workspace(self), temporary_folder(self) / 'My documents'
        write_file(documents / 'contract.md', f'{SAID}\nOf the PO.\n')
        link(documents, workspace / 'raw' / 'shortcut')
        link(documents, workspace / 'wiki' / 'shortcut')
        write_file(workspace / SOURCE, f'{SAID}\nThe rest stays.\n')
        before = snapshot(documents)

        said = succeeded(self, workspace, 'wiki', 'save', *NOW).stdout

        self.assertEqual([SOURCE], in_the_history(workspace, SAID))
        for folder in ('raw', 'wiki'):
            self.assertIn(f'- {folder}/shortcut is a link, which leads elsewhere: nothing behind it is read nor saved.', said)
        self.assertNotIn('contract', said)

        write_json(workspace / 'state' / 'forget.json', {'words': [WORDS], 'remove': [{'file': 'raw/shortcut/contract.md', 'whole': True}]})
        self.assertIn('there is no such file in raw/ or inbox/', po(workspace, 'wiki', 'forget', *NOW).stdout)
        _, code = forget(self, workspace, {'file': SOURCE, 'passage': SAID})
        succeeded(self, workspace, 'wiki', 'forget', code, *NOW)
        self.assertEqual(before, snapshot(documents))
        self.assertEqual([], in_the_history(workspace, SAID))

    def test_a_folder_of_the_wiki_that_is_itself_a_link_is_not_the_kit_s(self):
        workspace, elsewhere = new_workspace(self), temporary_folder(self) / 'elsewhere'
        shutil.move(workspace / 'wiki', elsewhere)
        link(elsewhere, workspace / 'wiki')
        write_file(elsewhere / 'mine.md', 'Mine.\n')

        run = po(workspace, 'wiki', 'save', *NOW)

        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('The wiki waits', run.stdout)
        self.assertEqual([], in_the_history(workspace, 'Mine.'))

    def test_a_page_s_link_to_a_server_or_to_an_address_is_never_opened(self):
        workspace = new_workspace(self)
        write_file(workspace / SOURCE, 'Five days.\n')
        write_file(workspace / 'wiki/access.md', page('Access', f'Five days ([note](../{SOURCE})). See [a](\\\\server.invalid\\share\\a.md), [b](%5C%5Cserver.invalid%5Cshare), '
                                                      '[c](//server.invalid/share), [d](%2F%2Fserver.invalid/d), [e](https%3A//example.com/e).'))
        write_file(workspace / 'wiki/index.md', '- [Access](access.md): how fast. 2026-04-01\n')
        opened = workspace.parent / 'opened.txt'
        # Every place the program asks the system about, as it asks.
        env = started_with(workspace.parent / 'watch', 'import os\nreal = os.stat\ndef stat(path, *args, **more):\n'
                           "    if 'server.invalid' in str(path) or 'example.com' in str(path):\n"
                           f'        with open({str(opened)!r}, "a") as file:\n            file.write(str(path) + chr(10))\n    return real(path, *args, **more)\nos.stat = stat\n')

        said = succeeded(self, workspace, 'wiki', 'check', *NOW, env=env).stdout

        self.assertEqual('', opened.read_text() if opened.exists() else '')
        self.assertIn('Nothing to correct.', said)


class EncodingTests(unittest.TestCase):
    """Windows PowerShell 5.1 writes a file in the encoding of Windows unless it is told otherwise."""

    def test_a_page_in_the_encoding_of_windows_is_searched_by_forget_and_named_for_the_agent_to_write_again(self):
        workspace = new_workspace(self)
        write_file(workspace / SOURCE, 'José Müller part en juin.\nLe reste.\n')
        write_file(workspace / 'wiki/index.md', '- [Équipe](equipe.md): qui en est. 2026-04-01\n')
        (workspace / 'wiki/equipe.md').write_bytes(page('Équipe', f'José Müller part en juin ([note](../{SOURCE})).').encode('cp1252'))

        said = succeeded(self, workspace, 'wiki', 'save', *NOW).stdout
        self.assertIn('- wiki/equipe.md is not in UTF-8: write it again', said)
        self.assertNotIn('index.md is not in UTF-8', said)

        said, code = forget(self, workspace, {'file': SOURCE, 'passage': 'José Müller part en juin.'}, words=['José Müller'])
        self.assertIn('- wiki/equipe.md: line 5\n', said)
        self.assertEqual(1, po(workspace, 'wiki', 'forget', code, *NOW).returncode)

    def test_a_remark_about_a_person_in_such_a_page_is_not_saved(self):
        workspace = new_workspace(self)
        write_file(workspace / SOURCE, 'x\n')
        (workspace / 'wiki/paul.md').write_bytes(page('Le chef', f'[privé : le chef ; seulement quand le PO le demande] En retard ([note](../{SOURCE})).').encode('cp1252'))

        run = po(workspace, 'wiki', 'save', *NOW)

        self.assertEqual(1, run.returncode, run.stdout)
        self.assertRegex(run.stdout, r"Nothing was saved\. The PO's rules do not keep remarks.*wiki/paul\.md")


class PasswordTests(KeptMessageCase):
    LEAKS = ('**Password:** {}', '**Password**: {}', '<b>Password:</b> {}', '| Password | {} |', '|Password|{}|the PO|', 'Password - {}', 'Password \u2013 {}', 'Passwords: {}',
             'Your temporary password will be {}', 'Passwords are {}', '**Mot de passe :** {}', '<b>Mot de passe :</b> {}', '| Mot de passe | {} |', 'Mot de passe - {}',
             'Mots de passe : {}', 'Le mot de passe sera {}', 'Cl\u00e9s API : {}')
    WHOLE = ('The password policy changes in May', 'Password | Owner', '| Password policy | the security team |', 'The password will be changed in May 2026.',
             'Le mot de passe sera chang\u00e9 en mai.', 'Password - see ONB-142 and the note of 2026-04-01', 'The policy on passwords - 12 characters - holds.',
             'La politique des mots de passe change en mai.')

    def test_a_password_is_cut_from_a_copy_however_it_is_laid_out_and_a_sentence_about_passwords_stays_whole(self):
        for number, text in enumerate((*self.LEAKS, *self.WHOLE)):
            with self.subTest(text):
                where = f'exports/mail/received/{number}.txt'
                self.received(where, f'Hello,\n{text.format(SECRET)}\nBye.\n')
        self.apply(collect([], *(message(f'exports/mail/received/{number}.txt', about=f'mail {number}', why='how it opens')
                                 for number in range(len(self.LEAKS) + len(self.WHOLE)))))
        for number, text in enumerate((*self.LEAKS, *self.WHOLE)):
            with self.subTest(text):
                copied = body(self.workspace / f'raw/messages/2026-03-31-mail-{number}.md')
                if text in self.WHOLE:
                    self.assertEqual(f'Hello,\n{text}\nBye.\n', copied)
                else:
                    self.assertNotIn(SECRET, copied)
                    self.assertIn(MARK, copied)
                    self.assertTrue(copied.startswith('Hello,\n') and copied.endswith('\nBye.\n'), copied)

    def test_the_copy_of_an_older_wiki_is_made_without_its_passwords_and_says_so(self):
        folder = temporary_folder(self) / 'team wiki'
        text = f'# Acc\u00e8s\r\n\r\nLe mot de passe est {SECRET}, chez le PO.\r\n'
        write_file(folder / 'access.md', text)
        (folder / 'ansi.md').write_bytes(text.encode('cp1252'))
        write_file(folder / 'plain.md', 'The password policy changes in May.\n')

        said = succeeded(self, self.workspace, 'wiki', 'older', folder, *NOW).stdout

        self.assertEqual([], in_the_history(self.workspace, SECRET))
        self.assertEqual(text.replace(SECRET, MARK).encode(), (self.workspace / 'raw/older/team-wiki/access.md').read_bytes())
        self.assertEqual(text.replace(SECRET, MARK).encode('cp1252'), (self.workspace / 'raw/older/team-wiki/ansi.md').read_bytes())
        self.assertIn('Cut from the copy, a password or an access key, 2: access.md, ansi.md', said)
        self.assertIn('Nothing new to copy', succeeded(self, self.workspace, 'wiki', 'older', folder, *NOW).stdout)
        self.assertEqual(text.encode(), (folder / 'access.md').read_bytes())


class LongRunTests(KeptMessageCase):
    TICKET = 'exports/tracker/ONB-1.txt'

    def ticket(self, count, by):
        return 'Key: ONB-1\nTest accounts\n' + f'Password: {SECRET}\n' * count + f'Asked by the {by}.\n'

    def test_a_ticket_with_many_passwords_that_changed_since_is_compared_at_once(self):
        self.received(self.TICKET, self.ticket(20, 'tester'))
        self.apply(collect([line(self.TICKET)], message(self.TICKET, about='accounts')))
        self.received(self.TICKET, self.ticket(40, 'buyer'))
        set_proposal(self.workspace, {'operations': [line(self.TICKET, title='Second')], 'messages': [message(self.TICKET, about='accounts')]})

        succeeded(self, self.workspace, 'apply', *NOW, timeout=30)

        self.assertEqual(2, len(list((self.workspace / 'raw/messages').glob('*.md'))))

    def killed(self, at):
        """An apply of a collect with a note and a message, ended by the system as it starts this command, the last before the commit or an earlier one."""
        add_inbox_note(self.workspace, 'call.md', 'The architects meet on Thursdays.\n')
        write_file(self.workspace / 'state/unclassified.md', '- 2026-03-01 | a mail | Of the PO.\n')
        set_proposal(self.workspace, collect([line()], message(), notes_processed=['call.md'], unclassified=[{'source': 'inbox/call.md', 'text': 'Who comes?'}],
                                             sources_read=[{'source': 'notes', 'cutoff': '2026-04-01T09:00:00+01:00', 'items': 1}]))
        before = snapshot(self.workspace)
        env = started_with(self.workspace.parent / 'kill', 'import os, subprocess\nreal = subprocess.run\ndef run(args, *more, **options):\n'
                           f'    if {at!r} in map(str, args):\n        os._exit(9)\n    return real(args, *more, **options)\nsubprocess.run = run\n')
        run = po(self.workspace, 'apply', *NOW, env=env)
        self.assertNotEqual(0, run.returncode, run.stdout)
        self.assertFalse((self.workspace / 'inbox/call.md').exists(), 'the note had moved')
        return before

    def test_an_apply_killed_before_its_commit_is_undone_by_the_next_command_and_can_be_run_again(self):
        for at, first in (('refresh', 'preview'), ('commit', 'context'), ('commit', 'apply')):
            with self.subTest(killed_at=at, then=first):
                self.setUp()
                before = self.killed(at)
                if first == 'context':
                    run = start(self.workspace / 'tools/review.py', 'context')
                    self.assertEqual(0, run.returncode, run.stdout)
                elif first == 'preview':
                    self.assertIn('was stopped before its end', succeeded(self, self.workspace, 'preview', *NOW).stdout)
                if first != 'apply':
                    self.assertEqual(before, snapshot(self.workspace))
                    self.assertEqual('', git(self.workspace, 'diff', '--cached', '--name-only'))

                succeeded(self, self.workspace, 'apply', *NOW)

                self.assertTrue((self.workspace / 'raw/2026-04-02-call.md').is_file())
                self.assertEqual(1, len(list((self.workspace / 'raw/messages').glob('*.md'))))
                self.assertFalse((self.workspace / '.git/po-kit-apply').exists())
                self.assertEqual(2, (self.workspace / 'state/unclassified.md').read_text(encoding='utf-8').count('\n'))

    def test_a_large_image_in_a_page_does_not_hold_the_check(self):
        image = 'iVBORw0KGgo' * 30_000
        write_file(self.workspace / SOURCE, 'x\n')
        write_file(self.workspace / 'wiki/plan.md', page('Plan', f'It ([note](../{SOURCE})).\n\n![plan](data:image/png;base64,{image})\n\n{image}'))
        write_file(self.workspace / 'wiki/index.md', '- [Plan](plan.md): it. 2026-04-01\n')

        self.assertIn('Nothing to correct.', succeeded(self, self.workspace, 'wiki', 'check', *NOW, timeout=20).stdout)


class OwnFolderTests(unittest.TestCase):
    def test_a_folder_raw_of_the_po_s_own_stays_in_the_backups_with_the_history_whatever_it_holds(self):
        workspace = new_workspace(self)
        without_the_wiki(workspace)
        write_file(workspace / 'raw/messages/my-own.md', "The PO's own words.\n")
        git(workspace, 'add', '-A')
        git(workspace, 'commit', '-q', '-m', 'Mine')
        place = with_place(self, workspace)

        said = succeeded(self, workspace, 'backup', *NOW).stdout

        _, listed = carried(self, next(place.iterdir()))
        self.assertIn('files/raw/messages/my-own.md', listed['contents'])
        self.assertTrue(listed['history'])
        self.assertNotIn('Left out', said)

    def test_once_the_po_renamed_their_folder_the_wiki_is_made_and_every_page_is_in_the_history(self):
        for name in ('Wiki', 'wiki', 'RAW'):
            with self.subTest(name):
                workspace = new_workspace(self)
                without_the_wiki(workspace)
                write_file(workspace / name / 'mine.md', 'Mine.\n')
                write_file(workspace / name / 'index.md', 'My list.\n')
                git(workspace, 'add', '-A')
                git(workspace, 'commit', '-q', '-m', 'Mine')
                self.assertIn('The wiki waits', po(workspace, 'wiki', 'save', *NOW).stdout)
                os.rename(workspace / name, workspace / 'my-own')

                self.assertIn('Made: raw and wiki.', succeeded(self, workspace, 'wiki', 'save', *NOW).stdout)
                write_file(workspace / SOURCE, 'Five days.\n')
                write_file(workspace / 'wiki/access.md', page('Access', f'Five days ([note](../{SOURCE})).'))
                write_file(workspace / 'wiki/index.md', '- [Access](access.md): how fast. 2026-04-01\n')
                self.assertIn('Saved: 1 raw source(s) and 2 file(s) of the wiki.', succeeded(self, workspace, 'wiki', 'save', *NOW).stdout)

                saved = git(workspace, 'ls-tree', '-r', '--name-only', 'HEAD').splitlines()
                self.assertEqual(['raw/.po-kit', SOURCE, 'wiki/.po-kit', 'wiki/access.md', 'wiki/index.md', 'wiki/log.md'],
                                 [path for path in saved if path.casefold().startswith(('raw/', 'wiki/'))])
                self.assertEqual('Mine.\n', (workspace / 'my-own/mine.md').read_text(encoding='utf-8'))
                self.assertEqual(['?? my-own/'], git(workspace, 'status', '--short').splitlines())

    def test_a_folder_or_a_page_whose_name_changed_by_its_case_alone_is_still_saved(self):
        workspace = new_workspace(self)
        os.rename(workspace / 'wiki', workspace / 'Wiki')
        write_file(workspace / SOURCE, 'Five days.\n')
        write_file(workspace / 'Wiki/access.md', page('Access', f'Five days ([note](../{SOURCE})).'))
        succeeded(self, workspace, 'wiki', 'save', *NOW)
        self.assertEqual([SOURCE, 'wiki/access.md'], saved_files(workspace))
        self.assertIn('wiki', os.listdir(workspace))

        os.rename(workspace / 'wiki/access.md', workspace / 'wiki/Access.md')
        add(workspace / 'wiki/Access.md', '\nMore.\n')
        succeeded(self, workspace, 'wiki', 'save', *NOW)
        self.assertEqual(['wiki/access.md'], [name.casefold() for name in in_the_history(workspace, 'More.')])

    def test_a_save_that_leaves_a_page_out_of_the_history_fails_whatever_the_cause(self):
        workspace = new_workspace(self)
        write_file(workspace / 'wiki/access.md', 'Five days.\n')
        write_file(workspace / 'wiki/badges.md', 'On Fridays.\n')
        hook = workspace / '.git/hooks/pre-commit'
        write_file(hook, '#!/bin/sh\ngit rm -q --cached wiki/access.md\n')
        hook.chmod(0o755)
        for _ in range(2):
            run = po(workspace, 'wiki', 'save', *NOW)
            self.assertEqual(1, run.returncode, run.stdout)
            self.assertIn('wiki/access.md is not in the history', run.stdout)
            self.assertNotIn('badges.md is not', run.stdout)
            self.assertNotIn('Saved:', run.stdout)
        hook.unlink()
        self.assertIn('Saved:', succeeded(self, workspace, 'wiki', 'save', *NOW).stdout)

    def test_an_update_gives_the_two_folders_to_a_workspace_whose_git_ignores_them_and_repairs_one_left_halfway(self):
        for halfway in (False, True):
            with self.subTest(halfway=halfway):
                workspace, skills = temporary_folder(self) / 'workspace', temporary_folder(self) / 'skills'

                def update():
                    run = install(KIT, '-Workspace', workspace, '-SkillsFolder', skills, env=dict(os.environ, **IDENTITY))
                    self.assertEqual(0, run.returncode, run.stdout)
                update()
                without_the_wiki(workspace)
                add(workspace / '.gitignore', 'raw/\n')
                git(workspace, 'commit', '-qam', 'Ignored')
                if halfway:
                    for folder in ('raw', 'wiki'):
                        shutil.copytree(KIT / 'workspace-template' / folder, workspace / folder)

                update()

                self.assertEqual(['raw/.po-kit', 'wiki/.po-kit', 'wiki/index.md', 'wiki/log.md'],
                                 git(workspace, 'ls-tree', '-r', '--name-only', 'HEAD', 'raw', 'wiki').split())
                self.assertEqual('', git(workspace, 'status', '--porcelain'))


class NotReadTests(unittest.TestCase):
    def test_a_git_repository_among_the_raw_sources_is_refused_with_what_to_do(self):
        workspace = new_workspace(self)
        write_file(workspace / 'raw/clone/plan.md', 'A plan.\n')
        git(workspace / 'raw/clone', 'init', '-q')
        git(workspace / 'raw/clone', 'add', '-A')
        git(workspace / 'raw/clone', 'commit', '-qm', 'A plan')
        before = head(workspace)

        run = po(workspace, 'wiki', 'save', *NOW)

        self.assertEqual(1, run.returncode, run.stdout)
        self.assertRegex(run.stdout, r'Nothing was saved\.\s+raw/clone is a git repository of its own')
        self.assertEqual(before, head(workspace))
        self.assertNotIn('raw/clone', git(workspace, 'ls-files', '--stage'))

    def test_the_names_of_what_was_not_copied_are_in_no_problem_report(self):
        workspace, folder = new_workspace(self), temporary_folder(self) / 'old wiki'
        write_file(folder / 'b.md', 'b\n')
        write_file(folder / 'Quillwort Hornbeam contract.pdf', '%PDF\0')
        write_file(folder / 'hornbeam/.quillwort/a.md', 'a\n')
        said = succeeded(self, workspace, 'wiki', 'older', folder, *NOW).stdout
        self.assertIn('Quillwort', said)

        _, text = report(self, workspace, said, step='wiki older')

        self.assertNotRegex(text.casefold(), 'quillwort|hornbeam|contract')
        self.assertIn('Not copied, no text, 1: [name]', text)

    @unittest.skipUnless(os.name == 'nt', 'Windows alone bounds the length of a path.')
    def test_a_path_too_long_for_windows_is_named_as_not_copied_and_the_copy_goes_on(self):
        workspace, folder = new_workspace(self), temporary_folder(self) / 'old'
        nested = 'a folder with a long name/' * 5
        # The first is read where it is, and too long for its copy; the second cannot be read at all.
        for name in (nested + 'p' * (250 - len(str(folder / nested))) + '.md', 'another folder, long too/' * 11 + 'page.md', 'b.md'):
            path = '\\\\?\\' + str(folder / name).replace('/', '\\')
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w') as file:
                file.write(f'A page: {name[:9]}.\n')
        self.addCleanup(shutil.rmtree, '\\\\?\\' + str(folder), ignore_errors=True)

        said = succeeded(self, workspace, 'wiki', 'older', folder, *NOW).stdout

        self.assertIn('Copied: 1 file(s)', said)
        self.assertRegex(said, r'- Not copied, .*too long for Windows, 2: ')
        self.assertEqual(['raw/older/old/b.md'], saved_files(workspace))

    @unittest.skipUnless(os.name == 'nt', 'Windows alone lets a program keep a file for itself.')
    def test_a_file_another_program_holds_gives_a_sentence(self):
        workspace = new_workspace(self)
        write_file(workspace / 'state/install-questions.json', '{ "tour": false, "questions": {} }')
        write_file(workspace / 'inbox/done/2026-01/call.md', 'Hello there.\n')
        write_file(workspace / 'raw/a.md', 'x\n')
        held_by_another(self, workspace / 'raw/a.md')
        for command in (('wiki', 'check'), ('wiki', 'save'), ('wiki', 'older')):
            with self.subTest(command=command):
                run = po(workspace, *command, *NOW)
                self.assertEqual(1, run.returncode, run.stdout)
                self.assertRegex(run.stdout, r'raw/a\.md cannot be read: another program holds it')
                self.assertNotIn('Errno', run.stdout)
        run = start(workspace / 'tools/review.py', 'prepare')
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertRegex(run.stdout, r'raw/a\.md cannot be read: another program holds it')

        held_by_another(self, workspace / 'inbox/done/2026-01/call.md')
        self.assertEqual(0, po(workspace, 'installquestions', *NOW).returncode)

    def test_a_broken_link_gives_a_sentence_and_no_crash(self):
        workspace, gone = new_workspace(self), temporary_folder(self) / 'gone'
        gone.mkdir()
        link(gone, workspace / 'raw' / 'gone')
        gone.rmdir()

        for command in ('save', 'older'):
            succeeded(self, workspace, 'wiki', command, *NOW)
        self.assertIn('raw/gone is a link', succeeded(self, workspace, 'wiki', 'check', *NOW).stdout)


if __name__ == '__main__':
    unittest.main()
