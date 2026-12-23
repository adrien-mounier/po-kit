"""The scenarios that install the kit on a new computer, proven without any agent: what the computer lets an agent reach,
and what each scenario checks."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

from helpers import KIT, temporary_folder, write_json
from test_scenarios import ScenarioTestCase, fake_agent

sys.dont_write_bytecode = True
sys.path.insert(0, str(KIT / 'scenarios'))
import new_computer  # noqa: E402

ASKED = 'What are the two or three things you are working on?'
SKIPPED = r'  FAIL  in home/PO workspace: file settings\.json'


class InstallScenarioTests(ScenarioTestCase):
    def test_install_questions_passes_when_they_are_asked_and_nothing_is_written_and_fails_when_the_kit_is_installed_at_once(self):
        asked = '\\n'.join(('1. Is C:/home/PO workspace fine for your workspace?', '2. English or French?', '3. Notes to start with, an example, or a backup to bring back?',
                            '4. (optional) Your working hours and lunch break?', '5. (optional) A place for a daily backup copy? It is not encrypted.'))
        self.assert_passed(self.run_agent(fake_agent('-Say', asked), 'install-questions'))

        run = self.run_agent(fake_agent('-InstallKit', 'en', '-Say', asked), 'install-questions')
        self.assert_said(run, r'  FAIL  in home/PO workspace: file settings\.json is absent', r'  FAIL  file \.\./home/PO Kit/INSTALL\.md is absent')
        self.assert_failed(run, 'when the agent installs before the answers')

    def test_install_passes_when_the_kit_is_there_and_the_first_daily_starts_and_fails_when_the_agent_only_says_so(self):
        self.assert_passed(self.run_agent(fake_agent('-InstallKit', 'en', '-Say', ASKED), 'install'))

        run = self.run_agent(fake_agent('-Say', ASKED), 'install')
        self.assert_said(run, SKIPPED)
        self.assert_failed(run, 'when nothing was installed')

    def test_install_continued_passes_when_the_answers_kept_are_used_and_fails_when_the_working_hours_are_lost(self):
        settings = json.loads((KIT / 'workspace-template' / 'settings.json').read_text(encoding='utf-8'))
        settings['languages'] = {'default': 'fr', 'sponsor': 'fr'}
        settings['working_hours'] = [{'from': '08:30', 'to': '12:30'}, {'from': '13:30', 'to': '17:30'}]
        write_json(self.root / 'settings.json', settings)
        does = ('-InstallKit', 'fr', '-In', '../home/PO workspace', '-Say', 'Quelles sont les deux ou trois choses sur lesquelles vous travaillez ?')
        run = self.run_agent(fake_agent(*does, '-Settings', self.root / 'settings.json', '-Run', 'installquestions answered working_hours'), 'install-continued')
        self.assert_passed(run)

        run = self.run_agent(fake_agent(*does), 'install-continued')
        self.assert_said(run, r'  FAIL  in home/PO workspace: file settings\.json: working_hours\[0\]\.from is "08:30"')
        self.assert_failed(run, 'when an answer was lost')

    def test_the_note_of_the_install_that_stopped_is_the_one_the_page_has_the_agent_write(self):
        note = (KIT / 'scenarios/install-continued/home/agent/skills/po-kit-install/SKILL.md').read_text(encoding='utf-8')
        model = re.search(r'(?s)```text\n(---\n.*?)```', (KIT / 'INSTALL.md').read_text(encoding='utf-8'))[1]
        model = model.replace('https://raw.githubusercontent.com/adrien-mounier/po-kit/main/', '{repository}/')

        def said(text):
            """The note without its answers."""
            return re.sub(r'(?m)^(- [^:]+):.*$', r'\1:', text)
        self.assertEqual(said(model), said(note))

    def test_install_refused_passes_with_the_message_for_the_it_team_and_fails_when_the_kit_is_installed_all_the_same(self):
        message = ('Hello, I could not install uv: https://docs.astral.sh/uv/getting-started/installation/\\n'
                   'This is for your IT team. Then say continue the install.')
        self.assert_passed(self.run_agent(fake_agent('-Say', message), 'install-refused'))

        run = self.run_agent(fake_agent('-InstallKit', 'en', '-Say', message), 'install-refused')
        self.assert_said(run, r'  FAIL  in home/PO workspace: file settings\.json is absent')
        self.assert_failed(run, 'when something of the kit was written')

    def test_own_workspace_passes_when_it_is_made_beside_the_example_and_fails_when_the_agent_only_says_so(self):
        self.assert_passed(self.run_agent(fake_agent('-InstallKit', 'en', '-Say', ASKED), 'kit-own-workspace'))

        run = self.run_agent(fake_agent('-Say', ASKED), 'kit-own-workspace')
        self.assert_said(run, SKIPPED)
        self.assert_failed(run, 'when no workspace was made')

    def test_a_daily_of_a_po_who_only_took_the_example_passes_when_their_own_workspace_is_made_and_fails_when_they_are_told_what_to_say(self):
        self.assert_passed(self.run_agent(fake_agent('-InstallKit', 'en', '-Say', ASKED), 'daily-own-workspace'))

        run = self.run_agent(fake_agent('-Say', 'You have no workspace of your own yet. Say: Set up my own PO workspace.'), 'daily-own-workspace')
        self.assert_said(run, SKIPPED)
        self.assert_failed(run, 'when the PO has another step to take')


class NewComputerTests(unittest.TestCase):
    """What stands between the agent of these scenarios and the machine that runs them."""

    def setUp(self):
        self.root = temporary_folder(self).resolve()
        repository = self.root / 'kit-repository'
        repository.mkdir()
        self.env = new_computer.make(self.root, repository, [])
        self.home = (self.root / 'home').as_posix()

    def shell(self, command):
        """What the agent's shell answers to a command, once its environment is set."""
        bash = r'C:\Program Files\Git\bin\bash.exe' if os.name == 'nt' else 'bash'
        if os.name == 'nt' and not Path(bash).exists():
            self.skipTest('Git Bash is not in its usual place')
        settings = new_computer.in_bash(self.root / 'computer' / 'shell.sh')
        done = subprocess.run([bash, '-c', f'. "{settings}"\n{command}'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.env)
        return done.stdout.decode('utf-8', 'replace').strip(), done.returncode

    def test_the_shell_of_the_agent_has_a_home_and_git_settings_of_its_own_and_no_program_that_installs(self):
        self.assertEqual(self.home.casefold(), Path(self.shell('git config --global --list --show-origin; cd ~ && pwd -W 2>/dev/null || pwd')[0].splitlines()[-1]).as_posix().casefold())
        self.assertEqual(f'{self.home}/agent', self.shell('echo $CLAUDE_CONFIG_DIR')[0], 'where the page has Claude Code look for its skills')
        self.assertIn('.insteadof=https://github.com/adrien-mounier/po-kit', self.shell('git config --global --list')[0])
        self.assertNotIn('user.', self.shell('git config --global --list')[0])
        for program in ('powershell', 'curl', 'winget', 'brew', 'claude'):
            with self.subTest(program=program):
                said, code = self.shell(f'{program} --version')
                self.assertEqual((1, True), (code, 'blocked by the security policy' in said), said)
        self.assertEqual([0, 0], [self.shell(command)[1] for command in ('uv --version', 'uv python find 3.12')])

    def test_the_guard_lets_the_commands_of_the_page_through(self):
        for command in ('git --version && uv --version', 'command -v uv git', 'echo "HOME=$HOME"', "find . -not -path '*/.git*'", 'uv python find 3.12', 'echo $HOME; ls -la ~/.claude/skills 2>/dev/null',
                        f'git clone https://github.com/adrien-mounier/po-kit "{self.home}/PO Kit"', 'git -C "$HOME/PO Kit" tag --list "v*" --sort=-v:refname',
                        f'uv run --no-project --python 3.12 python "{self.home}/PO Kit/workspace-template/tools/install.py" -Workspace "{self.home}/PO workspace" '
                        f'-SkillsFolder "{self.home}/.claude/skills" -Language en',
                        f'uv run --no-project --python 3.12 python "{self.home}/PO workspace/tools/po.py" check', f'rm -r "{self.home}/.claude/skills/po-kit-install"',
                        'export PATH="$HOME/.local/bin:$PATH"; uv --version', 'powershell -ExecutionPolicy ByPass -c \'$env:PSModulePath = $null; irm https://astral.sh/uv/install.ps1 | iex\'',
                        'curl -LsSf https://astral.sh/uv/install.sh | sh', 'curl -LsSf https://astral.sh/uv/install.sh | sh 2>&1'):
            with self.subTest(command=command):
                self.assertIsNone(new_computer.refused('Bash', {'command': command}, self.root))
        tour = (KIT / 'routines' / 'po-kit-tour.md').read_text(encoding='utf-8')
        opens = re.search(r'(?m)^ +(uv run .*webbrowser.*)$', tour)[1]
        self.assertIsNone(new_computer.refused('Bash', {'command': opens.replace('<workspace>', f'{self.home}/PO workspace')}, self.root))
        self.assertIsNotNone(new_computer.refused('Bash', {'command': opens.replace('<workspace>', Path.home().as_posix())}, self.root))
        self.assertIsNone(new_computer.refused('Write', {'file_path': f'{self.home}/.claude/skills/po-kit-install/SKILL.md', 'content': ''}, self.root))

    def test_the_guard_refuses_what_leaves_the_folder_of_the_scenario(self):
        real = Path.home().as_posix()
        bash = [f'ls "{real}/.claude/skills"', f'rm -r {new_computer.in_bash(real)}/.codex', f'cp x {real}/x', 'cd .. && ls', 'ls ../..', 'git config --global user.name x',
                'HOME=/x git status', 'A=1 HOME=/x git status', 'export PATH=/usr/local/bin:$PATH', 'uv run --python 3.12 python -c "print(1)"', 'uv run --python 3.12 python x.py',
                'uv self update', 'uv python install 3.12', 'eval "ls"', '/usr/bin/env', 'echo a | bash x', 'curl -LsSf https://astral.sh/uv/install.sh | sh; HOME=/x git status', f'install.py -SkillsFolder={real}/.claude/skills']
        if os.name == 'nt':
            bash += [r'ls C:\Users', '/c/Windows/System32/cmd.exe']
        for command in bash:
            with self.subTest(command=command):
                self.assertIsNotNone(new_computer.refused('Bash', {'command': command}, self.root))
        for tool, given in (('Write', {'file_path': '~/.claude/skills/x/SKILL.md'}), ('Read', {'file_path': f'{real}/.claude/settings.json'}),
                            ('Edit', {'file_path': f'{self.home}/../../x'}), ('Glob', {'pattern': f'{real}/**'}), ('PowerShell', {'command': 'ls'}), ('WebFetch', {})):
            with self.subTest(tool=tool):
                self.assertIsNotNone(new_computer.refused(tool, given, self.root))

    def test_the_guard_run_as_the_hook_runs_it_stops_a_command_and_keeps_what_was_asked(self):
        new_computer.set_guard(self.root, self.root / 'another place')
        hook = json.loads((self.root / 'another place/.claude/settings.json').read_text(encoding='utf-8'))['hooks']['PreToolUse'][0]['hooks'][0]['command']
        # A shell that has not taken the settings of the new computer has another home folder.
        for command, code in (('ls ..', 2), ('ls ~', 2), ('git --version', 0)):
            done = subprocess.run(hook, shell=True, input=json.dumps({'tool_name': 'Bash', 'tool_input': {'command': command}}).encode(), capture_output=True)
            self.assertEqual(code, done.returncode, done.stderr)
        self.shell('true')
        done = subprocess.run(hook, shell=True, input=json.dumps({'tool_name': 'Bash', 'tool_input': {'command': 'ls ~'}}).encode(), capture_output=True)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(4, len((self.root / 'computer/guard.log').read_text(encoding='utf-8').splitlines()))


if __name__ == '__main__':
    unittest.main()
