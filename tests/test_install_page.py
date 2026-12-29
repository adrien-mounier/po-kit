"""The install page, INSTALL.md: its commands, run as they are written, and what the documents say of it."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import unittest

from helpers import IDENTITY, KIT, edit_json, git, new_workspace, read_json, temporary_folder, write_file

sys.dont_write_bytecode = True
import install_page  # noqa: E402  the program the cloud runs on a machine without uv

SENTENCE = 'Install the PO Kit from https://github.com/adrien-mounier/po-kit and follow its install page. Ask me before you install anything on my computer.'
PROGRAM = KIT / 'tests' / 'install_page.py'


def text_of(name):
    return (KIT / name).read_text(encoding='utf-8')


class PageTests(unittest.TestCase):
    def test_the_commands_of_the_page_install_the_kit_in_the_home_folder_and_a_first_command_of_the_launcher_answers(self):
        home = temporary_folder(self).resolve() / 'home of the PO'
        home.mkdir()
        # uv keeps its own places, so that a home folder of the test's own makes it download nothing.
        places = {name: subprocess.run(['uv', *asked], capture_output=True, encoding='utf-8', check=True).stdout.strip()
                  for name, asked in (('UV_PYTHON_INSTALL_DIR', ('python', 'dir')), ('UV_CACHE_DIR', ('cache', 'dir')))}
        run = subprocess.run([sys.executable, str(PROGRAM)], capture_output=True, encoding='utf-8', errors='replace',
                             env={**os.environ, **IDENTITY, **places, 'HOME': str(home), 'USERPROFILE': str(home)})

        self.assertEqual(0, run.returncode, run.stdout + run.stderr)
        self.assertRegex(run.stdout, r'0 error\(s\)')
        record = read_json(home / '.claude' / 'skills' / 'po-kit-installation.json')
        self.assertEqual([home / 'PO workspace', home / 'PO Kit'], [Path(record[place]).resolve() for place in ('workspace', 'kit')])
        self.assertTrue((home / '.claude' / 'skills' / 'po-kit-start-daily' / 'SKILL.md').is_file(), 'the routines are not where Claude Code looks')
        self.assertEqual(install_page.ADDRESS, git(home / 'PO Kit', 'config', 'remote.origin.url').strip(), "the clone looks for its updates elsewhere than at the kit's page")

    def test_uv_is_never_installed_on_a_machine_that_is_not_the_clouds(self):
        env = {name: value for name, value in os.environ.items() if name != 'GITHUB_ACTIONS'}
        run = subprocess.run([sys.executable, str(PROGRAM), '--from-nothing'], capture_output=True, encoding='utf-8', env=env)
        self.assertNotEqual(0, run.returncode)
        self.assertIn('Nothing was done', run.stderr)

    def test_on_each_system_a_machine_without_uv_gets_it_from_its_publisher_and_finds_it_before_the_first_command_that_needs_it(self):
        for windows, official in ((True, 'powershell -ExecutionPolicy ByPass -c \'$env:PSModulePath = $null; irm https://astral.sh/uv/install.ps1 | iex\''),
                                  (False, 'curl -LsSf https://astral.sh/uv/install.sh | sh')):
            with self.subTest(windows=windows):
                lines = install_page.steps('C:/home', True, 'v1.0', windows)
                at = lines.index(official)
                self.assertIn('.local', lines[at + 1])
                self.assertFalse([line for line in lines[:at] if line.startswith('uv ')], 'uv is used before it is installed')
                self.assertIn('git -C "C:/home/PO Kit" -c advice.detachedHead=false checkout -q v1.0', lines)

    def test_the_page_asks_the_seven_questions_and_has_only_commands_that_look_before_the_answers(self):
        page = text_of('INSTALL.md')
        asked = page.split('## 2. Ask')[1].split('## 3.')[0]
        for question in ('1. May I install what is missing?', '2. Is `<home>/PO workspace` fine for your workspace?', '3. Which language: English or French?',
                         '4. Do you have notes to start with, shall we use an example, or do you have a backup to bring back?',
                         '5. (optional) Your working hours and lunch break?', '6. (optional) Where should I keep a daily backup copy?',
                         '7. (optional) Which of the tools connected to me may I read?'):
            self.assertIn(question, asked)
        before = page.split('## 2. Ask')[0]
        self.assertEqual({'echo "$HOME"', 'xcode-select -p', 'git --version', 'uv --version', 'uv python find 3.12'},
                         {line.strip() for block in re.findall(r'(?s)```\w+\n(.*?)```', before) for line in block.splitlines() if line.strip()})

    def test_every_program_of_the_kit_and_every_reference_that_the_page_names_is_there(self):
        page = text_of('INSTALL.md')
        named = set(re.findall(r'<kit>/([\w./-]+\.\w+)', page)) | {f'routines/{path}' for path in re.findall(r'<skills>/((?:po-kit-start-daily|po-kit-help)/SKILL\.md)', page)}
        self.assertLessEqual({'workspace-template/tools/install.py', 'workspace-template/tools/restore.py', 'workspace-template/tools/problem_report.py',
                              'INSTALL.md', 'routines/po-kit-start-daily/SKILL.md', 'routines/po-kit-help/SKILL.md'}, named)
        self.assertEqual([], [path for path in sorted(named) if not (KIT / path).is_file()])
        for heading, file in (('## The questions of the installation', 'workspace-template/AGENTS.md'), ('## The settings', 'workspace-template/AGENTS.md'),
                              ('## "show me on an example"', 'routines/po-kit-help/SKILL.md')):
            self.assertIn(heading, text_of(file))

    def run_line(self, line, places):
        for name, place in places.items():
            line = line.replace(f'<{name}>', Path(place).as_posix() if isinstance(place, Path) else place)
        self.assertNotRegex(line, '<[a-z]', 'a place that the test does not know')
        words = shlex.split(line)
        # The Python of the test, since uv would look for its own in the home folder that stands for the PO's.
        words = [sys.executable, '-B', *words[words.index('python') + 1:]] if words[0] == 'uv' else words
        home = str(places.get('home', ''))
        return subprocess.run(words, cwd=temporary_folder(self), capture_output=True, encoding='utf-8',
                              env={**os.environ, **({'HOME': home, 'USERPROFILE': home} if home else {})})

    def test_the_problem_report_of_an_install_holds_no_name_of_the_pos_work_whether_their_workspace_is_there_yet_or_not(self):
        workspace, home = new_workspace(self), temporary_folder(self)
        edit_json(workspace / 'settings.json', lambda settings: settings.update(clients=['harbour lagoon']))
        for place, marked in ((workspace, 'The restore failed for [name]'), (home / 'PO workspace', 'The restore failed for ')):
            with self.subTest(place=place.name):
                write_file(home / 'po-kit-error.txt', 'The restore failed for Harbour Lagoon\n')
                run = self.run_line(install_page.command('problem_report.py'), {
                    'kit': KIT, 'home': home, 'workspace': place, 'the step that failed': 'step 7', 'your name and version': 'the fake agent'})
                self.assertEqual(0, run.returncode, run.stderr)
                written = Path(run.stdout.splitlines()[0].partition(': ')[2])
                text = written.read_text(encoding='utf-8')
                self.assertIn(marked, text)
                self.assertNotRegex(text, '(?i)harbour|lagoon')
                self.assertTrue(written.is_relative_to(workspace if place == workspace else home), written)

    def test_before_the_kit_is_deleted_the_page_has_the_agent_look_for_anything_in_its_folder_that_is_not_the_kits(self):
        kit = temporary_folder(self) / 'PO Kit'
        git(kit.parent, 'clone', '-q', KIT, kit)
        # A PO's own setting must not hide what is there.
        git(kit, 'config', 'status.showUntrackedFiles', 'no')
        removal = text_of('INSTALL.md').split('## Remove the kit')[1]
        look = install_page.command('git -C "<kit>" status')
        self.assertIn(look, removal)
        self.assertLess(removal.index(look), removal.index('delete the folder'), 'looked at after it is deleted')
        self.assertEqual('', self.run_line(look, {'kit': kit}).stdout, 'the kit alone')

        own = {'PO workspace': kit / 'PO workspace' / 'settings.json', 'scratch': kit / '.scratch' / 'plan.md', 'Backups': kit / 'docs' / 'Backups' / 'copy.zip'}
        for path in own.values():
            write_file(path, 'Mine.')
        git(kit / 'PO workspace', 'init', '-q')
        said = self.run_line(look, {'kit': kit}).stdout
        for name in own:
            self.assertIn(name, said)

    def test_the_optional_answers_given_with_a_backup_to_bring_back_are_put_in_place_too(self):
        page = text_of('INSTALL.md')
        seventh, eighth = page.split('## 7. ')[1].split('\n## 8. ')
        self.assertNotIn('nor for a backup', seventh)
        self.assertIn('they are newer than the backup', seventh)
        self.assertIn('one they skipped changes nothing', seventh)
        self.assertRegex(eighth.split('\n## ')[0], r'\*\*a backup\*\*: .*which of their answers')

    def test_the_readme_gives_the_sentence_and_no_document_has_the_po_type_an_install_command(self):
        readme = ' '.join(text_of('README.md').replace('\n>', ' ').split())
        self.assertTrue(SENTENCE in readme, 'the README does not give the sentence')
        self.assertIn('https://raw.githubusercontent.com/adrien-mounier/po-kit/main/INSTALL.md', readme)
        self.assertIn('one person outside the project has installed it on a Mac', readme)
        for name in ('README.md', 'PRODUCT.md'):
            for typed in ('install.py -Workspace', 'install.py" -Workspace', 'astral.sh/uv/install', 'winget install', 'xcode-select --install', 'git clone'):
                self.assertNotIn(typed, text_of(name), name)

    def test_a_po_who_only_took_the_example_is_led_by_daily_alone_to_the_questions_of_the_page_with_nothing_more_to_say(self):
        said = 'Set up my own PO workspace'
        self.assertIn('(../po-kit-workspace-resolution.md)', text_of('routines/po-kit-start-daily/SKILL.md'))
        self.assertIn(f'On "daily", do not stop: go straight on to "{said}" in [the help](po-kit-help/SKILL.md)',
                      text_of('routines/po-kit-workspace-resolution.md'))
        for name in ('routines/po-kit-tour.md', 'routines/po-kit-help/SKILL.md'):
            self.assertNotIn('has you say to a PO who has none', text_of(name), 'another sentence for the PO to say')
        routine = text_of('routines/po-kit-help/SKILL.md')
        self.assertIn(f'"{said}"', routine.split('---')[1], 'a session that hears it does not pick the routine')
        self.assertIn(f'## "{said}"', routine)
        self.assertIn('<kit>/INSTALL.md', routine.split(f'## "{said}"')[1].split('\n## ')[0])


if __name__ == '__main__':
    unittest.main()
