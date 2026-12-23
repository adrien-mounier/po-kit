"""The install page, INSTALL.md: its commands, run as they are written, and what the documents say of it."""
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

from helpers import IDENTITY, KIT, git, read_json, temporary_folder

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
        self.assertTrue((home / '.claude' / 'skills' / 'daily' / 'SKILL.md').is_file(), 'the routines are not where Claude Code looks')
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
        named = set(re.findall(r'<kit>/([\w./-]+\.\w+)', page)) | {f'routines/{path}' for path in re.findall(r'<skills>/((?:daily|po-kit)/SKILL\.md)', page)}
        self.assertLessEqual({'workspace-template/tools/install.py', 'workspace-template/tools/restore.py', 'workspace-template/tools/problem_report.py',
                              'INSTALL.md', 'routines/daily/SKILL.md', 'routines/po-kit/SKILL.md'}, named)
        self.assertEqual([], [path for path in sorted(named) if not (KIT / path).is_file()])
        for heading, file in (('## The questions of the installation', 'workspace-template/AGENTS.md'), ('## The settings', 'workspace-template/AGENTS.md'),
                              ('## "show me on an example"', 'routines/po-kit/SKILL.md')):
            self.assertIn(heading, text_of(file))

    def test_the_readme_gives_the_sentence_and_no_document_has_the_po_type_an_install_command(self):
        readme = ' '.join(text_of('README.md').replace('\n>', ' ').split())
        self.assertTrue(SENTENCE in readme, 'the README does not give the sentence')
        self.assertIn('https://raw.githubusercontent.com/adrien-mounier/po-kit/main/INSTALL.md', readme)
        self.assertIn('**In preparation.**', readme)
        for name in ('README.md', 'PRODUCT.md'):
            for typed in ('install.py -Workspace', 'install.py" -Workspace', 'astral.sh/uv/install', 'winget install', 'xcode-select --install', 'git clone'):
                self.assertNotIn(typed, text_of(name), name)

    def test_a_po_who_only_took_the_example_is_led_from_the_words_they_are_given_to_the_questions_of_the_page(self):
        said = 'Set up my own PO workspace'
        self.assertIn(f'`{said}`', text_of('routines/po-kit-workspace-resolution.md'))
        routine = text_of('routines/po-kit/SKILL.md')
        self.assertIn(f'"{said}"', routine.split('---')[1], 'a session that hears it does not pick the routine')
        self.assertIn(f'## "{said}"', routine)
        self.assertIn('<kit>/INSTALL.md', routine.split(f'## "{said}"')[1].split('\n## ')[0])


if __name__ == '__main__':
    unittest.main()
