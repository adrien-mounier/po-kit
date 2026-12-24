"""dayplan: proposes, agrees and follows the PO's day plan, state/day-plan.json and
state/day-progress.json, through tools/morning/model.py, which only these commands write. Preview
and agreement, and the progress of the day, are kept apart from the records of the register; the
launcher, tools/po.py, holds the operation lock.

    dayplan preview <file>
    dayplan agree <file> --candidate <hash> --expected-plan <hash> --source <agreement>
    dayplan progress <file> --expected-plan <hash> --expected-progress <hash>
    dayplan show
    dayplan session [11:00]     which session of the plan fits the hour, or the one the PO named, for the PO who says "let's start"

What model.py prints is printed as it is, and its exit code is the command's.
"""
import subprocess
import sys

from register import TOOLS, WORKSPACE, assert_register_committed, through_windows_powershell


def run(r):
    assert_register_committed()
    sys.stdout.flush()
    return subprocess.run([sys.executable, '-B', str(TOOLS / 'morning' / 'model.py'), '--workspace', str(WORKSPACE), '--at', r.now,
                           *through_windows_powershell(r.arguments)]).returncode
