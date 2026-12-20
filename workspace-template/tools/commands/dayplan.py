"""dayplan: proposes, agrees and follows the PO's day plan, state/day-plan.json and
state/day-progress.json, through tools/morning/model.py, which only these commands write. Preview
and agreement, and the progress of the day, are kept apart from the records of the register; the
launcher, tools/po.ps1, holds the operation lock.

    dayplan preview <file>
    dayplan agree <file> --candidate <hash> --expected-plan <hash> --source <agreement>
    dayplan progress <file> --expected-plan <hash> --expected-progress <hash>
    dayplan show

What model.py prints is printed as it is, and its exit code is the command's.
"""
import subprocess
import sys

from register import TOOLS, WORKSPACE, assert_register_committed


def native_argument(text):
    """An argument as Windows PowerShell 5.1 wrote it on the command line of a program: quoted when
    it holds white space outside quotes, its own quotes left as they are, and nothing when it is
    empty. model.py has always read its arguments so: an old fault, kept until a ticket of its own
    corrects it."""
    quotes, spaced = 0, False
    for c in text:
        if c == '"':
            quotes += 1
        elif c.isspace() and quotes % 2 == 0:
            spaced = True
    return f'"{text}"' if spaced else text


def run(r):
    assert_register_committed()
    command = [sys.executable, '-B', str(TOOLS / 'morning' / 'model.py'), '--workspace', str(WORKSPACE), '--at', r.now]
    if sys.platform == 'win32':
        # ponytail: Windows only, as the register tool in PowerShell; a list everywhere once the
        # ticket of that old fault lands.
        command = subprocess.list2cmdline(command) + ''.join(' ' + native_argument(word) for word in r.arguments if word)
    sys.stdout.flush()
    return subprocess.run(command).returncode
