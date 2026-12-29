"""The practice workspace: a fictional example for a new PO who only looks around, which the installer makes
and removes. It is never taken for the PO's own, never backed up and never updated.

Every test installs into temporary folders, given explicitly, and removes nothing outside them."""
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess
import sys
import unittest

from helpers import (IDENTITY, KIT, edit_json, git, install, link, new_workspace, operation_lock, po, read_json, read_page, set_proposal, snapshot, subject_operation,
                     start, succeeded, temporary_folder, write_file, write_json)
from test_install import installed, new_kit, save_kit

sys.dont_write_bytecode = True
MARK = '.git/po-kit-practice-workspace.json'
DAYS = {'en': 'Monday Tuesday Wednesday Thursday Friday'.split(), 'fr': 'lundi mardi mercredi jeudi vendredi'.split()}
MONTHS = {'en': 'January February March April May June July August September October November December'.split(),
          'fr': 'janvier février mars avril mai juin juillet août septembre octobre novembre décembre'.split()}


def dates_of(text, language):
    """The dates a note gives in words, in its order; one whose day of the week is wrong fails."""
    found = []
    for day, number, month, year in re.findall(rf'\b({"|".join(DAYS[language])}) (\d+) ({"|".join(MONTHS[language])}) (\d{{4}})', text):
        at = date(int(year), MONTHS[language].index(month) + 1, int(number))
        if DAYS[language][at.weekday()] != day:
            raise AssertionError(f'{day} {number} {month} {year} is not that day of the week')
        found.append(at)
    return found


def everything(folder):
    """Every file and folder under a folder, its histories included, with the bytes of each file."""
    return {path.relative_to(folder).as_posix(): path.read_bytes() if path.is_file() else None for path in sorted(Path(folder).rglob('*'))}


class PracticeTestCase(unittest.TestCase):
    def setUp(self):
        self.root = temporary_folder(self) / 'install target'
        self.practice, self.own, self.skills = self.root / 'PO practice', self.root / 'PO workspace', self.root / 'agent skills'

    def make(self, *options, folder=None, kit=KIT):
        return install(kit, '-Practice', folder or self.practice, '-SkillsFolder', self.skills, *options, env=dict(os.environ, **IDENTITY))

    def made(self, *options, **where):
        run = self.make(*options, **where)
        self.assertEqual(0, run.returncode, run.stdout)
        return run.stdout

    def remove(self, folder, *options):
        return install(KIT, '-RemovePractice', folder, *options, env=dict(os.environ, **IDENTITY))

    def refused(self, run, *reasons):
        self.assertEqual(1, run.returncode, run.stdout)
        for reason in reasons:
            self.assertIn(reason, run.stdout)

    @property
    def record(self):
        return read_json(self.skills / 'po-kit-installation.json')


class MakingTests(PracticeTestCase):
    def test_the_installer_makes_a_practice_workspace_that_holds_one_fictional_note_dated_from_today_in_the_language_of_the_workspace(self):
        for language in ('en', 'fr'):
            with self.subTest(language=language):
                folder = self.root / f'practice {language}'
                self.skills = self.root / f'skills {language}'
                before = date.today()
                said = self.made(*(['-Language', language] if language != 'en' else []), folder=folder)

                self.assertIn(f'  Practice workspace: {folder}\n', said)
                self.assertIn(f'-RemovePractice "{folder.as_posix()}"', said, 'how to remove it')
                self.assertEqual(language, read_json(folder / 'settings.json')['languages']['default'])
                notes = [path for path in (folder / 'inbox').iterdir() if path.name != '.gitkeep']
                self.assertEqual(1, len(notes), notes)
                text = notes[0].read_bytes().decode('utf-8')
                self.assertNotRegex(text, r'(?i)[{}\ufeff]|\b(banks?|banques?|bancaires?|prêts?|crédits?)\b')
                met, *ahead = dates_of(text, language)
                self.assertTrue(notes[0].name.startswith(met.isoformat()), notes[0].name)
                self.assertTrue(before - timedelta(3) <= met < date.today(), f'the meeting was held on {met}')
                self.assertGreaterEqual(len(ahead), 2)
                self.assertTrue(all(date.today() < at <= before + timedelta(21) for at in ahead), ahead)
                self.assertEqual('', git(folder, 'status', '--porcelain'), 'left out of the first commit')

    def test_whatever_the_day_the_note_is_of_the_last_working_day_and_what_it_awaits_falls_on_working_days_to_come(self):
        write = ("import sys, datetime, practice\n"
                 "for day in range(21, 28):\n"
                 "    practice.add_note(f'{sys.argv[1]}/{day}', sys.argv[2], datetime.date(2026, 12, day))\n")
        # From Monday 21 to Sunday 27 December 2026.
        held = {21: 18, 22: 21, 23: 22, 24: 23, 25: 24, 26: 25, 27: 25}
        for language in ('en', 'fr'):
            for day in held:
                (self.root / language / str(day) / 'inbox').mkdir(parents=True)
            subprocess.run([sys.executable, '-B', '-c', write, str(self.root / language), language], cwd=KIT / 'workspace-template' / 'tools', check=True)
            for day, met in held.items():
                note, = (self.root / language / str(day) / 'inbox').iterdir()
                dates = dates_of(note.read_text(encoding='utf-8'), language)
                self.assertEqual(4, len(dates), note)
                self.assertEqual(date(2026, 12, met), dates[0])
                self.assertTrue(date(2026, 12, day) < dates[1] < dates[2] < dates[3], dates)

    def test_the_example_holds_a_small_wiki_that_tells_how_a_release_goes_out_with_nothing_to_correct_and_no_check_due(self):
        for language, asked, day in (('en', 'How a release goes out', 'Thursday'), ('fr', 'Comment se passe une mise en production', 'jeudi')):
            with self.subTest(language=language):
                folder, self.skills = self.root / f'practice {language}', self.root / f'skills {language}'
                self.made('-Language', language, folder=folder)

                said = succeeded(self, folder, 'wiki', 'check').stdout
                self.assertIn('The wiki holds 4 page(s) and 3 raw source(s). Nothing to correct.\n', said)
                due, = re.findall(r'^The next weekly check of the wiki is due on ([0-9-]+)\.$', said, re.M)
                self.assertGreater(date.fromisoformat(due), date.today())
                self.assertNotRegex(succeeded(self, folder, 'installquestions').stdout, '(?i)what a backup holds')

                texts = {path.relative_to(folder).as_posix(): path.read_bytes().decode('utf-8') for place in ('wiki', 'raw') for path in (folder / place).rglob('*.md')}
                for name, text in texts.items():
                    self.assertNotRegex(text, r'(?i)[{}\ufeff\r]|\b(banks?|banques?|bancaires?|prêts?|crédits?)\b', name)
                    self.assertTrue(all(date.fromisoformat(at) < date.today() for at in re.findall(r'\d{4}-\d\d-\d\d', name + text)), name)
                self.assertEqual(1, sum(name.startswith('raw/messages/') for name in texts), 'a message copied whole')
                page, = re.findall(rf'\[{asked}\]\(([\w-]+\.md)\)', texts['wiki/index.md'])
                self.assertIn(day, texts[f'wiki/{page}'])
                # The date of a page is that of its latest source, in the list too.
                for name in set(texts) - {'wiki/index.md', 'wiki/log.md'}:
                    if name.startswith('wiki/'):
                        latest = max(re.findall(r'\(\.\./raw/(?:messages/)?([0-9-]{10})-', texts[name]))
                        self.assertRegex(texts[name], rf'(?m)^Date ?: {latest}$', name)
                        self.assertRegex(texts['wiki/index.md'], rf'(?m)\({name[5:]}\).* {latest}$')

    def test_an_option_the_installer_has_not_is_refused_and_never_taken_for_a_folder(self):
        for args in (['-Practise', self.practice, '-SkillsFolder', self.skills], ['-Remove', self.practice]):
            run = install(KIT, *args, cwd=temporary_folder(self))
            self.refused(run, f"The installer has no option '{args[0]}'. Nothing was done.")
            self.assertFalse(self.root.exists())

    def test_the_record_keeps_the_pos_own_workspace_and_gives_the_practice_one_apart_whichever_came_first(self):
        # Only looking around: no workspace of their own yet, and a session finds the practice one.
        self.made()
        self.assertNotIn('workspace', self.record)
        self.assertEqual(self.practice.as_posix(), self.record['practice_workspace'])
        self.assertTrue((self.skills / 'po-kit-start-daily' / 'SKILL.md').is_file(), 'the tour has its routines')

        # Then their own.
        kept = everything(self.practice)
        run = installed(KIT, self.own, self.skills)
        self.assertEqual(0, run.returncode, run.stdout)
        self.assertEqual((self.own.as_posix(), self.practice.as_posix()), (self.record['workspace'], self.record['practice_workspace']))
        self.assertEqual([], [path for path in (self.own / 'inbox').iterdir() if path.name != '.gitkeep'], "a fictional note in the PO's own")
        self.assertEqual(kept, everything(self.practice))

        # The other way round, as it was byte for byte. An update forgets a practice workspace deleted by hand.
        shutil.move(self.practice, self.root / 'elsewhere')
        self.assertEqual(0, installed(KIT, self.own, self.skills).returncode)
        self.assertNotIn('practice_workspace', self.record)
        kept, routines = everything(self.own), snapshot(self.skills, ('po-kit-installation.json',))
        self.made()
        self.assertEqual((self.own.as_posix(), self.practice.as_posix()), (self.record['workspace'], self.record['practice_workspace']))
        self.assertEqual(kept, everything(self.own))
        self.assertEqual(routines, snapshot(self.skills, ('po-kit-installation.json',)))

    def test_a_practice_workspace_is_never_made_where_it_would_mix_with_the_pos_own_nor_one_of_theirs_in_it(self):
        self.assertEqual(0, installed(KIT, self.own, self.skills).returncode)
        (self.root / 'empty').mkdir()
        link(self.root / 'empty', self.root / 'link')
        write_file(self.root / 'plans' / 'holiday.txt', 'Mine.\n')
        before = everything(self.root)
        for folder, reason in ((self.own, 'holds files'), (self.root / 'plans', 'holds files'), (self.root / 'link', 'is a link'),
                               (self.own / 'practice', f'is in the workspace {self.own}'), ('', 'Give both locations')):
            with self.subTest(folder=folder):
                self.refused(install(KIT, '-Practice', folder, '-SkillsFolder', self.skills, env=dict(os.environ, **IDENTITY)), reason)
        self.refused(self.make('-Workspace', self.own), 'cannot be given too')
        self.refused(install(KIT, '-Practice', self.practice, '-SkillsFolder', self.practice / 'skills'), 'would go with it')
        self.assertEqual(before, everything(self.root))

        self.made()
        before = everything(self.root)
        self.refused(self.make(folder=self.root / 'another'), f'There is a practice workspace already: {self.practice}')
        self.refused(self.make(), f'There is a practice workspace already: {self.practice}')
        self.refused(installed(KIT, self.practice, self.skills), f'{self.practice} is a practice workspace, which is never updated.')
        self.refused(installed(KIT, self.practice / 'mine', self.root / 'other skills'), f'is in the practice workspace {self.practice}')
        self.refused(installed(KIT, self.root / 'mine', self.practice / 'skills'), f'is in the practice workspace {self.practice}')
        self.assertEqual(before, everything(self.root))

    def test_no_workspace_and_no_example_is_made_in_the_kits_own_folder_which_goes_when_the_kit_is_removed(self):
        kit = new_kit(self)
        save_kit(kit, 'v1')
        self.root.mkdir()
        link(kit, self.root / 'link to the kit')
        for folder in (kit / 'PO workspace', kit / 'workspace-template' / 'deeper' / 'PO workspace', self.root / 'link to the kit' / 'PO workspace'):
            for run in (installed(kit, folder, self.skills), self.make(folder=folder, kit=kit)):
                self.refused(run, f"{folder} is in the kit's own folder, {kit}, which is deleted when the kit is removed. Nothing was installed.")
        self.assertEqual('', git(kit, 'status', '--porcelain', '--ignored'))
        self.assertFalse(self.skills.exists())
        # Beside it, under a name that starts as its own does.
        self.assertEqual(0, installed(kit, kit.with_name('kit workspace'), self.skills).returncode)

    def test_a_practice_workspace_never_brings_the_routines_to_another_version_than_the_pos_own(self):
        kit = new_kit(self)
        save_kit(kit, 'v1')
        self.assertEqual(0, installed(kit, self.own, self.skills).returncode)
        save_kit(kit, 'v2')
        before = everything(self.root)

        self.refused(self.make(kit=kit), "The PO's own workspace has version v1 of the kit, and this clone is at v2.")

        self.assertEqual(before, everything(self.root))
        self.assertEqual(0, installed(kit, self.own, self.skills).returncode)
        self.made(kit=kit)

class CommandTests(PracticeTestCase):
    def test_backup_update_and_restore_refuse_a_practice_workspace_with_one_sentence_and_the_check_for_an_update_says_nothing(self):
        self.made()
        before = everything(self.root)
        for command in (['backup'], ['update'], ['update', 'check', 'now'], ['restore']):
            with self.subTest(command=command):
                run = po(self.practice, *command)
                self.assertEqual(1, run.returncode, run.stdout)
                self.assertEqual('This is a practice workspace: it is never backed up, updated nor restored. Nothing was done.\n', run.stdout)
        self.assertEqual('', succeeded(self, self.practice, 'update', 'check').stdout)
        written = {name for name, data in everything(self.root).items() if data != before.get(name)}
        self.assertEqual({'PO practice/state/operation.lock'}, {name for name in written if not name.endswith('/state')}, 'files written')

    def test_no_backup_follows_a_save_nor_the_day_page_even_with_a_place_set_and_the_page_says_nothing_of_it(self):
        self.made()
        place = self.root / 'Backups'
        place.mkdir()
        self.assertNotIn('No backup', self.day_page(self.practice))
        self.assertIn('No backup', self.day_page(new_workspace(self)), "the PO's own page")

        edit_json(self.practice / 'settings.json', lambda settings: settings.update(backup_folder=str(place)))
        self.assertEqual(0, start(self.practice / 'tools' / 'review.py', 'prepare', '--example').returncode)
        set_proposal(self.practice, {'operations': [subject_operation()]})
        said = succeeded(self, self.practice, 'apply', env=dict(os.environ, **IDENTITY)).stdout + succeeded(self, self.practice, 'morning').stdout

        self.assertNotRegex(said, '(?i)backup')
        self.assertEqual([], list(place.iterdir()))
        self.assertFalse((self.practice / 'state' / 'backup-status.json').exists())
        self.assertNotIn('class="backup', read_page(self.practice))

    def test_the_questions_of_the_installation_are_not_due_in_a_practice_workspace_whose_tour_is_over(self):
        self.made()
        for workspace, due in ((new_workspace(self), ['working_hours', 'backup', 'tools']), (self.practice, [])):
            write_file(workspace / 'state' / 'daily-review-history.jsonl', '{"status": "complete"}\n')
            asked = succeeded(self, workspace, 'installquestions').stdout
            self.assertEqual(due, re.findall(r'(?m)^Ask the PO, (\w+):', asked), workspace.name)

    def test_its_first_daily_is_the_tour_on_the_example_and_once_that_is_over_no_daily_and_no_fact_enters_it(self):
        self.made()
        review = lambda *args: start(self.practice / 'tools' / 'review.py', *args)
        first = review('prepare', '--example')
        self.assertEqual(0, first.returncode, first.stdout)
        first = json.loads(first.stdout)
        self.assertEqual((True, True), (first['tour'], first['practice']))
        self.assertIn('"On the example"', first['next'])
        self.assertIn('\n## On the example\n', (KIT / 'routines' / 'po-kit-tour.md').read_text(encoding='utf-8'))
        set_proposal(self.practice, {'operations': [subject_operation()]})
        succeeded(self, self.practice, 'apply', '-DeferMorning', env=dict(os.environ, **IDENTITY))
        coverage = self.root / 'coverage.json'
        write_json(coverage, [{'source': source, 'status': 'off', 'detail': 'Off in this test.'} for source in read_json(self.practice / 'connections.json')])
        self.assertEqual(0, review('prepared', coverage).returncode)
        self.assertEqual(0, review('finish', 'complete').returncode)
        succeeded(self, self.practice, 'morning')

        set_proposal(self.practice, {'operations': [subject_operation(title='The work of the PO')]})
        kept = {place: everything(self.practice / place) for place in ('register', 'inbox')}
        reviewed = (self.practice / 'state' / 'daily-review.json').read_bytes()
        over = "The tour of this practice workspace is over: no daily is held and nothing is recorded in it any more. What the PO works on goes in their own workspace."
        for run in (review('prepare', '--example'), review('prepare', '--new', '--example'), po(self.practice, 'apply'), po(self.practice, 'apply', 'plain', '-DeferMorning')):
            self.assertEqual(1, run.returncode, run.stdout)
            self.assertIn(over, run.stdout)
        self.assertEqual(kept, {place: everything(self.practice / place) for place in kept})
        self.assertEqual(reviewed, (self.practice / 'state' / 'daily-review.json').read_bytes())

    def test_with_a_workspace_of_the_pos_own_a_daily_goes_to_the_example_only_when_the_agent_says_that_the_po_asked_for_it(self):
        self.made()
        prepare = lambda *args: start(self.practice / 'tools' / 'review.py', 'prepare', *args)
        run = prepare()
        self.assertEqual(1, run.returncode, 'with none of their own')
        self.assertIn('The PO has no workspace of their own yet: make it now, as "Set up my own PO workspace" of the routine po-kit-help says, '
                      'without asking them to say anything more.', run.stdout)
        self.assertFalse((self.practice / 'state' / 'daily-review.json').exists())
        self.assertEqual(0, prepare('--example').returncode)
        self.assertEqual(0, installed(KIT, self.own, self.skills).returncode)
        (self.practice / 'state' / 'daily-review.json').unlink()
        before = everything(self.practice)

        run = prepare()
        self.assertEqual((1, f"This is the example, a practice workspace. The PO's own workspace is {self.own.as_posix()}: hold their daily there. "
                             'Only when the PO asked for the example in this conversation, run prepare again with --example.\n'), (run.returncode, run.stdout))
        after = everything(self.practice)
        self.assertEqual({'state/operation.lock'}, {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}, 'files written')

        self.assertEqual(0, prepare('--example').returncode)
        self.assertEqual(0, start(self.own / 'tools' / 'review.py', 'prepare').returncode)

    def test_nothing_is_recorded_in_it_before_its_tour_starts(self):
        self.made()
        set_proposal(self.practice, {'operations': [subject_operation(title='The work of the PO')]})
        run = po(self.practice, 'apply')
        self.assertEqual(1, run.returncode, run.stdout)
        self.assertIn('Its tour has not started', run.stdout)
        self.assertEqual([], list((self.practice / 'register').rglob('*.json')))

    def day_page(self, workspace):
        succeeded(self, workspace, 'morning')
        return read_page(workspace)


class RoutineTests(PracticeTestCase):
    """The two lines the routine po-kit-help has the agent run, as it writes them."""

    def line(self, option, **places):
        shown = (KIT / 'routines' / 'po-kit-help' / 'SKILL.md').read_text(encoding='utf-8')
        line, = re.findall(rf'(?m)^ +(uv run .* {option} .*)$', shown)
        for name, place in places.items():
            line = line.replace(f'<{name}>', Path(place).as_posix() if isinstance(place, Path) else place)
        self.assertNotRegex(line, '[<>]', 'a place the installation record does not give')
        return subprocess.run(shlex.split(line), cwd=temporary_folder(self), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8',
                              env=dict(os.environ, **IDENTITY))

    def test_the_example_is_made_beside_the_pos_own_workspace_and_deleted_by_the_lines_of_the_routine_from_what_the_record_gives(self):
        self.assertEqual(0, installed(KIT, self.own, self.skills).returncode)
        kept, record = everything(self.own), self.record
        made = self.line('-Practice', kit=record['kit'], skills_folder=record['skills_folder'], folder=Path(record['workspace']).parent, language='fr')
        self.assertEqual(0, made.returncode, made.stdout)
        example = self.own.parent / 'PO Kit example'
        self.assertEqual(example.as_posix(), self.record['practice_workspace'])
        self.assertEqual('fr', read_json(example / 'settings.json')['languages']['default'])

        removed = self.line('-RemovePractice', kit=record['kit'], practice_workspace=self.record['practice_workspace'])
        self.assertEqual(0, removed.returncode, removed.stdout)
        self.assertFalse(example.exists())
        self.assertEqual(record, self.record)
        self.assertEqual(kept, everything(self.own))


class RemovingTests(PracticeTestCase):
    def test_a_practice_workspace_goes_whole_and_nothing_else_does_whatever_a_link_in_it_leads_to(self):
        self.assertEqual(0, installed(KIT, self.own, self.skills).returncode)
        kept, routines = everything(self.own), snapshot(self.skills, ('po-kit-installation.json',))
        self.made()
        outside = self.root / 'documents'
        write_file(outside / 'plans' / 'mine.txt', 'Mine.\n')
        link(outside, self.practice / 'at the top')
        link(self.own, self.practice / 'inbox' / 'deeper')
        link(outside, self.practice / '.git' / 'in the history')
        for path in (self.practice / 'settings.json', next((self.practice / 'inbox').glob('*.md'))):
            path.chmod(stat.S_IREAD)
        self.assertTrue(any(not os.access(path, os.W_OK) for path in (self.practice / '.git' / 'objects').rglob('*') if path.is_file()), 'no read-only file of git')

        run = self.remove(self.practice)

        self.assertEqual(0, run.returncode, run.stdout)
        self.assertEqual(f'The practice workspace is removed: {self.practice}\n', run.stdout)
        self.assertFalse(os.path.lexists(self.practice))
        self.assertEqual({'plans': None, 'plans/mine.txt': b'Mine.\n'}, everything(outside))
        self.assertEqual(kept, everything(self.own))
        self.assertEqual(routines, snapshot(self.skills, ('po-kit-installation.json',)))
        self.assertEqual(self.own.as_posix(), self.record['workspace'])
        self.assertNotIn('practice_workspace', self.record)
        self.refused(self.remove(self.practice), 'Nothing was removed.')
        self.made()

    def test_any_folder_but_a_practice_workspace_is_refused_and_left_byte_for_byte(self):
        self.assertEqual(0, installed(KIT, self.own, self.skills).returncode)
        self.made()
        # A workspace the record does not know, the PO's own wrongly marked, and folders that only borrow the mark.
        other = self.root / 'other' / 'workspace'
        self.assertEqual(0, installed(KIT, other, self.root / 'other' / 'skills').returncode)
        shutil.copyfile(self.practice / MARK, self.own / MARK)
        write_file(self.root / 'borrowed' / 'mine.txt', 'Mine.\n')
        link(self.practice / '.git', self.root / 'borrowed' / '.git')
        write_file(self.root / 'copied' / Path(MARK).name, (self.practice / MARK).read_text(encoding='utf-8'))
        write_file(self.root / 'unreadable' / MARK, 'not the mark')
        link(self.practice, self.root / 'link to it')
        link(self.own, self.root / 'link to mine')
        before = everything(self.root)
        no_mark = 'is not a practice workspace'
        for folder, reason in (
                (other, no_mark), (self.own, "holds the PO's own workspace"), (self.root / 'borrowed', no_mark), (self.root / 'copied', no_mark),
                (self.root / 'unreadable', no_mark), (self.root / 'link to it', 'is a link'), (f"{self.root / 'link to mine'}{os.sep}", 'is a link'),
                (self.root, no_mark), (self.root.parent, no_mark), (self.practice / 'inbox', no_mark), (self.practice / '.git', no_mark),
                (self.practice / 'settings.json', no_mark), (self.root / 'nowhere', no_mark), (self.skills, no_mark),
                ('', 'Give the folder'), (' ', 'Give the folder')):
            with self.subTest(folder=str(folder)):
                self.refused(self.remove(folder), reason, 'Nothing was removed.')
                self.assertEqual(before, everything(self.root))
        # Named with something else, cut at its space as a path without quotes is, or by a shortened name.
        for args in (['-RemovePractice', self.practice, '-SkillsFolder', self.skills], ['-RemovePractice', self.practice, '-Practice', self.practice],
                     ['-RemovePractice', *str(self.practice).split(' ')], ['-RemovePractice'], ['-Remove', self.practice], ['-R', self.practice]):
            with self.subTest(args=args):
                run = install(KIT, *args, cwd=self.root)
                self.assertEqual(1, run.returncode, run.stdout)
                self.assertEqual(before, everything(self.root))

    def test_a_practice_workspace_that_came_to_hold_something_of_the_pos_is_refused(self):
        self.made()
        held = self.practice / 'work' / 'theirs'
        held.mkdir(parents=True)
        git(held, 'init', '-q')
        write_file(held / 'mine.txt', 'Mine.\n')
        self.refused(self.remove(self.practice), f'holds a folder with a history of its own, {held}', 'Nothing was removed.')
        self.refused(start(self.practice / 'tools' / 'install.py', '-RemovePractice', self.practice), 'holds this installer', 'Nothing was removed.')
        mark = (self.practice / MARK).read_bytes()
        edit_json(self.practice / MARK, lambda mark: mark.update(skills_folder=(self.practice / 'views').as_posix()))
        self.refused(self.remove(self.practice), 'holds the skills folder', 'Nothing was removed.')
        (self.practice / MARK).write_bytes(mark)
        self.assertEqual(b'Mine.\n', (held / 'mine.txt').read_bytes())
        self.assertTrue((self.practice / 'settings.json').is_file())

    def test_the_pos_backups_are_never_lost_with_the_example(self):
        self.made()
        self.assertEqual(0, install(KIT, '-Workspace', self.own, '-SkillsFolder', self.skills, env=dict(os.environ, **IDENTITY)).returncode)
        inside = self.practice / 'Backups'
        inside.mkdir()
        for place in (inside, self.practice):
            edit_json(self.own / 'settings.json', lambda settings: settings.update(backup_folder=place.as_posix()))
            refused = po(self.own, 'backup')
            self.assertEqual(1, refused.returncode, refused.stdout)
            self.assertIn(f'The backup place, {place}, is in the example', refused.stdout)
        self.assertEqual([], list(self.practice.rglob('po-kit-backup-*')))
        # One made there by an earlier kit, or moved there since.
        name = f'po-kit-backup-{"0" * 32}-2026-03-09.zip'
        for place in (inside, self.practice):
            write_file(place / name, 'A backup.')
            self.refused(self.remove(self.practice), f"holds backups of the PO's work, in {place}", 'Nothing was removed.')
            self.assertEqual(b'A backup.', (place / name).read_bytes())
            self.assertTrue((self.practice / 'settings.json').is_file())
            (place / name).unlink()
        self.assertEqual(0, self.remove(self.practice).returncode)

    def test_it_waits_for_the_operation_that_runs_there(self):
        self.made()
        before = snapshot(self.practice)
        with operation_lock(self.practice):
            self.refused(self.remove(self.practice), 'operation is running on this workspace. Nothing was done.')
            self.assertEqual(before, snapshot(self.practice))
        self.assertEqual(0, self.remove(self.practice).returncode)

    def test_one_whose_day_page_is_shown_and_that_a_shell_is_in_is_removed(self):
        self.made()
        succeeded(self, self.practice, 'morning')
        succeeded(self, self.practice, 'morningview', 'start')
        shell = subprocess.Popen([sys.executable, '-c', 'import sys; print(flush=True); sys.stdin.read()'], cwd=self.practice,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(shell.communicate)
        shell.stdout.readline()

        run = self.remove(self.practice)

        self.assertEqual(0, run.returncode, run.stdout)
        self.assertNotIn('practice_workspace', self.record)
        if os.name == 'nt':
            # Windows keeps a folder that a program is in.
            self.assertEqual([], list(self.practice.iterdir()))
            self.assertIn('The empty folder stays', run.stdout)
        else:
            self.assertFalse(self.practice.exists())

    @unittest.skipUnless(os.name == 'nt', 'only Windows keeps a file that a program holds')
    def test_stopped_by_a_file_that_a_program_holds_it_says_so_and_run_again_it_finishes(self):
        self.made()
        note = next((self.practice / 'inbox').glob('*.md'))
        with open(note, 'rb'):
            self.refused(self.remove(self.practice), 'could not all be removed', note.name, 'then run this again')
            self.assertTrue(note.exists())
        run = self.remove(self.practice)
        self.assertEqual(0, run.returncode, run.stdout)
        self.assertFalse(self.practice.exists())

    def test_one_whose_making_was_stopped_is_removed_as_any_other_and_can_be_made_again(self):
        failed = install(KIT, '-Practice', self.practice, '-SkillsFolder', self.skills, env=dict(os.environ, GIT_AUTHOR_DATE='not a date', **IDENTITY))
        self.assertEqual(1, failed.returncode, failed.stdout)
        self.refused(self.make(), 'There is a practice workspace already')
        run = self.remove(self.practice)
        self.assertEqual(0, run.returncode, run.stdout)
        self.assertFalse(self.practice.exists())
        self.made()


if __name__ == '__main__':
    unittest.main()
