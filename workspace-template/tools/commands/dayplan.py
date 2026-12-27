"""dayplan: proposes, agrees and follows the PO's day plan, state/day-plan.json and
state/day-progress.json, through tools/morning/model.py, which only these commands write. Preview
and agreement, and the progress of the day, are kept apart from the records of the register; the
launcher, tools/po.py, holds the operation lock.

    dayplan preview <file>
    dayplan agree <file> --candidate <hash> --expected-plan <hash> --source <agreement>
    dayplan progress <file> --expected-plan <hash> --expected-progress <hash>
    dayplan show
    dayplan session [11:00]     which session of the plan fits the hour, or the one the PO named, for the PO who says "let's start"

What model.py prints is printed as it is, and its exit code is the command's. Before a preview or a session, the plan follows
what the PO moved in their calendar (see bookings.py), and that is said, under "tell_the_po" in the preview.
"""
import json
from pathlib import Path
import subprocess
import sys

from register import TOOLS, WORKSPACE, assert_register_committed, load_command, say, stop, through_windows_powershell


def kept_out(file):
    """What keeps the titles of a plan out of the calendar. A file that cannot be read is model.py's to say."""
    try:
        blocks = json.loads(Path(through_windows_powershell(file)[0]).read_text(encoding='utf-8-sig'))['blocks']
        return load_command('bookings').plan_problems(blocks)
    except (OSError, ValueError, LookupError, TypeError):
        return []


def run(r):
    assert_register_committed()
    if r.arguments[:1] in (['preview'], ['agree']) and (problems := kept_out(r.arguments[1:2])):
        stop(*problems, 'Nothing was saved. Correct the plan, and show it to the PO again.')
    model = [sys.executable, '-B', str(TOOLS / 'morning' / 'model.py'), '--workspace', str(WORKSPACE), '--at', r.now, *through_windows_powershell(r.arguments)]
    told = load_command('bookings').taken_in(r) if r.arguments[:1] in (['preview'], ['session']) else []
    if told and r.arguments[:1] == ['session']:
        say(*(f'Tell the PO: {line}' for line in told))
    elif told:
        shown = subprocess.run(model, stdout=subprocess.PIPE, encoding='utf-8')
        say(*(f'Tell the PO: {line}' for line in told) if shown.returncode else
            [json.dumps({**json.loads(shown.stdout), 'tell_the_po': told}, ensure_ascii=False, indent=2)])
        return shown.returncode
    sys.stdout.flush()
    return subprocess.run(model).returncode
