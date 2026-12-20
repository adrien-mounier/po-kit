"""The arguments the kit hands a program are the ones the program received from the register tool in
PowerShell, on every system (#59). Windows PowerShell 5.1 put an argument that holds a space between
quotes without minding the quotes inside it, and left an empty one out: the program then read "Weekly
"sync" review" as "Weekly sync review". An old fault, kept until its ticket corrects it (#92)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import KIT_ROOT, new_kit_only, new_workspace

sys.dont_write_bytecode = True
sys.path.insert(0, str(KIT_ROOT / 'workspace-template' / 'tools'))
from register import through_windows_powershell

NOW = '2026-03-02T08:30:00+01:00'
CORPUS = ['Weekly "sync" review', 'say "hi"', '', 'a""b c', 'a ""b c', 'Harbour Bank', 'C:\\Example Bank\\notes\\',
          'end s\\', '"North Bank" pilot', 'team "big mail', "Réunion d'équipe → démo", 'x\\"y z', 'a\\\\"b c d',
          'tab\there', 'two\nlines', '\\"x y', 'x "y""z" w', '"" ""', 'plain', 'a""""b c']
# Prints what Windows PowerShell 5.1 handed each program: Python, which uv starts in the same way,
# and powershell.exe, which the launcher in PowerShell started the register tool through. Git read
# its command line as powershell.exe does until Git for Windows 2.56, which reads it as Python does.
PROBE = r"""param([string]$Words, [string]$Python, [string]$Reader, [string]$Echo)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$list = [IO.File]::ReadAllText($Words, [Text.Encoding]::UTF8) | ConvertFrom-Json
foreach ($word in $list) {
    $fromPython = & $Python $Reader 'start' $word 'end'
    $fromPowerShell = & powershell.exe -NoProfile -NonInteractive -File $Echo 'start' $word 'end'
    [Console]::Out.WriteLine((ConvertTo-Json -Compress -InputObject @("$fromPython", "$fromPowerShell")))
}
"""


@new_kit_only("the new tool's reproduction of the arguments Windows PowerShell 5.1 handed on")
class ArgumentTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Windows PowerShell 5.1 runs on Windows only')
    def test_the_kit_hands_a_program_what_windows_powershell_handed_it(self):
        temporary = tempfile.TemporaryDirectory(prefix='po-kit-tests-arguments ')
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        (folder / 'probe.ps1').write_text(PROBE, encoding='ascii')
        (folder / 'reader.py').write_text('import json, sys\nprint(json.dumps(sys.argv[1:]))\n', encoding='ascii')
        (folder / 'words.json').write_text(json.dumps(CORPUS), encoding='utf-8')
        (folder / 'echo.ps1').write_text("[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false\n"
                                         "[Console]::Out.WriteLine((ConvertTo-Json -Compress -InputObject @($args)))\n", encoding='ascii')

        done = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-File', str(folder / 'probe.ps1'),
                               '-Words', str(folder / 'words.json'), '-Python', sys.executable, '-Reader', str(folder / 'reader.py'),
                               '-Echo', str(folder / 'echo.ps1')],
                              capture_output=True)

        self.assertEqual(0, done.returncode, done.stderr.decode('utf-8', 'replace'))
        handed = [json.loads(line) for line in done.stdout.decode('utf-8').splitlines()]
        self.assertEqual(len(CORPUS), len(handed))
        for word, (python, powershell) in zip(CORPUS, handed):
            with self.subTest(word=word):
                self.assertEqual(json.loads(python), through_windows_powershell(['start', word, 'end']))
                self.assertEqual(json.loads(powershell), through_windows_powershell(['start', word, 'end'], 'git'))

    def test_the_launcher_hands_the_register_tool_a_date_with_quotes_as_windows_powershell_did(self):
        workspace = new_workspace(self)

        done = subprocess.run([sys.executable, '-B', str(workspace / 'tools' / 'po.py'), 'check', '-Today', '2026 "03" 02', '-Now', NOW],
                              capture_output=True)

        self.assertIn("The date given as today must be an ISO date (yyyy-mm-dd), not '2026 03 02'.", done.stdout.decode('utf-8'))

    def test_apply_commits_a_source_name_with_quotes_as_windows_powershell_handed_it_to_git(self):
        workspace = new_workspace(self)
        connections = json.loads((workspace / 'connections.json').read_text(encoding='utf-8'))
        connections['squad "pilot" chat'] = {'mode': 'off'}
        (workspace / 'connections.json').write_text(json.dumps(connections), encoding='utf-8')
        subprocess.run(['git', '-C', str(workspace), 'commit', '-qam', 'A chat of the squad'], check=True)
        (workspace / 'state' / 'proposal.json').write_text(json.dumps({
            'collected_at': NOW, 'sources_read': [], 'sources_not_covered': ['squad "pilot" chat'],
            'notes_processed': [], 'unclassified': [], 'operations': []}), encoding='utf-8')

        done = subprocess.run([sys.executable, '-B', str(workspace / 'tools' / 'po.py'), 'apply', '-Now', NOW], capture_output=True)

        self.assertEqual(0, done.returncode, done.stdout.decode('utf-8', 'replace'))
        body = subprocess.run(['git', '-C', str(workspace), 'log', '-1', '--format=%b'], capture_output=True, encoding='utf-8').stdout
        self.assertEqual(['settle the collect of 2026-03-02T08:30:00+01:00', 'not covered: squad pilot chat'], body.strip().splitlines())


if __name__ == '__main__':
    unittest.main()
