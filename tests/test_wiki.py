"""The wiki and its raw sources: the launcher's command wiki, which saves both and says what does not hold together,
and what protects the two folders. Driven as the agent does, on the fictional work of Example Bank."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

from helpers import (IDENTITY, KIT, MESSAGE, add_inbox_note, committed, edit_json, git, install, new_workspace, po, read_check_report, read_json,
                     record_operation, set_proposal, snapshot, subject_operation, succeeded, temporary_folder, unsaved, write_file)
from test_backup import exports, names, unpacked, with_place

NOW = '2026-04-01T10:00:00+01:00'
MAIL = '2026-04-01-access-delay.md'
MEETING = '2026-03-02-supplier-access.md'


def page(title, text, date='Date: 2026-04-01'):
    return f'# {title}\n\n{date}\n\n{text}\n'


def workspace_with_wiki(test):
    """A workspace whose wiki holds two pages and an overview, in the form the instructions show, saved."""
    workspace = new_workspace(test)
    write_file(workspace / 'raw' / MEETING, 'The buyer asks for the access, never the supplier.\n')
    write_file(workspace / 'raw' / MAIL, 'The security lead, by mail: five days.\n')
    write_file(workspace / 'wiki' / 'supplier-access.md', page(
        'Supplier access', f'The [security team](security-team.md) opens it within five days ([mail of the security lead, 2026-04-01](../raw/{MAIL})). '
        f'The buyer asks for it ([supplier meeting, 2026-03-02](../raw/{MEETING})).'))
    write_file(workspace / 'wiki' / 'security-team.md', page(
        'Security team', f'It opens a [supplier access](supplier-access.md) ([mail of the security lead, 2026-04-01](../raw/{MAIL})).'))
    write_file(workspace / 'wiki' / 'overview.md', page('Overview', 'Who opens what: [Supplier access](supplier-access.md).'))
    write_file(workspace / 'wiki' / 'index.md', '# The pages of the wiki\n\n## Processes\n\n- [Overview](overview.md): how it holds together. 2026-04-01\n'
               '- [Supplier access](supplier-access.md): who asks for it. 2026-04-01\n- [Security team](security-team.md): what it opens. 2026-04-01\n')
    write_file(workspace / 'wiki' / 'log.md', '# The log of the wiki\n\n## [2026-04-01] source | Access delay\nChanged: supplier-access.md, security-team.md\n')
    succeeded(test, workspace, 'wiki', 'save')
    return workspace


def collected(*notes):
    """The proposal of a collect that read these notes: a subject, and a commitment for each note."""
    return {'collected_at': NOW, 'notes_processed': list(notes), 'operations': [subject_operation(), *(
        record_operation('commitment', subject='line 1', source={'where': f'inbox/{note}', 'read_on': '2026-04-01'}) for note in notes)]}


def source_of(workspace, number):
    return read_json(workspace / 'register' / 'commitments' / '2026' / f'C-2026-{number:03d}.json')['source']['where']


def add(path, text):
    write_file(path, path.read_text(encoding='utf-8') + text)


def saved_files(workspace):
    return sorted(git(workspace, '-c', 'core.quotePath=false', 'show', '--name-only', '--format=', 'HEAD').splitlines())


def head(workspace):
    return git(workspace, 'rev-parse', 'HEAD')


class WikiSaveTests(unittest.TestCase):
    def test_a_save_puts_the_raw_sources_and_the_pages_in_the_history_and_nothing_else(self):
        workspace = new_workspace(self)
        write_file(workspace / 'raw' / '2026-04-01-café.md', 'As received.\n')
        write_file(workspace / 'raw' / 'minutes.log', 'A file that git is told to ignore on this machine.\n')
        write_file(workspace / 'wiki' / 'coffee.md', page('Coffee', 'Free on Fridays ([note](../raw/2026-04-01-café.md)).'))
        write_file(workspace / 'wiki' / '.obsidian' / 'workspace.json', '{}')
        write_file(workspace / 'inbox' / 'note.md', 'Not processed yet.\n')
        write_file(workspace / '.git' / 'info' / 'exclude', '*.log\n')
        edit_json(workspace / 'settings.json', lambda settings: settings.update(gates=['security review']))

        said = succeeded(self, workspace, 'wiki', 'save').stdout

        self.assertIn('Saved: 2 raw source(s) and 1 file(s) of the wiki.', said)
        self.assertEqual(['raw/2026-04-01-café.md', 'raw/minutes.log', 'wiki/coffee.md'], saved_files(workspace))
        self.assertEqual([' M settings.json', '?? inbox/note.md'], sorted(unsaved(workspace, 'settings.json', 'inbox', 'raw')))

        before = head(workspace)
        self.assertIn('Nothing new to save.', succeeded(self, workspace, 'wiki', 'save').stdout)
        self.assertEqual(before, head(workspace))

    def test_a_raw_source_changed_or_deleted_by_hand_is_refused_then_put_back_by_the_line_the_command_gives(self):
        workspace = workspace_with_wiki(self)
        before, commit = snapshot(workspace / 'raw'), head(workspace)
        add(workspace / 'raw' / MAIL, 'Ten days.\n')
        (workspace / 'raw' / MEETING).unlink()
        write_file(workspace / 'raw' / '2026-04-02-note.md', 'New.\n')
        add(workspace / 'wiki' / 'security-team.md', '\nMore.\n')

        run = po(workspace, 'wiki', 'save')

        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn(f'raw/{MAIL} was changed since it was saved.', run.stdout)
        self.assertIn(f'raw/{MEETING} was deleted since it was saved.', run.stdout)
        self.assertNotIn('2026-04-02-note.md', run.stdout)
        self.assertEqual(commit, head(workspace), 'nothing was saved')
        checked = po(workspace, 'wiki', 'check')
        self.assertEqual(1, checked.returncode, checked.stdout)
        self.assertIn(f'raw/{MAIL} was changed since it was saved.', checked.stdout)

        line, = [line for line in run.stdout.splitlines() if line.startswith('  git ')]
        subprocess.run(['powershell', '-NoProfile', '-Command', line] if os.name == 'nt' else ['sh', '-c', line], check=True, capture_output=True)
        succeeded(self, workspace, 'wiki', 'save')

        self.assertEqual({**before, '2026-04-02-note.md': b'New.\n'}, snapshot(workspace / 'raw'))
        self.assertEqual(['raw/2026-04-02-note.md', 'wiki/security-team.md'], saved_files(workspace))

    def test_a_raw_source_that_the_kit_itself_took_out_of_the_history_is_no_change(self):
        workspace = workspace_with_wiki(self)
        git(workspace, 'rm', '-q', f'raw/{MEETING}')
        git(workspace, 'commit', '-q', '-m', 'Forget a raw source')

        self.assertNotIn('since it was saved', succeeded(self, workspace, 'wiki', 'save').stdout)

    def test_a_save_with_a_broken_link_keeps_the_pages_and_says_which_link(self):
        workspace = workspace_with_wiki(self)
        add(workspace / 'wiki' / 'security-team.md', '\nSee [the badge desk](badge-desk.md).\n')

        said = succeeded(self, workspace, 'wiki', 'save').stdout

        self.assertIn('wiki/security-team.md links to badge-desk.md, which is not there.', said)
        self.assertEqual(['wiki/security-team.md'], saved_files(workspace))

    def test_a_save_with_nothing_new_says_so_after_a_daily_whose_working_files_git_ignores(self):
        workspace = workspace_with_wiki(self)
        write_file(workspace / 'state' / 'daily-review' / 'one' / 'context.json', '{}\n')

        self.assertIn('Nothing new to save.', succeeded(self, workspace, 'wiki', 'save').stdout)

        add(workspace / 'wiki' / 'overview.md', '\nMore.\n')
        self.assertIn('Saved: 0 raw source(s) and 1 file(s) of the wiki.', succeeded(self, workspace, 'wiki', 'save').stdout)

    def test_a_save_ends_with_what_the_po_is_told_and_with_the_faults_instead_while_there_is_one(self):
        workspace, told = workspace_with_wiki(self), 'Tell the PO in one line what the wiki now says, and nothing of files, the list or the log.'
        with_place(self, workspace)
        overview = workspace / 'wiki' / 'overview.md'
        add(overview, '\nMore: [nowhere](nowhere.md).\n')
        self.assertNotIn(told, succeeded(self, workspace, 'wiki', 'save', '-Now', NOW).stdout)

        write_file(overview, overview.read_text(encoding='utf-8').replace('[nowhere](nowhere.md)', 'nothing'))
        self.assertEqual(told, succeeded(self, workspace, 'wiki', 'save', '-Now', NOW).stdout.splitlines()[-1])

        self.assertNotIn(told, succeeded(self, workspace, 'wiki', 'save', '-Now', NOW).stdout, 'nothing new was saved')

    def test_a_save_that_git_refuses_loses_nothing_and_leaves_nothing_staged(self):
        workspace = workspace_with_wiki(self)
        add(workspace / 'wiki' / 'security-team.md', '\nMore.\n')
        write_file(workspace / '.git' / 'hooks' / 'pre-commit', '#!/bin/sh\nexit 1\n')
        (workspace / '.git' / 'hooks' / 'pre-commit').chmod(0o755)

        run = po(workspace, 'wiki', 'save')

        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('What was written is still in raw/ and wiki/', run.stdout)
        self.assertEqual([' M wiki/security-team.md'], unsaved(workspace, 'wiki'))

    def test_a_save_of_the_wiki_and_an_apply_leave_each_other_s_work_as_it_is(self):
        workspace = workspace_with_wiki(self)
        add(workspace / 'wiki' / 'security-team.md', '\nMore.\n')
        write_file(workspace / 'raw' / '2026-04-02-note.md', 'New.\n')
        set_proposal(workspace, {'operations': [subject_operation()]})

        succeeded(self, workspace, 'apply', '-Now', NOW)
        self.assertFalse([name for name in committed(workspace) if name.startswith(('raw/', 'wiki/'))])
        self.assertEqual([' M wiki/security-team.md', '?? raw/2026-04-02-note.md'], sorted(unsaved(workspace, 'raw', 'wiki')))

        set_proposal(workspace, {'operations': [subject_operation(title='Branch finder')]})
        git(workspace, 'add', 'state/proposal.json')
        proposal, staged = (workspace / 'state' / 'proposal.json').read_bytes(), git(workspace, 'diff', '--cached', '--name-only')
        succeeded(self, workspace, 'wiki', 'save')
        self.assertEqual(['raw/2026-04-02-note.md', 'wiki/security-team.md'], saved_files(workspace))
        self.assertEqual(proposal, (workspace / 'state' / 'proposal.json').read_bytes())
        self.assertEqual(staged, git(workspace, 'diff', '--cached', '--name-only'))
        git(workspace, 'reset', '-q')
        succeeded(self, workspace, 'apply', '-Now', NOW)

    def test_the_note_of_a_collect_is_a_raw_source_from_the_moment_it_is_applied_and_no_other_raw_source_is_saved_with_it(self):
        workspace = new_workspace(self)
        edit_json(workspace / 'settings.json', lambda settings: settings.update(
            project_folders=[{'folder': str(workspace.parent / 'mobile-onboarding'), 'subject': 'mobile-onboarding'}]))
        place = with_place(self, workspace)
        add_inbox_note(workspace, 'sponsor call.log', 'Five days.\n')
        write_file(workspace / 'raw' / '2026-04-01-halfway.md', 'Not saved yet.\n')
        # A name that git is told to ignore on this machine is a note like any other.
        write_file(workspace / '.git' / 'info' / 'exclude', '*.log\n')
        set_proposal(workspace, collected('sponsor call.log'))

        succeeded(self, workspace, 'apply', '-Now', NOW)

        note = 'raw/2026-04-01-sponsor-call.log'
        self.assertEqual(note, source_of(workspace, 1))
        self.assertEqual([note], [name for name in committed(workspace) if name.startswith('raw/')])
        self.assertEqual(['?? raw/2026-04-01-halfway.md'], unsaved(workspace, 'raw'))
        # In the workspace, though its subject has a project folder: so in the backup too.
        self.assertIn(f'files/{note}', unpacked(self, next(place.iterdir()))[0]['contents'])
        said = succeeded(self, workspace, 'wiki', 'check').stdout
        self.assertIn('raw/2026-04-01-halfway.md is named neither by a page', said)
        self.assertIn(f'{note} is named neither by a page', said)

        write_file(workspace / note, 'Ten days.\n')
        run = po(workspace, 'wiki', 'save')
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn(f'{note} was changed since it was saved.', run.stdout)

    def test_a_save_makes_the_backup_of_the_day_which_waits_for_the_morning_during_a_daily(self):
        workspace = workspace_with_wiki(self)
        place = with_place(self, workspace)
        add(workspace / 'wiki' / 'security-team.md', '\nMore.\n')
        receipt = workspace / 'state' / 'morning-update.json'

        succeeded(self, workspace, 'wiki', 'save', '-DeferMorning', '-Now', NOW)
        self.assertEqual([], names(place))
        self.assertFalse(receipt.exists(), 'the receipt is that of a save of the register or of the day plan')

        add(workspace / 'wiki' / 'security-team.md', '\nAnd more.\n')
        succeeded(self, workspace, 'wiki', 'save', '-Now', NOW)
        listed, _ = unpacked(self, next(place.iterdir()))
        self.assertIn('files/wiki/security-team.md', listed['contents'])
        self.assertIn(f'files/raw/{MAIL}', listed['contents'])

        refused = po(workspace, 'wiki', 'check', '-DeferMorning')
        self.assertEqual(1, refused.returncode)
        self.assertIn('-DeferMorning goes with a save only', refused.stdout)


class WikiCheckTests(unittest.TestCase):
    def faults(self, workspace):
        """What wiki check finds, one line each; it writes nothing."""
        before, commit = snapshot(workspace), head(workspace)
        run = succeeded(self, workspace, 'wiki', 'check')
        self.assertEqual((before, commit), (snapshot(workspace), head(workspace)), 'a check writes nothing')
        return [line.removeprefix('- ') for line in run.stdout.splitlines() if line.startswith('- ')]

    def test_a_wiki_in_the_form_the_instructions_show_has_no_fault_and_neither_has_an_empty_one(self):
        self.assertEqual([], self.faults(new_workspace(self)))
        workspace = workspace_with_wiki(self)
        self.assertEqual([], self.faults(workspace))
        self.assertIn('The wiki holds 3 page(s) and 2 raw source(s). Nothing to correct.', succeeded(self, workspace, 'wiki', 'check').stdout)

    def test_a_link_that_leads_nowhere_on_a_page_or_in_the_list(self):
        workspace = workspace_with_wiki(self)
        add(workspace / 'wiki' / 'security-team.md', '\n[The desk](badge-desk.md), [again](badge-desk.md), [the mail](../raw/2026-04-09-gone.md), [[Lost page]].\n')
        add(workspace / 'wiki' / 'index.md', '- [Old page](old-page.md): gone. 2026-01-01\n')

        self.assertEqual(['wiki/index.md links to old-page.md, which is not there.',
                          'wiki/security-team.md links to badge-desk.md, which is not there.',
                          'wiki/security-team.md links to ../raw/2026-04-09-gone.md, which is not there.',
                          'wiki/security-team.md links to Lost page, which is not there.'], self.faults(workspace))

    def test_a_link_that_leads_somewhere_in_any_form_or_that_is_none_is_no_fault(self):
        workspace = workspace_with_wiki(self)
        write_file(workspace / 'raw' / 'Plan (v1) d\u00e9finitif.md', 'The plan.\n')
        write_file(workspace / 'register' / 'commitments' / '2026' / 'C-2026-005.json', '{"id": "C-2026-005"}')
        add(workspace / 'wiki' / 'security-team.md', '''
[Section](supplier-access.md#what-changed), [here](#top), [site](https://example.com/a), [mail](mailto:po@example.com), [no ending](supplier-access),
[case](Supplier-Access.md), [titled](supplier-access.md "How it opens"), [plan](../raw/Plan%20(v1)%20d%C3%A9finitif.md), [plan](<../raw/Plan (v1) de\u0301finitif.md>),
[backslash](..\\raw\\2026-04-01-access-delay.md), [folder](../raw/), [record](../register/commitments/2026/C-2026-005.json), [C-2026-005], [[C-2026-005]],
[[supplier-access]], [[Supplier-access|the access]], [[2026-04-01-access-delay]], notes[1](see the note below), `[code](nowhere.md)`

```
[an example](nowhere.md)
```
''')
        add(workspace / 'wiki' / 'log.md', '\n## [2026-04-02] check | 1 page merged into another\nChanged: [badges](merged-since.md)\n')

        self.assertEqual([], self.faults(workspace))

    def test_a_wiki_of_three_pages_without_its_overview(self):
        workspace = workspace_with_wiki(self)
        os.rename(workspace / 'wiki' / 'overview.md', workspace / 'wiki' / 'access-compared.md')
        listed = workspace / 'wiki' / 'index.md'
        write_file(listed, listed.read_text(encoding='utf-8').replace('overview.md', 'access-compared.md'))
        fault = 'wiki/overview.md, which holds the pages together, is not there: write it.'
        self.assertIn(fault, self.faults(workspace))

        (workspace / 'wiki' / 'access-compared.md').unlink()
        self.assertNotIn(fault, self.faults(workspace))

    def test_a_log_that_lost_entries_since_the_last_save_is_named_with_the_line_that_puts_it_back_but_not_while_a_forget_is_under_way(self):
        workspace = workspace_with_wiki(self)
        log = workspace / 'wiki' / 'log.md'
        whole = log.read_text(encoding='utf-8')
        cut = '# The log of the wiki\n\n## [2026-04-02] source | Badges\nChanged: supplier-access.md\n'
        for command in ('check', 'save'):
            with self.subTest(command):
                write_file(log, cut)
                said = succeeded(self, workspace, 'wiki', command).stdout
                self.assertIn('- wiki/log.md lost 1 of its entries since the last save, and is only added to.', said)
                git(workspace, *re.search(r'^  git -C .*? (checkout \w+ -- wiki/log\.md)$', said, re.M)[1].split())
                self.assertEqual(whole, log.read_text(encoding='utf-8'))

        write_file(workspace / 'state' / 'forget.json', '{}')
        write_file(log, cut)
        self.assertNotIn('lost 1', succeeded(self, workspace, 'wiki', 'check').stdout)

    def test_an_entry_of_the_log_that_opens_otherwise_is_named_as_no_program_reads_it(self):
        # Two agents that had not read the instructions logged a list of days (#155): the weekly check would then be due every day.
        workspace = workspace_with_wiki(self)
        log = workspace / 'wiki' / 'log.md'
        whole = log.read_text(encoding='utf-8')
        for line in ('- 2026-04-02: took in raw/2026-04-01-access-delay.md into [supplier-access.md](supplier-access.md).', '## 2026-04-02 source | Badges', '**2026-04-02** Badges'):
            with self.subTest(line):
                write_file(log, f'{whole}\n{line}\n')
                fault, = self.faults(workspace)
                self.assertRegex(fault, r'^wiki/log\.md: 1 of its entries .* `## \[2026-04-02\] source \| <title>`.*po-kit-wiki\.md')
        # The save keeps such an entry, and the one that replaces it is no loss: told to put the old one back, an agent wrote it three times.
        write_file(log, f'{whole}\n## 2026-04-02 source | Badges\n')
        succeeded(self, workspace, 'wiki', 'save')
        write_file(log, f'{whole}\n## [2026-04-02] source | Badges\n')
        self.assertEqual([], self.faults(workspace))
        write_file(log, f'{whole}Read: raw/2026-04-01-access-delay.md\n- the mail of 2026-04-01\n\n## [2026-04-02] réponse | Badges\nChanged: overview.md\n')
        self.assertEqual([], self.faults(workspace))

    def test_a_raw_source_is_not_named_by_a_longer_name_that_ends_as_its_own(self):
        workspace = workspace_with_wiki(self)
        write_file(workspace / 'raw' / 'call.md', 'One.\n')
        write_file(workspace / 'raw' / 'long call.md', 'Two.\n')
        add(workspace / 'wiki' / 'log.md', '\n## [2026-04-02] source | Calls\nNothing that lasts: raw/long call.md\n')
        self.assertTrue(any(fault.startswith('raw/call.md is named neither') for fault in self.faults(workspace)), self.faults(workspace))
        self.assertFalse(any(fault.startswith('raw/long call.md') for fault in self.faults(workspace)))
        add(workspace / 'wiki' / 'log.md', 'Nothing that lasts: raw/call.md\n')
        self.assertEqual([], self.faults(workspace))

    def test_a_page_missing_from_the_list_and_a_page_no_other_links_to(self):
        workspace = workspace_with_wiki(self)
        write_file(workspace / 'wiki' / 'badges.md', page('Badges', f'Asked with the access ([mail](../raw/{MAIL})). See [this page](badges.md).'))

        self.assertEqual(['wiki/badges.md is missing from the list, wiki/index.md.', 'wiki/badges.md: no other page links to it.'], self.faults(workspace))

        add(workspace / 'wiki' / 'index.md', '- [Badges](badges.md): who asks for one. 2026-04-01\n')
        self.assertEqual(['wiki/badges.md: no other page links to it.'], self.faults(workspace))
        add(workspace / 'wiki' / 'security-team.md', '\nAnd the [badges](badges.md).\n')
        self.assertEqual([], self.faults(workspace))

        (workspace / 'wiki' / 'index.md').unlink()
        self.assertEqual(['wiki/index.md, the list of the pages, is not there.'], self.faults(workspace))

    def test_two_pages_whose_names_say_the_same_thing_and_not_two_that_share_a_word(self):
        workspace = workspace_with_wiki(self)
        for name in ('access-for-suppliers', 'it-team', 'hr-team', 'release-1', 'release-2', 'équipe-de-sécurité', 'sécurité-des-équipes'):
            write_file(workspace / 'wiki' / f'{name}.md', page(name, f'It ([note](../raw/{MAIL})).'))

        said = succeeded(self, workspace, 'wiki', 'check').stdout

        self.assertIn('wiki/access-for-suppliers.md and wiki/supplier-access.md are two pages on the same thing, by their names: ', said)
        self.assertIn('wiki/sécurité-des-équipes.md and wiki/équipe-de-sécurité.md are two pages', said)
        self.assertEqual(2, said.count('are two pages on the same thing'), said)

    def test_the_first_page_of_a_wiki_has_no_other_to_link_to_it(self):
        workspace = new_workspace(self)
        write_file(workspace / 'raw' / MAIL, 'Five days.\n')
        write_file(workspace / 'wiki' / 'supplier-access.md', page('Supplier access', f'Five days ([mail](../raw/{MAIL})).'))
        add(workspace / 'wiki' / 'index.md', '\n- [Supplier access](supplier-access.md): how fast. 2026-04-01\n')

        self.assertEqual([], self.faults(workspace))

    def test_a_page_without_a_raw_source_unless_its_date_carries_the_mark_of_the_agents_own_work(self):
        workspace = workspace_with_wiki(self)
        link_to = 'See [supplier access](supplier-access.md).'
        write_file(workspace / 'wiki' / 'badges.md', page('Badges', link_to))
        write_file(workspace / 'wiki' / 'compared.md', page('Compared', link_to, 'Date: 2026-04-01. Worked out by the agent.'))
        write_file(workspace / 'wiki' / 'compare.md', page('Compar\u00e9s', link_to, 'Date : 2026-04-01. Conclusion de l\u2019agent.'))
        write_file(workspace / 'wiki' / 'older.md', page('Older', link_to + ' [note](../inbox/done/2026-02/note.md)'))
        write_file(workspace / 'inbox' / 'done' / '2026-02' / 'note.md', 'Filed before the wiki.\n')
        for name in ('badges', 'compared', 'compare', 'older'):
            add(workspace / 'wiki' / 'index.md', f'- [{name}]({name}.md): it. 2026-04-01\n')
            add(workspace / 'wiki' / 'overview.md', f'\n[{name}]({name}.md)\n')

        self.assertEqual(['wiki/badges.md names no raw source.'], self.faults(workspace))

    def test_a_page_without_its_date_is_named_and_one_that_writes_it_in_another_language_is_not(self):
        # Four agents that had read the instructions in part wrote pages without one, and the save found nothing to correct (#155).
        workspace = workspace_with_wiki(self)
        undated = workspace / 'wiki' / 'security-team.md'
        text = undated.read_text(encoding='utf-8')
        write_file(undated, text.replace('Date: 2026-04-01\n\n', ''))
        self.assertEqual(['wiki/security-team.md has no line `Date: YYYY-MM-DD`, the date of its latest source, under its title.'], self.faults(workspace))

        write_file(undated, text.replace('Date: 2026-04-01', '**Date :** 2026-04-01'))
        self.assertEqual([], self.faults(workspace))

    def test_a_raw_source_is_an_item_left_halfway_until_a_page_or_the_log_names_it_whatever_the_register_names(self):
        workspace = workspace_with_wiki(self)
        left = {name: f'raw/{name} is named neither by a page nor by the log: an item left halfway. Finish it, or say in wiki/log.md, by its name, that nothing in it lasts.'
                for name in ('2026-04-02-note.md', '2026-04-03-mail.md', '2026-04-04-chat.md', '2026-04-05-plan.md', 'access-delay.md')}
        for name in left:
            write_file(workspace / 'raw' / name, 'As received.\n')
        write_file(workspace / 'raw' / '2026-04-05-plan.md', 'As received, with raw/plan.pdf attached.\n')
        write_file(workspace / 'raw' / 'plan.pdf', '%PDF')
        write_file(workspace / 'raw' / 'slides.pdf', '%PDF')
        write_file(workspace / 'raw' / '.DS_Store', 'A Mac made it.')
        self.assertEqual([*sorted(left.values()), 'raw/slides.pdf is named neither by a page nor by the log: an item left halfway. Finish it, or say in wiki/log.md, by its name, that nothing in it lasts.'], self.faults(workspace))
        # A save says it too: the next session finishes the item.
        self.assertIn(left['2026-04-02-note.md'], succeeded(self, workspace, 'wiki', 'save').stdout)

        add(workspace / 'wiki' / 'security-team.md', '\nAs said ([note](../raw/2026-04-02-note.md)), on the slides (`raw/slides.pdf`).\n')
        add(workspace / 'wiki' / 'log.md', '\n## [2026-04-05] source | Plan\nraw/2026-04-05-plan.md: nothing that lasts.\n')
        source = {'where': 'raw\\2026-04-03-mail.md', 'read_on': '2026-04-03'}
        set_proposal(workspace, {'operations': [subject_operation(), record_operation('commitment', subject='line 1', source=source)]})
        succeeded(self, workspace, 'apply', '-Now', NOW)
        set_proposal(workspace, {'operations': [record_operation('commitment', source={'where': 'raw/2026-04-04-chat.md', 'read_on': '2026-04-04'})]})

        self.assertEqual([left[name] for name in ('2026-04-03-mail.md', '2026-04-04-chat.md', 'access-delay.md')], self.faults(workspace))

    def with_what_moves(self):
        """A workspace whose register holds an open commitment, a pending decision and a commitment that was kept."""
        workspace = workspace_with_wiki(self)
        set_proposal(workspace, {'operations': [
            subject_operation(), record_operation('commitment', subject='line 1', due_date='2026-04-20'),
            record_operation('decision', subject='line 1', needed_by='2026-08-01'),
            record_operation('commitment', subject='line 1', title='Send the first list', due_date='2026-03-20', status='done')]})
        succeeded(self, workspace, 'apply')
        return workspace

    def test_a_page_that_repeats_the_date_of_an_open_record_it_cites_there_is_named_with_the_record_in_english_and_in_french(self):
        given = {'The list comes by 2026-04-20 ([C-2026-001]).': ('C-2026-001', '2026-04-20'),
                 '- The list, by 20 April 2026: C-2026-001.': ('C-2026-001', '20 April 2026'),
                 '- The list is due April 20th, 2026\n  and its record is `C-2026-001`.': ('C-2026-001', 'April 20th, 2026'),
                 "La liste arrive d'ici le 20 avril ([C-2026-001]).": ('C-2026-001', '20 avril'),
                 'Le sponsor doit avoir décidé avant le 1er août 2026 ([D-2026-001]).': ('D-2026-001', '1er août 2026'),
                 'The sponsor must decide by 1 Aug 2026: [the channel](../register/decisions/2026/D-2026-001.json).': ('D-2026-001', '1 Aug 2026'),
                 '- 2026-04-02: moved to 2026-04-20 ([C-2026-001]).': ('C-2026-001', '2026-04-20')}
        workspace = self.with_what_moves()
        path = workspace / 'wiki' / 'supplier-access.md'
        as_it_was = path.read_text(encoding='utf-8')
        for text, (record, date) in given.items():
            with self.subTest(text):
                write_file(path, f'{as_it_was}\n{text}\n')
                self.assertEqual([f'wiki/supplier-access.md repeats a date that {record} holds, "{date}": take it out of the page, the record keeps it.'],
                                 self.faults(workspace))

    def test_a_line_of_the_list_cites_the_records_its_page_cites_and_ends_with_the_date_of_that_page(self):
        workspace = self.with_what_moves()
        add(workspace / 'wiki' / 'supplier-access.md', '\nThe list is promised: [C-2026-001].\n')
        listed = workspace / 'wiki' / 'index.md'
        as_it_was = listed.read_text(encoding='utf-8')

        def faults(date, line, page='supplier-access'):
            path = workspace / 'wiki' / f'{page}.md'
            path.write_text(re.sub('(?m)^Date: .*', f'Date: {date}', path.read_text(encoding='utf-8')), encoding='utf-8')
            write_file(listed, re.sub(rf'(?m)^.*\({page}\.md\).*', line, as_it_was))
            return self.faults(workspace)
        repeated = 'wiki/index.md repeats a date that C-2026-001 holds, "{}": take it out of the page, the record keeps it.'

        self.assertEqual([repeated.format('20 April')], faults('2026-04-01', '- [Supplier access](supplier-access.md): the list due 20 April. 2026-04-01'))
        self.assertEqual([repeated.format('2026-04-20')], faults('2026-04-20', '- [Supplier access](supplier-access.md): the list due 2026-04-20. 2026-04-20'))
        self.assertEqual([repeated.format('2026-04-20')], faults('2026-04-01', '- [Supplier access](supplier-access.md): the list is due 2026-04-20'))
        self.assertEqual([], faults('2026-04-20', '- [Supplier access](supplier-access.md): who asks for it. 2026-04-20'), 'the date of the page')
        self.assertEqual([], faults('2026-04-01', '- [Security team](security-team.md): what it opens from 20 April. 2026-04-01', 'security-team'),
                         'a page that cites no record')

    def test_a_date_that_does_not_move_or_that_leaves_a_doubt_is_no_fault(self):
        workspace = self.with_what_moves()
        add(workspace / 'wiki' / 'supplier-access.md', '\n' + '\n\n'.join((
            'The list is promised: [C-2026-001].',
            'The list comes by 2026-04-20.',                                                       # no record cited there
            'The list is C-2026-001 ([call, 2026-04-20](../raw/2026-03-02-supplier-access.md)).',  # the date of a source
            '- 2026-04-20: the list is recorded as C-2026-001.',                                   # the day it happened
            'The sponsor decided on 20 April 2026 to go by lot; the list is C-2026-001.',          # the day something was decided
            'Décidé le 20 avril 2026 en comité. La liste : C-2026-001.',
            'The first list came on 20 March 2026: C-2026-002.',                                   # kept: its date moves no more
            'C-2026-001 rests on the plan of 20 April 2025 and on version 1.20 April.',
            'Date: 2026-04-20, C-2026-001.')) + '\n')
        add(workspace / 'wiki' / 'log.md', '\n## [2026-04-20] source | The list\nChanged: supplier-access.md, C-2026-001 is due 2026-04-20\n')

        self.assertEqual([], self.faults(workspace))


class WeeklyCheckTests(unittest.TestCase):
    """When the check of the wiki is due, and what one may not undo without the agent being told."""

    def due(self, workspace, day):
        line, = [line for line in succeeded(self, workspace, 'wiki', 'check', '-Today', day).stdout.splitlines() if 'weekly check' in line] or [None]
        return line

    def test_the_check_is_due_a_week_after_the_last_one_or_after_the_first_entry_of_a_log_that_has_none(self):
        workspace = workspace_with_wiki(self)
        self.assertEqual('The next weekly check of the wiki is due on 2026-04-08.', self.due(workspace, '2026-04-07'))
        self.assertRegex(self.due(workspace, '2026-04-08'), r'^The weekly check of the wiki is due, since 2026-04-08,.* read all 3,.*`## \[2026-04-08\] check \| `')
        self.assertTrue(succeeded(self, workspace, 'wiki', 'check', '-Today', '2026-04-08').stdout.startswith('The weekly check'), 'an agent cuts a long output')

        add(workspace / 'wiki' / 'log.md', '\n## [2026-04-09] Check | 1 link added\nChanged: overview.md\n\n## [2026-04-15] source | Badges\nChanged: overview.md\n')
        self.assertEqual('The next weekly check of the wiki is due on 2026-04-16.', self.due(workspace, '2026-04-15'))
        self.assertIn('is due, since 2026-04-16,', self.due(workspace, '2026-05-02'))

    def test_a_date_the_log_gets_wrong_never_puts_the_check_off_for_good(self):
        workspace = workspace_with_wiki(self)
        add(workspace / 'wiki' / 'log.md', '\n## [2062-04-02] check | nothing\n\n## [2026-04-31] check | nothing\n')
        self.assertIn('is due, since 2026-04-08,', self.due(workspace, '2026-04-20'))
        write_file(workspace / 'wiki' / 'log.md', '# The log of the wiki\n')
        self.assertIn('is due, since 2026-04-20,', self.due(workspace, '2026-04-20'))

    def test_a_wiki_of_two_pages_or_none_has_nothing_to_check(self):
        self.assertIsNone(self.due(new_workspace(self), '2026-04-20'))
        workspace = workspace_with_wiki(self)
        (workspace / 'wiki' / 'overview.md').unlink()
        self.assertIsNone(self.due(workspace, '2026-04-20'))

    def merged(self, kept):
        """A wiki whose page on the supplier access was merged into the security team's, which now says this; not saved."""
        workspace = workspace_with_wiki(self)
        add(workspace / 'wiki' / 'log.md', f'Read: raw/{MEETING}, raw/{MAIL}\n')
        succeeded(self, workspace, 'wiki', 'save')
        wiki = workspace / 'wiki'
        (wiki / 'supplier-access.md').unlink()
        write_file(wiki / 'security-team.md', page('Security team', f'It opens a supplier access within five days ([mail of the security lead, 2026-04-01](../raw/{MAIL})). {kept}'))
        write_file(wiki / 'overview.md', page('Overview', 'Who opens what: [Security team](security-team.md).'))
        write_file(wiki / 'index.md', '- [Overview](overview.md)\n- [Security team](security-team.md)\n')
        return workspace

    def test_a_merge_that_drops_a_raw_source_is_told_before_and_after_the_save_even_when_the_log_names_that_source(self):
        workspace = self.merged('')
        lost = f'raw/{MEETING}: a page named it at the last save, and none does any more.'
        self.assertIn(lost, succeeded(self, workspace, 'wiki', 'check').stdout)
        said = succeeded(self, workspace, 'wiki', 'save').stdout
        self.assertIn(lost, said)
        self.assertNotIn(f'raw/{MAIL}: a page', said)
        self.assertNotIn('Tell the PO', said)

    def test_a_raw_source_the_log_says_nothing_lasts_of_may_leave_the_pages(self):
        workspace = self.merged('')
        add(workspace / 'wiki' / 'log.md', f'\n## [2026-04-08] check | 2 pages made one\nNothing that lasts: raw/{MEETING}\n')
        self.assertNotIn('none does any more', succeeded(self, workspace, 'wiki', 'save').stdout)

    def test_a_merge_names_each_statement_that_no_page_makes_in_the_same_words_and_none_that_only_moved(self):
        asks = f'The buyer asks for it ([supplier meeting, 2026-03-02](../raw/{MEETING})).'
        said = succeeded(self, self.merged(asks), 'wiki', 'save').stdout
        self.assertIn('"The security team opens it within five days"', said)
        self.assertNotIn('The buyer asks', said)
        self.assertNotIn('Tell the PO', said)

    def test_a_check_names_the_statements_it_reworded_and_an_ordinary_correction_does_not(self):
        workspace = workspace_with_wiki(self)
        team = workspace / 'wiki' / 'supplier-access.md'
        write_file(team, team.read_text(encoding='utf-8').replace('within five days', 'within eight days'))
        said = succeeded(self, workspace, 'wiki', 'save').stdout
        self.assertNotIn('within five days', said)
        self.assertIn('Tell the PO', said)

        write_file(team, team.read_text(encoding='utf-8').replace('within eight days', 'within nine days'))
        add(workspace / 'wiki' / 'log.md', '\n## [2026-04-08] check | 1 page repaired\nChanged: supplier-access.md\n')
        self.assertIn('"The security team opens it within eight days"', succeeded(self, workspace, 'wiki', 'save').stdout)
        self.assertNotIn('within eight days', succeeded(self, workspace, 'wiki', 'save').stdout)


class WikiTakingInTests(unittest.TestCase):
    """Where the kit's programs tell the agent of a raw source that is still to be taken in."""

    def prepared(self, workspace):
        run = subprocess.run([sys.executable, '-B', str(workspace / 'tools' / 'review.py'), 'prepare'], capture_output=True, encoding='utf-8')
        self.assertEqual(0, run.returncode, run.stdout + run.stderr)
        return json.loads(run.stdout)

    def test_a_daily_starts_with_the_items_left_halfway_and_says_nothing_of_them_when_there_is_none(self):
        workspace = workspace_with_wiki(self)
        self.assertNotIn('left_halfway', self.prepared(workspace))
        write_file(workspace / 'raw' / '2026-04-02-architects.md', 'The architects meet on Thursdays.\n')

        receipt = self.prepared(workspace)

        self.assertEqual(['raw/2026-04-02-architects.md'], receipt['left_halfway'])
        self.assertRegex(receipt['next'], r'^First .*left_halfway.*po-kit-wiki\.md')

    def test_a_daily_offers_the_weekly_check_in_one_line_when_it_is_due_and_not_otherwise(self):
        workspace = workspace_with_wiki(self)
        self.assertNotIn('wiki_check_due_since', self.prepared(workspace), 'the tour of a new PO')
        write_file(workspace / 'state' / 'daily-review.json', json.dumps({
            'format_version': 1, 'id': 'tour', 'status': 'complete', 'scope': [], 'preparation_cutoff': NOW, 'completed_at': NOW,
            'register_commit': None, 'coverage': [], 'outcome_refs': []}))
        receipt = self.prepared(workspace)
        self.assertRegex(receipt['next'], r'^Read the context.*final summary.*never make that check yourself.*: The wiki\'s weekly check is due: say "check the wiki"\.$')
        self.assertEqual('2026-04-08', receipt['wiki_check_due_since'])

        add(workspace / 'wiki' / 'log.md', f'\n## [{receipt["today"].split()[1]}] check | nothing to repair\n')
        receipt = self.prepared(workspace)
        self.assertNotIn('wiki_check_due_since', receipt)
        self.assertNotIn('weekly check', receipt['next'])

    def test_a_daily_starts_as_before_while_a_folder_of_the_pos_own_has_the_name_of_the_wiki(self):
        workspace = workspace_with_wiki(self)
        git(workspace, 'rm', '-rq', 'raw', 'wiki')
        git(workspace, 'commit', '-q', '-m', 'Before the wiki')
        write_file(workspace / 'raw' / 'mine.md', 'Mine.\n')
        self.assertNotIn('left_halfway', self.prepared(workspace))

    def test_a_note_that_is_no_text_is_filed_byte_for_byte_and_taken_into_the_wiki_as_any_other(self):
        for name, data in (('price list.pdf', b'%PDF-1.7\r\n%\xe2\xe3\xcf\xd3\r\n1 0 obj\n\x00\xff\nendobj\n%%EOF\r\n'), ('charter.docx', b'PK\x03\x04\x14\x00\x06\x00\x08\x00\r\n\x00\xfe\xff')):
            with self.subTest(name=name):
                workspace = workspace_with_wiki(self)
                (workspace / 'inbox' / name).write_bytes(data)
                set_proposal(workspace, collected(name))
                filed = f'raw/2026-04-01-{name.replace(" ", "-")}'
                self.assertIn(f'Take what lasts in {filed} into the wiki now', succeeded(self, workspace, 'apply', '-Now', NOW).stdout)
                self.assertEqual(data, (workspace / filed).read_bytes())
                self.assertEqual(filed, source_of(workspace, 1))

                add(workspace / 'wiki' / 'security-team.md', f'\nIt has a list ([list of the buyer, 2026-04-01](../{filed})).\n')
                add(workspace / 'wiki' / 'log.md', '\n## [2026-04-01] source | A list\nChanged: security-team.md\n')
                self.assertIn('Nothing to correct.', succeeded(self, workspace, 'wiki', 'save', '-Now', NOW).stdout)
                saved = subprocess.run(['git', '-C', str(workspace), 'show', f'HEAD:{filed}'], capture_output=True).stdout
                self.assertEqual(data, saved)

    def test_an_apply_that_files_a_note_says_to_take_it_into_the_wiki_and_no_other_apply_does(self):
        workspace = new_workspace(self)
        add_inbox_note(workspace, 'sponsor call.md', 'Five days.\n')
        set_proposal(workspace, collected('sponsor call.md'))
        self.assertRegex(succeeded(self, workspace, 'apply', '-Now', NOW).stdout, r'Take what lasts in raw/2026-04-01-sponsor-call\.md into the wiki now.*Read the whole of po-kit-wiki\.md.* first')
        set_proposal(workspace, {'operations': [record_operation('commitment')]})
        self.assertNotIn('into the wiki', succeeded(self, workspace, 'apply', '-Now', NOW).stdout)


class WikiFoldersTests(unittest.TestCase):
    """What an update gives a workspace made before the wiki."""

    def older_workspace(self):
        """An installed workspace as a kit without the wiki left it, with its skills folder."""
        root = temporary_folder(self)
        workspace, skills = root / 'Example Bank workspace', root / 'skills'
        self.installed(workspace, skills)
        git(workspace, 'config', 'user.name', 'PO Kit tests')
        git(workspace, 'config', 'user.email', 'tests@example.com')
        git(workspace, 'rm', '-rq', 'raw', 'wiki')
        git(workspace, 'commit', '-q', '-m', 'Before the wiki')
        return workspace, skills

    def installed(self, workspace, skills):
        run = install(KIT, '-Workspace', workspace, '-SkillsFolder', skills, env=dict(os.environ, **IDENTITY))
        self.assertEqual(0, run.returncode, run.stdout)
        return run.stdout

    def test_an_update_gives_the_two_folders_empty_as_in_a_new_workspace_and_a_later_one_writes_over_nothing(self):
        workspace, skills = self.older_workspace()
        write_file(workspace / 'inbox' / 'note.md', 'Not processed yet.\n')

        self.assertNotIn('The wiki waits', self.installed(workspace, skills))

        def lines(folder):
            return {name: data.split() for name, data in snapshot(folder).items() if name.startswith(('raw/', 'wiki/'))}
        self.assertEqual(lines(new_workspace(self)), lines(workspace))
        self.assertEqual([], unsaved(workspace, 'raw', 'wiki'))
        self.assertEqual(['?? inbox/note.md'], unsaved(workspace, 'inbox'))

        write_file(workspace / 'raw' / MAIL, 'Five days.\n')
        write_file(workspace / 'wiki' / 'supplier-access.md', page('Supplier access', f'Five days ([mail](../raw/{MAIL})).'))
        add(workspace / 'wiki' / 'index.md', '\n- [Supplier access](supplier-access.md): how fast. 2026-04-01\n')
        (workspace / 'wiki' / 'log.md').unlink()
        (workspace / 'wiki' / '.po-kit').unlink()
        before, commit = snapshot(workspace), head(workspace)
        self.assertNotIn('The wiki waits', self.installed(workspace, skills))
        self.assertEqual((before, commit), (snapshot(workspace), head(workspace)))

    def test_a_folder_of_the_same_name_is_left_as_it_is_and_the_wiki_waits_until_it_is_renamed(self):
        workspace, skills = self.older_workspace()
        write_file(workspace / 'Wiki' / 'index.md', '# My own notes\n')
        before = snapshot(workspace)

        self.assertIn('The wiki waits: this workspace already had Wiki, which the kit did not make', self.installed(workspace, skills))

        for command in ('save', 'check'):
            run = po(workspace, 'wiki', command)
            self.assertEqual(1, run.returncode, run.stdout)
            self.assertIn('The wiki waits: this workspace already had Wiki', run.stdout)
        self.assertEqual(before, snapshot(workspace))
        self.assertFalse((workspace / 'raw').exists())

        (workspace / 'Wiki').rename(workspace / 'my notes')
        self.assertIn('run wiki save', po(workspace, 'wiki', 'check').stdout)
        self.assertIn('Made: raw and wiki.', succeeded(self, workspace, 'wiki', 'save').stdout)
        self.assertEqual(['raw/.po-kit', 'wiki/.po-kit', 'wiki/index.md', 'wiki/log.md'], saved_files(workspace))
        self.assertEqual([], unsaved(workspace, 'raw', 'wiki'))

    def test_a_workspace_with_notes_filed_before_the_wiki_updates_with_its_records_and_its_check_as_before_and_files_the_next_note_with_the_raw_sources(self):
        workspace, skills = self.older_workspace()
        old = 'inbox/done/2026-03/supplier meeting.md'
        write_file(workspace / old, 'The buyer asks for the access.\n')
        set_proposal(workspace, {'operations': [subject_operation(), record_operation('commitment', subject='line 1', source={'where': old, 'read_on': '2026-03-31'})]})
        succeeded(self, workspace, 'apply', '-Now', NOW)
        succeeded(self, workspace, 'check', '-Now', NOW)
        before, report = snapshot(workspace / 'register'), read_check_report(workspace)

        self.installed(workspace, skills)

        succeeded(self, workspace, 'check', '-Now', NOW)
        self.assertEqual((before, report), (snapshot(workspace / 'register'), read_check_report(workspace)))
        self.assertIn('Nothing to correct.', succeeded(self, workspace, 'wiki', 'check').stdout)
        add_inbox_note(workspace, 'supplier meeting.md')
        set_proposal(workspace, collected('supplier meeting.md'))
        succeeded(self, workspace, 'apply', '-Now', NOW)
        self.assertEqual([old, 'raw/2026-04-01-supplier-meeting.md'], [source_of(workspace, number) for number in (1, 2)])
        self.assertEqual('The buyer asks for the access.\n', (workspace / old).read_text(encoding='utf-8'))

    def test_a_folder_that_is_gone_is_made_again_as_it_was_saved(self):
        workspace = new_workspace(self)
        for _ in range(2):  # The second time, the folder made is the one the history holds, to the byte.
            shutil.rmtree(workspace / 'raw')
            git(workspace, 'add', '-A', 'raw')
            self.assertIn('Made: raw.', succeeded(self, workspace, 'wiki', 'save').stdout)
        self.assertEqual('', git(workspace, 'status', '--porcelain', 'raw', 'wiki').strip())

    def test_a_collect_is_settled_while_a_folder_of_the_pos_own_has_the_name_of_the_raw_sources_and_nothing_is_written_there(self):
        workspace, skills = self.older_workspace()
        write_file(workspace / 'Raw' / 'photo.md', 'My own.\n')
        self.installed(workspace, skills)
        add_inbox_note(workspace, 'supplier meeting.md')
        set_proposal(workspace, collected('supplier meeting.md'))

        run = succeeded(self, workspace, 'apply', '-Now', NOW)

        old = 'inbox/done/2026-04/supplier meeting.md'
        self.assertIn(f'file note supplier meeting.md as {old}, as the wiki waits: wiki check says why', run.stdout)
        self.assertEqual(old, source_of(workspace, 1))
        self.assertIn(old, committed(workspace))
        self.assertEqual({'photo.md': b'My own.\n'}, snapshot(workspace / 'Raw'))

        # Renamed: the next collect makes the folders, without waiting for a save of the wiki.
        (workspace / 'Raw').rename(workspace / 'my photos')
        add_inbox_note(workspace, 'supplier meeting.md')
        set_proposal(workspace, collected('supplier meeting.md'))
        succeeded(self, workspace, 'apply', '-Now', NOW)
        self.assertEqual('raw/2026-04-01-supplier-meeting.md', source_of(workspace, 2))
        self.assertEqual([], unsaved(workspace, 'raw', 'wiki', 'inbox'))

    def test_a_folder_raw_of_the_pos_own_that_holds_exported_mail_is_still_left_out_of_the_backups(self):
        workspace, skills = self.older_workspace()
        place = with_place(self, workspace)
        write_file(workspace / 'raw' / '1.md', MESSAGE)
        exports(workspace, mail='raw')
        self.installed(workspace, skills)

        self.assertIn('Left out: 1 file(s) of the exported mail', succeeded(self, workspace, 'backup', '-Now', NOW).stdout)
        self.assertNotIn('files/raw/1.md', unpacked(self, next(place.iterdir()))[0]['contents'])

    def test_a_restore_brings_back_the_wiki_and_the_raw_sources_as_the_backup_held_them(self):
        root = temporary_folder(self)
        workspace = root / 'workspace'
        self.installed(workspace, root / 'skills')
        for setting, value in (('user.name', 'PO Kit tests'), ('user.email', 'tests@example.com')):
            git(workspace, 'config', setting, value)
        place = with_place(self, workspace)
        write_file(workspace / 'raw' / MAIL, 'Five days.\n')
        write_file(workspace / 'wiki' / 'supplier-access.md', page('Supplier access', f'Five days ([mail](../raw/{MAIL})).'))
        add(workspace / 'wiki' / 'index.md', '\n- [Supplier access](supplier-access.md): how fast. 2026-04-01\n')
        succeeded(self, workspace, 'wiki', 'save', '-Now', NOW)
        write_file(workspace / 'raw' / '2026-04-01-halfway.md', 'Not saved yet.\n')
        succeeded(self, workspace, 'backup', '-Now', NOW)
        copy, = names(place)
        before = {name: data for name, data in snapshot(workspace).items() if name.startswith(('raw/', 'wiki/'))}

        (workspace / 'raw' / MAIL).unlink()
        write_file(workspace / 'wiki' / 'supplier-access.md', 'Lost.\n')
        write_file(workspace / 'wiki' / 'later.md', 'Written since.\n')
        later = '2026-04-03T10:00:00+01:00'
        fingerprint = succeeded(self, workspace, 'restore', copy, '-Now', later).stdout.split()[-1]
        succeeded(self, workspace, 'restore', copy, fingerprint, '-Now', later)

        self.assertEqual(before, {name: data for name, data in snapshot(workspace).items() if name.startswith(('raw/', 'wiki/'))})
        self.assertIn('raw/2026-04-01-halfway.md is named neither by a page', succeeded(self, workspace, 'wiki', 'save').stdout)


if __name__ == '__main__':
    unittest.main()
